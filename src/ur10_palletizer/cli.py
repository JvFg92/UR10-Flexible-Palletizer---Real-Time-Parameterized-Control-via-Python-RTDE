"""Interface de linha de comando (CLI) interativa para supervisão em tempo real."""

from __future__ import annotations

import time

from .recipes import PalletRecipe
from .registers import PalletizerState
from .supervisor import PalletizerSupervisor

HELP_TEXT = """
Comandos disponíveis:
  recipes                Lista o catálogo de receitas disponíveis
  load <id>              Seleciona e envia receita do catálogo (ex.: load 3)
  custom                 Cria e envia uma receita personalizada interativamente
  start                  Inicia a paletização ou retoma após PAUSE
  pause                  Pausa o ciclo em andamento no próximo segmento seguro
  stop                   Aborta o lote atual, desliga ventosa e retorna ao Home
  reset                  Zera contadores e retorna ao estado IDLE
  set <param> <valor>    Ajusta parâmetro em tempo real sem parar o robô:
                         vel_j | acc_j | vel_l | acc_l | folga_z | tempo_vacuo | slider
                         (ex.: set vel_l 0.35   ou   set slider 0.80)
  status                 Mostra telemetria completa atual do UR10
  watch                  Monitoramento ao vivo (Ctrl+C volta ao prompt)
  log on | off           Inicia ou encerra gravação de telemetria em data/*.csv
  help                   Exibe esta ajuda
  quit                   Encerra com parada segura e fecha a sessão RTDE
"""


