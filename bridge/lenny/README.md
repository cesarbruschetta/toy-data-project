# Lenny — ponte BLE → API

Lê os termômetros Bluetooth **Xiaomi LYWSD03MMC** (firmware pvvx) e envia as leituras para a API,
no mesmo JSON dos sensores ESP. Roda no Raspberry Pi 3 B+.

```
Xiaomi + pvvx ──anúncio BLE (BTHome v2)──► Lenny ──POST /temperature a cada 30 s──► Andy ──► pipeline
```

## Arquitetura

Hexagonal: o núcleo (domínio e aplicação) não conhece Bluetooth, HTTP nem arquivo de configuração.

```
        ENTRADA                      NÚCLEO                        SAÍDA
 adapters/inbound/ble ──► application/bridge ──► adapters/outbound/http_api  (normal)
                          domain/measurement     adapters/outbound/console   (--dry-run)
```

```
bridge/lenny/
├── pyproject.toml, poetry.lock     # pacote e dependências (Poetry)
├── deploy/                         # serviço systemd e configuração de exemplo
├── src/lenny/
│   ├── domain/                     # Medição, validade e heat_index (só biblioteca padrão)
│   ├── application/
│   │   ├── ports.py                # MeasurementReceiver (entrada) e MeasurementPublisher (saída)
│   │   └── bridge.py               # Caso de uso: receber, publicar a cada 30 s, vigiar o silêncio
│   ├── adapters/
│   │   ├── inbound/                # ble.py (bleak) e bthome.py (formato do anúncio)
│   │   └── outbound/               # http_api.py (Andy) e console.py (--dry-run)
│   ├── settings.py                 # Configuração validada com pydantic
│   └── cli.py                      # Linha de comando; escolhe os adaptadores e liga tudo
└── tests/                          # Mesma divisão do código
```

`tests/test_architecture.py` falha se o domínio ou a aplicação importar um adaptador ou uma
biblioteca externa. Para enviar a outro destino (MQTT, por exemplo), crie um adaptador de saída com o
método `publish` e escolha-o no `cli.py`.

## Comportamento

- **Sensor em silêncio:** sem medição nova por 5 min, o Lenny para de enviar aquele sensor em vez de
  repetir o último valor. Medição nova é a que chega com outro `packet_id`, porque o Bluetooth do
  Linux pode repetir um anúncio antigo guardado em cache.
- **Bluetooth travado:** se nenhum sensor for ouvido por 10 min, o processo termina e o systemd o
  inicia de novo. O bleak não avisa quando o Bluetooth do sistema cai.
- **Queda de internet:** as leituras do período são descartadas. A Andy usa o horário de chegada como
  `timestamp`; reenviar depois gravaria a hora errada.
- **Bateria:** aparece no log quando o sensor começa a ser recebido, mas não vai para a API.
- **Configuração:** opção desconhecida ou valor inválido impede o início, com a explicação no log.
- **Limite conhecido:** um sensor que continua medindo sempre o mesmo valor (como o DHT22 que travou
  em dez/2026) não é detectado aqui. Isso fica para o alarme de sensor travado, no pipeline.

## Desenvolvimento

Requer Python 3.12+ e Poetry 2. Os testes simulam os anúncios; não precisam de Bluetooth nem do Pi.

```bash
make bridge-setup-lenny
make bridge-test-lenny
```

## Preparar cada termômetro

1. Grave o firmware pvvx pelo
   [TelinkMiFlasher](https://pvvx.github.io/ATC_MiThermometer/TelinkMiFlasher.html) (Chrome ou Edge,
   bateria acima de 40%). Não atualize antes pelo Mi Home: o firmware 2.1.1_0159 exige passos extras.
2. Em *Advertising Type*, escolha **BTHome v2**, **sem criptografia**.
3. Anote qual endereço é de qual cômodo.

## Instalar no Raspberry Pi

> Ainda não testado no Pi: faltam o cartão e os termômetros. Revise na primeira instalação.

O Pi não precisa do Poetry: ele recebe o pacote pronto e a lista de versões travadas do `poetry.lock`.
Pré-requisitos: Raspberry Pi OS Lite 64 bits (Debian 13, Python 3.13) e Bluetooth ligado.

No seu computador, na raiz do projeto:

```bash
make bridge-build-lenny
rsync -a --delete bridge/lenny/dist/ <usuario>@<pi>:/tmp/lenny/
```

No Pi, para instalar ou atualizar:

```bash
sudo apt install -y python3-venv
id lenny || sudo useradd --system --home-dir /opt/lenny --shell /usr/sbin/nologin lenny
sudo install -d /opt/lenny /etc/lenny
sudo python3 -m venv /opt/lenny/.venv
sudo /opt/lenny/.venv/bin/pip install --require-hashes -r /tmp/lenny/requirements.txt
sudo /opt/lenny/.venv/bin/pip install --no-deps --force-reinstall /tmp/lenny/lenny-*.whl
```

Só na primeira vez:

```bash
# Descobrir os endereços dos termômetros
sudo /opt/lenny/.venv/bin/lenny --scan

# Configurar e conferir sem enviar nada (Ctrl+C para sair)
sudo cp /tmp/lenny/lenny.example.toml /etc/lenny/lenny.toml
sudo nano /etc/lenny/lenny.toml
sudo /opt/lenny/.venv/bin/lenny --dry-run

# Ligar o serviço
sudo cp /tmp/lenny/lenny.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lenny
journalctl -u lenny -f
```

Numa atualização, termine com `sudo systemctl restart lenny`.

Depois, confira a chegada na AWS: `make infra-hot-peek SENSOR=sala-mijia`.
