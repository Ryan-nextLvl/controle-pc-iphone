# Controle do PC pelo iPhone — desenho do projeto

> Em 2026-11-26 a senha e o código de 6 dígitos deram lugar ao Face ID: ver
> `superpowers/specs/2026-11-26-face-id-design.md`.

Data: 2026-11-26 · Tamanho: projeto · Situação: aguardando aprovação

## Intenção

Usar o próprio PC a partir de um iPhone 12, fora de casa, no 4G: passar pela tela de
login do Windows (escolher o usuário, digitar a senha) e continuar usando o PC, por
exemplo abrir o Claude Code e abrir a câmera. O app é feito pelo dono do PC, que quer
aprender um pouco de cibersegurança no caminho.

Hoje o PC já é ligado pelo celular com um app genérico, mas dali não dá para passar do
login.

## Objetivos

1. Do iPhone no 4G, ver a tela do PC desde a tela de login e fazer login.
2. Depois do login, usar o PC: tocar, arrastar, clique direito, rolagem, zoom e digitação.
3. Digitar com conforto em um terminal (Claude Code): Esc, Tab, Ctrl, setas, Enter, colar.
4. Abrir a câmera do PC e ver a imagem na tela remota.
5. Só o dono entra, e toda tentativa de acesso fica registrada.
6. O dono entende cada camada de proteção e consegue testá-la.

## Fora do escopo (versão 1)

- Ligar o PC desligado ou acordá-lo de fora. Continua com o app atual. Fazer isso por
  fora de casa exige um aparelho sempre ligado na rede; fica para uma segunda etapa.
- Áudio, vídeo fluido da webcam e transferência de arquivos.
- App nativo na App Store.
- Mais de um usuário do app ou mais de um PC.

## O que faria o projeto falhar, mesmo funcionando

- O app ficar acessível pela internet aberta.
- Alguma senha gravada em texto puro, no código ou no git.
- Digitar no terminal pelo celular ser tão ruim que não compense usar.

## Restrições

- PC: Windows 11 Home, ligado ao roteador por cabo (Ethernet 1 Gbps).
- Desenvolvimento só em Windows (sem Mac): o app do iPhone é um web app no Safari,
  adicionado à tela de início.
- Celular: iPhone 12, em rede móvel.
- A Área de Trabalho Remota do Windows não está disponível como servidor na edição Home.

## Abordagens consideradas

| Abordagem | Ganha | Perde |
|---|---|---|
| **1. Painel próprio sobre um VNC pronto (escolhida)** | O trabalho se concentra em autenticação e defesa; a parte privilegiada do Windows vem de software maduro | A captura de tela não é própria |
| 2. Tudo próprio, inclusive captura, teclado e serviço | Aprende o Windows por dentro | Muito mais difícil; um erro em um serviço com privilégio máximo entrega o PC |
| 3. App exposto direto na internet (descartada) | Sem VPN | Qualquer pessoa alcança o PC; muitos provedores bloqueiam a entrada |

O dono escolheu a 1.

## Arquitetura

```
iPhone (4G)                                  PC
┌──────────────────┐   Tailscale (WireGuard)  ┌─────────────────────────────┐
│ Web app (Safari) │ ═══════════ HTTPS ═════► │ tailscale serve             │
│ noVNC + teclado  │                          │   ↓ 127.0.0.1               │
└──────────────────┘                          │ servidor Python             │
                                              │   login, 2FA, sessão, logs  │
                                              │   ↓ 127.0.0.1               │
                                              │ VNC (serviço do Windows)    │
                                              └─────────────────────────────┘
```

### Peças

| Peça | O que faz | Pronta ou nossa |
|---|---|---|
| Tailscale | Rede privada entre iPhone e PC, sem porta aberta no roteador | Pronta |
| `tailscale serve` | HTTPS com certificado, visível só na rede privada (nunca `funnel`) | Pronta |
| Servidor VNC (TightVNC) | Captura a tela, inclusive a de login, e recebe teclado e mouse | Pronta |
| noVNC | Desenha a tela do PC no navegador | Pronta |
| Servidor Python | Autentica, controla sessão, repassa a tela por WebSocket, registra | Nossa |
| Web app | Telas de acesso, gestos, teclado e atalhos | Nosso |

### Fluxo de acesso

1. Liga o Tailscale no iPhone e abre o app pela tela de início.
2. Informa a senha do app e o código de 6 dígitos de um app autenticador.
3. O servidor cria a sessão e abre a ponte para o VNC.
4. Aparece a tela de login do Windows; o usuário escolhe a conta e digita a senha.

