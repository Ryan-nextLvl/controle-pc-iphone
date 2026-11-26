# Controle do PC pelo iPhone — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Web app para ver e usar o PC, desde a tela de login, pelo iPhone no 4G.

**Architecture:** `tailscale serve` (HTTPS) → servidor FastAPI em `127.0.0.1:8765` (login, 2FA, sessão, ponte WebSocket) → TightVNC em `127.0.0.1:5900`. O celular usa noVNC.

**Tech Stack:** Python 3.12, uv, FastAPI, uvicorn, argon2-cffi, pyotp, pycryptodome, pywin32, pytest, noVNC, JavaScript sem framework, `node --test`.

**Spec:** `docs/superpowers/specs/2026-11-26-controle-pc-iphone-design.md` (no worktree `Control_Pc`; a Tarefa 1 copia spec e plano para o repositório novo).

## Global Constraints

- Repositório novo: `C:\Users\Ryan\controle-pc` (git local; sem remoto sem pedido do usuário).
- Commits sem `Co-Authored-By` e sem arquivos de agente.
- Servidor e VNC escutam só em `127.0.0.1`. Nunca `tailscale funnel`.
- Nenhuma senha em texto puro no código, no git, nos logs ou em disco.
- Logs: data, aparelho e resultado; nunca teclas nem senhas.
- Cookie `Secure`, `HttpOnly`, `SameSite=Strict`; sessão expira após 900 s sem uso.
- O servidor não executa comandos no PC.
- Contas, senhas e instaladores com privilégio de administrador: o usuário executa e digita.
- Textos da interface em português do Brasil.
- Cada tarefa com peça de segurança termina com explicação curta ao usuário (o que protege e contra qual ataque).

## Review Focus

1. noVNC pede atualização de tela o tempo todo: isso não pode renovar a sessão (Tarefa 5).
2. Teclado do iPhone com acentos, `ç`, autocorreção e maiúscula automática: o texto chega igual ao digitado (Tarefa 7).
3. Código TOTP digitado com espaços, ou relógio com 30 s de diferença: aceito (Tarefa 3).
4. VNC parado ou com senha trocada: mensagem clara, sem detalhe interno e sem laço de reconexão (Tarefas 5 e 6).
5. iPhone bloqueia a tela e volta: reconecta se a sessão vale, senão volta ao login (Tarefa 6).

## Arquivos

```
controle-pc/
  pyproject.toml
  controle/config.py     segredos e configuração
  controle/auth.py       senha, TOTP, bloqueio
  controle/sessions.py   sessões
  controle/audit.py      registro
  controle/rfb.py        autenticação VNC
  controle/app.py        rotas HTTP e ponte WebSocket
  controle/setup.py      assistente de configuração
  static/                index.html, app.js, keys.js, gestures.js, style.css, manifest.webmanifest, novnc/
  tools/probe_vnc.py     teste da tela de login
  tools/install.ps1      tarefa agendada e permissões
  tests/
```

---

### Task 1: Provar o caminho (VNC, tela de login, câmera)

**Files:** Create `pyproject.toml`, `.gitignore`, `tools/probe_vnc.py`, `docs/` (cópia de spec e plano).

- [ ] **Step 1:** Criar o repositório com `uv init`, Python 3.12, `.gitignore` com `.venv/`, `config.json`, `state.json`, `*.log`, `*.png`.
- [ ] **Step 2:** Usuário instala (PowerShell como administrador): `winget install GlavSoft.TightVNC` e `winget install tailscale.tailscale`. No TightVNC: modo serviço, senha de 8 caracteres aleatórios, "Allow loopback connections" e "Allow only loopback" ligados. No Tailscale: login com verificação em duas etapas e "Run unattended".
- [ ] **Step 3:** `tools/probe_vnc.py`: pede a senha com `getpass`, espera 20 s e salva `tela.png` via `vncdotool` de `127.0.0.1:5900`.
- [ ] **Step 4:** Verificar: usuário roda o script e bloqueia o PC (Win+L). Passa se `tela.png` mostra a tela de login. Repetir com o app Câmera aberto; passa se a imagem da webcam aparece (não preta).
- [ ] **Step 5:** Verificar escuta: `Get-NetTCPConnection -LocalPort 5900 -State Listen` mostra só `127.0.0.1`.
- [ ] **Step 6:** Com o mesmo script, enviar Win+R e Win+L e anotar se funcionam (decide os atalhos da Tarefa 7).
- [ ] **Step 7:** Commit `chore: projeto e teste do caminho VNC`.

