"""Ponto de partida do cliente: monta as peças (de baixo para cima) e abre a janela."""

import logging

from chat_cliente.apresentacao.janela_principal import JanelaPrincipal
from chat_cliente.configuracao import Configuracao
from chat_cliente.dominio.servico_cliente import ServicoCliente
from chat_cliente.infraestrutura.persistencia.historico_local import HistoricoLocal
from chat_cliente.infraestrutura.rede.conexao_servidor import ConexaoServidor


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(threadName)s] %(levelname)s %(name)s: %(message)s")
    configuracao = Configuracao.do_ambiente()

    # Infraestrutura
    historico = HistoricoLocal(configuracao.caminho_historico)
    conexao = ConexaoServidor()

    # Serviço (regras) usa a infraestrutura; a interface usa só o serviço
    servico = ServicoCliente(conexao, historico)
    JanelaPrincipal(servico, configuracao).mainloop()


if __name__ == "__main__":
    main()