class PalletizerCLI:
    """Loop interativo para controle operacional e ajuste de parâmetros via RTDE."""

    def __init__(self, supervisor: PalletizerSupervisor) -> None:
        self.sup = supervisor

    def print_recipes(self) -> None:
        print("\nID | Nome                   | Grade   | Modo        | Padrão     | vel_l | folga_z")
        print("-" * 86)
        for rid, rec in sorted(self.sup.catalog.items()):
            mark = "*" if rid == self.sup.active_recipe.recipe_id else " "
            modo = "Auto-bordas" if rec.modo_espacamento == 0 else "Passo fixo "
            padrao = "Serp.+90° " if rec.alternar_camada == 1 else "Linear    "
            grade = f"{rec.qtd_x}x{rec.qtd_y}x{rec.qtd_z}"
            print(
                f"{mark}{rid:<2d}| {rec.name:<22s} | {grade:<7s} | {modo} | {padrao} | "
                f"{rec.vel_l:5.2f} | {rec.folga_z:7.3f}"
            )
        print("(* = receita ativa no supervisor)\n")

    def print_status(self) -> None:
        tel = self.sup.get_telemetry()
        tcp = tel["tcp_pose"]
        rec = self.sup.active_recipe
        print("\n==================== TELEMETRIA UR10 (RTDE) ====================")
        print(f"Estado          : {tel['state_name']} (heartbeat={tel['heartbeat']})")
        print(f"Receita ativa   : #{tel['recipe_id']} ({rec.name}) — {rec.qtd_x}x{rec.qtd_y}x{rec.qtd_z}")
        print(f"Progresso       : {tel['current_box']}/{tel['total_boxes']} caixas | índice (i,j,k)=({tel['i']},{tel['j']},{tel['k']})")
        print(f"Ventosa (DO[0]) : {'LIGADA (ON)' if tel['vacuum_active'] else 'DESLIGADA (OFF)'}")
        print(f"Parâmetros RTDE : vel_l={tel['applied_vel_l_m_s']:.3f} m/s | folga_z={tel['applied_folga_z_m']:.3f} m | vel_j={rec.vel_j:.2f} rad/s")
        print(f"Velocidade      : slider={tel['target_speed_fraction']*100:.0f}% | scaling={tel['speed_scaling']*100:.0f}%")
        print(f"Último ciclo    : {tel['last_cycle_time_s']:.2f} s")
        print(f"TCP [m]         : X={tcp[0]:+.4f}, Y={tcp[1]:+.4f}, Z={tcp[2]:+.4f}")
        print("================================================================\n")

    def watch_live(self) -> None:
        print("\n[WATCH] Telemetria ao vivo (pressione Ctrl+C para retornar ao prompt)")
        print("Caixa | (i,j,k) | Estado    | Vent | vel_l | folga_z | Slider | Ciclo[s] | TCP (X, Y, Z) [m]")
        print("-" * 96)
        last_sig: tuple | None = None
        last_print = 0.0
        try:
            while True:
                tel = self.sup.get_telemetry()
                tcp = tel["tcp_pose"]
                sig = (
                    tel["state_code"],
                    tel["current_box"],
                    tel["i"],
                    tel["j"],
                    tel["k"],
                    tel["vacuum_active"],
                    round(tel["applied_vel_l_m_s"], 3),
                    round(tel["applied_folga_z_m"], 3),
                )
                now = time.monotonic()
                if sig != last_sig or (now - last_print) >= 1.0:
                    vac = "ON " if tel["vacuum_active"] else "OFF"
                    print(
                        f"{tel['current_box']:2d}/{tel['total_boxes']:<2d} | "
                        f"({tel['i']},{tel['j']},{tel['k']}) | "
                        f"{tel['state_name']:<9s} | {vac}  | "
                        f"{tel['applied_vel_l_m_s']:5.2f} | {tel['applied_folga_z_m']:7.3f} | "
                        f"{tel['target_speed_fraction']*100:5.0f}% | "
                        f"{tel['last_cycle_time_s']:8.2f} | "
                        f"({tcp[0]:+.3f}, {tcp[1]:+.3f}, {tcp[2]:+.3f})"
                    )
                    last_sig = sig
                    last_print = now
                if tel["state"] in (PalletizerState.COMPLETED, PalletizerState.ERROR_SAFETY):
                    print(f"[WATCH] Evento final detectado: {tel['state_name']}.")
                    break
                time.sleep(0.15)
        except KeyboardInterrupt:
            print("\n[WATCH] Retornando ao prompt (robô continua executando normalmente).\n")

    def create_custom_recipe(self) -> None:
        print("\n--- Nova Receita Personalizada (Enter mantém o padrão) ---")
        try:
            rid = int(input("ID da receita [10]: ").strip() or "10")
            name = input("Nome curto [custom]: ").strip() or f"custom_{rid}"
            qx = int(input("Caixas em X (1..10) [3]: ").strip() or "3")
            qy = int(input("Caixas em Y (1..10) [2]: ").strip() or "2")
            qz = int(input("Camadas em Z (1..10) [2]: ").strip() or "2")
            modo = int(input("Modo espaçamento (0=Auto-bordas, 1=Passo fixo) [0]: ").strip() or "0")
            alt = int(input("Padrão (0=Linear, 1=Serpentina+90°) [1]: ").strip() or "1")
            altura = float(input("Altura da caixa em Z [m] [0.045]: ").strip() or "0.045")
            px, py = 0.08, 0.08
            if modo == 1:
                px = float(input("Passo fixo X [m] [0.09]: ").strip() or "0.09")
                py = float(input("Passo fixo Y [m] [0.09]: ").strip() or "0.09")
            vl = float(input("Velocidade linear movel [m/s] [0.25]: ").strip() or "0.25")
            fz = float(input("Folga vertical Z [m] [0.05]: ").strip() or "0.05")
        except ValueError:
            print("[ERRO] Entrada numérica inválida. Operação cancelada.")
            return

        rec = PalletRecipe(
            recipe_id=rid,
            name=name,
            description=f"{qx}x{qy}x{qz} personalizada",
            qtd_x=qx,
            qtd_y=qy,
            qtd_z=qz,
            modo_espacamento=modo,
            alternar_camada=alt,
            vel_l=vl,
            folga_z=fz,
            altura_caixa=altura,
            passo_x=px,
            passo_y=py,
        )
        ok, msg = self.sup.apply_recipe(rec)
        print(f"[{'OK' if ok else 'AVISO'}] {msg}")

    def run(self) -> None:
        print("\n=== Supervisor RTDE — Paletização Flexível UR10 CB3 ===")
        print("Digite 'help' para listar os comandos disponíveis.")
        self.print_recipes()
        self.print_status()

        while True:
            try:
                line = input("ur10-palletizer> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n[SAFETY] Encerrando supervisor com parada controlada...")
                break

            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "recipes":
                self.print_recipes()
            elif cmd == "load":
                if len(parts) != 2 or not parts[1].isdigit():
                    print("[USO] load <id>  (ex.: load 2)")
                    continue
                ok, msg = self.sup.load_recipe_by_id(int(parts[1]))
                print(f"[{'OK' if ok else 'AVISO'}] {msg}")
            elif cmd == "custom":
                self.create_custom_recipe()
            elif cmd in ("start", "resume"):
                self.sup.start()
                print("[CMD] START/RESUME enviado via RTDE.")
            elif cmd == "pause":
                self.sup.pause()
                print("[CMD] PAUSE enviado via RTDE.")
            elif cmd == "stop":
                self.sup.stop()
                print("[CMD] STOP enviado via RTDE (robô retornará ao Home).")
            elif cmd == "reset":
                self.sup.reset()
                print("[CMD] RESET enviado via RTDE.")
            elif cmd == "set":
                if len(parts) != 3:
                    print("[USO] set <param> <valor>  (ex.: set vel_l 0.35 | set slider 0.8)")
                    continue
                try:
                    val = float(parts[2])
                except ValueError:
                    print("[ERRO] Valor deve ser numérico.")
                    continue
                ok, msg = self.sup.update_runtime_param(parts[1], val)
                print(f"[{'OK' if ok else 'ERRO'}] {msg}")
            elif cmd == "status":
                self.print_status()
            elif cmd == "watch":
                self.watch_live()
            elif cmd == "log":
                if len(parts) != 2 or parts[1].lower() not in ("on", "off"):
                    print("[USO] log on | log off")
                    continue
                if parts[1].lower() == "on":
                    path = self.sup.start_logging()
                    print(f"[LOG] Gravando telemetria em: {path}")
                else:
                    path, count = self.sup.stop_logging()
                    if path is None:
                        print("[LOG] Gravação já está desligada.")
                    else:
                        print(f"[LOG] Gravação finalizada: {count} amostras em {path}")
            else:
                print(f"[AVISO] Comando desconhecido: '{cmd}'. Digite 'help'.")
