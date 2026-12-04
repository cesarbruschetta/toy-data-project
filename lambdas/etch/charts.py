"""
Geração do gráfico (PNG) e do resumo em texto.

matplotlib vem da Lambda Layer do Etch e só é importado aqui, dentro da função —
assim o resto do pacote (e os testes que não desenham) não dependem dele.
"""

import io
from datetime import datetime, tzinfo

# Mesma paleta dos ícones do Slack (teal, laranja, azul-escuro…)
PALETTE = ["#2BB3A3", "#FF7A45", "#14425A", "#8E6CEF", "#E8B931", "#5AA9E6"]


def _local(ts_ms, tz: tzinfo) -> datetime:
    return datetime.fromtimestamp(int(ts_ms) / 1000, tz)


def _values(rows: list[dict], field: str) -> tuple[list, list[float]]:
    xs, ys = [], []
    for r in rows:
        if r.get(field) is not None:
            xs.append(r["ts"])
            ys.append(float(r[field]))
    return xs, ys


def render_chart(series: dict[str, list[dict]], tz: tzinfo, hours: int, now: datetime) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    fig, (ax_t, ax_h) = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True, dpi=120)
    for i, (sensor, rows) in enumerate(sorted(series.items())):
        color = PALETTE[i % len(PALETTE)]
        ts, temps = _values(rows, "temperature")
        ax_t.plot([_local(t, tz) for t in ts], temps, color=color, linewidth=2, label=sensor)
        ts, hums = _values(rows, "humidity")
        ax_h.plot([_local(t, tz) for t in ts], hums, color=color, linewidth=2, label=sensor)

    ax_t.set_ylabel("Temperatura (°C)")
    ax_h.set_ylabel("Umidade (%)")
    for ax in (ax_t, ax_h):
        ax.grid(True, alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    ax_t.legend(loc="upper left", frameon=False)
    ax_h.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=tz))
    fig.suptitle(f"Últimas {hours}h · atualizado {now:%d/%m %H:%M}", fontsize=13, fontweight="bold")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def _fmt(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def summarize(series: dict[str, list[dict]], tz: tzinfo) -> str:
    """Uma linha por sensor: atual, mínimo, máximo, média e horário da última leitura."""
    lines = []
    for sensor, rows in sorted(series.items()):
        _, temps = _values(rows, "temperature")
        if not temps:
            continue
        last = rows[-1]
        line = (
            f"*{sensor}*: {_fmt(temps[-1])} °C agora "
            f"(mín {_fmt(min(temps))} · máx {_fmt(max(temps))} · média {_fmt(sum(temps) / len(temps))})"
        )
        if last.get("humidity") is not None:
            line += f" · {_fmt(float(last['humidity']))}% umidade"
        line += f" · {_local(last['ts'], tz):%H:%M}"
        lines.append(line)
    return "\n".join(lines)


def describe_latest(sensor: str, item: dict, tz: tzinfo) -> str:
    parts = [f"*{sensor}*: {_fmt(float(item['temperature']))} °C" if item.get("temperature") is not None else f"*{sensor}*"]
    if item.get("humidity") is not None:
        parts.append(f"{_fmt(float(item['humidity']))}% umidade")
    if item.get("pressure") is not None:
        parts.append(f"{_fmt(float(item['pressure']))} hPa")
    parts.append(f"às {_local(item['ts'], tz):%d/%m %H:%M}")
    return " · ".join(parts)
