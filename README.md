# toy-data-project

Pipeline de dados de IoT de ponta a ponta, desde sensores físicos até consultas analíticas na nuvem. Os componentes são nomeados como personagens do Toy Story.

## Fluxo de dados

```
Sensores físicos (Buzz / Woody)
ou Simulador (dev/sensor/simulator_aws.py)
         │
         │  POST /temperature
         ▼
  API Gateway ──► Lambda Andy          (valida, + message_id, + timestamp)
                      │  sns:Publish
                      ▼
                  SNS Topic ──────────────────────────────────────┐  (fan-out)
                      │  raw_message_delivery                       │
                      ▼                                             ▼
                  SQS Queue  ◄── acumulam aqui  (→ DLQ)    SQS hot-path ──► Lambda Bullseye
                      │                                                         │  tempo real
                      │                                                         ▼
                      │                                     HOT   DynamoDB readings-hot (TTL 48h)
                      │                                           consultas de baixa latência
                      │
                      │  EventBridge (cron a cada 6h)
                      ▼
                  Lambda Hamm
                      │  s3:PutObject — JSON Lines gzip, 1 arquivo por partição
                      ▼
  LANDING         S3 Data Lake
                  └── landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/*.jsonl.gz
                      │
                      │  Glue trigger (cron a cada 6h, 30 min após a Hamm)
                      ▼
                  Glue Job "Slinky"    (incremental via bookmark, MERGE por message_id)
                      │
                      ▼
  RAW             S3 Tables — Apache Iceberg
                  └── toy_data_raw.sensor_readings  (Parquet, partição por dia, compactação automática)
                      │
                      ▼
                  Athena (queries analíticas)
```

Os JSON da landing **não** têm tabela no catálogo: são só a entrada do job e a fonte para
reprocessamento. Toda consulta e análise é feita sobre a tabela Iceberg `toy_data_raw.sensor_readings`,
que fica no catálogo federado `s3tablescatalog/toy-data-project-lakehouse` (no Athena, escolha
esse *Data source*).

O **caminho quente** (DynamoDB) guarda só as últimas 48h, em tempo real, para consultas rápidas
como o gráfico das últimas 24h; o **caminho em lote** (landing → Iceberg) é a base analítica.

---

## Schema dos dados

### Landing (JSON Lines — arquivos, sem tabela)

| Campo | Tipo | Origem |
|---|---|---|
| `message_id` | string | UUID — adicionado pela Lambda Andy (chave de deduplicação) |
| `sensor_id` | string | Sensor |
| `temperature` | double | DHT22 — temperatura em °C |
| `humidity` | double | DHT22 — umidade relativa em % |
| `heat_index` | double | Calculado pelo sensor |
| `pressure` | double | BMP280 — pressão em hPa (opcional) |
| `altitude` | double | BMP280 — altitude em metros (opcional) |
| `temperature_bmp` | double | BMP280 — temperatura (opcional) |
| `timestamp` | bigint | Unix ms — adicionado pela Lambda Andy |
| `ingested_at` | string | ISO 8601 — adicionado pela Lambda Hamm |
| `dt=` (pasta) | — | Partição YYYY-MM-DD no caminho S3 — derivada do timestamp |

### Raw (Iceberg — `toy_data_raw.sensor_readings`) — base das consultas

| Campo | Tipo | Observação |
|---|---|---|
| `message_id` | string | Único — registros antigos sem ID recebem hash SHA-256 do conteúdo |
| `sensor_id` | string | |
| `temperature`, `humidity`, `heat_index` | double | |
| `pressure`, `altitude`, `temperature_bmp` | double | NULL quando o sensor não envia |
| `event_ts` | timestamp (UTC) | `timestamp` convertido — **coluna de partição** (`days(event_ts)`) |
| `ingested_at` | timestamp (UTC) | Quando a Hamm gravou na landing |
| `processed_at` | timestamp (UTC) | Quando o Slinky gravou no Iceberg |

---

## Estrutura de pastas