**Portão:** se login ou câmera falharem, parar e rever o motor de tela com o usuário.

### Task 2: Configuração e segredos

**Files:** Create `controle/config.py`, `controle/setup.py`; Test `tests/test_config.py`.

**Interfaces — Produces:**
- `@dataclass Config(password_hash: str, totp_secret: str, vnc_password: str, origin: str, data_dir: Path)`
- `save(cfg: Config) -> None`, `load(data_dir: Path) -> Config`
- `protect(b: bytes) -> bytes`, `unprotect(b: bytes) -> bytes` (DPAPI, escopo de máquina, flag `0x4`)
- `DATA_DIR = C:\ProgramData\ControlePC`, substituível por `CONTROLE_DATA_DIR`

- [ ] **Step 1: Teste**

```python
def test_roundtrip_sem_segredo_em_texto_puro(tmp_path):
    cfg = Config("$argon2id$x", "JBSWY3DPEHPK3PXP", "s3nhaVNC", "https://pc.exemplo.ts.net", tmp_path)
    save(cfg)
    raw = (tmp_path / "config.json").read_text()
    assert "JBSWY3DPEHPK3PXP" not in raw and "s3nhaVNC" not in raw
    assert load(tmp_path) == cfg
```

- [ ] **Step 2:** `uv run pytest tests/test_config.py -v` → FAIL.
- [ ] **Step 3:** Implementar. `totp_secret` e `vnc_password` vão protegidos e em base64.
- [ ] **Step 4:** `python -m controle.setup`: pede senha do app duas vezes (mínimo 12 caracteres) e senha do VNC com `getpass`, pede a origem, gera o segredo TOTP, mostra o QR no terminal (`qrcode`) e exige um código válido antes de salvar.
- [ ] **Step 5:** Testes passam; commit `feat: configuração protegida`.

### Task 3: Senha, 2FA e bloqueio

**Files:** Create `controle/auth.py`; Test `tests/test_auth.py`.

**Interfaces:**
- Consumes: `Config`.
- Produces: `Authenticator(cfg, clock=time.time)`; `check(password: str, code: str) -> Result`; `Result(ok: bool, retry_after: int)`. Contadores e último passo TOTP usado ficam em `data_dir/state.json`.

Regra: após o erro `n` < 5, esperar `2**(n-1)` s; a partir do 5º, `min(300 * 2**(n-5), 3600)` s. Acerto zera. Durante a espera, tudo é recusado sem conferir. TOTP com janela de ±1 passo; passo igual ou anterior ao último usado é recusado. Erro de senha e de código dão a mesma resposta.

- [ ] **Step 1: Testes** (relógio falso):
  - `test_aceita_senha_e_codigo_certos` → `ok`
  - `test_recusa_codigo_repetido` → segunda chamada `not ok`
  - `test_atraso_cresce` → `retry_after` = 1, 2, 4, 8, 300, 600 nos erros 1 a 6
  - `test_bloqueado_recusa_ate_o_certo`
  - `test_bloqueio_sobrevive_a_reinicio` (nova instância, mesmo `data_dir`)
  - `test_codigo_com_espacos_e_30s_de_atraso` → `ok`
- [ ] **Step 2:** rodar → FAIL. **Step 3:** implementar com `argon2.PasswordHasher` e `pyotp.TOTP`. **Step 4:** rodar → PASS. **Step 5:** commit `feat: autenticação com 2FA e bloqueio`.

### Task 4: Sessão, rotas e registro

**Files:** Create `controle/sessions.py`, `controle/audit.py`, `controle/app.py`; Test `tests/test_app.py`.

