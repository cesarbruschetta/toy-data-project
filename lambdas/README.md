# lambdas

Funções AWS Lambda do toy-data-project. Cada função tem seu próprio virtualenv, dependências e testes — pode ser desenvolvida e testada de forma independente, sem Terraform ou AWS.

```
lambdas/
├── andy/                   # Producer: recebe HTTP do API Gateway e publica no SNS
│   ├── handler.py
│   ├── requirements.txt
│   └── tests/
│       └── test_handler.py
├── hamm/                   # Consumer: drena SQS e grava JSON Lines no S3
├── bullseye/               # Hot path: grava cada leitura no DynamoDB (TTL 48h)
└── etch/                   # Bot do Slack: receiver (Function URL) + worker (gráfico)
    ├── pyproject.toml      # Poetry (as outras usam pip)
    ├── src/etch/           # arquitetura hexagonal
    └── tests/
```

---

## Setup

```bash
make lambda-setup
```

Ou manualmente:

```bash
python -m venv lambdas/andy/.venv
lambdas/andy/.venv/bin/pip install -r lambdas/andy/requirements-dev.txt

python -m venv lambdas/hamm/.venv
lambdas/hamm/.venv/bin/pip install -r lambdas/hamm/requirements-dev.txt
```

O Etch usa [Poetry](https://python-poetry.org) 2 e Python 3.12: `cd lambdas/etch && poetry install`.

---

## Testes

Os testes usam [moto](https://github.com/getmoto/moto) para mockar SNS, SQS e S3 em memória. Nenhum serviço precisa estar rodando.

```bash
make lambda-test        # roda Andy, Hamm, Bullseye e Etch
make lambda-test-andy   # só Andy
make lambda-test-hamm   # só Hamm
make lambda-test-etch   # só Etch
```

---

## Invocação local via LocalStack

Com o LocalStack rodando (`make dev-up`) e as variáveis exportadas:

```bash
export $(cat dev/localstack/.env.localstack | xargs)

make lambda-invoke-andy   # simula POST /temperature → SNS → SQS
make lambda-invoke-hamm   # drena a fila SQS → S3
```

---

## Andy — Lambda Producer

**Handler:** `andy/handler.py`  
**Runtime:** Python 3.12  
**Trigger:** API Gateway REST — `POST /temperature`, `GET /health-check`

Valida o payload recebido, descarta campos fora do schema, adiciona `message_id` (UUID —
chave de deduplicação usada pelo job Glue) e `timestamp` de ingestão, e publica no SNS.
O `message_id` também é devolvido na resposta HTTP.

Variáveis de ambiente:

| Variável | Descrição |
|---|---|
| `SNS_TOPIC_ARN` | ARN do tópico SNS para publicação |

Payload esperado:

```json
{
  "sensor_id": "buzz",
  "temperature": 24.5,
  "humidity": 65.0,
  "heat_index": 27.75
}
```

Campos opcionais: `pressure`, `altitude`, `temperature_bmp`.

---

## Hamm — Lambda Consumer

**Handler:** `hamm/handler.py`  
**Runtime:** Python 3.12  
**Trigger:** EventBridge schedule (padrão: `cron(0 */6 * * ? *)`)

A cada execução drena a fila SQS, agrupa os registros por data de partição e grava um único arquivo
JSON Lines **comprimido (gzip)** por partição no S3 — a **landing**. O job Glue Slinky depois
processa esses arquivos e gera a tabela Iceberg `toy_data_raw.sensor_readings` (ver `jobs/slinky`).

Path no S3: `landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/<uuid>.jsonl.gz`

Garantias:

- Só apaga da fila depois de gravar no S3.
- Mensagens com JSON inválido **não** são apagadas: após 3 recebimentos a SQS move para a DLQ.
- Duplicatas na mesma execução são descartadas pelo `message_id`.
- Para de buscar mensagens quando restam < 60s do timeout, garantindo tempo para gravar e apagar.

Variáveis de ambiente:

| Variável | Descrição |
|---|---|
| `SQS_QUEUE_URL` | URL da fila SQS a drenar |
| `DATA_LAKE_BUCKET` | Nome do bucket S3 de destino |
| `LANDING_PREFIX` | Prefixo S3 da landing (padrão: `landing`) |
| `TOPIC_PREFIX` | Pasta do dataset dentro da landing (padrão: `toydata-topic-temperature-v1`) |
| `SQS_BATCH_SIZE` | Mensagens por chamada ReceiveMessage (padrão e máximo: `10`) |
| `MAX_MESSAGES_PER_RUN` | Limite de mensagens por execução (padrão: `5000`) |
| `TIME_RESERVE_MS` | Tempo reservado para gravar/apagar antes do timeout (padrão: `60000`) |

---

## Bullseye — Lambda do caminho quente (hot path)

**Handler:** `bullseye/handler.py`
**Runtime:** Python 3.12 (arm64)
**Trigger:** fila SQS `toy-data-project-hot-path-queue` (lotes de até 10, janela de 5s),
que assina o mesmo tópico SNS da Andy (fan-out)

Grava cada leitura numa tabela DynamoDB para consultas de baixa latência sobre os dados
recentes — ex.: o gráfico das últimas 24h — sem esperar o pipeline em lote.

| Chave | Tipo | Conteúdo |
|---|---|---|
| `sensor_id` (PK) | S | Sensor |
| `ts` (SK) | N | `timestamp` da Andy (Unix ms) |
| `expires_at` | N | TTL (Unix s) = `ts` + `TTL_HOURS` |

Também grava `message_id` e os campos numéricos presentes na leitura.

Padrão de acesso: `Query sensor_id = :s AND ts >= :agora_menos_24h` (já vem ordenado por `ts`).
O TTL remove itens de forma assíncrona (pode levar dias), então sempre filtre por `ts`.

Garantias:

- Gravação idempotente: a mesma leitura (mesmo `sensor_id` + `ts`) sobrescreve o item igual.
- Mensagens inválidas voltam via `batchItemFailures`; após 3 tentativas vão para a DLQ
  `toy-data-project-hot-path-dlq` (com alarme).

Variáveis de ambiente:

| Variável | Descrição |
|---|---|
| `HOT_TABLE_NAME` | Tabela DynamoDB de destino |
| `TTL_HOURS` | Horas até o item expirar (padrão: `48`) |

---

## Etch — bot do Slack

**Handlers:** `etch.entrypoints.receiver` e `etch.entrypoints.worker` (mesmo pacote, duas Lambdas)  
**Runtime:** Python 3.12 (arm64) · worker com a Lambda Layer de matplotlib (`etch/build_layer.sh`)

Arquitetura hexagonal: as dependências apontam sempre para dentro (`tests/test_architecture.py` garante).

```
src/etch/
├── domain/                     # só biblioteca padrão
│   ├── command.py              # o que se pode pedir (Command)
│   └── reading.py              # Reading e o resumo do período (mín/máx/média)
├── application/
│   ├── ports.py                # portas: interpretador, leituras, gráfico, resposta, despacho
│   ├── accept_message.py       # receiver: só o dono, no workspace dele
│   └── answer_request.py       # worker: interpreta, busca as leituras e responde
├── adapters/
│   ├── inbound/                # assinatura e eventos do Slack; evento do worker
│   └── outbound/               # DynamoDB, SSM, invocação do worker, matplotlib, Slack e regras de comando
├── entrypoints/                # os dois lambda_handler: montam as peças
└── settings.py                 # variáveis de ambiente
```

- **Interpretação dos comandos:** `outbound/rules_interpreter.py`, a peça a trocar pela IA no passo 2.
- **Textos das respostas:** `outbound/slack_replier.py`.
- **Receiver sem dependências:** ele não tem a layer e precisa responder ao Slack em até 3 s, então
  só usa a biblioteca padrão e o boto3.
- **Bibliotecas da layer:** grupo `layer` do `pyproject.toml`. Depois de `poetry update --only layer`,
  rode `make lambda-build-layer-etch`.

Setup, segredos e segurança: [docs/slack/README.md](../docs/slack/README.md).

---

## Relação com o Terraform

O Terraform em `infra/` referencia esta pasta via `lambdas_source_dir` e empacota cada função em `.zip` automaticamente no `terraform apply` usando o `archive_file` data source. O único passo manual é a layer do Etch: `make lambda-build-layer-etch` antes do `terraform plan`.

Só o código entra no pacote — `.venv/`, `tests/`, caches e `requirements*.txt` são excluídos; do Etch
vai apenas `src/` (boto3 já vem no runtime da Lambda). As funções rodam em `arm64` (Graviton).
