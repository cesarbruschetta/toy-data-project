"""
Gráfico em PNG com matplotlib.

O matplotlib vem da Lambda Layer do worker e só é importado ao desenhar — assim o
resto do pacote (inclusive o receiver, que não tem a layer) não depende dele.
"""

import io
from collections.abc import Mapping, Sequence
from datetime import datetime, tzinfo

from ...domain.reading import Reading

# Mesma paleta dos ícones do Slack (teal, laranja, azul-escuro…)
PALETTE = ["#2BB3A3", "#FF7A45", "#14425A", "#8E6CEF", "#E8B931", "#5AA9E6"]


class MatplotlibChartRenderer:
    def __init__(self, tz: tzinfo):
        self._tz = tz

    def render(self, series: Mapping[str, Sequence[Reading]], hours: int, now: datetime) -> bytes:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.dates as mdates
        import matplotlib.pyplot as plt

        fig, (ax_t, ax_h) = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True, dpi=120)
        for i, (sensor, readings) in enumerate(sorted(series.items())):
            color = PALETTE[i % len(PALETTE)]
            for ax, field in ((ax_t, "temperature"), (ax_h, "humidity")):
                points = [(r.ts_ms, value) for r in readings if (value := getattr(r, field)) is not None]
                times = [datetime.fromtimestamp(ts_ms / 1000, self._tz) for ts_ms, _ in points]
                ax.plot(times, [value for _, value in points], color=color, linewidth=2, label=sensor)

        ax_t.set_ylabel("Temperatura (°C)")
        ax_h.set_ylabel("Umidade (%)")
        for ax in (ax_t, ax_h):
            ax.grid(True, alpha=0.3)
            ax.spines[["top", "right"]].set_visible(False)
        ax_t.legend(loc="upper left", frameon=False)
        ax_h.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=self._tz))
        updated_at = now.astimezone(self._tz)
        fig.suptitle(f"Últimas {hours}h · atualizado {updated_at:%d/%m %H:%M}", fontsize=13, fontweight="bold")
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        return buf.getvalue()
