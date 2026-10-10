"""Tela de login e registro."""

import tkinter as tk
from tkinter import ttk
from typing import Callable


class TelaLogin(ttk.Frame):
    """Só desenha a tela e repassa os cliques por callbacks. Não fala com rede nem disco."""

    def __init__(self, pai, host_padrao: str, porta_padrao: int,
                 ao_entrar: Callable[[str, int, str, str], None],
                 ao_registrar: Callable[[str, int, str, str], None]):
        super().__init__(pai, padding=30)
        self._ao_entrar = ao_entrar
        self._ao_registrar = ao_registrar

        self._var_host = tk.StringVar(value=host_padrao)
        self._var_porta = tk.StringVar(value=str(porta_padrao))
        self._var_usuario = tk.StringVar()
        self._var_senha = tk.StringVar()
        self._var_mensagem = tk.StringVar()

        ttk.Label(self, text="Chat", font=("TkDefaultFont", 22, "bold")).grid(
            row=0, column=0, columnspan=2, pady=(0, 20))

        # (rótulo, variável, esconder o texto?)
        campos = [("Servidor", self._var_host, False), ("Porta", self._var_porta, False),
                  ("Usuário", self._var_usuario, False), ("Senha", self._var_senha, True)]
        for linha, (rotulo, variavel, secreto) in enumerate(campos, start=1):
            ttk.Label(self, text=rotulo).grid(row=linha, column=0, sticky="e", padx=5, pady=4)
            entrada = ttk.Entry(self, textvariable=variavel, width=28, show="•" if secreto else "")
            entrada.grid(row=linha, column=1, pady=4)
            if secreto:
                entrada.bind("<Return>", lambda _evento: self._clicou_entrar())

        quadro_botoes = ttk.Frame(self)
        quadro_botoes.grid(row=5, column=0, columnspan=2, pady=(15, 5))
        self._botao_entrar = ttk.Button(quadro_botoes, text="Entrar", command=self._clicou_entrar)
        self._botao_entrar.pack(side="left", padx=5)
        self._botao_registrar = ttk.Button(quadro_botoes, text="Criar conta",
                                           command=self._clicou_registrar)
        self._botao_registrar.pack(side="left", padx=5)

        self._rotulo_mensagem = ttk.Label(self, textvariable=self._var_mensagem,
                                          wraplength=320, justify="center")
        self._rotulo_mensagem.grid(row=6, column=0, columnspan=2, pady=10)

    # ---- chamados pela janela principal ----
    def mostrar_mensagem(self, texto: str, erro: bool = False) -> None:
        self._var_mensagem.set(texto)
        self._rotulo_mensagem.configure(foreground="#c0392b" if erro else "#1e8449")

    def definir_ocupado(self, ocupado: bool) -> None:
        """Desabilita os botões enquanto espera a resposta do servidor."""
        estado = "disabled" if ocupado else "normal"
        self._botao_entrar.configure(state=estado)
        self._botao_registrar.configure(state=estado)

    def limpar_senha(self) -> None:
        self._var_senha.set("")

    # ---- cliques ----
    def _coletar_campos(self):
        """Lê e valida os campos. Devolve (host, porta, usuario, senha) ou None."""
        host = self._var_host.get().strip()
        usuario = self._var_usuario.get().strip()
        senha = self._var_senha.get()
        try:
            porta = int(self._var_porta.get())
        except ValueError:
            self.mostrar_mensagem("A porta deve ser um número", erro=True)
            return None
        if not host or not usuario or not senha:
            self.mostrar_mensagem("Preencha servidor, usuário e senha", erro=True)
            return None
        return host, porta, usuario, senha

    def _clicou_entrar(self) -> None:
        campos = self._coletar_campos()
        if campos:
            self._ao_entrar(*campos)

    def _clicou_registrar(self) -> None:
        campos = self._coletar_campos()
        if campos:
            self._ao_registrar(*campos)
