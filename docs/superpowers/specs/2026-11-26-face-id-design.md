# Entrada só com Face ID (passkey)

Aprovado pelo dono em 2026-11-26. Substitui senha + código do autenticador, que incomodavam no uso.

- Entrar: Face ID (WebAuthn, verificação do usuário obrigatória).
- Cadastrar: o assistente, como administrador no PC, mostra um código temporário (10 min, um uso).
  Rodar o assistente apaga o cadastro anterior. Um iPhone por vez.
- Mantidos: Tailscale, sessão de 15 min, bloqueio crescente, registro, senha do Windows.
- Risco aceito: o iOS aceita o código de desbloqueio do iPhone no lugar do rosto.
- Alternativa recusada: Cloudflare + Google (expõe o endereço na internet e põe um terceiro no meio do tráfego).