**Interfaces:**
- Consumes: `Authenticator.check`.
- Produces: `Sessions(ttl=900, clock=time.time)` com `create() -> str` (`secrets.token_urlsafe(32)`), `valid(token) -> bool` (não renova), `touch(token)`, `drop(token)`; `audit(data_dir, event: str, ip: str, agent: str)`; `create_app(cfg, vnc_addr=("127.0.0.1", 5900), clock=time.time) -> FastAPI`.
- Rotas: `POST /api/login {password, code}` → 204 + cookie `session`, 401, ou 429 com `Retry-After`; `GET /api/session` → 204/401; `POST /api/logout` → 204; `/` serve `static/`.

POSTs com `Origin` diferente de `cfg.origin` → 403. IP do aparelho vem de `X-Forwarded-For` (posto pelo `tailscale serve`). Cabeçalhos: `Content-Security-Policy: default-src 'self'`, `X-Frame-Options: DENY`.

- [ ] **Step 1: Testes** com `TestClient`: cookie com `Secure`, `HttpOnly`, `SameSite=Strict`; origem errada → 403; 401 sem sessão; 429 com `Retry-After`; sessão expira em 901 s; logout invalida; o log tem `login_ok`/`login_fail` e não contém a senha nem o código enviados.
- [ ] **Step 2–4:** FAIL → implementar → PASS. Log com `RotatingFileHandler` (1 MB, 3 arquivos).
- [ ] **Step 5:** commit `feat: sessão, rotas e registro`.

### Task 5: Ponte para o VNC

**Files:** Create `controle/rfb.py`; Modify `controle/app.py`; Test `tests/test_bridge.py` (com servidor VNC falso em asyncio).

**Interfaces:**
- Produces: `vnc_response(password: str, challenge: bytes) -> bytes`; `async connect(addr, password) -> tuple[StreamReader, StreamWriter]` (faz versão 3.8 e autenticação tipo 2); `WS /ws`.

Algoritmo da resposta (os testes não o determinam sozinhos): chave = senha em latin-1, cortada/completada com zeros até 8 bytes, **com os bits de cada byte invertidos**; DES-ECB sobre os 16 bytes do desafio.

Para o navegador, o servidor finge um VNC sem senha: envia `b"RFB 003.008\n"`, lê 12 bytes, envia `b"\x01\x01"`, lê 1 byte, envia `b"\x00\x00\x00\x00"`; depois repassa os bytes nos dois sentidos.

Fechamento do WebSocket: `4401` sem sessão ou expirada, `4403` origem errada, `4502` VNC indisponível. Só mensagens do cliente com primeiro byte `4`, `5` ou `255` (teclado e ponteiro) chamam `touch`.

- [ ] **Step 1: Testes:** sem cookie → 4401; origem errada → 4403; VNC fora → 4502; senha VNC errada → 4502; caminho feliz repassa bytes nos dois sentidos e a senha VNC nunca chega ao cliente; pedido de atualização (byte `3`) a cada 100 s não impede expirar aos 900 s e a conexão aberta é encerrada com 4401; logout encerra a conexão aberta.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** commit `feat: ponte WebSocket para o VNC`.

### Task 6: Telas de acesso e controle

**Files:** Create `static/index.html`, `static/app.js`, `static/style.css`, `static/novnc/`.

- [ ] **Step 1:** Copiar `core/` e `vendor/` do pacote npm `@novnc/novnc` (fixar a versão estável atual, conferida com `npm view`) para `static/novnc/`, com a licença.
- [ ] **Step 2:** Tela de acesso (senha, código com `inputmode="numeric"` e `autocomplete="one-time-code"`), contagem regressiva no 429.
- [ ] **Step 3:** Tela de controle com `RFB`, `scaleViewport=true`, qualidade 5 e compressão 6. Ao cair: 4401 → login; 4502 → "A tela do PC não está disponível" com botão "Tentar de novo"; outro → reconectar em 1, 2, 4 s e depois mostrar o botão. No `visibilitychange`, conferir `/api/session` e reconectar.
- [ ] **Step 4:** Verificar no navegador, viewport 844×390 e 390×844: login, tela do PC, clique, e os três casos de queda (parando o serviço `tvnserver`, fazendo logout, ocultando a aba).
- [ ] **Step 5:** commit `feat: telas de acesso e controle`.

### Task 7: Teclado, atalhos, zoom e tela de início

**Files:** Create `static/keys.js`, `static/gestures.js`, `static/manifest.webmanifest`, ícones; Modify `static/app.js`, `static/index.html`; Test `tests/keys.test.mjs`.

