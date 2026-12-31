# Handover — toy-data-project

> Contexto para uma nova sessão do Claude Code continuar o trabalho sem reler o histórico.
> Atualizado em **2026-12-30**. Cobre as sessões de 2026-11-28 a 2026-12-10.
> Legenda: **[confirmado]** = verificado na AWS ou no git; **[não confirmado]** = depende de um passo
> manual do usuário que não foi verificado.

---

## 1. Comece por aqui

1. Leia este arquivo, depois `README.md`, `infra/README.md`, `lambdas/README.md` e `docs/slack/README.md`.
2. AWS: sempre `AWS_PROFILE=dev`, região `us-east-1`, conta `643626749185`. A sessão SSO expira com
   frequência. Se aparecer `Token has expired and refresh failed`, peça ao usuário
   `aws sso login --profile dev`; não tente contornar.
3. Em 2026-12-30 foram escritos o Lenny e o refactor do Etch. Confira no `git status` se o usuário já
   fez o commit. Os próximos passos estão na seção 7.

## 2. Como o usuário trabalha (respeite)

- **Idioma:** português, em conversa, docs e comentários. Identificadores em inglês.
- **Conversar antes de agir em tema novo.** Ele pediu explicitamente: "antes de fazer algo, vamos
  conversar e tirar todas as dúvidas". Em feature nova, apresente opções e pergunte antes de codar.
- **Ele mesmo roda o `terraform apply`.** O agente pode rodar `validate` e `plan` (com `-lock=false`)
  e consultas de leitura na AWS. Mudanças na AWS (apply, delete, `s3 mv`, `put-parameter`) são dele.
- **Segredos nunca passam pelo chat.** Tokens do Slack ficam no SSM e são gravados por ele no terminal.
- **Mensagens de commit:** ele pede "mensagem de commit para os itens preparados". Escreva no
  padrão Conventional Commits, em português, olhando o `git diff --cached`. Ele faz o commit.
- **Nomes de componentes** são personagens do Toy Story (Andy, Hamm, Slinky, Bullseye, Etch). Ele
  gosta. Mantenha o padrão em componentes novos.
- **Shell do usuário: zsh.** Não use sintaxe só do bash em comandos para ele (ex.: `read -p`).

## 3. O que é o projeto

Pipeline IoT pessoal de ponta a ponta: sensores de temperatura e umidade em casa → AWS → consulta
analítica e um bot no Slack que manda gráficos.

```
Sensores ESP-01 + DHT22 ("sala", "quarto-bebe")  — POST JSON a cada ~30 s
        │
        ▼
API Gateway (POST /temperature) ──► Lambda Andy (valida; + message_id UUID; + timestamp ms)
        │ sns:Publish
        ▼
SNS toy-data-project-temperature ──┬──► SQS (lote) ─► Lambda Hamm (cron 0 */6) ─► S3 LANDING
                                   │                    landing/toydata-topic-temperature-v1/dt=YYYY-MM-DD/*.jsonl.gz
                                   │                               │ Glue job Slinky (cron 30 */6, bookmark + MERGE)
                                   │                               ▼
                                   │                    S3 Tables — RAW (Iceberg)
                                   │                    "s3tablescatalog/toy-data-project-lakehouse"."toy_data_raw"."sensor_readings"
                                   │                               ▼
                                   │                             Athena
                                   │
                                   └──► SQS hot-path ─► Lambda Bullseye ─► DynamoDB toy-data-project-readings-hot (TTL 48h)
                                                                                     │
Slack (DM para @etch, workspace toy-data-lab) ─► Function URL ─► etch-receiver ─► etch-worker ─► gráfico PNG na DM
```

Camadas (decisão do usuário): **landing** = arquivos JSON, sem tabela no catálogo; **raw** = tabela
Iceberg, base de toda consulta; **hot** = DynamoDB, só as últimas 48h, para o bot.

## 4. Componentes

