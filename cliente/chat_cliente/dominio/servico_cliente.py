"""Regras do cliente: sessão, conversas, presença e digitação.

É a ÚNICA porta de entrada da interface gráfica. A interface chama os métodos
públicos daqui e recebe de volta "eventos" por um ouvinte, que é chamado a partir
de OUTRAS threads (recepção, temporizador). Por isso o ouvinte da interface deve
apenas enfileirar o evento, nunca mexer em widgets diretamente.

Eventos emitidos (nome -> dados):
    registro_respondido  {sucesso, mensagem}
    acesso_respondido    {sucesso, mensagem}
    contatos_atualizados {}
    presenca_alterada    {contato, online}
    mensagem_recebida    {contato, remetente, texto, timestamp}
    digitacao_alterada   {contato, digitando}
    conexao_perdida      {mensagem}
    erro_conexao         {mensagem}   (falha ao conectar para registrar/entrar)
    erro                 {mensagem}   (erro informado pelo servidor)
"""

import logging
import threading
import time
from typing import Callable, Optional

from ..infraestrutura.persistencia.historico_local import HistoricoLocal
from ..infraestrutura.rede.conexao_servidor import ConexaoServidor, ErroDeConexao
from ..infraestrutura.rede.protocolo import (
    AVISO_DIGITACAO, ENTREGA_MENSAGEM, ERRO, FILA_OFFLINE, FIM_DIGITACAO, INICIO_DIGITACAO,
    LISTA_CONTATOS, MENSAGEM, MUDANCA_PRESENCA, PEDIDO_ACESSO, REGISTRO, RESPOSTA_ACESSO,
    RESPOSTA_REGISTRO, dados_mensagem)

registro = logging.getLogger(__name__)

SEGUNDOS_PARA_FIM_DIGITACAO = 2.0  # sem teclar por esse tempo = "parou de digitar"


