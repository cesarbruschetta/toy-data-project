# Handover — toy-data-project

> **Propósito deste documento**: transferir contexto completo para outra IA (ou desenvolvedor)
> retomar o trabalho neste repositório sem precisar reler o histórico de chat.
> Gerado em: 2026-11-28. **Atualizado em 2026-11-28 (sessão 2)** — ver seção 5.

---

## 1. O que é o projeto

`toy-data-project` é um pipeline de dados de IoT **end-to-end**, do dispositivo físico
até consultas analíticas na AWS. Componentes nomeados com personagens do Toy Story.

Fluxo de dados:

```
Sensores físicos (Buzz / Woody)
ou Simulador (dev/sensor/simulator_aws.py)
         │  POST /temperature
         ▼
  API Gateway ──► Lambda Andy
                      │  sns:Publish
                      ▼
                  SNS Topic
                      │  raw_message_delivery
                      ▼
                  SQS Queue  ◄── mensagens acumulam aqui
                      │
                      │  EventBridge (cron(0 */6 * * ? *))
                      ▼
                  Lambda Hamm
                      │  s3:PutObject — JSON Lines, 1 arquivo por partição
                      ▼
                  S3 Data Lake — LANDING (só arquivos, sem tabela)
                  └── landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/*.jsonl.gz
                      │
                      │  Glue trigger (cron 30 */6) — job Slinky
                      ▼
                  S3 Tables — RAW (Iceberg)
                  └── s3tablescatalog/toy-data-project-lakehouse . toy_data_raw . sensor_readings
                      │
                      ▼
                  Athena (queries analíticas)
```

### Schema dos dados

| Campo | Tipo | Origem |
|---|---|---|
| `sensor_id` | string | Sensor |
| `temperature` | double | DHT22 (°C) |
| `humidity` | double | DHT22 (%) |
| `heat_index` | double | Calculado pelo sensor |
| `pressure` | double | BMP280 (opcional) |
| `altitude` | double | BMP280 (opcional) |
| `temperature_bmp` | double | BMP280 (opcional) |
| `timestamp` | bigint | Unix ms — adicionado pela Lambda Andy |
| `ingested_at` | string | ISO 8601 — adicionado pela Lambda Hamm |
| `dt` | date | Partição YYYY-MM-DD — derivada do timestamp |

---

## 2. Estrutura de pastas

```
toy-data-project/
├── sensors/                        # Firmware C++ / PlatformIO (ESP8266)
│   ├── buzz/                       # ESP8266 + DHT22
│   └── woody/                      # ESP8266 + DHT22 + BMP280 (em dev)
├── lambdas/                        # AWS Lambda (Python 3.12)
│   ├── andy/                       # Producer: HTTP → SNS
│   └── hamm/                       # Consumer: SQS drain → S3
├── infra/                          # Infraestrutura AWS (Terraform)
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   └── modules/
│       ├── api_gateway/            # REST API + stage v1 + validação + throttling
│       ├── athena/                 # Workgroup + named queries
│       ├── iam/                    # Roles para Andy, Hamm e Athena
│       ├── lambda/                 # Funções + EventBridge schedule
│       ├── messaging/              # SNS + SQS + DLQ
│       ├── s3_tables/              # ⚠️ ÓRFÃO — ver seção 5
│       └── storage/                # S3 data lake + S3 athena results
├── dev/
│   ├── localstack/init.sh          # Cria SNS/SQS/S3 no LocalStack
│   └── sensor/simulator_aws.py     # Simula leituras (HTTP/HTTPS)
├── k8s/                            # (vazio)
├── Makefile                        # Comandos centralizados
├── docker-compose.yml              # LocalStack
└── README.md
```

---

## 3. Módulos Terraform (estado ATUAL do código)

| Módulo | O que provisiona |
|---|---|
| `storage` | Buckets data lake (landing), athena-results e **glue-assets** (`<project>-glue-assets-<account>`), todos com policy TLS-only e lifecycle |
| `messaging` | SNS topic + SQS queue + DLQ (SSE-SQS, redrive 3x). **Sem** KMS e **sem** topic policy customizada |
| `s3_tables` | Table bucket `<project>-lakehouse` + namespace `toy_data_raw` + `aws_glue_catalog.s3tables` (catálogo federado `s3tablescatalog`, modo IAM) |
| `iam` | Roles Andy, Hamm e **Glue job** (a role "athena" antiga, nunca usada, foi removida) |
| `lambda` | Andy + Hamm em arm64, log groups criados antes das funções, EventBridge com retry |
| `api_gateway` | REST API + throttling **no stage** (o usage plan só vale com API key) + custom domain opcional |
| `etl` | Job Glue **Slinky** (Glue 5.0, FLEX, 2×G.1X) + upload do script + trigger `cron(30 */6 * * ? *)` |
| `athena` | Workgroup + named queries sobre a tabela Iceberg (inclui `daily-ingestion-volume`) |
| `monitoring` | Tópico `<project>-alerts` + alarmes DLQ / idade da fila / erros Lambda + regra EventBridge de falha do Glue job |

