"""Configuração do cliente, lida de variáveis de ambiente (com valores padrão)."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Configuracao:
    host_padrao: str          # preenche o campo "Servidor" da tela de login
    porta_padrao: int
    caminho_historico: Path   # arquivo SQLite com o histórico das conversas

    @classmethod
    def do_ambiente(cls) -> "Configuracao":
        pasta_padrao = Path.home() / ".chat_cliente"
        return cls(
            host_padrao=os.environ.get("CHAT_HOST", "127.0.0.1"),
            porta_padrao=int(os.environ.get("CHAT_PORTA", "5000")),
            caminho_historico=Path(os.environ.get("CHAT_HISTORICO",
                                                  pasta_padrao / "historico.db")),
        )
