# Testes de segurança (Tarefa 9)

2026-11-27, contra o app instalado, no PC e na rede do próprio dono.

| Ataque | Resultado |
|---|---|
| `/ws` sem cookie ou com cookie inventado | Fechado com 4401 |
| `/ws` com origem falsa | Fechado com 4403 |
| POST sem `Origin` ou com origem falsa | 403 |
| Resposta de Face ID forjada | 401 |
| `/docs`, `/openapi.json`, caminhos com `..` até `config.json` | 404 |
| Portas 8765 e 5900 pelo IP da rede de casa e pelo IP do Tailscale | Fechadas |
| `tailscale funnel status` | Só rede privada (`tailnet only`) |
| Usuário sem administrador lendo `config.json` | Acesso negado |
| Chutar o código de cadastro | Espera de 2, 4, 8 e 300 s; durante o bloqueio, 429 |
| `X-Forwarded-For` falso para enganar o registro | Ignorado; o registro mostra o IP real |
| Ler o registro de acessos | Sem códigos tentados, cookies, chaves nem teclas |

Cobertos só pelos testes automáticos (`uv run pytest`), porque exigem a chave do iPhone:
resposta de Face ID reaproveitada, desafio vencido, rosto não conferido, endereço errado,
aparelho desconhecido, código de cadastro usado duas vezes ou vencido, sessão expirada.

## Ainda por conferir pelo dono

- Com o Tailscale desligado no iPhone, o app não abre.
- Reiniciar o PC e, sem fazer login, entrar na conta pelo iPhone no 4G.
- De outro aparelho na rede de casa, as portas 8765 e 5900 não respondem
  (aqui o teste partiu do próprio PC).

## Fraquezas conhecidas, não corrigidas

Todas exigem um aparelho já dentro da sua rede Tailscale:

- Errar de propósito bloqueia também o dono (até 1 hora).
- Muitos pedidos de desafio podem derrubar o login do dono enquanto durarem.
- Não há limite para o tamanho do corpo dos pedidos (pode gastar memória).

Fora disso: um programa rodando no próprio PC alcança `127.0.0.1`, e um administrador
malicioso lê os segredos.