```
toy-data-project/
│
├── sensors/                        # Firmware dos sensores físicos (C++ / PlatformIO)
│   ├── buzz/                       # ESP8266 + DHT22
│   └── woody/                      # ESP8266 + DHT22 + BMP280 (em desenvolvimento)
│
├── bridge/                         # Pontes que rodam em casa
│   └── lenny/                      # Termômetros BLE Xiaomi → API (Raspberry Pi)
│
├── lambdas/                        # Funções AWS Lambda (Python)
│   ├── andy/                       # Producer: HTTP → SNS
│   │   ├── handler.py
│   │   ├── requirements.txt
│   │   └── tests/test_handler.py
│   ├── hamm/                       # Consumer: SQS drain → S3 (JSON Lines gzip)
│   ├── bullseye/                   # Hot path: SQS → DynamoDB (TTL 48h)
│   └── etch/                       # Bot do Slack: DM → gráfico das últimas 24h
│       ├── pyproject.toml          # Poetry
│       ├── src/etch/               # domain, application, adapters e entrypoints
│       └── tests/
│
├── jobs/                           # Jobs AWS Glue (PySpark)
│   └── slinky/                     # landing JSON Lines → Iceberg raw (S3 Tables)
│       ├── job.py
│       └── tests/                  # unit + integração com Iceberg (imagem Glue 5.0)
│
├── infra/                          # Infraestrutura AWS (Terraform)
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   └── modules/
│       ├── api_gateway/            # REST API + stage v1 + throttling
│       ├── athena/                 # Workgroup + named queries sobre a tabela Iceberg
│       ├── etl/                    # Job Glue Slinky + trigger agendado
│       ├── iam/                    # Roles para Andy, Hamm e job Glue
│       ├── lambda/                 # Funções + EventBridge schedule
│       ├── chatops/                # Bot Etch: Lambdas receiver/worker, layer, Function URL
│       ├── dynamodb/               # Tabela de leituras recentes (hot path)
│       ├── messaging/              # SNS + SQS + DLQ (lote e hot path)
│       ├── monitoring/             # Alertas: DLQ, fila, Lambdas, job Glue
│       ├── s3_tables/              # Table bucket Iceberg + integração com Glue Catalog
│       └── storage/                # S3 data lake + athena results + glue assets
│
├── dev/                            # Recursos para desenvolvimento local
│   ├── localstack/
│   │   ├── init.sh                 # Cria SNS, SQS e S3 no LocalStack ao iniciar
│   │   └── .env.localstack         # Variáveis para rodar as Lambdas localmente
│   └── sensor/
│       └── simulator_aws.py        # Simula leituras de sensor (HTTP/HTTPS)
│
├── Makefile                        # Comandos centralizados do projeto
├── docker-compose.yml              # LocalStack para desenvolvimento local
└── README.md
```

---

## Pré-requisitos

| Ferramenta | Uso |
|---|---|
| Docker + Docker Compose | LocalStack para dev local |
| Python 3.11+ | Lambdas e simulador de sensor |
| Terraform ~> 1.14.9 | Provisionar infraestrutura AWS |
| AWS CLI | Credenciais e operações na AWS |
| Imagem `public.ecr.aws/glue/aws-glue-libs:5` | Testes do job Glue (baixada pelo Docker) |
| awslocal | Inspecionar recursos no LocalStack |
| PlatformIO | Compilar e fazer upload do firmware dos sensores |

---

## Comandos rápidos

O `Makefile` na raiz centraliza todos os fluxos do projeto.

```bash
make          # exibe o menu completo com todos os comandos
```

### Dev local

```bash
make dev-up             # sobe o LocalStack
make dev-status         # lista SNS, SQS e S3 criados
make dev-queue-peek     # inspeciona mensagens na fila SQS
make dev-s3-ls          # lista arquivos gravados no S3 local
make dev-down           # para os containers
```

### Lambdas

```bash
make lambda-setup       # cria virtualenvs e instala dependências
make lambda-test        # roda todos os testes (moto — sem Docker)
make lambda-invoke-andy # invoca a Andy localmente via LocalStack
make lambda-invoke-hamm # invoca a Hamm localmente via LocalStack
```

### Job Glue (Slinky)

```bash
make job-test-slinky            # testes na imagem oficial do Glue 5.0 (Docker)
make job-run-slinky             # dispara a conversão landing → Iceberg na AWS
make job-status-slinky          # últimas execuções
make job-reset-bookmark-slinky  # reprocessar toda a landing (MERGE evita duplicatas)
```

### Infra AWS

```bash
make infra-init         # terraform init
make infra-validate     # terraform fmt + validate
make infra-plan         # terraform plan
make infra-apply        # terraform apply
make infra-outputs      # exibe URLs e nomes dos recursos
make infra-hamm-invoke  # dispara o drain da fila na AWS manualmente
```

### Sensores

```bash
make sensor-simulator   # roda o simulador apontando para o API Gateway AWS
```

---

## Fluxo de desenvolvimento

```bash
# 1. Instalar dependências das Lambdas
make lambda-setup

# 2. Rodar os testes unitários (sem Docker, sem AWS)
make lambda-test
make job-test-slinky      # job Glue (requer Docker)

# 3. Testar o fluxo completo localmente com LocalStack
make dev-up
make lambda-invoke-andy   # publica uma mensagem no SNS → SQS
make lambda-invoke-hamm   # drena a fila e grava no S3
make dev-s3-ls            # confirma que os dados chegaram

# 4. Deploy na AWS
make infra-init
make infra-apply
make infra-outputs        # pega a URL do API Gateway

# 5. Simular sensores contra a AWS real
make sensor-simulator

# 6. Forçar o ciclo completo sem esperar os schedules
make infra-hamm-invoke    # SQS → landing
make infra-hot-peek SENSOR=buzz   # confere o hot path (DynamoDB)
make job-run-slinky       # landing → Iceberg raw
```