| Componente | Onde | Resumo |
|---|---|---|
| Firmware | `sensors/buzz`, `sensors/woody` | ESP8266 (ESP-01) + DHT22; o woody tem BMP280 opcional. `secrets.h` fora do git. Os `sensor_id` em uso são **`sala`** e **`quarto-bebe`** |
| Lenny | `bridge/lenny` | Ponte BLE → API no Raspberry Pi: anúncios BTHome v2 dos Xiaomi → POST a cada 30 s. Código e testes prontos; **ainda não rodou no Pi** |
| Andy | `lambdas/andy` | HTTP → SNS. Gera `message_id` (chave de dedup), descarta campos fora do schema |
| Hamm | `lambdas/hamm` | SQS → landing (gzip). Inválidas vão para a DLQ; dedup na execução; para quando restam < 60 s |
| Slinky | `jobs/slinky/job.py` | Glue 5.0 FLEX. Bookmark (`transformation_ctx=landing_sensor_readings`) + `MERGE INTO ... WHEN NOT MATCHED INSERT *`. Garante a partição `days(event_ts)` e zstd (`ensure_table_layout`) |
| Bullseye | `lambdas/bullseye` | SQS hot → DynamoDB (PK `sensor_id`, SK `ts` ms, TTL `expires_at`). `batchItemFailures` |
| Etch | `lambdas/etch` | Bot do Slack, em arquitetura hexagonal com Poetry. Duas Lambdas: receiver (HMAC + anti-replay, allowlist, async) e worker (DynamoDB → matplotlib → upload). Comandos: `gráfico [sensor] [Nh]`, `agora`, `ajuda`. `rules_interpreter.py` é a peça a trocar por IA |
| Infra | `infra/` + 10 módulos | `storage`, `messaging`, `s3_tables`, `dynamodb`, `iam`, `lambda`, `api_gateway`, `etl`, `athena`, `monitoring`, `chatops` |

Detalhes que não estão óbvios no código:

- A **tabela Iceberg é do Terraform** (`aws_s3tables_table`, com `ignore_changes = [metadata]`), mas
  **a partição é criada pelo job**, porque o recurso não declara partição. Manter o schema igual a
  `TABLE_COLUMNS` em `jobs/slinky/job.py`.
- A integração S3 Tables ↔ Glue usa o catálogo federado `s3tablescatalog` em **modo IAM** (sem Lake
  Formation). As tabelas **não aparecem no `AwsDataCatalog`**: no Athena, escolha o *Data source*
  `s3tablescatalog/toy-data-project-lakehouse`.
- Os logs do Glue vão para `/aws-glue/jobs/toy-data-project-slinky/{error,output}`, via
  `--custom-logGroup-prefix`, com tags e retenção.
- **Segredos do Etch:** SSM SecureString `/toy-data-project/etch/slack-signing-secret` e
  `/toy-data-project/etch/slack-bot-token`, **criados fora do Terraform** (não entram no state).
- **IDs do Slack:** em `infra/slack.auto.tfvars` (gitignored): `slack_team_id = "T0CN4SNEX47"` e
  `slack_allowed_user_ids = ["U0CNN57GNUR"]`. A validação recusa IDs começando com `D`, que são de
  conversa. Com a lista vazia, o bot fica fechado.
- **Layer do Etch:** `make lambda-build-layer-etch` gera `lambdas/etch/dist/etch-layer.zip`
  (matplotlib, arm64, sem Docker, zip reproduzível). **Precisa existir antes do `terraform plan`**:
  um `precondition` avisa se faltar.
- `docs/slack/` tem o manifesto do app, os ícones (SVG/PNG, arte original) e o guia de setup.

## 5. Estado na AWS

| Item | Estado |
|---|---|
| Pipeline em lote (API → Hamm → landing → Slinky → Iceberg) | **[confirmado]** em produção. ~850 mil linhas desde jun/2026, sem duplicatas |
| Caminho quente (Bullseye + DynamoDB) | **[confirmado]** aplicado e recebendo dados |
| Lambdas do Etch + Function URL | **[confirmado]** versão hexagonal aplicada em 2026-12-30, com a allowlist correta |
| Request URL do Etch | `https://iwg7hj2g2q35sf57dajhqmvp2q0gikve.lambda-url.us-east-1.on.aws/` (`make infra-etch-url`) |
| Segredos do Slack no SSM | **[confirmado]** os dois existem, gravados em 2026-12-04 |
| Bot respondendo no Slack | **[confirmado pelo usuário]** em 2026-12-30: funciona, e foi nos testes dele que apareceram as temperaturas acima do real (seção 6) |