**Interfaces — Produces:** `keysym(char: string) -> number` (`\n` → `0xff0d`, `\t` → `0xff09`, código ≤ `0xff` direto, senão `0x01000000 + código`); `diffText(before, after) -> {backspaces: number, insert: string}`; `SHORTCUTS`.

- [ ] **Step 1: Testes:** `keysym("a")===0x61`, `keysym("ç")===0xe7`, `keysym("€")===0x010020ac`; `diffText("teh","the")` → `{backspaces:2, insert:"he"}`; `diffText("","ação")` → `insert:"ação"`.
- [ ] **Step 2–4:** `node --test tests/` FAIL → implementar → PASS.
- [ ] **Step 5:** Campo oculto com `autocapitalize="off" autocorrect="off" spellcheck="false"`; barra `⌨ Esc Tab Ctrl ← ↑ ↓ → Enter Colar ⋯`; `Ctrl` fica preso até a próxima tecla; "Colar" abre um campo e envia o texto como teclas.
- [ ] **Step 6:** Menu `⋯`: Ctrl+Alt+Del (`sendCtrlAltDel`), bloquear, câmera (Win+R, `microsoft.windows.camera:`, Enter), Claude Code (Win+R, `wt claude`, Enter), sair. Esperar 500 ms após Win+R. Se Win+L não funcionou na Tarefa 1, remover "bloquear" e avisar o usuário.
- [ ] **Step 7:** Zoom: pinça muda o tamanho do contêiner (1× a 4×) dentro de uma área rolável, para o noVNC continuar calculando as coordenadas; com zoom > 1, dois dedos movem a imagem; em 1×, dois dedos rolam no PC. Toque e toque longo ficam com o noVNC.
- [ ] **Step 8:** Manifest e metatags `apple-mobile-web-app-capable`, com `safe-area-inset`.
- [ ] **Step 9:** commit `feat: teclado, atalhos e zoom`.

### Task 8: Instalar no PC e publicar na rede privada

**Files:** Create `tools/install.ps1`, `README.md`.

- [ ] **Step 1:** `install.ps1` (usuário roda como administrador): copia o app para `C:\ProgramData\ControlePC\app`; instala o Python com `UV_PYTHON_INSTALL_DIR` dentro dessa pasta; ACL: Administradores e SYSTEM controle total, `LOCAL SERVICE` leitura no app e escrita só na pasta de dados, demais usuários sem acesso; tarefa agendada "ao iniciar o sistema" como `LOCAL SERVICE`, reiniciando em falha: `uvicorn` em `127.0.0.1:8765`.
- [ ] **Step 2:** Usuário roda `python -m controle.setup` e `tailscale serve --bg 8765`, e desliga a suspensão (`powercfg /change standby-timeout-ac 0`).
- [ ] **Step 3:** Verificar: reiniciar o PC e, sem fazer login, abrir o app no iPhone pelo 4G. Passa se dá para entrar na conta do Windows.
- [ ] **Step 4:** README com instalação, uso e o que fazer se perder o iPhone ou o autenticador. Commit `feat: instalação como serviço`.

### Task 9: Atacar o próprio app

**Files:** Create `docs/testes-de-seguranca.md`.

Só contra o PC e a rede do próprio usuário.

- [ ] Força bruta com script local: bloqueio conforme a Tarefa 3.
- [ ] Reuso de código TOTP: recusado.
- [ ] `/ws` sem cookie e com origem falsa: 4401 e 4403.
- [ ] De outro aparelho na rede de casa: portas 8765 e 5900 fechadas.
- [ ] `tailscale funnel status` desligado; sem o Tailscale no iPhone o app não abre.
- [ ] Ler os logs: nenhuma senha, código ou tecla.
- [ ] Do 4G: entrar, abrir o Claude Code, abrir a câmera.
- [ ] Registrar resultado e correção de cada item; commit `docs: testes de segurança`.

## Limites conhecidos

- A senha do VNC tem no máximo 8 caracteres e o TightVNC a guarda no registro apenas ofuscada. A proteção é aceitar só conexões locais.
- Um programa malicioso já rodando no PC como administrador lê os segredos; isso o app não impede.
