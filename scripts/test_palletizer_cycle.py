"""Teste automatizado da Fase 3: valida paletizacao 2x2x2 + ajuste em tempo real + pause/resume."""

from __future__ import annotations

import argparse
from pathlib import Path
import time

from ur10_palletizer import (
    Command,
    PalletizerState,
    RECIPE_INPUT_FIELDS,
    RTDEClient,
    SLIDER_INPUT_FIELDS,
    TELEMETRY_OUTPUT_FIELDS,
    send_urscript,
)

ROOT = Path(__file__).resolve().parents[1]


def make_payload(
    *,
    cmd: int = Command.NOP,
    recipe_id: int = 1,
    qtd_x: int = 2,
    qtd_y: int = 2,
    qtd_z: int = 2,
    modo_espacamento: int = 0,
    alternar_camada: int = 1,
    vel_j: float = 0.85,
    acc_j: float = 1.20,
    vel_l: float = 0.25,
    acc_l: float = 1.00,
    folga_z: float = 0.05,
    tempo_vacuo: float = 0.20,
    altura_caixa: float = 0.045,
    passo_x: float = 0.08,
    passo_y: float = 0.08,
) -> dict:
    return {
        "input_int_register_24": int(cmd),
        "input_int_register_25": int(recipe_id),
        "input_int_register_26": int(qtd_x),
        "input_int_register_27": int(qtd_y),
        "input_int_register_28": int(qtd_z),
        "input_int_register_29": int(modo_espacamento),
        "input_int_register_30": int(alternar_camada),
        "input_double_register_24": float(vel_j),
        "input_double_register_25": float(acc_j),
        "input_double_register_26": float(vel_l),
        "input_double_register_27": float(acc_l),
        "input_double_register_28": float(folga_z),
        "input_double_register_29": float(tempo_vacuo),
        "input_double_register_30": float(altura_caixa),
        "input_double_register_31": float(passo_x),
        "input_double_register_32": float(passo_y),
    }


def pulse_cmd(client: RTDEClient, recipe_in: int, payload: dict, cmd: Command) -> None:
    payload["input_int_register_24"] = int(cmd)
    client.send_inputs(recipe_in, payload)
    time.sleep(0.15)
    payload["input_int_register_24"] = int(Command.NOP)
    client.send_inputs(recipe_in, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validação da Fase 3 (URScript de paletização 2x2x2).")
    parser.add_argument("--host", default="127.0.0.1", help="IP do URSim (padrão: 127.0.0.1)")
    parser.add_argument("--no-upload", action="store_true", help="Não envia palletizer.script pela porta 30002.")
    args = parser.parse_args()

    payload = make_payload(
        recipe_id=1,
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
        tempo_vacuo=0.20,
        altura_caixa=0.045,
    )

    print(f"[RTDE] Conectando ao URSim em {args.host}:30004...")
    with RTDEClient(host=args.host) as client:
        client.setup_outputs(TELEMETRY_OUTPUT_FIELDS, frequency=25.0)
        recipe_in = client.setup_inputs(RECIPE_INPUT_FIELDS)
        slider_in = client.setup_inputs(SLIDER_INPUT_FIELDS)
        client.start()

        client.send_inputs(recipe_in, payload)
        client.send_inputs(slider_in, {"speed_slider_mask": 1, "speed_slider_fraction": 1.0})

        if not args.no_upload:
            script_path = ROOT / "urscript" / "palletizer.script"
            print(f"[URScript] Enviando {script_path.name} para {args.host}:30002...")
            send_urscript(args.host, script_path.read_text(encoding="utf-8"))
            time.sleep(1.5)

        print("[CMD] Aplicando receita 2x2x2 (8 caixas, serpentina + rotacao 90 deg por camada)...")
        pulse_cmd(client, recipe_in, payload, Command.APPLY_RECIPE)
        time.sleep(0.3)

        st0 = client.get_state(wait_timeout=1.5)
        print(
            f"[INFO] Estado={PalletizerState(st0['output_int_register_24']).name} | "
            f"Receita={st0['output_int_register_25']} | "
            f"Total={st0['output_int_register_27']} | "
            f"Slider={st0['target_speed_fraction']*100:.0f}%"
        )

        print("[CMD] Iniciando paletizacao (START)...")
        pulse_cmd(client, recipe_in, payload, Command.START)

        paused_tested = False
        boosted_tested = False
        last_box = -1

        print("\nCaixa | (i,j,k) | Estado    | Ventosa | vel_l [m/s] | folga_z [m] | Ciclo [s]")
        print("-" * 78)

        try:
            while True:
                st = client.get_state()
                state = PalletizerState(st["output_int_register_24"])
                box = st["output_int_register_26"]
                total = st["output_int_register_27"]
                ci, cj, ck = st["output_int_register_28"], st["output_int_register_29"], st["output_int_register_30"]
                vac = "ON " if st["output_int_register_31"] else "OFF"
                vl = st["output_double_register_25"]
                fz = st["output_double_register_26"]
                cyc = st["output_double_register_24"]

                if box != last_box:
                    print(f"{box:2d}/{total:<2d} | ({ci},{cj},{ck}) | {state.name:<9s} | {vac}     | {vl:11.3f} | {fz:11.3f} | {cyc:9.2f}")
                    last_box = box

                # Apos a 2a caixa: testa PAUSE por 1.5s e RESUME
                if box == 2 and not paused_tested:
                    paused_tested = True
                    print("[TESTE TEMPO REAL] Enviando PAUSE por 1.5 s...")
                    pulse_cmd(client, recipe_in, payload, Command.PAUSE)
                    time.sleep(1.5)
                    st_p = client.get_state()
                    print(f"[TESTE TEMPO REAL] Estado durante pausa: {PalletizerState(st_p['output_int_register_24']).name}")
                    print("[TESTE TEMPO REAL] Enviando RESUME (START)...")
                    pulse_cmd(client, recipe_in, payload, Command.START)

                # Apos a 4a caixa (entrada na Camada 2): altera vel_l e folga_z ao vivo
                if box == 4 and not boosted_tested:
                    boosted_tested = True
                    print("[TESTE TEMPO REAL] Camada 2: alterando vel_l -> 0.35 m/s, folga_z -> 0.08 m e slider -> 85%...")
                    payload["input_double_register_26"] = 0.35
                    payload["input_double_register_28"] = 0.08
                    client.send_inputs(recipe_in, payload)
                    client.send_inputs(slider_in, {"speed_slider_mask": 1, "speed_slider_fraction": 0.85})

                if state in (PalletizerState.COMPLETED, PalletizerState.ERROR_SAFETY, PalletizerState.STOPPED):
                    print("-" * 78)
                    print(
                        f"[FIM] Estado final: {state.name} | Caixas: {box}/{total} | "
                        f"Slider alvo: {st['target_speed_fraction']*100:.0f}% | "
                        f"Heartbeat: {st['output_int_register_32']}"
                    )
                    break

                time.sleep(0.15)
        except KeyboardInterrupt:
            print("\n[SAFETY] Ctrl+C detectado — enviando STOP ao URScript...")
            pulse_cmd(client, recipe_in, payload, Command.STOP)
        finally:
            pulse_cmd(client, recipe_in, payload, Command.SHUTDOWN)


if __name__ == "__main__":
    main()
