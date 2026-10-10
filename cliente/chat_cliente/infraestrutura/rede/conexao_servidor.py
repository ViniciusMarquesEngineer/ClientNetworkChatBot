"""Conexão TCP do cliente com o servidor, com a thread de recepção."""

import logging
import socket
import threading
from typing import Callable, Optional

from .protocolo import (TAMANHO_MAXIMO_PACOTE, ProtocoloInvalido, codificar, decodificar)

registro = logging.getLogger(__name__)


class ErroDeConexao(Exception):
    """Falha ao conectar ou ao enviar dados ao servidor."""


class ConexaoServidor:
    """Só cuida do socket: conectar, enviar pacotes e receber pacotes em outra thread.

    Não conhece regras do chat nem a interface gráfica.
    """

    def __init__(self):
        self._soquete: Optional[socket.socket] = None
        self._trava_envio = threading.Lock()

    @property
    def conectada(self) -> bool:
        return self._soquete is not None

    def conectar(self, host: str, porta: int, tempo_limite: float = 5.0) -> None:
        """Abre a conexão TCP. Lança ErroDeConexao se não conseguir."""
        try:
            soquete = socket.create_connection((host, porta), timeout=tempo_limite)
        except OSError as erro:
            raise ErroDeConexao(f"Não foi possível conectar a {host}:{porta} ({erro})") from erro
        soquete.settimeout(None)  # depois de conectar, a leitura espera sem limite
        soquete.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        self._soquete = soquete

    def iniciar_recepcao(self, ao_receber_pacote: Callable[[str, dict], None],
                         ao_perder_conexao: Callable[[str], None]) -> None:
        """Cria a thread que fica esperando pacotes do servidor (sem travar a tela)."""
        thread = threading.Thread(
            target=self._ouvir, args=(self._soquete, ao_receber_pacote, ao_perder_conexao),
            name="recepcao", daemon=True)
        thread.start()

    def _ouvir(self, soquete: socket.socket, ao_receber_pacote, ao_perder_conexao) -> None:
        motivo = "O servidor encerrou a conexão"
        try:
            leitor = soquete.makefile("rb")
            while True:
                linha = leitor.readline(TAMANHO_MAXIMO_PACOTE)
                if not linha:
                    break  # servidor fechou
                try:
                    tipo, dados = decodificar(linha)
                except ProtocoloInvalido as erro:
                    registro.warning("Pacote inválido ignorado: %s", erro)
                    continue
                ao_receber_pacote(tipo, dados)
        except OSError as erro:
            motivo = f"A conexão com o servidor caiu ({erro})"
        # Se o socket ainda é o atual, a queda foi involuntária; se o cliente chamou
        # fechar() (ou já abriu outra conexão), não há nada a avisar.
        if soquete is self._soquete:
            ao_perder_conexao(motivo)

    def enviar(self, tipo: str, dados: dict) -> None:
        """Envia um evento ao servidor. Lança ErroDeConexao se falhar."""
        soquete = self._soquete
        if soquete is None:
            raise ErroDeConexao("Sem conexão com o servidor")
        try:
            with self._trava_envio:
                soquete.sendall(codificar(tipo, dados))
        except OSError as erro:
            raise ErroDeConexao(f"Falha ao enviar ao servidor ({erro})") from erro

    def fechar(self) -> None:
        """Fecha a conexão por vontade própria (a thread de recepção termina em silêncio)."""
        soquete, self._soquete = self._soquete, None
        if soquete is not None:
            try:
                soquete.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            soquete.close()