Para verificar sem ler os segredos:

```bash
export AWS_PROFILE=dev AWS_REGION=us-east-1
aws ssm describe-parameters --parameter-filters "Key=Name,Option=BeginsWith,Values=/toy-data-project/etch/" --query 'Parameters[].Name'
make infra-etch-logs
```

## 6. Achados de qualidade de dados (sessão de 2026-12-04 a 12-10)

**1. Os sensores leem de 8 a 10 °C acima do real.**
- Referência do usuário (termômetro na sala): ~26 °C em 09/12 à tarde e ~24 °C em 10/12.
  O sensor da sala marcou 33,7 e 32,6–34,1 °C nesses momentos.
- **Causa provável:** calor do ESP-01 (Wi-Fi sempre ligado) e do regulador de tensão dentro da caixa
  impressa em 3D (`modelo3d/`).
- **Evidência:** depois de paradas longas, a temperatura sobe de 4 a 15 °C em 30 min. Em 12/09, os
  dois sensores voltaram juntos de 24,4/25,3 °C para 32,5/33,7 °C. As médias das 4h da manhã
  passam de 32 °C.
- **Consequência:** a umidade sai subestimada e o `heat_index` está errado. O desvio **não é
  constante** (7,7 a 10 °C), então um offset fixo não resolve.

**2. O DHT22 do `quarto-bebe` travou.** De 08/12 à noite até 10/12 ele mandou sempre 31,5 °C /
54,3% (~4.300 leituras idênticas) enquanto o ESP continuava enviando. O usuário reiniciou em 10/12
e ele voltou a variar.

**Recomendações apresentadas ao usuário** (ele ainda não decidiu tudo):
- **Não corrigir no firmware.** A ideia dele era um offset no ESP-01. Expliquei que isso exige
  regravar o firmware a cada ajuste, não corrige o histórico e perde o dado bruto.
- **Calibrar no pipeline:** uma tabela de correção por sensor aplicada no Slinky e no hot path,
  mantendo o valor bruto. A umidade é corrigida pela física (ponto de orvalho mantido, RH recalculada
  na temperatura real). Para isso faltam **3 a 5 pares (horário + termômetro) por sensor**.
- **Alarme de sensor travado** (mesmo valor por mais de 30 min) e reinício automático no firmware.
  Propus fazer primeiro; aguarda o OK dele.
- **Trocar os sensores:** decidido, com 2 Xiaomi LYWSD03MMC já comprados (seção 7). Enquanto os
  antigos estiverem ligados, deixar os novos ao lado deles por alguns dias gera os pares de calibração.

Consultas úteis estão no histórico, mas são fáceis de refazer: por hora e sensor, voltas depois de
paradas (`lag()` com intervalo ≥ 30 min), contagem de valores distintos por dia (detecta travamento).

## 7. Próximos passos e conversas em aberto

1. **Testar o Etch novo no Slack.** O refactor foi aplicado em 2026-12-30: as duas Lambdas estão
   ativas, e o receiver respondeu 401 a uma requisição sem assinatura (início a frio de ~0,7 s).
   Falta o usuário mandar `ajuda`, `agora` e `gráfico 24h` na DM: o **worker** novo ainda não rodou
   na AWS **[não confirmado]**. Os segredos ficam em cache por container; depois de trocar um valor,
   aguarde ou reimplante.
