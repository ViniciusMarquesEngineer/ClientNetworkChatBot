"""Funções de formatação para exibir dados na tela."""

from datetime import datetime


def formatar_horario(timestamp_ms: int) -> str:
    """'14:32' se for de hoje, ou '08/10 14:32' se for de outro dia."""
    momento = datetime.fromtimestamp(timestamp_ms / 1000)
    if momento.date() == datetime.now().date():
        return momento.strftime("%H:%M")
    return momento.strftime("%d/%m %H:%M")
