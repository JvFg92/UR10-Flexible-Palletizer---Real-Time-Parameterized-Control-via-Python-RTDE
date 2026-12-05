"""Teste da Fase 2: valida handshake bidirecional RTDE (registradores GP 24-32)."""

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


def build_default_inputs(cmd: int = 0, recipe_id: int = 1, vel_l: float = 0.25, folga_z: float = 0.06) -> dict:
    return {
        "input_int_register_24": cmd,
        "input_int_register_25": recipe_id,
        "input_int_register_26": 4,
        "input_int_register_27": 4,
        "input_int_register_28": 2,
        "input_int_register_29": 0,
        "input_int_register_30": 0,
        "input_double_register_24": 0.60,
        "input_double_register_25": 0.80,
        "input_double_register_26": vel_l,
        "input_double_register_27": 0.80,
        "input_double_register_28": folga_z,
        "input_double_register_29": 0.50,
        "input_double_register_30": 0.05,
        "input_double_register_31": 0.0,
        "input_double_register_32": 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validação do handshake RTDE no URSim CB3.")
    parser.add_argument("--host", default="127.0.0.1", help="IP do URSim (padrão: 127.0.0.1)")
    parser.add_argument(
        "--no-upload",
        action="store_true",
        help="Não envia test_handshake.script via porta 30002 (use se já iniciou no Polyscope).",
    )
    args = parser.parse_args()

    print(f"[RTDE] Conectando ao URSim em {args.host}:30004...")
    with RTDEClient(host=args.host) as client:
        client.setup_outputs(TELEMETRY_OUTPUT_FIELDS, frequency=25.0)
        recipe_in = client.setup_inputs(RECIPE_INPUT_FIELDS)
        slider_in = client.setup_inputs(SLIDER_INPUT_FIELDS)
        client.start()

        # Garante comando neutro antes de subir o script
        client.send_inputs(recipe_in, build_default_inputs(cmd=Command.NOP, recipe_id=7, vel_l=0.25, folga_z=0.06))
        client.send_inputs(slider_in, {"speed_slider_mask": 1, "speed_slider_fraction": 0.75})

        if not args.no_upload:
            script_path = ROOT / "urscript" / "test_handshake.script"
            print(f"[URScript] Enviando {script_path.name} para {args.host}:30002...")
            send_urscript(args.host, script_path.read_text(encoding="utf-8"))

        time.sleep(0.6)
        st1 = client.get_state(wait_timeout=1.5)
        print("\n--- Teste 1: Receita ID=7, vel_l=0.25 m/s, folga_z=0.06 m, slider=75% ---")
        print(f"Estado URScript : {PalletizerState(st1['output_int_register_24']).name}")
        print(f"Receita eco     : {st1['output_int_register_25']} (esperado: 7)")
        print(f"vel_l eco       : {st1['output_double_register_25']:.3f} m/s (esperado: 0.250)")
        print(f"folga_z eco     : {st1['output_double_register_26']:.3f} m (esperado: 0.060)")
        print(f"speed_scaling   : {st1['speed_scaling']*100:.1f}% (esperado: ~75.0%)")
        print(f"Heartbeat       : {st1['output_int_register_32']}")
        print(f"TCP atual [m]   : {[round(v, 4) for v in st1['actual_TCP_pose'][:3]]}")

        # Atualização em tempo real sem reiniciar o URScript
        client.send_inputs(recipe_in, build_default_inputs(cmd=Command.NOP, recipe_id=12, vel_l=0.35, folga_z=0.08))
        client.send_inputs(slider_in, {"speed_slider_mask": 1, "speed_slider_fraction": 1.00})
        time.sleep(0.5)
        st2 = client.get_state()
        print("\n--- Teste 2: Atualização em tempo real (ID=12, vel_l=0.35, folga_z=0.08, slider=100%) ---")
        print(f"Receita eco     : {st2['output_int_register_25']} (esperado: 12)")
        print(f"vel_l eco       : {st2['output_double_register_25']:.3f} m/s (esperado: 0.350)")
        print(f"folga_z eco     : {st2['output_double_register_26']:.3f} m (esperado: 0.080)")
        print(f"speed_scaling   : {st2['speed_scaling']*100:.1f}% (esperado: ~100.0%)")
        print(f"Heartbeat       : {st2['output_int_register_32']} (delta: +{st2['output_int_register_32'] - st1['output_int_register_32']})")

        # Encerramento controlado do script de teste
        client.send_inputs(recipe_in, build_default_inputs(cmd=Command.STOP))
        time.sleep(0.3)
        st3 = client.get_state()
        print(f"\n[OK] Encerramento controlado — Estado final: {PalletizerState(st3['output_int_register_24']).name}")


if __name__ == "__main__":
    main()