2. **Novos sensores BLE (decidido em 2026-12-30; Lenny escrito, falta instalar).**
   - **Lenny** (`bridge/lenny`, veja o README de lá): serviço Python com systemd, sem Docker. A pedido
     do usuário, usa arquitetura hexagonal, configuração com pydantic e pacote com Poetry (como o
     Etch; as outras Lambdas usam pip). O Pi não precisa do Poetry: recebe o pacote de `make bridge-build-lenny`. Envia os
     sensores `sala-mijia` e `quarto-bebe-mijia`, com nomes próprios para não misturar com a série
     antiga, que está de 8 a 10 °C acima do real. Testado só com anúncios simulados.
   - **Próximos passos:** instalar o sistema no Pi, gravar o pvvx nos termômetros, instalar o Lenny
     (o README lista os comandos, ainda não testados no Pi) e deixar novos e antigos lado a lado.
   - **Comprados:** 2 termômetros **Xiaomi LYWSD03MMC** (AliExpress). Ainda não chegaram
     **[não confirmado]**. Serão usados com o firmware aberto **pvvx** (*pvvx/ATC_MiThermometer*),
     que transmite as leituras sem pareamento.
   - **Ponte BLE → API:** **Raspberry Pi 3 B+** (BT 4.2/BLE), escolha do usuário porque ele já tem a
     placa. ESP32 foi oferecido e descartado. O ESP-01 não tem Bluetooth.
   - **O Pi está zerado:** sem cartão microSD e sem sistema instalado. Vai rodar o Lenny **e** um DNS
     com bloqueio de anúncios (era um plano; ainda não existe). Fica no cabo de rede, no cômodo entre
     a sala e o quarto, a 3–4 m de cada sensor. Sistema base e DNS são tratados em outra sessão.
   - **Cuidados com o LYWSD03MMC** (README do pvvx, lido em 2026-12-30): unidades com hardware
     B1.5/B1.6 fabricadas desde 03/2025 não são recomendadas (consumo alto, tela fraca); o firmware
     de fábrica `2.1.1_0159` exige registro no Mi Home e obtenção de IDs antes da troca (issue 602 do
     repositório); bateria acima de 40% para gravar; a partir da versão 6.0 o único formato de
     anúncio é o **BTHome v2**, então a ponte deve ler esse formato. Dá para voltar ao firmware
     original.
   - **API sem mudança:** a ponte calcula o `heat_index` e envia o mesmo JSON de hoje. Se um dia o
     campo virar opcional, inclua o modelo nos `triggers` do `aws_api_gateway_deployment`: hoje ele
     não está lá, e o stage `v1` continuaria com a validação antiga.
   - **Limitação conhecida:** a Andy carimba o `timestamp` na chegada. Se a ponte guardar leituras
     durante uma queda de internet e reenviar depois, elas entram com o horário errado.
3. **Calibração no pipeline + alarme de sensor travado** (seção 6).
4. **Pendências antigas:** `aws_api_gateway_account` no Terraform (hoje a role de logs do API GW foi
   configurada à mão); versionamento do S3; CI com GitHub Actions + OIDC (`make lambda-test`,
   `job-test-slinky`, `infra-validate`); autenticação dos sensores (API key por sensor, ou IoT Core);
   conferir se os alarmes chegam a alguém (`alert_email` é vazio por padrão e, em 2026-12-30, não
   havia `terraform.tfvars` na cópia local).
5. **Evolução do Etch:** passo 2 com IA (Bedrock/Claude): um novo adaptador da porta `CommandInterpreter`,
   ligado em `entrypoints/worker.py` no lugar do `RulesInterpreter`. Alertas do
   CloudWatch no Slack.

## 8. Comandos

```bash
make help                        # todos os alvos
make lambda-setup && make lambda-test          # 4 Lambdas (moto); o Etch usa Poetry
make bridge-setup-lenny && make bridge-test-lenny   # Lenny (anúncios BLE simulados)
make job-test-slinky             # Slinky na imagem public.ecr.aws/glue/aws-glue-libs:5 (Docker, ~3 min)
make lambda-build-layer-etch     # antes do plan
make infra-validate              # fmt + validate
cd infra && AWS_PROFILE=dev terraform plan -lock=false   # o agente pode; o apply é do usuário
make infra-hot-peek SENSOR=sala  # últimas leituras no DynamoDB
make job-run-slinky / job-status-slinky
make infra-etch-url / infra-etch-logs
```

Athena: workgroup `toy-data-project-workgroup`. Tabela:
`"s3tablescatalog/toy-data-project-lakehouse"."toy_data_raw"."sensor_readings"`, com as colunas
`message_id, sensor_id, temperature, humidity, heat_index, pressure, altitude, temperature_bmp,
event_ts, ingested_at, processed_at`.

## 9. Armadilhas do ambiente (aprendidas na prática)

- **WSL + `/mnt/c` (9p):** I/O lento. `rm -rf` de muitos arquivos e o build da layer podem levar
  minutos. O plugin do Terraform às vezes dá `timeout while waiting for plugin to start`: tente de novo.
