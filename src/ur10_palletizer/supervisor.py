"""Supervisor externo em Python para paletização flexível via RTDE."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import threading
import time
from typing import Any

from .csv_logger import CSVTelemetryLogger
from .recipes import DEFAULT_RECIPES, PARAM_BOUNDS, PalletRecipe
from .registers import (
    Command,
    PalletizerState,
    RECIPE_INPUT_FIELDS,
    SLIDER_INPUT_FIELDS,
    TELEMETRY_OUTPUT_FIELDS,
)
from .rtde_client import RTDEClient, send_urscript

DEFAULT_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "urscript" / "palletizer.script"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

RUNTIME_PARAMETERS = ("vel_j", "acc_j", "vel_l", "acc_l", "folga_z", "tempo_vacuo")


class PalletizerSupervisor:
    """Gerencia conexão RTDE, receitas, parâmetros em tempo real e logs CSV.

    Args:
        host: Endereço IP do URSim/controlador (padrão: ``"127.0.0.1"``).
        upload_script: Se ``True``, envia ``urscript/palletizer.script`` via porta 30002.
        script_path: Caminho do arquivo URScript a ser carregado no controlador.
        rtde_frequency: Frequência de telemetria RTDE [Hz].
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        upload_script: bool = True,
        script_path: Path = DEFAULT_SCRIPT_PATH,
        rtde_frequency: float = 25.0,
    ) -> None:
        self.host = host
        self.upload_script = upload_script
        self.script_path = Path(script_path)
        self.rtde_frequency = rtde_frequency

        self.client = RTDEClient(host=host)
        self.catalog: dict[int, PalletRecipe] = {k: v.clone() for k, v in DEFAULT_RECIPES.items()}
        self.active_recipe: PalletRecipe = self.catalog[1].clone()
        self.speed_slider: float = 1.0

        self._recipe_in_id: int = -1
        self._slider_in_id: int = -1
        self._cmd_lock = threading.Lock()

        # Controle do gravador CSV em segundo plano
        self._logger: CSVTelemetryLogger | None = None
        self._log_stop = threading.Event()
        self._log_thread: threading.Thread | None = None
        self._log_t0: float = 0.0

    def __enter__(self) -> "PalletizerSupervisor":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def connect(self) -> None:
        """Estabelece sessão RTDE, registra receitas I/O e inicia o URScript."""
        self.client.connect()
        self.client.setup_outputs(TELEMETRY_OUTPUT_FIELDS, frequency=self.rtde_frequency)
        self._recipe_in_id = self.client.setup_inputs(RECIPE_INPUT_FIELDS)
        self._slider_in_id = self.client.setup_inputs(SLIDER_INPUT_FIELDS)
        self.client.start()

        # Inicializa registradores neutros antes de subir o URScript
        self._send_recipe_inputs(Command.NOP)
        self.set_speed_slider(self.speed_slider)

        if self.upload_script:
            script_text = self.script_path.read_text(encoding="utf-8")
            send_urscript(self.host, script_text)
            time.sleep(1.2)

        # Aplica a receita inicial no URScript
        self.apply_recipe(self.active_recipe)

    def _send_recipe_inputs(self, cmd: Command = Command.NOP) -> None:
        self.client.send_inputs(self._recipe_in_id, self.active_recipe.to_rtde_inputs(cmd=cmd))

    def _pulse_command(self, cmd: Command, hold_s: float = 0.14) -> None:
        with self._cmd_lock:
            self._send_recipe_inputs(cmd)
            time.sleep(hold_s)
            self._send_recipe_inputs(Command.NOP)

    def get_telemetry(self) -> dict[str, Any]:
        """Retorna um snapshot estruturado da telemetria atual do controlador."""
        raw = self.client.get_state(wait_timeout=1.0)
        if not raw:
            raise RuntimeError("Sem pacotes de telemetria RTDE recebidos do controlador.")
        state_code = int(raw.get("output_int_register_24", 0))
        try:
            state = PalletizerState(state_code)
        except ValueError:
            state = PalletizerState.IDLE
        tcp = raw.get("actual_TCP_pose", (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        return {
            "controller_timestamp_s": float(raw.get("timestamp", 0.0)),
            "state": state,
            "state_code": int(state),
            "state_name": state.name,
            "recipe_id": int(raw.get("output_int_register_25", 0)),
            "current_box": int(raw.get("output_int_register_26", 0)),
            "total_boxes": int(raw.get("output_int_register_27", 0)),
            "i": int(raw.get("output_int_register_28", 0)),
            "j": int(raw.get("output_int_register_29", 0)),
            "k": int(raw.get("output_int_register_30", 0)),
            "vacuum_active": bool(raw.get("output_int_register_31", 0)),
            "heartbeat": int(raw.get("output_int_register_32", 0)),
            "last_cycle_time_s": float(raw.get("output_double_register_24", 0.0)),
            "applied_vel_l_m_s": float(raw.get("output_double_register_25", 0.0)),
            "applied_folga_z_m": float(raw.get("output_double_register_26", 0.0)),
            "speed_scaling": float(raw.get("speed_scaling", 0.0)),
            "target_speed_fraction": float(raw.get("target_speed_fraction", 0.0)),
            "runtime_state": int(raw.get("runtime_state", 0)),
            "tcp_pose": tuple(float(v) for v in tcp),
        }

    def apply_recipe(self, recipe: PalletRecipe) -> tuple[bool, str]:
        """Carrega uma nova receita no URScript (permitido quando não está em RUNNING)."""
        tel = self.get_telemetry()
        if tel["state"] == PalletizerState.RUNNING:
            return (
                False,
                "Não é possível trocar a receita geométrica durante RUNNING. Envie 'stop' primeiro.",
            )
        self.active_recipe = recipe.clone()
        self.catalog[self.active_recipe.recipe_id] = self.active_recipe.clone()
        self._pulse_command(Command.APPLY_RECIPE)
        time.sleep(0.15)
        confirm = self.get_telemetry()
        return (
            True,
            f"Receita #{confirm['recipe_id']} ({self.active_recipe.name}) aplicada: "
            f"{self.active_recipe.qtd_x}x{self.active_recipe.qtd_y}x{self.active_recipe.qtd_z} "
            f"= {confirm['total_boxes']} caixas.",
        )

    def load_recipe_by_id(self, recipe_id: int) -> tuple[bool, str]:
        """Seleciona e aplica uma receita do catálogo pelo seu ID."""
        if recipe_id not in self.catalog:
            return False, f"Receita ID={recipe_id} não encontrada no catálogo."
        return self.apply_recipe(self.catalog[recipe_id])

    def start(self) -> None:
        """Inicia o ciclo de paletização ou retoma a execução pausada."""
        self._pulse_command(Command.START)

    def pause(self) -> None:
        """Pausa a paletização no próximo ponto seguro entre segmentos."""
        self._pulse_command(Command.PAUSE)

    def stop(self) -> None:
        """Aborta o lote atual, desliga a ventosa e retorna à postura Home."""
        self._pulse_command(Command.STOP)

    def reset(self) -> None:
        """Zera contadores e limpa estado de erro/concluído para IDLE."""
        self._pulse_command(Command.RESET)

    def set_speed_slider(self, fraction: float) -> float:
        """Ajusta em tempo real o slider global de velocidade do controlador (0.10..1.00)."""
        clamped = max(0.10, min(1.00, float(fraction)))
        self.speed_slider = clamped
        with self._cmd_lock:
            self.client.send_inputs(
                self._slider_in_id,
                {"speed_slider_mask": 1, "speed_slider_fraction": clamped},
            )
        return clamped

    def update_runtime_param(self, name: str, value: float) -> tuple[bool, str]:
        """Atualiza um parâmetro operacional em tempo real (sem interromper o ciclo)."""
        key = name.strip().lower()
        if key == "slider":
            applied = self.set_speed_slider(value)
            return True, f"Slider global ajustado em tempo real para {applied * 100:.0f}%."

        if key not in RUNTIME_PARAMETERS:
            valid = ", ".join((*RUNTIME_PARAMETERS, "slider"))
            return False, f"Parâmetro '{name}' inválido para ajuste ao vivo. Use: {valid}."

        lo, hi = PARAM_BOUNDS[key]
        clamped = max(lo, min(hi, float(value)))
        setattr(self.active_recipe, key, clamped)
        with self._cmd_lock:
            self._send_recipe_inputs(Command.NOP)
        return True, f"Parâmetro '{key}' atualizado em tempo real para {clamped:.3f} (faixa [{lo}, {hi}])."

    def start_logging(self, filepath: Path | None = None, rate_hz: float = 5.0) -> Path:
        """Inicia a gravação assíncrona de telemetria em CSV."""
        if self._logger is not None:
            return self._logger.filepath
        if filepath is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = DEFAULT_DATA_DIR / f"palletizer_{stamp}.csv"
        self._logger = CSVTelemetryLogger(filepath)
        self._log_t0 = time.monotonic()
        self._log_stop.clear()
        period = 1.0 / max(1.0, float(rate_hz))
        self._log_thread = threading.Thread(
            target=self._log_loop, args=(period,), name="csv-telemetry", daemon=True
        )
        self._log_thread.start()
        return filepath

    def stop_logging(self) -> tuple[Path | None, int]:
        """Encerra a gravação CSV e retorna ``(caminho, total_amostras)``."""
        if self._logger is None:
            return None, 0
        self._log_stop.set()
        if self._log_thread is not None and self._log_thread.is_alive():
            self._log_thread.join(timeout=1.0)
        path = self._logger.filepath
        count = self._logger.sample_count
        self._logger.close()
        self._logger = None
        return path, count

    def _log_loop(self, period: float) -> None:
        while not self._log_stop.is_set() and self._logger is not None:
            try:
                tel = self.get_telemetry()
                tcp = tel["tcp_pose"]
                self._logger.log_row(
                    {
                        "t_rel_s": f"{time.monotonic() - self._log_t0:.3f}",
                        "controller_timestamp_s": f"{tel['controller_timestamp_s']:.4f}",
                        "state_code": tel["state_code"],
                        "state_name": tel["state_name"],
                        "recipe_id": tel["recipe_id"],
                        "current_box": tel["current_box"],
                        "total_boxes": tel["total_boxes"],
                        "i": tel["i"],
                        "j": tel["j"],
                        "k": tel["k"],
                        "vacuum_active": int(tel["vacuum_active"]),
                        "applied_vel_l_m_s": f"{tel['applied_vel_l_m_s']:.4f}",
                        "applied_folga_z_m": f"{tel['applied_folga_z_m']:.4f}",
                        "last_cycle_time_s": f"{tel['last_cycle_time_s']:.3f}",
                        "speed_scaling": f"{tel['speed_scaling']:.4f}",
                        "target_speed_fraction": f"{tel['target_speed_fraction']:.4f}",
                        "tcp_x_m": f"{tcp[0]:.5f}",
                        "tcp_y_m": f"{tcp[1]:.5f}",
                        "tcp_z_m": f"{tcp[2]:.5f}",
                        "heartbeat": tel["heartbeat"],
                    }
                )
            except Exception:
                break
            self._log_stop.wait(period)

    def close(self) -> None:
        """Encerra logging, sinaliza parada segura no URScript e fecha a sessão RTDE."""
        path, count = self.stop_logging()
        if path is not None:
            print(f"[LOG] {count} amostras salvas em {path}")
        try:
            self._pulse_command(Command.STOP, hold_s=0.10)
            if self.upload_script:
                self._pulse_command(Command.SHUTDOWN, hold_s=0.10)
        except Exception:
            pass
        finally:
            self.client.close()
