# Etch — bot do Slack (toy-data-lab)

Converse com o **@etch** por DM no workspace `toy-data-lab` e receba o gráfico dos sensores.

```
Você → DM: "gráfico 24h"
   │  Slack Events API (message.im)
   ▼
Function URL ──► etch-receiver ──async──► etch-worker ──► DynamoDB (hot path)
                 assinatura HMAC           matplotlib → PNG ──► Slack (DM)
                 allowlist (você)
```

| Comando | Resposta |
|---|---|
| `gráfico` / `gráfico 24h` | Temperatura e umidade de todos os sensores (1h a 48h) |
| `gráfico buzz` / `gráfico buzz 6h` | Só um sensor |
| `agora` | Última leitura de cada sensor |
| `ajuda` | Lista de comandos |

Arquivos desta pasta:

- `etch-manifest.yaml` — manifesto do app (criar em api.slack.com/apps → *From a manifest*)
- `etch-icon.png` / `.svg` — ícone do app
- `toy-data-lab-icon.png` / `.svg` — ícone do workspace

---

## Configuração (uma vez)

### 1. App no Slack

Criado a partir do `etch-manifest.yaml` e instalado no `toy-data-lab`
(*Install App → Install to toy-data-lab*). Ícone: `etch-icon.png`.

### 2. IDs que restringem o bot a você

Em `infra/slack.auto.tfvars` (fora do git):

```hcl
slack_team_id          = "T…"            # URL do Slack web: app.slack.com/client/T…/
slack_allowed_user_ids = ["U…"]          # sua foto → Perfil → ⋮ → Copiar ID de membro
```

Com a lista vazia o Etch fica fechado — os logs do receiver mostram
`Ignored DM from team=… user=U…`, útil para descobrir o seu Member ID.

### 3. Deploy

```bash
make lambda-build-layer-etch      # layer com matplotlib (arm64) — antes do plan
cd infra && terraform plan && terraform apply
```

### 4. Segredos (direto do seu terminal — nunca no chat nem no git)

Valores em **api.slack.com/apps → Etch**:
*Basic Information → Signing Secret* e *OAuth & Permissions → Bot User OAuth Token* (`xoxb-…`).

```bash
export AWS_PROFILE=dev AWS_REGION=us-east-1

printf 'Signing secret: '; read -rs V; echo
aws ssm put-parameter --name /toy-data-project/etch/slack-signing-secret \
  --type SecureString --overwrite --value "$V"; unset V

printf 'Bot token (xoxb-...): '; read -rs V; echo
aws ssm put-parameter --name /toy-data-project/etch/slack-bot-token \
  --type SecureString --overwrite --value "$V"; unset V
```

`read -s` não mostra o valor na tela nem o grava no histórico do shell.
Os parâmetros são criados fora do Terraform para os segredos não irem para o state.

### 5. Ligar os eventos no app do Slack

1. `make infra-etch-url` → copie a URL.
2. api.slack.com/apps → **Etch → Event Subscriptions** → *Enable Events* → cole em **Request URL**
   (o Slack testa na hora; deve aparecer **Verified ✓**).
3. **Subscribe to bot events** → *Add Bot User Event* → `message.im` → **Save Changes**.
4. Se o Slack pedir, **reinstale** o app (*Install App → Reinstall*).

### 6. Testar

Na DM do **@etch**: `ajuda`, depois `gráfico 24h`.
Logs em tempo real: `make infra-etch-logs`.

---

## Segurança

- **Assinatura**: toda requisição precisa do HMAC-SHA256 do Slack com o signing secret e
  timestamp de no máximo 5 minutos (anti-replay); o resto recebe 401.
- **Allowlist**: só DMs do seu Member ID no seu workspace; bots, edições e retentativas
  do Slack são ignorados.
- **Menor privilégio**: o receiver só lê o signing secret e invoca o worker; o worker só lê
  o token do bot e consulta a tabela do hot path. Escopos do bot: `chat:write`,
  `im:history`, `files:write`.
- **Segredos**: SSM SecureString (KMS), fora do Terraform state e do repositório.

## Próximo passo (IA)

A interpretação do texto é uma porta (`CommandInterpreter`, em `application/ports.py`). Hoje quem
a atende é o `RulesInterpreter`; no passo 2, outro adaptador usa um modelo (ex.: Claude no Bedrock)
para ler o texto livre e devolver o mesmo `Command`. Só muda a montagem em `entrypoints/worker.py`:
receiver, gráfico e envio continuam iguais.
