# infra

Terraform que provisiona toda a infraestrutura AWS do toy-data-project.

> O código das Lambdas fica em `lambdas/` e o do job Glue em `jobs/slinky/`.
> O Terraform empacota/publica ambos no `apply` — não há passo manual de build.

---

## Arquitetura

```
Sensores / Simulador
       │  POST /temperature
       ▼
  API Gateway (REST, throttling no stage) → Lambda Andy  (+ message_id, timestamp)
       │  sns:Publish
       ▼
  SNS Topic ──raw delivery──► SQS Queue ──3 falhas──► DLQ
      │
      └──raw delivery──► SQS hot-path ──► Lambda Bullseye ──► DynamoDB readings-hot (TTL 48h)
                         (3 falhas → DLQ)                    HOT: tempo real, consultas rápidas
                                  │
                                  │  EventBridge cron(0 */6 * * ? *)
                                  ▼
                              Lambda Hamm
                                  │  JSON Lines gzip, 1 arquivo por partição
                                  ▼
  LANDING  s3://toy-data-project-data-lake/landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/*.jsonl.gz
           (só arquivos — sem tabela no catálogo; fonte para reprocessamento)
                                  │
                                  │  Glue trigger cron(30 */6 * * ? *)
                                  ▼
                         Glue Job "Slinky" (Spark 3.5 / Glue 5.0, FLEX)
                         bookmark (incremental) + MERGE por message_id (idempotente)
                                  │
                                  ▼
  RAW      S3 Table Bucket toy-data-project-lakehouse
           └─ toy_data_raw.sensor_readings  (Iceberg v2, Parquet zstd, partição days(event_ts))
              compactação + expiração de snapshots automáticas (S3 Tables)
                                  │
                                  │  catálogo federado s3tablescatalog (Glue Data Catalog, modo IAM)
                                  ▼
                               Athena
```

---

## Módulos

| Módulo | O que provisiona |
|---|---|
| `modules/storage` | Buckets: data lake (landing), resultados do Athena, assets do Glue — todos com TLS obrigatório e lifecycle |
| `modules/messaging` | SNS topic + SQS queue + DLQ (lote) e fila + DLQ do hot path (SSE-SQS, redrive após 3 tentativas) |
| `modules/chatops` | Bot Etch no Slack: Lambdas receiver (Function URL) e worker, layer com matplotlib, IAM. Segredos no SSM (criados fora do Terraform) |
| `modules/dynamodb` | Tabela `readings-hot` (on-demand, `sensor_id` + `ts`, TTL em `expires_at`) |
| `modules/s3_tables` | S3 Table Bucket + namespace `toy_data_raw` + integração `s3tablescatalog` com o Glue Data Catalog |
| `modules/iam` | Roles: Andy (SNS publish), Hamm (SQS + S3 landing), Bullseye (SQS hot + DynamoDB write), Glue job (S3 landing read + S3 Tables read/write) |
| `modules/lambda` | Lambdas Andy, Hamm e Bullseye (arm64) + log groups + EventBridge schedule + gatilho SQS da Bullseye |
| `modules/api_gateway` | REST API + stage `v1` + validação de schema + throttling + custom domain opcional |
| `modules/etl` | Job Glue Slinky + upload do script + trigger agendado |
| `modules/athena` | Workgroup (cutoff 1 GB/query) + named queries sobre a tabela Iceberg |
| `modules/monitoring` | Tópico de alertas + alarmes (DLQ, idade da fila, erros das Lambdas) + falha do job Glue |

---

## Lakehouse: landing JSON → Iceberg raw (S3 Tables)

### Por que S3 Tables

| | Landing (JSON Lines) | Raw (Iceberg em S3 Tables) |
|---|---|---|
| Formato | Texto (gzip) | Parquet colunar (zstd) |
| Custo de query no Athena | Lê tudo da partição | Só as colunas/arquivos necessários |
| Duplicatas (SQS at-least-once) | Possíveis | Removidas no MERGE |
| Arquivos pequenos | Acumulam | Compactação automática |
| Time travel / snapshots | ❌ | ✅ |
| Schema evolution | Manual | Nativo |

### Como o job Slinky funciona

1. **Bookmark do Glue**: cada execução lê só os arquivos da landing que ainda não foram processados.
2. **`normalize()`**: aplica o schema da tabela, converte `timestamp` (Unix ms) em `event_ts`,
   descarta registros sem `sensor_id`/`timestamp` e remove duplicatas do lote.
   Registros antigos sem `message_id` recebem um hash determinístico do conteúdo.
3. **Layout da tabela**: a tabela é criada pelo **Terraform** (`aws_s3tables_table`, com schema e tags).
   Como esse recurso não declara spec de partição, o job garante `days(event_ts)` com
   `ALTER TABLE ... ADD PARTITION FIELD` (só se faltar) e as propriedades de escrita (zstd).
   O bloco `metadata` tem `ignore_changes`: depois de criada, quem evolui o schema é o Iceberg.
