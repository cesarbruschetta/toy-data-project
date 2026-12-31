.DEFAULT_GOAL := help

# ─── Cores ────────────────────────────────────────────────────────────────────
CYAN  := \033[36m
RESET := \033[0m
BOLD  := \033[1m

# ─── Help ─────────────────────────────────────────────────────────────────────

.PHONY: help
help: ## Mostra este menu de ajuda
	@echo ""
	@echo "$(BOLD)toy-data-project$(RESET)"
	@echo ""
	@echo "$(BOLD)$(CYAN)Dev local (LocalStack)$(RESET)"
	@grep -E '^dev-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-28s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BOLD)$(CYAN)Lambdas$(RESET)"
	@grep -E '^lambda-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-32s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BOLD)$(CYAN)Job Glue — Slinky (landing JSON → Iceberg raw)$(RESET)"
	@grep -E '^job-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-28s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BOLD)$(CYAN)Ponte BLE — Lenny (Raspberry Pi)$(RESET)"
	@grep -E '^bridge-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-28s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BOLD)$(CYAN)Infra (Terraform / AWS)$(RESET)"
	@grep -E '^infra-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-28s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BOLD)$(CYAN)Sensores$(RESET)"
	@grep -E '^sensor-[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(CYAN)%-28s$(RESET) %s\n", $$1, $$2}'
	@echo ""

# ─── Dev local ────────────────────────────────────────────────────────────────

.PHONY: dev-up
dev-up: ## Sobe o LocalStack
	docker compose up localstack -d

.PHONY: dev-down
dev-down: ## Para e remove os containers
	docker compose down

.PHONY: dev-logs
dev-logs: ## Exibe os logs do LocalStack
	docker compose logs -f localstack

.PHONY: dev-status
dev-status: ## Mostra os recursos criados no LocalStack (SNS, SQS, S3)
	@echo "\n$(CYAN)SNS Topics$(RESET)"
	@awslocal sns list-topics --query 'Topics[].TopicArn' --output table 2>/dev/null || echo "  LocalStack não está rodando"
	@echo "\n$(CYAN)SQS Queues$(RESET)"
	@awslocal sqs list-queues --query 'QueueUrls' --output table 2>/dev/null
	@echo "\n$(CYAN)S3 Buckets$(RESET)"
	@awslocal s3 ls 2>/dev/null

.PHONY: dev-queue-peek
dev-queue-peek: ## Exibe as mensagens na fila SQS (sem consumir)
	@awslocal sqs receive-message \
	  --queue-url http://sqs.us-east-1.localhost.localstack.cloud:4566/000000000000/toy-data-project-temperature-queue \
	  --max-number-of-messages 10 \
	  --output json 2>/dev/null || echo "  Fila vazia ou LocalStack não está rodando"

.PHONY: dev-s3-ls
dev-s3-ls: ## Lista os arquivos gravados no S3 local
	@awslocal s3 ls s3://toy-data-project-data-lake/landing/ --recursive 2>/dev/null || echo "  Bucket vazio ou LocalStack não está rodando"

.PHONY: dev-simulator
dev-simulator: ## Sobe o simulador de sensor apontando para o LocalStack
	docker compose --profile simulator up sensor-simulator

# ─── Lambdas ──────────────────────────────────────────────────────────────────

.PHONY: lambda-setup
lambda-setup: ## Cria virtualenvs e instala dependências das Lambdas
	@echo "$(CYAN)Configurando Andy...$(RESET)"
	python -m venv lambdas/andy/.venv
	lambdas/andy/.venv/bin/pip install -q -r lambdas/andy/requirements-dev.txt
	@echo "$(CYAN)Configurando Hamm...$(RESET)"
	python -m venv lambdas/hamm/.venv
	lambdas/hamm/.venv/bin/pip install -q -r lambdas/hamm/requirements-dev.txt
	@echo "$(CYAN)Configurando Bullseye...$(RESET)"
	python -m venv lambdas/bullseye/.venv
	lambdas/bullseye/.venv/bin/pip install -q -r lambdas/bullseye/requirements-dev.txt
	@echo "$(CYAN)Configurando Etch...$(RESET)"
	cd lambdas/etch && poetry install --quiet
	@echo "✓ Virtualenvs prontos"

.PHONY: lambda-test
lambda-test: ## Roda os testes de todas as Lambdas
	@echo "$(CYAN)Testando Andy...$(RESET)"
	lambdas/andy/.venv/bin/pytest lambdas/andy/tests/ -v
	@echo "$(CYAN)Testando Hamm...$(RESET)"
	lambdas/hamm/.venv/bin/pytest lambdas/hamm/tests/ -v
	@echo "$(CYAN)Testando Bullseye...$(RESET)"
	lambdas/bullseye/.venv/bin/pytest lambdas/bullseye/tests/ -v
	@echo "$(CYAN)Testando Etch...$(RESET)"
	cd lambdas/etch && poetry run pytest -v

.PHONY: lambda-test-andy
lambda-test-andy: ## Roda apenas os testes da Lambda Andy
	lambdas/andy/.venv/bin/pytest lambdas/andy/tests/ -v

.PHONY: lambda-test-hamm
lambda-test-hamm: ## Roda apenas os testes da Lambda Hamm
	lambdas/hamm/.venv/bin/pytest lambdas/hamm/tests/ -v

.PHONY: lambda-test-bullseye
lambda-test-bullseye: ## Roda apenas os testes da Lambda Bullseye (hot path)
	lambdas/bullseye/.venv/bin/pytest lambdas/bullseye/tests/ -v

.PHONY: lambda-test-etch
lambda-test-etch: ## Roda apenas os testes do bot Etch (Slack)
	cd lambdas/etch && poetry run pytest -v

.PHONY: lambda-build-layer-etch
lambda-build-layer-etch: ## Monta a Lambda Layer do Etch (matplotlib, arm64) — necessária antes do terraform plan
	bash lambdas/etch/build_layer.sh

.PHONY: lambda-invoke-andy
lambda-invoke-andy: ## Invoca a Lambda Andy localmente via LocalStack (requer dev-up)
	@export $$(cat dev/localstack/.env.localstack | xargs) && \
	python -c "\
import json, sys; \
sys.path.insert(0, '.'); \
from lambdas.andy.handler import lambda_handler; \
event = {'httpMethod': 'POST', 'path': '/temperature', 'body': json.dumps({'sensor_id': 'dev_sensor', 'temperature': 25.0, 'humidity': 60.0, 'heat_index': 28.0})}; \
print(json.dumps(lambda_handler(event, None), indent=2))"

.PHONY: lambda-invoke-hamm
lambda-invoke-hamm: ## Invoca a Lambda Hamm localmente via LocalStack (requer dev-up)
	@export $$(cat dev/localstack/.env.localstack | xargs) && \
	python -c "\
import json, sys; \
sys.path.insert(0, '.'); \
from lambdas.hamm.handler import lambda_handler; \
print(json.dumps(lambda_handler({}, None), indent=2))"

# ─── Job Glue — Slinky ────────────────────────────────────────────────────────

GLUE_IMAGE := public.ecr.aws/glue/aws-glue-libs:5

.PHONY: job-test-slinky
job-test-slinky: ## Testes do Slinky (transformação + MERGE em Iceberg local) na imagem do Glue 5.0
	docker run --rm \
	  -v "$(CURDIR)/jobs:/home/hadoop/workspace/jobs" \
	  -w /home/hadoop/workspace/jobs \
	  --entrypoint bash $(GLUE_IMAGE) \
	  -c "python3 -m pytest slinky/tests -v -p no:cacheprovider"

.PHONY: job-run-slinky
job-run-slinky: ## Dispara o job Slinky na AWS agora (sem esperar o schedule)
	@JOB=$$(terraform -chdir=infra output -raw glue_job_name) && \
	echo "Iniciando: $$JOB" && \
	aws glue start-job-run --job-name $$JOB --query JobRunId --output text

.PHONY: job-status-slinky
job-status-slinky: ## Mostra as últimas execuções do job Slinky
	@JOB=$$(terraform -chdir=infra output -raw glue_job_name) && \
	aws glue get-job-runs --job-name $$JOB --max-items 5 \
	  --query 'JobRuns[].[StartedOn,JobRunState,ExecutionTime,ErrorMessage]' --output table

.PHONY: job-reset-bookmark-slinky
job-reset-bookmark-slinky: ## Reseta o bookmark do Slinky (próxima execução reprocessa toda a landing; MERGE evita duplicatas)
	@JOB=$$(terraform -chdir=infra output -raw glue_job_name) && \
	aws glue reset-job-bookmark --job-name $$JOB

# ─── Ponte BLE — Lenny ────────────────────────────────────────────────────────

.PHONY: bridge-setup-lenny
bridge-setup-lenny: ## Instala o Lenny e as dependências (Poetry)
	cd bridge/lenny && poetry install

.PHONY: bridge-test-lenny
bridge-test-lenny: ## Roda os testes do Lenny (anúncios simulados, sem Bluetooth)
	cd bridge/lenny && poetry run pytest -v

.PHONY: bridge-build-lenny
bridge-build-lenny: ## Gera em bridge/lenny/dist o que vai para o Raspberry Pi (pacote, versões travadas e deploy)
	cd bridge/lenny && rm -rf dist && poetry build --format wheel \
	  && poetry export --only main --output dist/requirements.txt \
	  && cp deploy/* dist/

# ─── Infra (Terraform) ────────────────────────────────────────────────────────

.PHONY: infra-init
infra-init: ## Inicializa o Terraform
	terraform -chdir=infra init

.PHONY: infra-validate
infra-validate: ## Formata e valida o Terraform
	terraform -chdir=infra fmt -recursive
	terraform -chdir=infra validate

.PHONY: infra-plan
infra-plan: ## Mostra o plano de mudanças na AWS
	terraform -chdir=infra plan

.PHONY: infra-apply
infra-apply: ## Aplica a infraestrutura na AWS
	terraform -chdir=infra apply

.PHONY: infra-destroy
infra-destroy: ## Destrói todos os recursos na AWS
	terraform -chdir=infra destroy

.PHONY: infra-outputs
infra-outputs: ## Exibe os outputs do Terraform (URLs, nomes dos recursos)
	terraform -chdir=infra output

.PHONY: infra-api-url
infra-api-url: ## Exibe a URL do endpoint POST /temperature
	@terraform -chdir=infra output -raw api_temperature_endpoint

.PHONY: infra-hamm-invoke
infra-hamm-invoke: ## Dispara manualmente o drain da fila SQS na AWS
	@FUNC=$$(terraform -chdir=infra output -raw hamm_lambda_name) && \
	echo "Invocando: $$FUNC" && \
	aws lambda invoke \
	  --function-name $$FUNC \
	  --payload '{}' \
	  --cli-binary-format raw-in-base64-out \
	  /tmp/hamm-response.json && \
	cat /tmp/hamm-response.json

.PHONY: infra-hot-peek
infra-hot-peek: ## Últimas 5 leituras de um sensor no DynamoDB (hot path) — ex.: make infra-hot-peek SENSOR=buzz
	@TABLE=$$(terraform -chdir=infra output -raw hot_table_name) && \
	aws dynamodb query --table-name $$TABLE \
	  --key-condition-expression "sensor_id = :s" \
	  --expression-attribute-values '{":s": {"S": "$(or $(SENSOR),buzz)"}}' \
	  --no-scan-index-forward --max-items 5 \
	  --query 'Items[].{ts: ts.N, temperature: temperature.N, humidity: humidity.N}' --output table

.PHONY: infra-etch-url
infra-etch-url: ## Request URL do Etch para colar em Event Subscriptions no app do Slack
	@terraform -chdir=infra output -raw etch_request_url

.PHONY: infra-etch-logs
infra-etch-logs: ## Acompanha os logs do Etch (receiver e worker) em tempo real
	aws logs tail /aws/lambda/toy-data-project-etch-receiver /aws/lambda/toy-data-project-etch-worker --follow --since 10m

# ─── Sensores ─────────────────────────────────────────────────────────────────

.PHONY: sensor-simulator
sensor-simulator: ## Roda o simulador de sensor apontando para a AWS (requer infra-apply)
	@API_URL=$$(terraform -chdir=infra output -raw api_temperature_endpoint) \
	SENSOR_ID=dev_sensor \
	SENSOR_INTERVAL=30 \
	python dev/sensor/simulator_aws.py
