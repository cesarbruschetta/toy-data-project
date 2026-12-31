"""
Linha de comando e montagem do Lenny: escolhe os adaptadores e liga tudo.

    lenny                  # serviço (usa /etc/lenny/lenny.toml)
    lenny --dry-run        # lê os sensores e só mostra o que enviaria
    lenny --scan           # procura termômetros por 30 s e mostra os endereços
"""

import argparse
import asyncio
import logging
import os
from collections.abc import Sequence
from pathlib import Path

from bleak.exc import BleakError

from .adapters.inbound.ble import BleListener, scan
from .adapters.outbound.console import ConsolePublisher
from .adapters.outbound.http_api import HttpApiPublisher
from .application.bridge import Bridge, SensorsSilentError
from .settings import Settings, SettingsError, load_settings

logger = logging.getLogger("lenny")

DEFAULT_CONFIG = "/etc/lenny/lenny.toml"
SCAN_SECONDS = 30


async def run_bridge(settings: Settings, dry_run: bool) -> None:
    sensors = settings.sensor_by_mac
    bridge = Bridge(
        sensors.values(),
        ConsolePublisher() if dry_run else HttpApiPublisher(str(settings.api_url)),
        send_interval_s=settings.send_interval_s,
        max_reading_age_s=settings.max_reading_age_s,
        restart_after_silence_s=settings.restart_after_silence_s,
    )
    async with BleListener(sensors, bridge):
        await bridge.run()


def print_scan() -> None:
    print(f"Procurando termômetros por {SCAN_SECONDS} s…")
    found = asyncio.run(scan(SCAN_SECONDS))
    for address, description in sorted(found.items()):
        print(f"{address}  {description}")
    if not found:
        print("Nenhum termômetro BTHome encontrado. O firmware pvvx está gravado e em BTHome v2?")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lenny", description="Ponte BLE → API do toy-data-project")
    parser.add_argument("--config", type=Path, default=Path(os.environ.get("LENNY_CONFIG", DEFAULT_CONFIG)))
    parser.add_argument("--dry-run", action="store_true", help="não envia nada; só mostra as leituras")
    parser.add_argument("--scan", action="store_true", help="lista os termômetros por perto e sai")
    args = parser.parse_args(argv)

    # Sem horário no formato: no serviço, o journald já registra
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        if args.scan:
            print_scan()
        else:
            asyncio.run(run_bridge(load_settings(args.config), args.dry_run))
    except SettingsError as exc:
        logger.error("Configuração: %s", exc)
        return 2
    except SensorsSilentError as exc:
        logger.error("Reiniciando: %s", exc)
        return 1
    except BleakError as exc:
        logger.error("Bluetooth indisponível: %s", exc)
        return 1
    except KeyboardInterrupt:
        pass
    return 0
