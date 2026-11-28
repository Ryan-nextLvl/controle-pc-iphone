# Histórico do projeto

Documentos escritos antes e durante a construção, mantidos como registro das decisões.
Partes deles já não valem: o README principal descreve o estado atual.

| Documento | O que é |
|---|---|
| [desenho-inicial.md](desenho-inicial.md) | Objetivos, ameaças e abordagens consideradas no início |
| [plano-de-implementacao.md](plano-de-implementacao.md) | Plano em tarefas, com testes previstos para cada uma |
| [decisao-face-id.md](decisao-face-id.md) | Troca de senha + TOTP por passkey (Face ID) e por que não Cloudflare |

Mudanças depois do plano:

- **Senha + código TOTP → passkey.** Os códigos do autenticador se confundiam no celular.
- **Modo mouse.** Acertar botões pequenos com o dedo era difícil; o dedo passou a empurrar um cursor.
- **Teclado próprio.** O teclado do iPhone repetia letras (autocorreção) e o TightVNC, no layout
  ABNT2, transformava o `6` em `¨6`; o `6` passou a ir pelo teclado numérico.
