"""Catálogo de receitas parametrizadas de paletização e mapeamento para RTDE."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from .registers import Command

# Limites seguros espelhados no urscript/palletizer.script
PARAM_BOUNDS: dict[str, tuple[float, float]] = {
    "vel_j": (0.05, 1.50),
    "acc_j": (0.10, 2.00),
    "vel_l": (0.03, 0.50),
    "acc_l": (0.10, 1.50),
    "folga_z": (0.01, 0.20),
    "tempo_vacuo": (0.05, 3.00),
    "altura_caixa": (0.01, 0.25),
    "passo_x": (0.01, 0.40),
    "passo_y": (0.01, 0.40),
}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


@dataclass
class PalletRecipe:
    """Define uma receita completa de paletização e seus parâmetros operacionais.

    Attributes:
        recipe_id: Identificador numérico único da receita (1..99).
        name: Nome curto da receita para seleção e logs.
        description: Descrição resumida do padrão geométrico.
        qtd_x: Número de caixas ao longo do eixo X do palete (1..10).
        qtd_y: Número de caixas ao longo do eixo Y do palete (1..10).
        qtd_z: Número de camadas verticais em Z (1..10).
        modo_espacamento: ``0`` = Auto-bordas (interpola cantos); ``1`` = Passo fixo.
        alternar_camada: ``0`` = Linear; ``1`` = Serpentina + rotação de 90° em camadas ímpares.
        vel_j: Velocidade articular ``movej`` [rad/s].
        acc_j: Aceleração articular ``movej`` [rad/s²].
        vel_l: Velocidade linear ``movel`` [m/s].
        acc_l: Aceleração linear ``movel`` [m/s²].
        folga_z: Altura de aproximação/recuo vertical acima da caixa [m].
        tempo_vacuo: Tempo de estabilização da ventosa [s].
        altura_caixa: Incremento de altura por camada [m].
        passo_x: Espaçamento físico em X [m] (usado se ``modo_espacamento == 1``).
        passo_y: Espaçamento físico em Y [m] (usado se ``modo_espacamento == 1``).
    """

    recipe_id: int
    name: str
    description: str
    qtd_x: int = 2
    qtd_y: int = 2
    qtd_z: int = 2
    modo_espacamento: int = 0
    alternar_camada: int = 1
    vel_j: float = 0.85
    acc_j: float = 1.20
    vel_l: float = 0.22
    acc_l: float = 1.00
    folga_z: float = 0.05
    tempo_vacuo: float = 0.25
    altura_caixa: float = 0.045
    passo_x: float = 0.080
    passo_y: float = 0.080

    def __post_init__(self) -> None:
        self.recipe_id = max(1, min(99, int(self.recipe_id)))
        self.qtd_x = max(1, min(10, int(self.qtd_x)))
        self.qtd_y = max(1, min(10, int(self.qtd_y)))
        self.qtd_z = max(1, min(10, int(self.qtd_z)))
        self.modo_espacamento = 1 if int(self.modo_espacamento) == 1 else 0
        self.alternar_camada = 1 if int(self.alternar_camada) == 1 else 0
        for field_name, (lo, hi) in PARAM_BOUNDS.items():
            setattr(self, field_name, _clamp(getattr(self, field_name), lo, hi))

    @property
    def total_boxes(self) -> int:
        """Retorna o número total de caixas da receita."""
        return self.qtd_x * self.qtd_y * self.qtd_z

    def clone(self) -> "PalletRecipe":
        """Retorna uma cópia independente da receita."""
        return replace(self)

    def to_rtde_inputs(self, cmd: Command = Command.NOP) -> dict[str, Any]:
        """Serializa a receita no dicionário exato dos registradores RTDE GP 24-32."""
        return {
            "input_int_register_24": int(cmd),
            "input_int_register_25": int(self.recipe_id),
            "input_int_register_26": int(self.qtd_x),
            "input_int_register_27": int(self.qtd_y),
            "input_int_register_28": int(self.qtd_z),
            "input_int_register_29": int(self.modo_espacamento),
            "input_int_register_30": int(self.alternar_camada),
            "input_double_register_24": float(self.vel_j),
            "input_double_register_25": float(self.acc_j),
            "input_double_register_26": float(self.vel_l),
            "input_double_register_27": float(self.acc_l),
            "input_double_register_28": float(self.folga_z),
            "input_double_register_29": float(self.tempo_vacuo),
            "input_double_register_30": float(self.altura_caixa),
            "input_double_register_31": float(self.passo_x),
            "input_double_register_32": float(self.passo_y),
        }


DEFAULT_RECIPES: dict[int, PalletRecipe] = {
    1: PalletRecipe(
        recipe_id=1,
        name="multicamada_2x2x2",
        description="2x2x2 (8 cx) | Auto-bordas | Serpentina + amarração 90°",
        qtd_x=2,
        qtd_y=2,
        qtd_z=2,
        modo_espacamento=0,
        alternar_camada=1,
        vel_j=0.90,
        acc_j=1.20,
        vel_l=0.22,
        acc_l=1.00,
        folga_z=0.05,
        tempo_vacuo=0.25,
        altura_caixa=0.045,
    ),
    2: PalletRecipe(
        recipe_id=2,
        name="base_4x4x1",
        description="4x4x1 (16 cx) | Auto-bordas | Linear (parâmetros do paletizer.txt)",
        qtd_x=4,
        qtd_y=4,
        qtd_z=1,
        modo_espacamento=0,
        alternar_camada=0,
        vel_j=0.50,
        acc_j=0.80,
        vel_l=0.15,
        acc_l=0.80,
        folga_z=0.05,
        tempo_vacuo=0.50,
        altura_caixa=0.040,
    ),
    3: PalletRecipe(
        recipe_id=3,
        name="passo_fixo_3x2x2",
        description="3x2x2 (12 cx) | Passo fixo 100x110 mm | Serpentina + 90°",
        qtd_x=3,
        qtd_y=2,
        qtd_z=2,
        modo_espacamento=1,
        alternar_camada=1,
        vel_j=0.95,
        acc_j=1.30,
        vel_l=0.28,
        acc_l=1.10,
        folga_z=0.06,
        tempo_vacuo=0.25,
        altura_caixa=0.055,
        passo_x=0.100,
        passo_y=0.110,
    ),
    4: PalletRecipe(
        recipe_id=4,
        name="alta_velocidade_3x3x2",
        description="3x3x2 (18 cx) | Auto-bordas | Alta cadência + amarração 90°",
        qtd_x=3,
        qtd_y=3,
        qtd_z=2,
        modo_espacamento=0,
        alternar_camada=1,
        vel_j=1.15,
        acc_j=1.50,
        vel_l=0.35,
        acc_l=1.20,
        folga_z=0.04,
        tempo_vacuo=0.15,
        altura_caixa=0.040,
    ),
}
