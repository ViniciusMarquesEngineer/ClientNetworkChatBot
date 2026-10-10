"""Tela principal: lista de contatos à esquerda e janela de conversa à direita."""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from .formatacao import formatar_horario

COR_ONLINE = "#1e8449"
COR_OFFLINE = "#7f8c8d"


class TelaConversas(ttk.Frame):
    """Só desenha e repassa ações por callbacks. Não fala com rede nem disco."""

    def __init__(self, pai,
                 ao_selecionar_contato: Callable[[str], None],
                 ao_enviar: Callable[[str], None],
                 ao_digitar: Callable[[bool], None],
                 ao_sair: Callable[[], None]):
        super().__init__(pai)
        self._ao_selecionar_contato = ao_selecionar_contato
        self._ao_enviar = ao_enviar
        self._ao_digitar = ao_digitar

        self._nomes_na_lista: list[str] = []      # nome de cada linha da lista, na ordem
        self._nao_lidas: dict[str, int] = {}      # contato -> mensagens ainda não vistas
        self._contato_atual: Optional[str] = None

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._montar_painel_contatos(ao_sair)
        self._montar_painel_conversa()

    # ------------------------------------------------------------------
    # Construção dos widgets
    # ------------------------------------------------------------------
    def _montar_painel_contatos(self, ao_sair) -> None:
        painel = ttk.Frame(self, padding=8)
        painel.grid(row=0, column=0, sticky="ns")
        painel.rowconfigure(2, weight=1)

        self._rotulo_usuario = ttk.Label(painel, font=("TkDefaultFont", 11, "bold"))
        self._rotulo_usuario.grid(row=0, column=0, sticky="w")
        ttk.Label(painel, text="Contatos").grid(row=1, column=0, sticky="w", pady=(10, 2))

        self._lista = tk.Listbox(painel, width=24, exportselection=False, activestyle="none")
        self._lista.grid(row=2, column=0, sticky="ns")
        self._lista.bind("<<ListboxSelect>>", self._ao_clicar_na_lista)

        ttk.Button(painel, text="Sair", command=ao_sair).grid(row=3, column=0, pady=(8, 0), sticky="ew")

    def _montar_painel_conversa(self) -> None:
        painel = ttk.Frame(self, padding=8)
        painel.grid(row=0, column=1, sticky="nsew")
        painel.columnconfigure(0, weight=1)
        painel.rowconfigure(1, weight=1)

        # Cabeçalho: nome do contato e se está online
        cabecalho = ttk.Frame(painel)
        cabecalho.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._rotulo_contato = ttk.Label(cabecalho, text="Selecione um contato",
                                         font=("TkDefaultFont", 12, "bold"))
        self._rotulo_contato.pack(side="left")
        self._rotulo_status = ttk.Label(cabecalho, text="")
        self._rotulo_status.pack(side="left", padx=10)

        # Mensagens
        self._texto = tk.Text(painel, state="disabled", wrap="word", padx=8, pady=8)
        rolagem = ttk.Scrollbar(painel, command=self._texto.yview)
        self._texto.configure(yscrollcommand=rolagem.set)
        self._texto.grid(row=1, column=0, sticky="nsew", pady=6)
        rolagem.grid(row=1, column=1, sticky="ns", pady=6)
        # Minhas mensagens à direita (verde), as do contato à esquerda (cinza)
        self._texto.tag_configure("minha", justify="right", background="#dcf8c6",
                                  lmargin1=80, lmargin2=80, spacing3=6)
        self._texto.tag_configure("deles", justify="left", background="#ececec",
                                  rmargin=80, spacing3=6)

        # "Fulano está digitando…"
        self._rotulo_digitando = ttk.Label(painel, text="", foreground=COR_OFFLINE)
        self._rotulo_digitando.grid(row=2, column=0, sticky="w")

        # Campo de envio
        rodape = ttk.Frame(painel)
        rodape.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        rodape.columnconfigure(0, weight=1)
        self._var_mensagem = tk.StringVar()
        self._entrada = ttk.Entry(rodape, textvariable=self._var_mensagem)
        self._entrada.grid(row=0, column=0, sticky="ew")
        self._entrada.bind("<Return>", lambda _evento: self._clicou_enviar())
        self._entrada.bind("<KeyRelease>", self._ao_soltar_tecla)
        ttk.Button(rodape, text="Enviar", command=self._clicou_enviar).grid(row=0, column=1, padx=(6, 0))

    # ------------------------------------------------------------------
    # Chamados pela janela principal
    # ------------------------------------------------------------------
    def limpar(self) -> None:
        """Volta ao estado inicial (usado ao entrar ou sair)."""
        self._contato_atual = None
        self._nao_lidas = {}
        self._nomes_na_lista = []
        self._lista.delete(0, "end")
        self._escrever_texto(limpar=True)
        self._rotulo_contato.configure(text="Selecione um contato")
        self._rotulo_status.configure(text="")
        self._rotulo_digitando.configure(text="")
        self._var_mensagem.set("")

    def definir_usuario(self, nome: str) -> None:
        self._rotulo_usuario.configure(text=f"👤 {nome}")

    def atualizar_contatos(self, contatos: list[tuple[str, bool]]) -> None:
        """Redesenha a lista, mantendo o contato selecionado."""
        self._nomes_na_lista = [nome for nome, _ in contatos]
        self._lista.delete(0, "end")
        for posicao, (nome, online) in enumerate(contatos):
            pendentes = self._nao_lidas.get(nome, 0)
            sufixo = f"  ({pendentes})" if pendentes else ""
            self._lista.insert("end", f"● {nome}{sufixo}")
            self._lista.itemconfigure(posicao, foreground=COR_ONLINE if online else COR_OFFLINE)
        if self._contato_atual in self._nomes_na_lista:
            self._lista.selection_set(self._nomes_na_lista.index(self._contato_atual))

    def mostrar_conversa(self, contato: str, online: bool, mensagens: list[dict],
                         usuario: str, digitando: bool) -> None:
        """Abre a conversa com `contato`, exibindo o histórico."""
        self._contato_atual = contato
        self._nao_lidas.pop(contato, None)
        self._rotulo_contato.configure(text=contato)
        self.atualizar_status(online)
        self.mostrar_digitando(contato if digitando else None)
        self._escrever_texto(limpar=True)
        for mensagem in mensagens:
            self.adicionar_mensagem(mensagem["remetente"] == usuario,
                                    mensagem["texto"], mensagem["enviado_em"])
        self._entrada.focus_set()

    def adicionar_mensagem(self, minha: bool, texto: str, timestamp: int) -> None:
        linha = f"{texto}\n{formatar_horario(timestamp)}\n"
        self._escrever_texto(linha, "minha" if minha else "deles")

    def atualizar_status(self, online: bool) -> None:
        self._rotulo_status.configure(
            text="online" if online else "offline",
            foreground=COR_ONLINE if online else COR_OFFLINE)

    def mostrar_digitando(self, nome: Optional[str]) -> None:
        """Mostra 'nome está digitando…' (ou apaga o aviso se nome for None)."""
        self._rotulo_digitando.configure(text=f"{nome} está digitando…" if nome else "")

    def marcar_nao_lida(self, contato: str) -> None:
        self._nao_lidas[contato] = self._nao_lidas.get(contato, 0) + 1

    # ------------------------------------------------------------------
    # Eventos dos widgets
    # ------------------------------------------------------------------
    def _ao_clicar_na_lista(self, _evento) -> None:
        selecao = self._lista.curselection()
        if selecao:
            self._ao_selecionar_contato(self._nomes_na_lista[selecao[0]])

    def _clicou_enviar(self) -> None:
        texto = self._var_mensagem.get().strip()
        if texto and self._contato_atual:
            self._ao_enviar(texto)
            self._var_mensagem.set("")

    def _ao_soltar_tecla(self, evento) -> None:
        if evento.keysym == "Return":
            return
        self._ao_digitar(not self._var_mensagem.get().strip())

    def _escrever_texto(self, texto: str = "", etiqueta: str = "", limpar: bool = False) -> None:
        """O Text fica desabilitado (somente leitura); habilita só para escrever."""
        self._texto.configure(state="normal")
        if limpar:
            self._texto.delete("1.0", "end")
        if texto:
            self._texto.insert("end", texto, etiqueta)
            self._texto.see("end")
        self._texto.configure(state="disabled")