---

## Sensores físicos

### Buzz (`sensors/buzz`)
ESP8266 (ESP-01) + DHT22. Coleta temperatura, umidade e heat index.

### Woody (`sensors/woody`)
ESP8266 + DHT22 + BMP280 (em integração). Adiciona pressão, altitude e temperatura BMP.

**Configuração:**

```bash
cp sensors/buzz/src/secrets_example.h sensors/buzz/src/secrets.h
# edite secrets.h com WIFI_SSID, WIFI_PASSWORD e SENSOR_ID
```

```bash
cd sensors/buzz
pio run --target upload
```

---

## Componentes

### Ponte Lenny
Serviço Python no Raspberry Pi que lê os termômetros Bluetooth Xiaomi LYWSD03MMC (firmware pvvx) e envia as leituras para o mesmo `POST /temperature` dos sensores ESP. Testes: `make bridge-setup-lenny && make bridge-test-lenny`. Instalação e detalhes em [bridge/lenny/README.md](bridge/lenny/README.md).

### Lambda Andy
Recebe `POST /temperature` do API Gateway, valida o payload e publica no SNS com `message_id` (UUID) e o timestamp de ingestão. A resposta devolve o `message_id`.

Rotas: `POST /temperature` · `GET /health-check`

Payload mínimo:
```json
{
  "sensor_id": "buzz",
  "temperature": 24.5,
  "humidity": 65.0,
  "heat_index": 27.75
}
```

### Lambda Hamm
Invocada pelo EventBridge a cada 6 horas. Drena a fila SQS, agrupa os registros por data de partição e grava um arquivo JSON Lines comprimido (gzip) por partição por execução no S3. Mensagens inválidas não são apagadas — após 3 tentativas a SQS as move para a DLQ.

### Lambda Bullseye (caminho quente)
Consome uma segunda fila assinada no mesmo tópico SNS e grava cada leitura na tabela DynamoDB `toy-data-project-readings-hot` (chave `sensor_id` + `ts`, TTL de 48h). Leituras ficam disponíveis em segundos para consultas como "últimas 24h do sensor X". Detalhes em [lambdas/README.md](lambdas/README.md#bullseye--lambda-do-caminho-quente-hot-path).

### Bot Etch (Slack)
No workspace `toy-data-lab`, mande uma DM para o **@etch** (`gráfico 24h`, `gráfico buzz`, `agora`, `ajuda`) e receba o gráfico gerado a partir do caminho quente (DynamoDB). Duas Lambdas: o *receiver* (Function URL pública, valida a assinatura do Slack e só aceita o dono) e o *worker* (matplotlib via Lambda Layer). Configuração e segurança em [docs/slack/README.md](docs/slack/README.md).

### Job Glue Slinky
Roda 30 minutos depois de cada execução da Hamm. Lê só os arquivos novos da landing (job bookmark), normaliza o schema e faz `MERGE INTO` (insert-only por `message_id`) na tabela Iceberg `toy_data_raw.sensor_readings` do S3 Tables. Reexecuções nunca duplicam linhas. Detalhes em [infra/README.md](infra/README.md#lakehouse-landing-json--iceberg-raw-s3-tables).

### Athena
Named queries disponíveis no workgroup após o `terraform apply`:

| Query | Descrição |
|---|---|
| `latest-sensor-readings` | 100 leituras mais recentes (Iceberg) |
| `daily-average-by-sensor` | Média diária por sensor (Iceberg) |
| `hourly-average-last-24h` | Média horária das últimas 24h (Iceberg) |
| `active-sensors` | Sensores vistos nos últimos 30 dias (Iceberg) |
| `iceberg-snapshots` | Histórico de snapshots — um por execução do Slinky |
| `daily-ingestion-volume` | Leituras por dia, sensores ativos e latência do pipeline |

### Monitoramento
Alarmes de DLQ, idade da fila, erros das Lambdas e falha do job Glue publicam no tópico SNS `toy-data-project-alerts`. Defina `alert_email` no `terraform.tfvars` para receber por e-mail.

---|---|
| `latest-sensor-readings` | 100 leituras mais recentes |
| `daily-average-by-sensor` | Média diária por sensor |
| `hourly-average-last-24h` | Média horária das últimas 24h |
| `active-sensors` | Sensores com última data de leitura |

---