Backend S3 agora usa `use_lockfile = true` → rodar `terraform -chdir=infra init -reconfigure` uma vez.
`.terraform.lock.hcl` passou a ser versionado.

---

## 4. Estado das Lambdas e do job

### `lambdas/andy/handler.py`
- Valida payload (rejeita bool como número e body não-objeto), descarta campos fora do schema.
- Gera `message_id` (UUID) **no corpo da mensagem** — chave de deduplicação do Iceberg — e o devolve na resposta.
- `X-Request-Id` = `context.aws_request_id`.

### `lambdas/hamm/handler.py`
- Grava `landing/<topic>/dt=YYYY-MM-DD/<uuid>.jsonl.gz` (gzip). Env var `LANDING_PREFIX`.
- Mensagem inválida **não é apagada** → vai para a DLQ após 3 recebimentos (antes era descartada).
- Dedup por `message_id` dentro da execução; para de buscar mensagens quando restam < 60s; retry nos deletes.
- `reserved_concurrent_executions` é variável (`hamm_reserved_concurrency`, padrão -1). O handover anterior
  dizia que era 1 — **não era**.

### `jobs/slinky/job.py` (novo)
- Lê o raw via `create_dynamic_frame.from_options` com **job bookmark** (só arquivos novos).
- `normalize()` → schema fixo; `message_id` ausente vira SHA-256 do conteúdo.
- Tabela criada pelo **Terraform** (`aws_s3tables_table`, schema + tags, `ignore_changes = [metadata]`);
  o job garante a partição `days(event_ts)` (`ensure_table_layout`) e as propriedades zstd.
- Logs do job em `/aws-glue/jobs/toy-data-project-slinky/{error,output}` (Terraform, 14 dias, tags).
- `MERGE INTO ... WHEN NOT MATCHED THEN INSERT *` → idempotente, só snapshots `append`.
- Testes: `make job-test-slinky` (imagem `public.ecr.aws/glue/aws-glue-libs:5`), inclusive integração
  com Iceberg real (catálogo hadoop local).

---

## 5. Decisões da sessão 2 (2026-11-28)

- **Retomada a migração para Iceberg + S3 Tables**, mas mantendo a Hamm simples (JSON Lines na landing)
  e fazendo a conversão num **job Glue** (pedido do usuário) — o oposto do experimento revertido,
  que colocava PyIceberg dentro da Lambda.
- O módulo órfão `s3_tables/` foi reescrito e agora é usado.
- Buckets existentes **não** foram renomeados para incluir o account ID (renomear = recriar = perder dados).
- Integração S3 Tables ↔ Glue Catalog em **modo IAM** (sem Lake Formation). Se já existir na conta,
  importar (`terraform import 'module.s3_tables.aws_glue_catalog.s3tables[0]' s3tablescatalog`) ou
  `enable_s3tables_catalog_integration = false`.
- Hamm passou de `rate(6 hours)` para `cron(0 */6 * * ? *)` para alinhar com o job (`cron(30 */6 ...)`).

### Reorganização em camadas (sessão 2, após o 1º apply)
- Decisão do usuário: **JSON = landing** (só arquivos, sem tabela) → **Iceberg = raw** (base das consultas).
- Prefixo S3 `raw/` → `landing/`; namespace S3 Tables `curated` → `raw`; módulo `glue`
  (DB `toy_data_raw` + tabela JSON com Partition Projection) **removido**.
- Usuário escolheu **manter S3 Tables** (tabela fica no catálogo federado `s3tablescatalog/...`,
  não no `AwsDataCatalog`) em vez de Iceberg em S3 comum no catálogo padrão.
- Job: argumento `--raw_path` → `--landing_path`; `transformation_ctx` renomeado (bookmark zerado).
- Migração exige apagar `curated.sensor_readings` ANTES do apply (namespace não-vazio não pode ser
  removido) e mover `raw/` → `landing/` no S3 depois — runbook passado ao usuário no chat.
- AWS: usar `AWS_PROFILE=dev` (conta 643626749185).
- Namespace definido pelo usuário: `toy_data_raw` (variável `iceberg_namespace`).
- Tags: tabela Iceberg (criada pelo job) importada no Terraform via bloco `import` em
  `infra/main.tf` — **remover o bloco depois do apply**. Log groups padrão `/aws-glue/jobs/*`
  (sem tag, sem retenção) ficaram órfãos e podem ser apagados.

### Caminho quente — DynamoDB (sessão 2)
- Feature pedida: consultar/gerar gráfico das últimas 24h pelo chat (WhatsApp ou Telegram — canal
  ainda a decidir; o usuário está avaliando o cadastro do WhatsApp Business via AWS End User
  Messaging Social, ~US$ 2–3/mês).
