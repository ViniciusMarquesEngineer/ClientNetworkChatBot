"""Janela principal: liga as telas ao ServicoCliente.

REGRA DE OURO DO TKINTER: só a thread da interface pode mexer nos widgets.
Os eventos do serviço chegam de outras threads (recepção, temporizador), então o
ouvinte apenas os coloca em uma fila, e a interface esvazia a fila a cada 100 ms
com `after`. Assim a tela nunca congela esperando o socket.
"""

import logging
import queue
import tkinter as tk
from tkinter import messagebox, ttk

from ..configuracao import Configuracao
from ..dominio.servico_cliente import ServicoCliente
from .tela_conversas import TelaConversas
from .tela_login import TelaLogin

registro = logging.getLogger(__name__)

INTERVALO_FILA_MS = 100


class JanelaPrincipal(tk.Tk):
    def __init__(self, servico: ServicoCliente, configuracao: Configuracao):
        super().__init__()
        self.title("Chat")
        self.geometry("820x540")
        self.minsize(640, 420)
        ttk.Style(self).theme_use("clam" if "clam" in ttk.Style(self).theme_names() else "default")

        self._servico = servico
        self._contato_atual = None
        self._fila_eventos: queue.Queue = queue.Queue()
        # Chamado por OUTRAS threads: só enfileira (queue.Queue é thread-safe)
        servico.definir_ouvinte(lambda evento, dados: self._fila_eventos.put((evento, dados)))

        self._tela_login = TelaLogin(
            self, configuracao.host_padrao, configuracao.porta_padrao,
            ao_entrar=self._pedir_entrada, ao_registrar=self._pedir_registro)
        self._tela_conversas = TelaConversas(
            self, ao_selecionar_contato=self._selecionar_contato, ao_enviar=self._enviar,
            ao_digitar=self._digitou, ao_sair=self._sair)

        # Para cada evento do serviço, qual método atualiza a tela
        self._tratadores = {
            "registro_respondido": self._ao_registro_respondido,
            "acesso_respondido": self._ao_acesso_respondido,
            "contatos_atualizados": self._ao_contatos_atualizados,
            "presenca_alterada": self._ao_presenca_alterada,
            "mensagem_recebida": self._ao_mensagem_recebida,
            "digitacao_alterada": self._ao_digitacao_alterada,
            "conexao_perdida": self._ao_conexao_perdida,
            "erro_conexao": self._ao_erro_conexao,
            "erro": self._ao_erro,
        }

        self._mostrar(self._tela_login)
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar_janela)
        self.after(INTERVALO_FILA_MS, self._processar_fila)

    # ------------------------------------------------------------------
    # Fila de eventos
    # ------------------------------------------------------------------
    def _processar_fila(self) -> None:
        """Roda na thread da interface: aplica na tela os eventos que chegaram."""
        while True:
            try:
                evento, dados = self._fila_eventos.get_nowait()
            except queue.Empty:
                break
            try:
                self._tratadores[evento](dados)
            except Exception:  # um erro de tela não pode parar o processamento da fila
                registro.exception("Erro ao tratar o evento '%s'", evento)
        self.after(INTERVALO_FILA_MS, self._processar_fila)

    def _mostrar(self, tela: ttk.Frame) -> None:
        """Mostra uma tela por vez, ocupando a janela inteira."""
        for outra in (self._tela_login, self._tela_conversas):
            outra.place_forget()
        tela.place(relx=0, rely=0, relwidth=1, relheight=1)

    # ------------------------------------------------------------------
    # Ações do usuário
    # ------------------------------------------------------------------
    def _pedir_entrada(self, host: str, porta: int, usuario: str, senha: str) -> None:
        self._tela_login.definir_ocupado(True)
        self._tela_login.mostrar_mensagem("Conectando…")
        self._servico.entrar(host, porta, usuario, senha)

    def _pedir_registro(self, host: str, porta: int, usuario: str, senha: str) -> None:
        self._tela_login.definir_ocupado(True)
        self._tela_login.mostrar_mensagem("Registrando…")
        self._servico.registrar(host, porta, usuario, senha)

    def _selecionar_contato(self, contato: str) -> None:
        self._contato_atual = contato
        self._tela_conversas.mostrar_conversa(
            contato, self._servico.contato_esta_online(contato),
            self._servico.historico_com(contato), self._servico.usuario,
            self._servico.contato_esta_digitando(contato))
        self._tela_conversas.atualizar_contatos(self._servico.contatos())  # zera o contador

    def _enviar(self, texto: str) -> None:
        mensagem = self._servico.enviar_mensagem(self._contato_atual, texto)
        if mensagem:
            self._tela_conversas.adicionar_mensagem(True, mensagem["texto"], mensagem["timestamp"])

    def _digitou(self, campo_vazio: bool) -> None:
        if not self._contato_atual:
            return
        if campo_vazio:
            self._servico.encerrar_digitacao()
        else:
            self._servico.notificar_digitacao(self._contato_atual)

    def _sair(self) -> None:
        self._servico.sair()
        self._voltar_ao_login("Você saiu da conta", erro=False)

    def _ao_fechar_janela(self) -> None:
        self._servico.sair()
        self.destroy()

    def _voltar_ao_login(self, mensagem: str, erro: bool) -> None:
        self._contato_atual = None
        self._tela_conversas.limpar()
        self._tela_login.limpar_senha()
        self._tela_login.definir_ocupado(False)
        self._tela_login.mostrar_mensagem(mensagem, erro=erro)
        self._mostrar(self._tela_login)

    # ------------------------------------------------------------------
    # Eventos do serviço
    # ------------------------------------------------------------------
    def _ao_registro_respondido(self, dados: dict) -> None:
        self._tela_login.definir_ocupado(False)
        self._tela_login.mostrar_mensagem(dados["mensagem"], erro=not dados["sucesso"])

    def _ao_acesso_respondido(self, dados: dict) -> None:
        if not dados["sucesso"]:
            self._tela_login.definir_ocupado(False)
            self._tela_login.mostrar_mensagem(dados["mensagem"], erro=True)
            return
        self._tela_conversas.limpar()
        self._tela_conversas.definir_usuario(self._servico.usuario)
        self._tela_login.limpar_senha()
        self._tela_login.definir_ocupado(False)
        self._tela_login.mostrar_mensagem("")
        self._mostrar(self._tela_conversas)

    def _ao_contatos_atualizados(self, _dados: dict) -> None:
        self._tela_conversas.atualizar_contatos(self._servico.contatos())

    def _ao_presenca_alterada(self, dados: dict) -> None:
        self._tela_conversas.atualizar_contatos(self._servico.contatos())
        if dados["contato"] == self._contato_atual:
            self._tela_conversas.atualizar_status(dados["online"])
            if not dados["online"]:
                self._tela_conversas.mostrar_digitando(None)

    def _ao_mensagem_recebida(self, dados: dict) -> None:
        if dados["contato"] == self._contato_atual:
            self._tela_conversas.adicionar_mensagem(False, dados["texto"], dados["timestamp"])
        else:
            self._tela_conversas.marcar_nao_lida(dados["contato"])
        self._tela_conversas.atualizar_contatos(self._servico.contatos())

    def _ao_digitacao_alterada(self, dados: dict) -> None:
        if dados["contato"] == self._contato_atual:
            self._tela_conversas.mostrar_digitando(dados["contato"] if dados["digitando"] else None)

    def _ao_conexao_perdida(self, dados: dict) -> None:
        self._voltar_ao_login(dados["mensagem"], erro=True)

    def _ao_erro_conexao(self, dados: dict) -> None:
        self._tela_login.definir_ocupado(False)
        self._tela_login.mostrar_mensagem(dados["mensagem"], erro=True)

    def _ao_erro(self, dados: dict) -> None:
        messagebox.showwarning("Aviso do servidor", dados["mensagem"])
