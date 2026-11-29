from __future__ import annotations

import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

MS_PER_S = 1000.0          # перевод секунд в миллисекунды
MAX_ITERATIONS = 1000      # защита итерационного расчёта от расходимости
DEFAULT_DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "industrial_network.csv"


@dataclass(frozen=True)
class Message:
    """Периодическое сообщение, передаваемое по каналу."""
    name: str
    priority: int          # 1 — высший приоритет
    size_bits: int
    period_ms: float
    deadline_ms: float     # если в файле не задан, берётся равным периоду


@dataclass(frozen=True)
class Channel:
    """Параметры канала передачи данных."""
    name: str
    bitrate_bps: float
    propagation_ms: float
    processing_ms: float
    non_preemptive: bool = True   # начатая передача не прерывается (как в CAN, Profibus)


# ---------------------------------------------------------------- расчёты

def transmission_time(msg: Message, channel: Channel) -> float:
    """Время передачи, мс: размер / скорость."""
    return msg.size_bits / channel.bitrate_bps * MS_PER_S


def delivery_delay(msg: Message, channel: Channel) -> float:
    """Задержка доставки без конкуренции, мс: передача + распространение + обработка."""
    return transmission_time(msg, channel) + channel.propagation_ms + channel.processing_ms

def arbitration_time(msg: Message, all_msgs: list[Message], channel: Channel) -> float:
    """Наихудшее время доставки при приоритетном арбитраже, мс.

    Если решение не сходится (перегрузка канала), возвращается inf.
    """
    higher = [m for m in all_msgs if m.priority < msg.priority]
    lower = [m for m in all_msgs if m.priority > msg.priority]

    blocking = max((transmission_time(m, channel) for m in lower), default=0.0) \
        if channel.non_preemptive else 0.0
    bit_time = MS_PER_S / channel.bitrate_bps

    wait = blocking + sum(transmission_time(m, channel) for m in higher)
    for _ in range(MAX_ITERATIONS):
        new_wait = blocking + sum(
            math.ceil((wait + bit_time) / m.period_ms) * transmission_time(m, channel)
            for m in higher
        )
        if math.isclose(new_wait, wait, abs_tol=1e-12):
            return wait + delivery_delay(msg, channel)
        wait = new_wait
    return math.inf

def jitter(delays: list[float]) -> float:
    """Джиттер как разброс времени доставки: max - min, мс."""
    return max(delays) - min(delays) if delays else 0.0


def meets_deadline(msg: Message, deadline: float, delivery_time: float) -> bool:
    """Укладывается ли время доставки сообщения msg в дедлайн, мс."""
    return delivery_time <= deadline


def utilization(msgs: list[Message], channel: Channel) -> float:
    """Загрузка канала: сумма C_i / T_i."""
    return sum(transmission_time(m, channel) / m.period_ms for m in msgs)

def load_data(path: Path) -> tuple[Channel, list[Message]]:
    """Читает канал и сообщения из CSV-файла (колонка kind: channel / message)."""
    channel: Channel | None = None
    messages: list[Message] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kind = row["kind"].strip().lower()
            if kind == "channel":
                channel = Channel(
                    name=row["name"],
                    bitrate_bps=float(row["bitrate_bps"]),
                    propagation_ms=float(row["propagation_ms"]),
                    processing_ms=float(row["processing_ms"]),
                    non_preemptive=row["non_preemptive"].strip() == "1",
                )
            elif kind == "message":
                period = float(row["period_ms"])
                deadline = float(row["deadline_ms"]) if row["deadline_ms"].strip() else period
                messages.append(Message(
                    name=row["name"],
                    priority=int(row["priority"]),
                    size_bits=int(row["size_bits"]),
                    period_ms=period,
                    deadline_ms=deadline,
                ))
            else:
                raise ValueError(f"Неизвестный тип записи: {row['kind']!r}")
    if channel is None:
        raise ValueError("В файле нет строки с параметрами канала (kind=channel)")
    if not messages:
        raise ValueError("В файле нет сообщений (kind=message)")
    return channel, sorted(messages, key=lambda m: m.priority)

