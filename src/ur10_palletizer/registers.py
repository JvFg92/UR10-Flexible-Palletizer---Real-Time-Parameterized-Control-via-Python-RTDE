"""Mapa de registradores RTDE (faixa GP 24-47) e códigos de comando/estado."""

from __future__ import annotations

from enum import IntEnum


class Command(IntEnum):
    """Comandos enviados pelo cliente externo via ``input_int_register_24``."""

    NOP = 0
    START = 1
    PAUSE = 2
    STOP = 3
    APPLY_RECIPE = 4
    RESET = 5
    SHUTDOWN = 6


class PalletizerState(IntEnum):
    """Estados publicados pelo URScript via ``output_int_register_24``."""

    IDLE = 0
    RUNNING = 1
    PAUSED = 2
    COMPLETED = 3
    ERROR_SAFETY = 4
    STOPPED = 5


RECIPE_INPUT_FIELDS: list[str] = [
    "input_int_register_24",
    "input_int_register_25",
    "input_int_register_26",
    "input_int_register_27",
    "input_int_register_28",
    "input_int_register_29",
    "input_int_register_30",
    "input_double_register_24",
    "input_double_register_25",
    "input_double_register_26",
    "input_double_register_27",
    "input_double_register_28",
    "input_double_register_29",
    "input_double_register_30",
    "input_double_register_31",
    "input_double_register_32",
]

SLIDER_INPUT_FIELDS: list[str] = [
    "speed_slider_mask",
    "speed_slider_fraction",
]

TELEMETRY_OUTPUT_FIELDS: list[str] = [
    "timestamp",
    "actual_TCP_pose",
    "speed_scaling",
    "target_speed_fraction",
    "runtime_state",
    "output_int_register_24",
    "output_int_register_25",
    "output_int_register_26",
    "output_int_register_27",
    "output_int_register_28",
    "output_int_register_29",
    "output_int_register_30",
    "output_int_register_31",
    "output_int_register_32",
    "output_double_register_24",
    "output_double_register_25",
    "output_double_register_26",
]
