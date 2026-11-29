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
