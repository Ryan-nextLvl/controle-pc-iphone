# Controle do PC pelo iPhone

Ver e usar o próprio PC com Windows, desde a tela de login, pelo iPhone no 4G, direto no
Safari. Projeto pessoal para aprender cibersegurança.

> Desenvolvido com ajuda de IA (Claude Code): o código foi escrito por ela; as decisões, a
> instalação e os testes no aparelho foram meus.

<img src="docs/img/entrada.png" alt="Tela de entrada com Face ID" width="260">

## Como funciona

```
iPhone (Safari)  →  Tailscale (rede privada, HTTPS)  →  servidor Python em 127.0.0.1
                                                          →  TightVNC em 127.0.0.1
```

A captura de tela é do [TightVNC](https://www.tightvnc.com/) e o desenho no navegador é do
[noVNC](https://novnc.com/). O que é deste projeto: autenticação, sessão, ponte WebSocket,
registro, instalador, modo mouse e teclado.

## Segurança

| Camada | O que protege |
|---|---|
| Só rede privada (Tailscale) | Nada exposto na internet; nenhuma porta aberta no roteador |
| Passkey com Face ID (WebAuthn) | Sem senha para adivinhar, vazar ou cair em phishing |
| Cadastro com código gerado no PC | Só quem administra o PC cadastra um aparelho |
| Atraso crescente | Chutar o código de cadastro não é viável |
| Cookie `Secure`, `HttpOnly`, `SameSite=Strict` e checagem de `Origin` | Outro site não usa a sessão |
| Sessão de 15 min sem uso | A atualização automática da tela não conta como uso |
| Ponte autentica no VNC | A senha do VNC nunca vai para o celular |
| Segredo cifrado com DPAPI e permissões de pasta | Outros usuários do PC não leem |
| Serviço como `LOCAL SERVICE` | Pouco privilégio; não pode alterar o próprio código |
| Registro de acessos | Sem teclas nem códigos |

Os ataques que fiz contra o app e as **fraquezas que continuam** estão em
[docs/testes-de-seguranca.md](docs/testes-de-seguranca.md). Não houve auditoria
independente.

## Antes de instalar

- **TightVNC** como serviço, com senha de 8 caracteres aleatórios e conexões só locais
  ("Allow loopback connections" e "Allow only loopback").
- **Tailscale** no PC e no iPhone, conta com verificação em duas etapas, "Run unattended"
  ligado. O nome do PC não deve ter informação pessoal (aparece em registros públicos).
- Face ID ligado no iPhone, com as Chaves do iCloud (app Senhas).
- `uv` instalado no PC.

## Instalação

Em um PowerShell **como administrador**, na pasta do projeto:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install.ps1
```

Depois, no mesmo PowerShell:

```powershell
cd C:\ProgramData\ControlePC\app; .\.venv\Scripts\python.exe -m controle.setup
```

O assistente pede a senha do VNC e o endereço
(`https://NOME-DO-PC.NOME-DA-REDE.ts.net`, sem barra no final) e mostra um **código de
cadastro**, válido por 10 minutos e um único uso.

```powershell
Start-ScheduledTask ControlePC
```

```powershell
tailscale serve --bg 8765
```

```powershell
powercfg /change standby-timeout-ac 0
```

Nunca use `tailscale funnel`: ele publica o app na internet aberta.

## Uso

1. Ligue o Tailscale no iPhone e abra o endereço no Safari.
2. Compartilhar → **Adicionar à Tela de Início**.
3. Na primeira vez: **Cadastrar este iPhone**, digite o código do PC e confirme com o Face ID.
   Depois é só **Entrar com Face ID**. O iOS aceita o código de desbloqueio do iPhone se o
   rosto falhar, então use um código forte.

**Modo mouse** (botão `Mouse`, ligado por padrão no celular): o dedo empurra um cursor.
Arrastar move · toque clica · segurar parado e arrastar arrasta · toque com dois dedos =
clique direito · deslizar dois dedos = rolagem · pinça = zoom.

Com o modo desligado: toque = clique no lugar tocado · toque longo = clique direito.
**Teclado** (botão ⌨): teclado próprio na tela, com páginas ABC, 123 (bom para PIN),
#+= (símbolos e acentos) e Fn (Esc, Del, F1–F12). ⇧ vale para uma letra; dois toques
prendem. Segurar ⌫ apaga em sequência. Para textos longos ou ditado, use **Colar**.

A barra de baixo tem o teclado; `⋯` tem Ctrl+Alt+Del, bloquear, câmera, Claude Code e sair.

A sessão expira após 15 minutos sem toque nem tecla.

## Atualizar

Rode `tools\install.ps1` de novo como administrador. A configuração é mantida.

## Se algo der errado

| Situação | O que fazer |
|---|---|
| Perdi o iPhone | No painel do Tailscale, remova o aparelho. Depois rode o assistente de novo (apaga o cadastro) e reinicie a tarefa. |
| Troquei de iPhone ou o Face ID não é aceito | No PC, rode o assistente de novo (Enter mantém o que já estava), reinicie a tarefa e cadastre. |
| "A tela do PC não está disponível" | Confira o serviço `tvnserver` e se a senha do VNC é a mesma do assistente. |
| O app não abre | PC ligado? Tailscale ligado nos dois? `Get-ScheduledTask ControlePC` está `Running`? |
| Bloqueado por erros | Espere o tempo indicado (no máximo 1 hora). |

Reiniciar a tarefa (encerra todas as sessões), como administrador:

```powershell
Stop-ScheduledTask ControlePC; Start-ScheduledTask ControlePC
```

Registro de acessos: `C:\ProgramData\ControlePC\acesso.log` (data, evento, IP e aparelho;
sem códigos nem teclas).

## Desenvolvimento

```powershell
uv run pytest
```

```powershell
node --test tests/*.test.mjs
```

## Componentes de terceiros

noVNC 1.7.0 (MPL 2.0) e pako (MIT) estão em `static/novnc/`, sem alterações, com suas
licenças.