class ServicoCliente:
    def __init__(self, conexao: ConexaoServidor, historico: HistoricoLocal):
        self._conexao = conexao
        self._historico = historico
        self._ouvinte: Optional[Callable[[str, dict], None]] = None
        self._trava = threading.RLock()
        # Serializa tentativas de conectar sem segurar a trava geral (conectar pode demorar)
        self._trava_conexao = threading.Lock()

        self._destino: Optional[tuple[str, int]] = None   # (host, porta) da conexão atual
        self._ativo = False                               # há uma conexão em uso?
        self.usuario: Optional[str] = None                # preenchido após o login
        self._usuario_pendente: Optional[str] = None      # quem tentou logar (aguardando resposta)
        self._contatos: dict[str, bool] = {}              # contato -> está online?
        self._digitando: set[str] = set()                 # contatos que estão digitando para mim

        self._contato_em_digitacao: Optional[str] = None  # para quem EU estou digitando
        self._temporizador_digitacao: Optional[threading.Timer] = None

        # Para cada evento do servidor, qual método trata
        self._tratadores = {
            RESPOSTA_REGISTRO: self._ao_resposta_registro,
            RESPOSTA_ACESSO: self._ao_resposta_acesso,
            LISTA_CONTATOS: self._ao_lista_contatos,
            ENTREGA_MENSAGEM: self._registrar_mensagem_recebida,
            FILA_OFFLINE: self._ao_fila_offline,
            AVISO_DIGITACAO: self._ao_aviso_digitacao,
            MUDANCA_PRESENCA: self._ao_mudanca_presenca,
            ERRO: lambda dados: self._emitir("erro", {"mensagem": dados.get("mensagem", "Erro")}),
        }

    def definir_ouvinte(self, ouvinte: Callable[[str, dict], None]) -> None:
        self._ouvinte = ouvinte

    # ------------------------------------------------------------------
    # Ações pedidas pela interface
    # ------------------------------------------------------------------
    def registrar(self, host: str, porta: int, usuario: str, senha: str) -> None:
        """Pede o registro de uma conta nova (resposta no evento registro_respondido)."""
        self._em_segundo_plano(self._conectar_e_enviar, host, porta, REGISTRO,
                               {"usuario": usuario, "senha": senha})

    def entrar(self, host: str, porta: int, usuario: str, senha: str) -> None:
        """Pede acesso ao chat (resposta no evento acesso_respondido)."""
        self._usuario_pendente = usuario
        self._em_segundo_plano(self._conectar_e_enviar, host, porta, PEDIDO_ACESSO,
                               {"usuario": usuario, "senha": senha})

    def sair(self) -> None:
        """Encerra a sessão por vontade do usuário (não gera evento de conexão perdida)."""
        self.encerrar_digitacao()
        with self._trava:
            self._ativo = False
        self._conexao.fechar()
        self._limpar_sessao()

    def enviar_mensagem(self, contato: str, texto: str) -> Optional[dict]:
        """Envia e guarda no histórico. Devolve a mensagem enviada, ou None se não foi possível."""
        texto = texto.strip()
        if not texto or self.usuario is None:
            return None
        self.encerrar_digitacao()  # enviar a mensagem encerra o "digitando…"

        timestamp = int(time.time() * 1000)
        try:
            self._conexao.enviar(MENSAGEM, dados_mensagem(self.usuario, contato, timestamp, texto))
        except ErroDeConexao as erro:
            self._tratar_perda_de_conexao(str(erro))
            return None
        self._historico.salvar(self.usuario, contato, self.usuario, texto, timestamp)
        return {"remetente": self.usuario, "texto": texto, "timestamp": timestamp}

    def notificar_digitacao(self, contato: str) -> None:
        """A interface chama a cada tecla: manda 'início de digitação' uma vez e
        agenda o 'fim' para daqui a 2 s sem teclas."""
        if self.usuario is None:
            return
        if self._contato_em_digitacao not in (None, contato):
            self.encerrar_digitacao()  # trocou de conversa digitando
        with self._trava:
            if self._contato_em_digitacao != contato:
                self._contato_em_digitacao = contato
                self._enviar_sem_falhar(INICIO_DIGITACAO, {"destinatario": contato})
            if self._temporizador_digitacao:
                self._temporizador_digitacao.cancel()
            self._temporizador_digitacao = threading.Timer(
                SEGUNDOS_PARA_FIM_DIGITACAO, self.encerrar_digitacao)
            self._temporizador_digitacao.daemon = True
            self._temporizador_digitacao.start()

    def encerrar_digitacao(self) -> None:
        """Avisa o servidor que parei de digitar (se eu estava digitando)."""
        with self._trava:
            if self._temporizador_digitacao:
                self._temporizador_digitacao.cancel()
                self._temporizador_digitacao = None
            contato, self._contato_em_digitacao = self._contato_em_digitacao, None
        if contato:
            self._enviar_sem_falhar(FIM_DIGITACAO, {"destinatario": contato})

    # ------------------------------------------------------------------
    # Consultas (a interface lê o estado por aqui, nunca do socket ou do disco)
    # ------------------------------------------------------------------
    def contatos(self) -> list[tuple[str, bool]]:
        """[(nome, online)] com os online primeiro e depois em ordem alfabética."""
        with self._trava:
            itens = list(self._contatos.items())
        return sorted(itens, key=lambda item: (not item[1], item[0].lower()))

    def contato_esta_online(self, contato: str) -> bool:
        return self._contatos.get(contato, False)

    def contato_esta_digitando(self, contato: str) -> bool:
        return contato in self._digitando

    def historico_com(self, contato: str) -> list[dict]:
        """Conversa completa com um contato, lida do histórico local."""
        if self.usuario is None:
            return []
        return self._historico.listar(self.usuario, contato)

    # ------------------------------------------------------------------
    # Conexão
    # ------------------------------------------------------------------
    def _em_segundo_plano(self, funcao, *argumentos) -> None:
        """Roda em outra thread para a tela não congelar enquanto conecta."""
        threading.Thread(target=funcao, args=argumentos, name="conexao", daemon=True).start()

    def _conectar_e_enviar(self, host: str, porta: int, tipo: str, dados: dict) -> None:
        try:
            self._conectar_se_preciso(host, porta)
            self._conexao.enviar(tipo, dados)
        except ErroDeConexao as erro:
            self._conexao.fechar()
            with self._trava:
                self._ativo = False
            self._emitir("erro_conexao", {"mensagem": str(erro)})

    def _conectar_se_preciso(self, host: str, porta: int) -> None:
        """Reaproveita a conexão aberta (ex.: registrou e agora vai entrar) ou abre outra."""
        with self._trava_conexao:
            if self._ativo and self._destino == (host, porta):
                return
            self._conexao.fechar()
            self._conexao.conectar(host, porta)  # pode demorar: não segura a trava geral
            with self._trava:
                self._destino = (host, porta)
                self._ativo = True
            self._conexao.iniciar_recepcao(self._receber_pacote, self._tratar_perda_de_conexao)

    def _tratar_perda_de_conexao(self, motivo: str) -> None:
        """Conexão caiu sem o usuário pedir: limpa tudo e avisa a interface (uma vez só)."""
        with self._trava:
            if not self._ativo:
                return
            self._ativo = False
        self.encerrar_digitacao_local()
        self._conexao.fechar()
        self._limpar_sessao()
        self._emitir("conexao_perdida", {"mensagem": motivo})

    def encerrar_digitacao_local(self) -> None:
        """Descarta o estado de digitação sem tentar avisar o servidor (a conexão já caiu)."""
        with self._trava:
            if self._temporizador_digitacao:
                self._temporizador_digitacao.cancel()
                self._temporizador_digitacao = None
            self._contato_em_digitacao = None

    def _limpar_sessao(self) -> None:
        with self._trava:
            self.usuario = None
            self._usuario_pendente = None
            self._contatos = {}
            self._digitando = set()

    def _enviar_sem_falhar(self, tipo: str, dados: dict) -> None:
        """Para eventos de digitação: se falhar, a thread de recepção detecta a queda."""
        try:
            self._conexao.enviar(tipo, dados)
        except ErroDeConexao:
            pass

    # ------------------------------------------------------------------
    # Eventos vindos do servidor (executam na thread de recepção)
    # ------------------------------------------------------------------
    def _receber_pacote(self, tipo: str, dados: dict) -> None:
        tratador = self._tratadores.get(tipo)
        if tratador is None:
            registro.warning("Evento desconhecido do servidor: %s", tipo)
            return
        try:
            tratador(dados)
        except (KeyError, TypeError, ValueError):
            registro.exception("Pacote '%s' com campos inválidos", tipo)

    def _ao_resposta_registro(self, dados: dict) -> None:
        self._emitir("registro_respondido",
                     {"sucesso": bool(dados["sucesso"]), "mensagem": dados["mensagem"]})

    def _ao_resposta_acesso(self, dados: dict) -> None:
        sucesso = bool(dados["sucesso"])
        if sucesso:
            self.usuario = self._usuario_pendente
        self._emitir("acesso_respondido", {"sucesso": sucesso, "mensagem": dados["mensagem"]})

    def _ao_lista_contatos(self, dados: dict) -> None:
        with self._trava:
            self._contatos = {c["usuario"]: bool(c["online"]) for c in dados["contatos"]}
        self._emitir("contatos_atualizados", {})

    def _ao_fila_offline(self, dados: dict) -> None:
        """Mensagens retidas enquanto eu estava offline: tratadas uma a uma, em ordem."""
        for pacote in dados["mensagens"]:
            self._registrar_mensagem_recebida(pacote)

    def _registrar_mensagem_recebida(self, pacote: dict) -> None:
        """Guarda a mensagem no histórico e avisa a interface."""
        contato = pacote["remetente"]
        with self._trava:
            self._contatos.setdefault(contato, False)
        self._historico.salvar(self.usuario, contato, contato, pacote["texto"], pacote["timestamp"])
        self._emitir("mensagem_recebida", {
            "contato": contato, "remetente": contato,
            "texto": pacote["texto"], "timestamp": pacote["timestamp"]})

    def _ao_aviso_digitacao(self, dados: dict) -> None:
        contato, digitando = dados["usuario"], bool(dados["digitando"])
        if digitando:
            self._digitando.add(contato)
        else:
            self._digitando.discard(contato)
        self._emitir("digitacao_alterada", {"contato": contato, "digitando": digitando})

    def _ao_mudanca_presenca(self, dados: dict) -> None:
        contato, online = dados["usuario"], bool(dados["online"])
        with self._trava:
            self._contatos[contato] = online
        if not online:
            self._digitando.discard(contato)  # quem saiu não está mais digitando
        self._emitir("presenca_alterada", {"contato": contato, "online": online})

    def _emitir(self, evento: str, dados: dict) -> None:
        if self._ouvinte:
            self._ouvinte(evento, dados)
