"""Pacote de supervisão e comunicação RTDE para paletização flexível no UR10 CB3."""

from .cli import PalletizerCLI
from .csv_logger import CSVTelemetryLogger, TELEMETRY_CSV_COLUMNS
from .recipes import DEFAULT_RECIPES, PARAM_BOUNDS, PalletRecipe
from .registers import (
    Command,
    PalletizerState,
    RECIPE_INPUT_FIELDS,
    SLIDER_INPUT_FIELDS,
    TELEMETRY_OUTPUT_FIELDS,
)
from .rtde_client import RTDEClient, RTDEError, send_urscript
from .supervisor import PalletizerSupervisor

__all__ = [
    "Command",
    "PalletizerState",
    "RECIPE_INPUT_FIELDS",
    "SLIDER_INPUT_FIELDS",
    "TELEMETRY_OUTPUT_FIELDS",
    "RTDEClient",
    "RTDEError",
    "send_urscript",
    "PalletRecipe",
    "DEFAULT_RECIPES",
    "PARAM_BOUNDS",
    "CSVTelemetryLogger",
    "TELEMETRY_CSV_COLUMNS",
    "PalletizerSupervisor",
    "PalletizerCLI",
]