- Implementado o hot path: 2ª assinatura SQS no tópico SNS → Lambda **Bullseye** → DynamoDB
  `toy-data-project-readings-hot` (PK `sensor_id`, SK `ts` ms, TTL `expires_at` 48h, on-demand).
- Próximo: Lambda do chat ("Etch") que consulta o DynamoDB, gera PNG (matplotlib, imagem de
  container) e responde no canal escolhido; lista de números autorizados.
- O bloco `import` temporário da tabela Iceberg já foi removido do `infra/main.tf`.

### ChatOps — Slack (sessão 3, 2026-12-01)
- WhatsApp **descartado** (cadastro Meta travou no erro de moeda INR da WABA). Canal escolhido: **Slack**,
  workspace novo `toy-data-lab` (o antigo foi apagado após um usuário invasor `@nacebot.com`).
- Bot **Etch**: `lambdas/etch` (receiver + worker), módulo `infra/modules/chatops` (substituiu o tópico
  SNS do WhatsApp), layer matplotlib via `lambdas/etch/build_layer.sh` (sem Docker).
- Segredos no SSM SecureString **criados fora do Terraform**; IDs do Slack em `infra/slack.auto.tfvars`
  (gitignored). Member ID do usuário ainda pendente (ele enviou um ID `D…`, que é de conversa).
- Guia completo: `docs/slack/README.md`. Ícones e manifesto em `docs/slack/`.

### Pendências / próximos passos sugeridos
1. **`terraform plan` real ainda não foi executado** (credenciais AWS expiradas na sessão 2).
   Só `terraform validate` + `fmt` passaram. Revisar o plan antes do apply — esperado: recursos novos
   (lakehouse, etl, monitoring, glue-assets), remoção da role athena e da topic policy SNS,
   updates in-place nas Lambdas (arm64) e no API Gateway.
2. Depois do primeiro apply, `make job-run-slinky` converte todo o histórico do raw (o bookmark
   começa vazio). Conferir com a named query `daily-ingestion-volume`.
3. Autenticação dos sensores (API key por sensor no usage plan, ou AWS IoT Core) — exige firmware.
4. CI (GitHub Actions + OIDC) rodando `make lambda-test`, `job-test-slinky`, `infra-validate`.

### 5.2 Comparação de custo feita na sessão 1 (para referência)
Premissas: 100 GB/mês brutos → ~10 GB após Parquet; 500 queries/mês; us-east-1.

| Configuração | Storage/mês | Athena/mês | Total aprox. |
|---|---|---|---|
| JSON + S3 Standard | ~$2.30 | ~$250 | **~$252** |
| Iceberg + S3 Standard | ~$0.32 | ~$2.50 | **~$2.82** |
| Iceberg + S3 Tables (atual) | ~$0.39 | ~$2.50 | **~$2.89** |

Somar ~US$ 1–2/mês do job Glue (FLEX, 4 execuções/dia).

---

## 6. Como rodar / validar

```bash
# Infra (preferir via Makefile na raiz)
make infra-init
make infra-plan
make infra-apply
make infra-outputs

# ou direto
cd infra && terraform init && terraform plan
```

- **Terraform 1.14.9** está instalado via asdf (`infra/.tool-versions`). Fora de `infra/`, exporte
  `ASDF_TERRAFORM_VERSION=1.14.9`. O backend S3 exige credenciais AWS válidas até para `init`.
- **LocalStack** via `docker-compose.yml`; `dev/localstack/init.sh` cria SNS/SQS/S3.
  Lambdas locais usam as env vars em `dev/localstack/.env.localstack`.
- Testes: `make lambda-test` (moto) e `make job-test-slinky` (Docker, imagem Glue 5.0).
- Lakehouse (S3 Tables/Glue) não é emulado no LocalStack — o job é testado na imagem do Glue com
  catálogo Iceberg local.

---

## 7. Convenções do repositório

- **Idioma da documentação**: português. Comentários de código em português, identificadores em inglês.
- **Nomes de recursos AWS**: prefixados com `var.project_name`.
- **Tags default** via `provider.default_tags`: `Project`, `ManagedBy=terraform`.
- **Buckets globais**: usar `data.aws_caller_identity.current.account_id` quando necessário
  para evitar colisão de nomes (ver `modules/storage`).
- **Segredos dos sensores**: `sensors/*/src/secrets.h` (há `secrets_example.h` como template).

---

## 8. Resumo executivo para a próxima IA

1. Pipeline: Sensores → API GW → Andy → SNS → SQS → Hamm → **landing JSON Lines gzip (S3)** →
   **job Glue Slinky** → **Iceberg em S3 Tables** (`toy_data_raw.sensor_readings`) → Athena.
2. Tudo validado localmente (pytest das Lambdas, testes do Slinky na imagem Glue 5.0, `terraform validate`),
   mas **o plan/apply contra a AWS ainda não foi feito**.
3. Terraform: use `ASDF_TERRAFORM_VERSION=1.14.9` se o asdf reclamar de versão.
