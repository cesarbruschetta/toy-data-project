"""
Sensação térmica com a mesma fórmula do firmware dos sensores antigos.

É a `DHT::computeHeatIndex` da biblioteca Adafruit usada em sensors/buzz e
sensors/woody (Steadman + regressão de Rothfusz, em °F). Usar a mesma conta mantém
o `heat_index` comparável entre os sensores antigos e os novos.
"""

import math


def heat_index(temperature_c: float, humidity: float) -> float:
    t = temperature_c * 1.8 + 32
    rh = humidity

    hi = 0.5 * (t + 61.0 + (t - 68.0) * 1.2 + rh * 0.094)

    if hi > 79:
        hi = (
            -42.379
            + 2.04901523 * t
            + 10.14333127 * rh
            - 0.22475541 * t * rh
            - 0.00683783 * t**2
            - 0.05481717 * rh**2
            + 0.00122874 * t**2 * rh
            + 0.00085282 * t * rh**2
            - 0.00000199 * t**2 * rh**2
        )
        if rh < 13 and 80 <= t <= 112:
            hi -= (13 - rh) * 0.25 * math.sqrt((17 - abs(t - 95)) * 0.05882)
        elif rh > 85 and 80 <= t <= 87:
            hi += (rh - 85) * 0.1 * (87 - t) * 0.2

    return round((hi - 32) * 0.55555, 2)