4. **`MERGE INTO ... WHEN NOT MATCHED THEN INSERT *`**: insere só o que é novo. Reprocessar arquivos
   (reset do bookmark, retry do Flex) não duplica nada e não reescreve arquivos existentes.

### Integração S3 Tables ↔ Glue Data Catalog

O módulo `s3_tables` cria o catálogo federado `s3tablescatalog` (modo IAM, sem Lake Formation).
Ele é **único por conta+região**. Se já foi habilitado pelo console do S3:

```bash
# opção 1 — trazer para o Terraform
terraform -chdir=infra import 'module.s3_tables.aws_glue_catalog.s3tables[0]' s3tablescatalog

# opção 2 — não gerenciar aqui
# terraform.tfvars
enable_s3tables_catalog_integration = false
```

### Consultando no Athena

A tabela **não** aparece no catálogo padrão (`AwsDataCatalog`). Ela fica no catálogo federado:

- **Console do Glue:** Data Catalog → *Catalogs* → `s3tablescatalog` → `toy-data-project-lakehouse` → `toy_data_raw` → `sensor_readings`
- **Athena:** no seletor *Data source*, escolha `s3tablescatalog/toy-data-project-lakehouse`

Use o workgroup `toy-data-project-workgroup` e o nome totalmente qualificado
(também disponível em `terraform output iceberg_table`):

```sql
SELECT sensor_id, date_trunc('hour', event_ts) AS hour, avg(temperature)
FROM "s3tablescatalog/toy-data-project-lakehouse"."toy_data_raw"."sensor_readings"
WHERE event_ts >= current_timestamp - interval '1' day
GROUP BY 1, 2
ORDER BY 2 DESC;
```

O usuário/role que consulta precisa de `glue:GetCatalog/GetDatabase/GetTable` em
`catalog/s3tablescatalog*` e `s3tables:GetTable*/GetTableData` no table bucket
(admins já têm).

### Backfill / reprocessamento

```bash
make job-reset-bookmark-slinky   # esquece o que já foi lido
make job-run-slinky              # relê toda a landing; MERGE ignora o que já existe
make job-status-slinky
```

### Custo aproximado do job

2 workers G.1X em FLEX (~US$ 0,29/DPU-hora), cobrança mínima de 1 min, ~2–3 min por
execução, 4 execuções/dia → **~US$ 1–2/mês**. Para dados mais frescos, reduza os schedules
(`hamm_schedule_expression` e `glue_job_schedule_expression`) — o custo cresce linearmente.

---

## Pré-requisitos

- Terraform `~> 1.14.9` (fixado em `infra/.tool-versions`)
- AWS CLI configurado
- Docker (só para `make job-test-slinky`)
- Permissões: IAM, Lambda, API Gateway, SNS, SQS, S3, S3 Tables, Glue, Athena, EventBridge, CloudWatch

---

## Uso

> O bot Etch precisa da Lambda Layer montada antes do plan: `make lambda-build-layer-etch`.
> IDs do Slack em `infra/slack.auto.tfvars` (fora do git) — veja `docs/slack/README.md`.

```bash
make infra-init      # terraform init  (use `terraform -chdir=infra init -reconfigure` após mudar o backend)
make infra-validate  # fmt + validate
make infra-plan      # terraform plan
make infra-apply     # terraform apply
make infra-outputs   # URLs e nomes dos recursos
```

O state remoto fica no S3 com **lock nativo** (`use_lockfile = true`, sem DynamoDB).
O `.terraform.lock.hcl` é versionado para fixar versões e hashes dos providers.

---

## Variáveis

Todas têm valores padrão. Para sobrescrever, crie `infra/terraform.tfvars`:

```hcl
aws_region                   = "us-east-1"
project_name                 = "toy-data-project"

# Ingestão
hamm_schedule_expression     = "cron(0 */6 * * ? *)"
hamm_reserved_concurrency    = -1        # 1 = uma execução por vez (requer limite de concorrência > 10)
landing_retention_days       = 0         # 0 = manter a landing para sempre

# Lakehouse
iceberg_namespace                   = "toy_data_raw"
iceberg_table_name                  = "sensor_readings"
glue_job_schedule_expression        = "cron(30 */6 * * ? *)"
glue_job_execution_class            = "FLEX"   # ou STANDARD
enable_s3tables_catalog_integration = true

# Hot path
hot_ttl_hours                = 48        # horas que uma leitura fica no DynamoDB

# Monitoramento
alert_email                  = "voce@exemplo.com"   # confirme a assinatura no e-mail
queue_max_age_alarm_seconds  = 25200                # 7h

# Opcional — custom domain para o API Gateway (ver seção abaixo)
custom_domain                = "andy-api.aws.our-cluster.ovh"
```

---

## Caminho quente (DynamoDB)

O tópico SNS das leituras tem duas assinaturas (fan-out): a fila em lote (Hamm → Iceberg) e a
fila `hot-path`, consumida pela Lambda **Bullseye**, que grava cada leitura na tabela
`toy-data-project-readings-hot` em segundos.

