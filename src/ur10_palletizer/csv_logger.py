"""Gravador de telemetria RTDE em arquivos CSV para rastreabilidade e análise."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

TELEMETRY_CSV_COLUMNS: list[str] = [
    "t_rel_s",
    "controller_timestamp_s",
    "state_code",
    "state_name",
    "recipe_id",
    "current_box",
    "total_boxes",
    "i",
    "j",
    "k",
    "vacuum_active",
    "applied_vel_l_m_s",
    "applied_folga_z_m",
    "last_cycle_time_s",
    "speed_scaling",
    "target_speed_fraction",
    "tcp_x_m",
    "tcp_y_m",
    "tcp_z_m",
    "heartbeat",
]


class CSVTelemetryLogger:
    """Registra amostras de telemetria da paletização em um arquivo ``.csv``."""

    def __init__(self, filepath: Path) -> None:
        self.filepath = Path(filepath)
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.filepath.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=TELEMETRY_CSV_COLUMNS)
        self._writer.writeheader()
        self._file.flush()
        self.sample_count = 0

    def log_row(self, row: dict[str, Any]) -> None:
        """Grava uma amostra no CSV e força flush para segurança contra quedas."""
        self._writer.writerow(row)
        self._file.flush()
        self.sample_count += 1

    def close(self) -> None:
        """Fecha o arquivo de log."""
        if not self._file.closed:
            self._file.close()