- **asdf:** o Terraform pode reclamar de versão fora de `infra/`; use `ASDF_TERRAFORM_VERSION=1.14.9`.
  O `python3` do asdf pode estar sem versão na raiz; use
  `/home/ubuntu/.pyenv/versions/3.12.8/bin/python3`.
- **Não há Java local:** os testes PySpark rodam só na imagem do Glue (Docker).
- **Glue 5.0 tem boto3 1.34.131, sem o cliente `s3tables`.** Por isso as tags da tabela vêm do
  Terraform, não do job.
- **Layer do Etch:** as versões vêm do `poetry.lock` (grupo `layer`). Mantenha `python-dateutil` < 3. A layer entra no `sys.path` antes do runtime e a 4.x
  quebraria o botocore.
- **Function URL pública** precisa de duas permissões: `InvokeFunctionUrl` (auth NONE) e
  `InvokeFunction` com `invoked_via_function_url = true`. As duas já estão no `chatops`.
- **`zsh`:** `$R:a` é um modificador de variável. Em scripts, use `${R}` com chaves.
- **Bloco `backend`:** foi editado à mão pelo usuário. Já tem `use_lockfile = true`.
- **Em 2026-11-28 a pasta `infra/modules/` foi apagada fora da sessão** (causa desconhecida) e
  restaurada a partir de uma cópia. Se módulos "sumirem", confira o `git status` antes de diagnosticar
  o Terraform.

## 10. Histórico de decisões (por quê)

- **Conversão no Glue, e não PyIceberg na Lambda** (um experimento anterior foi revertido). O usuário
  pediu um job Glue. A Hamm ficou simples.
- **S3 Tables em vez de Iceberg no catálogo padrão:** escolha do usuário pela manutenção gerenciada
  (compactação, snapshots), aceitando o catálogo federado.
- **Buckets antigos não renomeados** para incluir o account ID: renomear recriaria e apagaria os dados.
- **WhatsApp descartado:** o cadastro da Meta falhou com
  `WABA was previously billed in a currency other than INR` no vínculo com o AWS End User Messaging
  Social (us-east-1; conta BR). O tópico SNS criado para isso foi removido. Trocado pelo **Slack**,
  porque o usuário não quer instalar outro app.
- **Workspace do Slack antigo apagado** depois que apareceu um usuário invasor
  (`…@nacebot.com`, provavelmente via link de convite antigo). O novo, `toy-data-lab`, não tem link de
  convite nem domínio liberado.
- **Duas Lambdas no Etch:** o Slack exige resposta em < 3 s, então o receiver é leve e o matplotlib
  fica só no worker. O worker não faz retentativa, para não duplicar respostas.
- **Etch hexagonal, mas sem pydantic** (2026-12-30, a pedido do usuário, como no Lenny): o receiver
  precisa iniciar rápido e não tem layer, e o pydantic traz binário; a configuração usa dataclasses.
  Andy, Hamm e Bullseye continuam com um arquivo cada: são pequenas demais para isso.
- **SSM em vez de Secrets Manager** para os tokens: gratuito, com a mesma criptografia KMS.
- **Caminho quente em DynamoDB** em vez de rodar o pipeline em lote de hora em hora: tempo real e mais
  barato. O Iceberg continua como base analítica.

## 11. Custos aproximados (referência)

- Lakehouse Iceberg + S3 Tables: alguns dólares por mês (a estimativa original era ~US$ 2,9 para
  100 GB brutos, contra ~US$ 252 em JSON consultado pelo Athena).
- Job Glue FLEX 4 vezes por dia: ~US$ 1–2/mês. DynamoDB hot path: < US$ 0,50/mês. Etch: ~zero.
- **CloudWatch:** em dez/2026 foi o maior gasto da conta. Estimativa: ~US$ 6 de métricas do Slinky
  (~124 por execução, a US$ 0,30 por métrica-mês) e ~US$ 1,50 de métricas por método do API Gateway,
  menos a cota grátis de 10 métricas. As duas foram desligadas na AWS em 2026-12-30; em janeiro,
  o esperado é perto de zero. **[não confirmado]** na fatura: o usuário do perfil `dev` não
  tem acesso ao Cost Explorer. Não religue `--enable-metrics` nem `--enable-observability-metrics`
  sem necessidade.