- Chave: `sensor_id` (partição) + `ts` (Unix ms, ordenação) — "últimas 24h do sensor X" é uma `Query`.
- TTL de 48h em `expires_at` (remoção gratuita, assíncrona — sempre filtre por `ts`).
- On-demand, sem PITR (dado efêmero, reconstruível a partir do Iceberg).
- Custo com 2 sensores a cada 30s (~5.800 leituras/dia): **< US$ 0,50/mês**.

```bash
make infra-hot-peek SENSOR=buzz   # últimas 5 leituras do sensor no DynamoDB
```

## Tags

O `default_tags` do provider aplica `Project` e `ManagedBy=terraform` a todo recurso que aceita
tag — inclusive a tabela Iceberg (gerenciada pelo Terraform) e os log groups do job Glue
(`/aws-glue/jobs/toy-data-project-slinky/{error,output}`, via `--custom-logGroup-prefix`).
Recursos criados em tempo de execução pelos serviços (job runs, snapshots/arquivos do Iceberg)
não recebem tags.

## Monitoramento

Tudo publica no tópico SNS `toy-data-project-alerts` (output `alerts_topic_arn`):

| Alerta | Condição |
|---|---|
| `toy-data-project-dlq-not-empty` | Qualquer mensagem na DLQ |
| `toy-data-project-hot-path-dlq-not-empty` | Leituras que não foram gravadas no DynamoDB |
| `toy-data-project-queue-backlog-age` | Mensagem mais antiga na fila > 7h (Hamm não está drenando) |
| `toy-data-project-{andy,hamm,bullseye}-errors` | Erros nas Lambdas |
| `toy-data-project-glue-job-failed` (EventBridge) | Job Slinky em FAILED / TIMEOUT / ERROR |

---

## Custom Domain (DNS externo — OVH)

Por padrão o API Gateway expõe um URL gerado pela AWS:
```
https://<id>.execute-api.us-east-1.amazonaws.com/v1/temperature
```

Para usar um domínio próprio como `andy-api.aws.our-cluster.ovh/temperature`, defina
`custom_domain` no `terraform.tfvars` e siga os dois passos abaixo.

### Passo 1 — Primeiro apply (cria o certificado)

```bash
make infra-apply
```

O Terraform pausa aguardando a validação do certificado ACM. Pegue o registro de validação:

```bash
terraform -chdir=infra output -json acm_validation_cname
```

```json
{
  "name":  "_<hash>.andy-api.aws.our-cluster.ovh.",
  "value": "_<hash>.acm-validations.aws."
}
```

Crie esse CNAME no painel DNS do OVH (nome e valor exatamente como no output) e aguarde
alguns minutos. O Terraform detecta a validação e continua.

### Passo 2 — Apontar o domínio para o API Gateway

```bash
terraform -chdir=infra output -raw custom_domain_target
```

Crie o segundo CNAME no OVH:

| Tipo | Nome | Valor |
|---|---|---|
| CNAME | `andy-api.aws` | output `custom_domain_target` |

Após a propagação DNS (~5 min): `https://andy-api.aws.our-cluster.ovh/temperature`

### Desabilitar o custom domain

Deixe `custom_domain = ""` e rode `make infra-apply`. O API Gateway continua
funcionando pelo URL padrão da AWS.

---

## Outputs

| Output | Descrição |
|---|---|
| `api_temperature_endpoint` | URL completa do `POST /temperature` |
| `api_gateway_url` | URL base do API Gateway |
| `custom_domain_url` / `custom_domain_target` / `acm_validation_cname` | Custom domain |
| `sns_topic_arn` | ARN do tópico SNS |
| `sqs_queue_url` / `sqs_dlq_url` | Fila e DLQ |
| `data_lake_bucket_name` | Bucket da landing (JSON Lines) |
| `athena_results_bucket` | Bucket de resultados do Athena |
| `table_bucket_name` | S3 Table Bucket (camada raw Iceberg) |
| `iceberg_table` | Nome totalmente qualificado da tabela Iceberg para o Athena |
| `glue_job_name` | Job Slinky |
| `glue_assets_bucket` | Scripts, temp e logs do Spark UI |
| `athena_workgroup` | Workgroup do Athena |
| `andy_lambda_name` / `hamm_lambda_name` | Lambdas |
| `alerts_topic_arn` | Tópico de alertas |
| `hot_table_name` | Tabela DynamoDB do hot path |
| `etch_request_url` | Request URL para o *Event Subscriptions* do app Etch no Slack |
| `etch_signing_secret_param` / `etch_bot_token_param` | Parâmetros SSM onde gravar os segredos do Slack |
| `bullseye_lambda_name` | Lambda Bullseye |

---

## Operações manuais

```bash
make infra-hamm-invoke   # drena a fila SQS agora
make job-run-slinky      # converte a landing para Iceberg agora
make job-status-slinky   # últimas execuções do job
make infra-api-url       # URL do endpoint
```