### Telas do app

```
 Acesso                        Controle (celular deitado)
┌──────────────┐        ┌────────────────────────────────────┐
│ Senha  [____]│        │                                    │
│ Código [____]│        │          tela do PC (zoom)         │
│   [Entrar]   │        │                                    │
└──────────────┘        ├────────────────────────────────────┤
                        │ ⌨  Esc Tab Ctrl ← ↑ ↓ → Colar  ⋯  │
                        └────────────────────────────────────┘
```

- Toque = clique; toque longo = clique direito; dois dedos = rolagem; pinça = zoom.
- O menu `⋯` tem: Ctrl+Alt+Del, bloquear o PC, abrir a câmera, abrir um terminal com o
  Claude Code e sair.
- Os atalhos do menu só enviam teclas pela mesma sessão remota. O servidor não ganha
  nenhuma função de executar comandos no PC.

## Segurança

Três barreiras: rede Tailscale, login do app com 2FA e senha do Windows.

| Proteção | Regra |
|---|---|
| Exposição | Servidor e VNC escutam só em `127.0.0.1` |
| Senha do app | Guardada apenas como hash Argon2 |
| 2FA | TOTP (código de 6 dígitos); um código não vale duas vezes |
| Força bruta | Atraso crescente e bloqueio temporário após 5 erros |
| Sessão | Cookie `Secure`, `HttpOnly`, `SameSite=Strict`; expira após 15 min sem uso |
| WebSocket | Exige sessão válida e confere a origem do pedido |
| Senha do VNC | Fica no PC; o servidor autentica no VNC e o celular nunca a recebe |
| Senha do Windows | Só atravessa como teclas; nunca é gravada nem registrada |
| Registro | Data, aparelho e resultado de cada tentativa; sem teclas digitadas e sem senhas |
| Segredos | Fora do código e do git |

A conta do Tailscale é a chave da rede: precisa de verificação em duas etapas. Contas e
senhas são criadas e digitadas pelo dono. O nome do PC na rede Tailscale aparece em
registros públicos de certificados, então deve ser um nome sem informação pessoal.

## Quando algo dá errado

- PC desligado ou fora da rede: o app não abre; o Tailscale mostra o PC como offline.
- Conexão 4G cai: o app reconecta sozinho se a sessão ainda for válida.
- VNC parado: o app informa isso, sem detalhes internos.
- Perdeu o iPhone: remover o aparelho no painel do Tailscale.
- Perdeu o autenticador: redefinir o 2FA estando fisicamente no PC.

## Preparação do PC (feita pelo dono, com guia)

- Tailscale instalado, em modo "unattended" (conecta antes de qualquer login).
- VNC instalado como serviço, aceitando apenas conexões locais.
- Servidor Python iniciando junto com o Windows, também antes do login, com uma conta de
  privilégio baixo.
- PC configurado para não suspender sozinho.

## Etapas

1. **Provar o caminho:** Tailscale e VNC instalados; testar no PC a tela de login e a
   imagem da câmera através do VNC.
2. **Ponte:** servidor Python e noVNC funcionando na rede local do PC.
3. **Proteção:** senha, 2FA, sessão, bloqueio e registro.
4. **Celular:** gestos, teclado, atalhos e instalação na tela de início.
5. **Atacar o próprio app:** força bruta, reuso de código, WebSocket sem sessão, portas
   visíveis de outro aparelho, leitura dos logs. Corrigir o que aparecer.

## Como saber que deu certo

- No 4G, com o PC parado na tela de login, dá para entrar na conta e abrir o Claude Code.
- Dá para abrir a câmera e ver a imagem.
- Sem senha e código, não se chega à tela do PC por nenhum caminho testado na etapa 5.

## Riscos a testar cedo

- A prévia da câmera pode aparecer preta na captura do VNC.
- A imagem pode ficar lenta no 4G; ajustar qualidade e resolução.
- O teclado do iPhone no Safari pode limitar teclas especiais.

## Decisões tomadas por mim (corrija se discordar)

- Python no servidor, TightVNC como motor de tela.
- Eu escrevo o código em etapas e explico cada peça de segurança.
- "Abrir a câmera" é ver a webcam do PC pela tela remota, com o app Câmera do Windows:
  sem áudio e com poucos quadros por segundo.
- O projeto vai para um repositório próprio, separado do atual.
- Prazos de sessão e número de tentativas conforme a tabela acima.

## Fica a critério de quem constrói

Bibliotecas Python, organização dos arquivos, visual do app e formato do registro.
