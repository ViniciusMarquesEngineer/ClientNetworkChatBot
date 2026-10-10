"""Protocolo de comunicação — o ÚNICO lugar onde o formato dos pacotes é definido.

Cada pacote é um JSON em uma linha, terminada por '\\n':

    {"tipo": "<evento>", "dados": {...}}

O cliente tem uma cópia idêntica deste arquivo (a "camada gêmea" da especificação),
é isso que faz um lado entender o que o outro enviou.
"""

import json

CODIFICACAO = "utf-8"
TAMANHO_MAXIMO_PACOTE = 64 * 1024  # bytes por linha; protege contra linhas gigantes

# ---- Eventos enviados pelo CLIENTE ------------------------------------------
REGISTRO = "registro"                    # {usuario, senha}
PEDIDO_ACESSO = "pedido_acesso"          # {usuario, senha}
MENSAGEM = "mensagem"                    # {remetente, destinatario, timestamp, texto}
INICIO_DIGITACAO = "inicio_digitacao"    # {destinatario}
FIM_DIGITACAO = "fim_digitacao"          # {destinatario}

# ---- Eventos enviados pelo SERVIDOR -----------------------------------------
RESPOSTA_REGISTRO = "resposta_registro"  # {sucesso, mensagem}
RESPOSTA_ACESSO = "resposta_acesso"      # {sucesso, mensagem}
LISTA_CONTATOS = "lista_contatos"        # {contatos: [{usuario, online}, ...]}
ENTREGA_MENSAGEM = "entrega_mensagem"    # {remetente, destinatario, timestamp, texto}
AVISO_DIGITACAO = "aviso_digitacao"      # {usuario, digitando}
MUDANCA_PRESENCA = "mudanca_presenca"    # {usuario, online}
FILA_OFFLINE = "fila_offline"            # {mensagens: [<pacote de mensagem>, ...]}
ERRO = "erro"                            # {mensagem}  (extra, para falhas gerais)


class ProtocoloInvalido(Exception):
    """Lançada quando uma linha recebida não segue o formato do protocolo."""


def codificar(tipo: str, dados: dict) -> bytes:
    """Transforma um evento em bytes prontos para enviar pelo socket."""
    texto = json.dumps({"tipo": tipo, "dados": dados}, ensure_ascii=False)
    return texto.encode(CODIFICACAO) + b"\n"


def decodificar(linha: bytes) -> tuple[str, dict]:
    """Transforma uma linha recebida em (tipo, dados). Lança ProtocoloInvalido se malformada."""
    try:
        pacote = json.loads(linha.decode(CODIFICACAO))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ProtocoloInvalido("Pacote não é um JSON válido") from erro

    if not isinstance(pacote, dict) or not isinstance(pacote.get("tipo"), str):
        raise ProtocoloInvalido("Pacote sem o campo 'tipo'")
    dados = pacote.get("dados", {})
    if not isinstance(dados, dict):
        raise ProtocoloInvalido("Campo 'dados' deve ser um objeto")
    return pacote["tipo"], dados


# ---- Construtores dos dados mais repetidos (evitam repetir chaves pelo código) --
def dados_mensagem(remetente: str, destinatario: str, timestamp: int, texto: str) -> dict:
    """Pacote de mensagem: os quatro campos exigidos pela especificação."""
    return {
        "remetente": remetente,
        "destinatario": destinatario,
        "timestamp": timestamp,  # milissegundos desde 1970 (epoch)
        "texto": texto,
    }


def dados_resposta(sucesso: bool, mensagem: str) -> dict:
    """Dados de uma resposta de registro ou de acesso."""
    return {"sucesso": sucesso, "mensagem": mensagem}
