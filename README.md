# Chat — Cliente

Cliente desktop (Tkinter) do Projeto 1 (Redes de Computadores): tela de login/registro,
lista de contatos com presença, janela de conversa com "digitando…", recebimento das
mensagens retidas enquanto estava offline e histórico local das conversas.

## Como executar (passo a passo)

### 1. Instalar os requisitos
- **Python 3.10 ou mais novo** (https://www.python.org/downloads/). No Windows, marque
  *Add python.exe to PATH* durante a instalação.
- **Tkinter** (a biblioteca da interface gráfica). Já vem com o Python no Windows e no macOS.
  No Linux: `sudo apt install python3-tk`.
- Não há nada para instalar com `pip`: o cliente usa só a biblioteca padrão.
- O cliente **não** precisa do MySQL. Só o servidor usa.

### 2. Iniciar o servidor primeiro
O cliente precisa de um servidor rodando. Siga o README do repositório do servidor e espere
aparecer `Servidor escutando em 0.0.0.0:5000`.

### 3. Iniciar o cliente
Abra um terminal na pasta `cliente` (a que contém `principal.py`) e rode:

**PowerShell / CMD (Windows)**
```bat
cd C:\caminho\para\cliente
python principal.py
```
(se `python` não for reconhecido, tente `py principal.py`)

**Linux / macOS**
```bash
cd /caminho/para/cliente
python3 principal.py
```

**PyCharm**
1. Clique com o botão direito em `principal.py` → **Run 'principal'**.
2. Se também tiver o servidor aberto no PyCharm, confira qual configuração está selecionada
   ao lado do ▶ antes de executar, porque as duas se chamam `principal`.
3. Em **Edit Configurations...**, **Script path** deve terminar em `principal.py`.
   Não precisa de variáveis de ambiente.

### 4. Criar uma conta e entrar
Na tela de login:
1. **Servidor** e **Porta**: `127.0.0.1` e `5000` (se o servidor estiver em **outro**
   computador, digite o IP dele).
2. **Usuário**: de 3 a 30 letras, números, `_`, `.` ou `-`. **Senha**: no mínimo 4 caracteres.
3. Clique em **Criar conta**; quando aparecer *Registro feito com sucesso*, clique em **Entrar**.

### 5. Testar a conversa (duas contas)
Para conversar é preciso ter **duas instâncias** do cliente abertas, cada uma com uma conta.

- **Terminal:** abra um segundo terminal na pasta `cliente` e rode `python principal.py`
  de novo.
- **PyCharm:** em **Edit Configurations...**, marque **Allow multiple instances** e execute
  duas vezes.

Roteiro de teste:
1. **Tempo real:** envie uma mensagem de uma conta para a outra (clique no contato na lista).
2. **Digitando…:** comece a digitar em uma conta e veja o aviso na outra; ele some depois
   de 2 segundos sem teclar.
3. **Presença:** feche uma conta e veja o contato ficar offline (cinza) na outra.
4. **Fila offline:** com a conta B fechada, envie mensagens da conta A; ao entrar com a B,
   as mensagens chegam na hora do login.
5. **Histórico:** feche e abra o cliente: as conversas continuam lá.

### Problemas comuns

| Mensagem | Causa e solução |
|---|---|
| `Não foi possível conectar a 127.0.0.1:5000 ... recusada` | O servidor não está rodando ou está em outra porta. Inicie o servidor primeiro. |
| `ModuleNotFoundError: No module named 'tkinter'` | Linux: `sudo apt install python3-tk`. Windows: reinstale o Python marcando *tcl/tk and IDLE*. |
| `Usuário ou senha inválidos` | Confira o usuário e a senha, ou crie a conta com **Criar conta**. |
| `Este usuário já está online em outro lugar` | A conta já está aberta em outra janela. Use outra conta ou feche a outra janela. |
| `can't find '__main__' module` | O Python foi mandado rodar a **pasta**. Rode o arquivo `principal.py`. |

### Variáveis de configuração (opcionais)

| Variável | Padrão | Para quê |
|---|---|---|
| `CHAT_HOST` | `127.0.0.1` | Servidor sugerido na tela de login |
| `CHAT_PORTA` | `5000` | Porta sugerida na tela de login |
| `CHAT_HISTORICO` | `~/.chat_cliente/historico.db` | Arquivo SQLite do histórico |

O histórico já é separado por usuário, então duas contas no mesmo computador não misturam
conversas.

## Arquitetura

Três camadas, como na seção 7.2 da especificação. A interface **só fala com o serviço**:
nunca com o socket nem com o disco. Por isso dá para trocar o Tkinter sem reescrever o resto.

```
┌────────────────────────── APRESENTAÇÃO ─────────────────────────┐
│ Interface gráfica: login, lista de contatos, janela de conversa │
└───────────────────────────────┬──────────────────────────────────┘
┌───────────────────────────────▼───────── DOMÍNIO ───────────────┐
│ Serviço: sessão, conversas, presença de cada contato            │
└───────────────┬──────────────────────────────┬──────────────────┘
┌───────────────▼─────────── INFRAESTRUTURA ───▼──────────────────┐
│ Rede e protocolo               │ Persistência                    │
│ socket e thread de recepção    │ histórico das conversas         │
└────────────────────────────────┴─────────────────────────────────┘
```

```
cliente/
├── principal.py                      # monta as peças e abre a janela
└── chat_cliente/
    ├── configuracao.py
    ├── apresentacao/                 # só desenha; usa apenas o serviço
    │   ├── janela_principal.py       # liga as telas ao serviço (fila de eventos)
    │   ├── tela_login.py
    │   ├── tela_conversas.py         # contatos + janela de conversa
    │   └── formatacao.py             # formata horários
    ├── dominio/
    │   └── servico_cliente.py        # sessão, contatos, mensagens, digitação
    └── infraestrutura/
        ├── rede/
        │   ├── protocolo.py          # cópia idêntica à do servidor
        │   └── conexao_servidor.py   # socket + thread de recepção
        └── persistencia/
            └── historico_local.py    # SQLite com o histórico
```

### Concorrência (a tela nunca congela)

- **Thread da interface**: desenha e responde ao usuário. É a única que mexe nos widgets.
- **Thread de recepção**: fica esperando o socket (`conexao_servidor.py`).
- Conectar ao servidor roda em uma thread curta, para a tela não travar se o servidor demorar.
- As threads de fora **nunca tocam na tela**: o serviço emite eventos, o ouvinte da janela os
  coloca em uma `queue.Queue` e a janela a esvazia a cada 100 ms (`after`).

### Digitação

Ao teclar, o serviço envia `inicio_digitacao` uma única vez e agenda `fim_digitacao` para 2 s
sem teclas (um `threading.Timer` que é reiniciado a cada tecla). Enviar a mensagem ou apagar
o campo também encerra a digitação.

## Decisões de projeto

- O histórico é gravado em SQLite **por usuário**: contas diferentes no mesmo computador não
  misturam conversas. Mensagens recebidas da fila offline também entram no histórico.
- Contatos com mensagens novas ficam com um contador `(n)` na lista até a conversa ser aberta.
- Falhas de conexão (servidor fora do ar, queda no meio da conversa) mostram a mensagem na
  tela de login em vez de travar ou fechar o programa.
