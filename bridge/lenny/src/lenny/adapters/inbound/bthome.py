"""
Decodificação de anúncios BTHome v2 sem criptografia (https://bthome.io/format/).

É o formato que o firmware pvvx transmite nos termômetros Xiaomi LYWSD03MMC.
O conteúdo é um byte de informação do dispositivo seguido de objetos
`<id> <valor little-endian>`, em ordem crescente de id.
"""

# Chave do BTHome (UUID de 16 bits 0xFCD2) em `AdvertisementData.service_data`
SERVICE_UUID = "0000fcd2-0000-1000-8000-00805f9b34fb"

_ENCRYPTED_FLAG = 0x01
_VERSION = 2

# id → (nome, tamanho em bytes, com sinal, fator).
# Só o que um termômetro envia. Um id fora daqui encerra a leitura, como manda a
# especificação: sem conhecer o tamanho dele não dá para achar o próximo objeto.
_OBJECTS = {
    0x00: ("packet_id", 1, False, 1),
    0x01: ("battery", 1, False, 1),
    0x02: ("temperature", 2, True, 0.01),
    0x03: ("humidity", 2, False, 0.01),
    0x0C: ("voltage", 2, False, 0.001),
    0x10: ("power", 1, False, 1),
    0x11: ("opening", 1, False, 1),
    0x2E: ("humidity", 1, False, 1),
    0x45: ("temperature", 2, True, 0.1),
}


class BTHomeError(ValueError):
    """Anúncio que não é BTHome v2 válido e aberto."""


def decode(data: bytes) -> dict[str, float]:
    """Converte os dados do anúncio em `{nome: valor}`."""
    if not data:
        raise BTHomeError("anúncio vazio")

    info = data[0]
    if info >> 5 != _VERSION:
        raise BTHomeError(f"versão do BTHome não suportada: {info >> 5}")
    if info & _ENCRYPTED_FLAG:
        raise BTHomeError("anúncio criptografado; desligue a criptografia no termômetro")

    values: dict[str, float] = {}
    pos = 1
    while pos < len(data):
        if data[pos] not in _OBJECTS:
            break
        name, size, signed, factor = _OBJECTS[data[pos]]
        raw = data[pos + 1 : pos + 1 + size]
        if len(raw) < size:
            raise BTHomeError(f"anúncio truncado no objeto 0x{data[pos]:02X}")
        value = int.from_bytes(raw, "little", signed=signed)
        values[name] = value if factor == 1 else round(value * factor, 3)
        pos += 1 + size
    return values
