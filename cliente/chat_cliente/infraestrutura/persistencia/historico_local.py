"""Histórico das conversas, guardado em um arquivo SQLite local."""

import sqlite3
import threading
from pathlib import Path


class HistoricoLocal:
    """Cada linha pertence a um 'dono' (o usuário logado), então várias contas
    podem usar o mesmo computador sem misturar as conversas."""

    def __init__(self, caminho: Path):
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        # A thread de recepção grava e a da interface lê, por isso check_same_thread=False
        # junto com uma trava que impede acessos simultâneos.
        self._conexao = sqlite3.connect(caminho, check_same_thread=False)
        self._conexao.row_factory = sqlite3.Row
        self._trava = threading.Lock()
        self._criar_tabela()

    def _criar_tabela(self) -> None:
        with self._trava, self._conexao:
            self._conexao.execute(
                "CREATE TABLE IF NOT EXISTS mensagens ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " dono TEXT NOT NULL,"
                " contato TEXT NOT NULL,"
                " remetente TEXT NOT NULL,"
                " texto TEXT NOT NULL,"
                " enviado_em INTEGER NOT NULL)")
            self._conexao.execute(
                "CREATE INDEX IF NOT EXISTS idx_conversa ON mensagens (dono, contato)")

    def salvar(self, dono: str, contato: str, remetente: str, texto: str, enviado_em: int) -> None:
        """Grava uma mensagem (enviada ou recebida) na conversa com `contato`."""
        with self._trava, self._conexao:
            self._conexao.execute(
                "INSERT INTO mensagens (dono, contato, remetente, texto, enviado_em) "
                "VALUES (?, ?, ?, ?, ?)", (dono, contato, remetente, texto, enviado_em))

    def listar(self, dono: str, contato: str) -> list[dict]:
        """Toda a conversa, da mais antiga para a mais nova."""
        with self._trava:
            linhas = self._conexao.execute(
                "SELECT remetente, texto, enviado_em FROM mensagens "
                "WHERE dono = ? AND contato = ? ORDER BY enviado_em, id", (dono, contato))
            return [dict(linha) for linha in linhas.fetchall()]

    def fechar(self) -> None:
        with self._trava:
            self._conexao.close()
