"""Gera gráficos em alta resolução (300 DPI) e resumo estatístico a partir do CSV de telemetria RTDE.

Uso:
    uv run python scripts/plot_telemetry.py
    uv run python scripts/plot_telemetry.py --csv data/palletizer_20261205_155759.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
FIG_DIR = ROOT_DIR / "figures"

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.grid": True,
        "grid.alpha": 0.30,
        "grid.linestyle": "--",
        "legend.fontsize": 8.5,
        "figure.dpi": 150,
        "savefig.dpi": 300,
    }
)

STATE_LABELS = {
    0: "IDLE",
    1: "RUNNING",
    2: "PAUSED",
    3: "COMPLETED",
    4: "ERROR_SAFETY",
    5: "STOPPED",
}


def find_latest_csv(data_dir: Path) -> Path:
    """Localiza o arquivo CSV de telemetria mais recente em ``data/``."""
    candidates = sorted(data_dir.glob("palletizer_*.csv"))
    if not candidates:
        raise FileNotFoundError(
            f"Nenhum arquivo 'palletizer_*.csv' encontrado em {data_dir}. "
            "Execute 'uv run main.py --log' primeiro."
        )
    return candidates[-1]


def load_telemetry_csv(filepath: Path) -> dict[str, Any]:
    """Carrega o CSV de telemetria convertendo colunas numéricas em arrays NumPy."""
    with filepath.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"Arquivo CSV vazio: {filepath}")

    data: dict[str, Any] = {}
    for col in rows[0].keys():
        raw = [r[col] for r in rows]
        if col == "state_name":
            data[col] = raw
        else:
            data[col] = np.array([float(v) for v in raw], dtype=float)
    return data


def extract_box_events(data: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extrai número da caixa, camada (k) e duração do ciclo a cada incremento de ``current_box``."""
    boxes = data["current_box"].astype(int)
    layers = data["k"].astype(int)
    cycles = data["last_cycle_time_s"]

    box_ids: list[int] = []
    box_layers: list[int] = []
    box_times: list[float] = []

    prev = int(boxes[0])
    for idx in range(1, len(boxes)):
        cur = int(boxes[idx])
        if cur > prev:
            # Usa a camada da amostra imediatamente anterior (antes de avançar para a próxima caixa)
            layer_val = int(layers[idx - 1])
            cyc_val = float(cycles[idx])
            if cyc_val > 0.0:
                box_ids.append(cur)
                box_layers.append(layer_val)
                box_times.append(cyc_val)
        prev = cur

    return np.array(box_ids), np.array(box_layers), np.array(box_times)


def _shade_intervals(ax: plt.Axes, t: np.ndarray, mask: np.ndarray, color: str, alpha: float, label: str) -> None:
    """Destaca intervalos contíguos no eixo temporal onde ``mask`` é verdadeiro."""
    if not np.any(mask):
        return
    labeled = False
    in_seg = False
    start = t[0]
    for i, flag in enumerate(mask):
        if flag and not in_seg:
            start = t[i]
            in_seg = True
        elif not flag and in_seg:
            ax.axvspan(start, t[i - 1], color=color, alpha=alpha, label=None if labeled else label)
            labeled = True
            in_seg = False
    if in_seg:
        ax.axvspan(start, t[-1], color=color, alpha=alpha, label=None if labeled else label)


def plot_trajectory(data: dict[str, Any], out_path: Path) -> None:
    """Figura 1: Trajetória 3D do TCP e projeção superior (X, Y) com pontos de deposição."""
    x = data["tcp_x_m"]
    y = data["tcp_y_m"]
    z = data["tcp_z_m"]
    vac = data["vacuum_active"] > 0.5
    layers = data["k"].astype(int)

    # Transições de coleta (OFF -> ON) e depósito (ON -> OFF)
    vac_int = vac.astype(int)
    pick_idx = np.where(np.diff(vac_int) == 1)[0] + 1
    place_idx = np.where(np.diff(vac_int) == -1)[0] + 1

    fig = plt.figure(figsize=(12.2, 5.4))

    # Painel esquerdo: 3D
    ax3d = fig.add_subplot(1, 2, 1, projection="3d")
    ax3d.plot(x, y, z, color="#7f7f7f", lw=1.0, alpha=0.55, label="Trajetória TCP (trânsito)")
    if np.any(vac):
        ax3d.scatter(x[vac], y[vac], z[vac], c="#1f77b4", s=8, alpha=0.75, label="Transporte (Ventosa ON)")
    if len(pick_idx) > 0:
        ax3d.scatter(x[pick_idx], y[pick_idx], z[pick_idx], c="#2ca02c", marker="^", s=45, label="Coleta (Pick)")
    if len(place_idx) > 0:
        ax3d.scatter(x[place_idx], y[place_idx], z[place_idx], c="#d62728", marker="s", s=45, label="Depósito (Place)")

    ax3d.set_xlabel("X [m]")
    ax3d.set_ylabel("Y [m]")
    ax3d.set_zlabel("Z [m]")
    ax3d.set_title("Trajetória 3D do TCP no Espaço Cartesiano")
    ax3d.legend(loc="upper left", fontsize=8)

    # Painel direito: Projeção superior (X, Y) com axis equal
    ax2d = fig.add_subplot(1, 2, 2)
    ax2d.plot(x, y, color="#999999", lw=1.0, alpha=0.50, label="Percurso XY")
    ax2d.scatter([x[0]], [y[0]], color="black", marker="o", s=60, zorder=5, label="Home / Início")

    if len(pick_idx) > 0:
        ax2d.scatter(x[pick_idx], y[pick_idx], color="#2ca02c", marker="^", s=65, zorder=5, label="Ponto de Coleta")

    layer_colors = ["#1f77b4", "#ff7f0e", "#9467bd", "#e377c2"]
    if len(place_idx) > 0:
        for k_val in sorted(set(layers[place_idx])):
            sub = place_idx[layers[place_idx] == k_val]
            col = layer_colors[k_val % len(layer_colors)]
            ax2d.scatter(
                x[sub],
                y[sub],
                color=col,
                marker="s",
                s=65,
                edgecolors="black",
                linewidths=0.6,
                zorder=6,
                label=f"Depósito Camada {k_val + 1} (k={k_val})",
            )

    ax2d.set_aspect("equal", adjustable="datalim")
    ax2d.set_xlabel("TCP X [m]")
    ax2d.set_ylabel("TCP Y [m]")
    ax2d.set_title("Projeção Superior (X, Y) — Coleta e Grade do Palete")
    ax2d.legend(loc="best", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_realtime_params_and_states(data: dict[str, Any], out_path: Path) -> None:
    """Figura 2: Z(t), parâmetros RTDE alterados ao vivo, progresso e estados."""
    t = data["t_rel_s"]
    z = data["tcp_z_m"]
    vac = data["vacuum_active"] > 0.5
    state_code = data["state_code"].astype(int)
    paused_mask = state_code == 2
    vel_l = data["applied_vel_l_m_s"]
    folga_z = data["applied_folga_z_m"]
    slider_pct = data["target_speed_fraction"] * 100.0
    scaling_pct = data["speed_scaling"] * 100.0
    boxes = data["current_box"]
    total_boxes = int(np.max(data["total_boxes"]))

    fig, axes = plt.subplots(3, 1, figsize=(11.0, 8.6), sharex=True)

    # Painel 1: Altura Z do TCP + ventosa + pausa
    ax = axes[0]
    ax.plot(t, z, color="#1f77b4", lw=1.7, label="TCP Z(t) [m]")
    _shade_intervals(ax, t, vac, color="#2ca02c", alpha=0.18, label="Ventosa LIGADA (DO[0]=1)")
    _shade_intervals(ax, t, paused_mask, color="#d62728", alpha=0.18, label="Estado PAUSED")
    ax.set_ylabel("Altura TCP Z [m]")
    ax.set_title("Evolução Temporal da Paletização e Ajustes Operacionais em Tempo Real (RTDE)")
    ax.legend(loc="upper right", ncol=3)

    # Painel 2: Parâmetros RTDE ao vivo (vel_l, folga_z e slider)
    ax = axes[1]
    l1 = ax.step(t, vel_l, where="post", color="#1f77b4", lw=2.0, label="vel_l aplicada [m/s]")
    l2 = ax.step(t, folga_z, where="post", color="#ff7f0e", lw=2.0, label="folga_z aplicada [m]")
    ax.set_ylabel("vel_l [m/s]  |  folga_z [m]")
    ax.set_ylim(0.0, max(0.45, float(np.max(vel_l)) * 1.25))

    ax_r = ax.twinx()
    ax_r.grid(False)
    l3 = ax_r.step(t, slider_pct, where="post", color="#d62728", linestyle="--", lw=1.8, label="Speed Slider alvo [%]")
    l4 = ax_r.plot(t, scaling_pct, color="#9467bd", lw=1.2, alpha=0.75, label="Speed Scaling real [%]")
    ax_r.set_ylabel("Velocidade Global [%]", color="#d62728")
    ax_r.tick_params(axis="y", labelcolor="#d62728")
    ax_r.set_ylim(0.0, 115.0)

    lines = l1 + l2 + l3 + l4
    ax.legend(lines, [ln.get_label() for ln in lines], loc="lower left", ncol=2)

    # Painel 3: Caixas concluídas e máquina de estados
    ax = axes[2]
    l1 = ax.step(t, boxes, where="post", color="#2ca02c", lw=2.2, label=f"Caixas concluídas (total={total_boxes})")
    ax.set_ylabel("Caixas Depositadas", color="#2ca02c")
    ax.tick_params(axis="y", labelcolor="#2ca02c")
    ax.set_xlabel("Tempo Relativo [s]")
    ax.set_ylim(-0.5, max(1, total_boxes) + 1.0)

    ax_r = ax.twinx()
    ax_r.grid(False)
    l2 = ax_r.step(t, state_code, where="post", color="#333333", linestyle=":", lw=1.8, label="Estado da máquina")
    used_states = sorted(set(state_code.tolist()))
    ax_r.set_yticks(used_states)
    ax_r.set_yticklabels([STATE_LABELS.get(s, str(s)) for s in used_states], fontsize=8)
    ax_r.set_ylabel("Estado URScript")

    lines = l1 + l2
    ax.legend(lines, [ln.get_label() for ln in lines], loc="upper left")

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_cycles_and_heartbeat(data: dict[str, Any], out_path: Path) -> None:
    """Figura 3: Tempo de ciclo por caixa e saúde da thread RTDE (heartbeat)."""
    box_ids, box_layers, box_times = extract_box_events(data)
    t = data["t_rel_s"]
    hb = data["heartbeat"]

    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.6))

    # Painel esquerdo: Tempo de ciclo por caixa
    ax = axes[0]
    layer_colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd"]
    if len(box_ids) > 0:
        colors = [layer_colors[int(k) % len(layer_colors)] for k in box_layers]
        bars = ax.bar(box_ids, box_times, color=colors, edgecolor="black", linewidth=0.6, alpha=0.88)
        mean_cyc = float(np.mean(box_times))
        ax.axhline(mean_cyc, color="#d62728", linestyle="--", lw=1.6, label=f"Média global ({mean_cyc:.2f} s)")

        # Legenda por camada
        for k_val in sorted(set(box_layers.tolist())):
            ax.bar([], [], color=layer_colors[k_val % len(layer_colors)], edgecolor="black", label=f"Camada {k_val + 1} (k={k_val})")

        for bar, val in zip(bars, box_times):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 0.15,
                f"{val:.1f}s",
                ha="center",
                va="bottom",
                fontsize=7.5,
            )
        ax.set_xticks(box_ids)
        ax.set_ylim(0.0, float(np.max(box_times)) * 1.18)
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "Nenhuma caixa concluída no log", ha="center", va="center", transform=ax.transAxes)

    ax.set_xlabel("Número da Caixa")
    ax.set_ylabel("Duração do Ciclo [s]")
    ax.set_title("Tempo de Ciclo por Caixa (Pick & Place)")

    # Painel direito: Heartbeat da thread RTDE (125 Hz)
    ax = axes[1]
    ax.plot(t, hb, color="#1f77b4", lw=2.0, label="Heartbeat URScript (125 Hz)")
    dt = np.diff(t)
    dhb = np.diff(hb)
    valid = dt > 1e-3
    hz_est = float(np.median(dhb[valid] / dt[valid])) if np.any(valid) else 0.0
    ax.set_xlabel("Tempo Relativo [s]")
    ax.set_ylabel("Contador Heartbeat [ticks]")
    ax.set_title(f"Integridade da Comunicação RTDE (~{hz_est:.1f} Hz)")
    ax.legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def print_summary(csv_path: Path, data: dict[str, Any]) -> None:
    """Imprime métricas consolidadas do ensaio para documentação."""
    t = data["t_rel_s"]
    hb = data["heartbeat"]
    dt_total = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    hb_rate = float((hb[-1] - hb[0]) / dt_total) if dt_total > 0 else 0.0

    recipes = sorted(set(int(v) for v in data["recipe_id"] if v > 0))
    box_ids, box_layers, box_times = extract_box_events(data)
    paused_samples = int(np.sum(data["state_code"] == 2))
    paused_s = paused_samples * (dt_total / max(1, len(t) - 1))

    vel_vals = sorted(set(round(float(v), 3) for v in data["applied_vel_l_m_s"] if v > 0))
    folga_vals = sorted(set(round(float(v), 3) for v in data["applied_folga_z_m"] if v > 0))
    slider_vals = sorted(set(round(float(v) * 100.0, 1) for v in data["target_speed_fraction"] if v > 0))

    print("\n" + "=" * 78)
    print(f" RESUMO DA TELEMETRIA RTDE — {csv_path.name}")
    print("=" * 78)
    print(f"  Amostras gravadas   : {len(t)} ({dt_total:.2f} s totais)")
    print(f"  Receita(s) ativa(s) : {recipes}")
    print(f"  Caixas registradas  : {int(np.max(data['current_box']))}/{int(np.max(data['total_boxes']))}")
    print(f"  Estado final        : {data['state_name'][-1]}")
    print(f"  Tempo em PAUSED     : {paused_s:.2f} s ({paused_samples} amostras)")
    print(f"  vel_l observados    : {vel_vals} m/s")
    print(f"  folga_z observados  : {folga_vals} m")
    print(f"  Slider observados   : {slider_vals} %")
    if len(box_times) > 0:
        print(
            f"  Ciclo por caixa     : média={np.mean(box_times):.2f} s | "
            f"mín={np.min(box_times):.2f} s | máx={np.max(box_times):.2f} s "
            f"(n={len(box_times)})"
        )
    print(
        f"  Envelope TCP [m]    : X=[{np.min(data['tcp_x_m']):+.3f}, {np.max(data['tcp_x_m']):+.3f}] | "
        f"Y=[{np.min(data['tcp_y_m']):+.3f}, {np.max(data['tcp_y_m']):+.3f}] | "
        f"Z=[{np.min(data['tcp_z_m']):+.3f}, {np.max(data['tcp_z_m']):+.3f}]"
    )
    print(f"  Heartbeat RTDE      : {int(hb[0])} -> {int(hb[-1])} (~{hb_rate:.1f} Hz)")
    print("=" * 78 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera gráficos de telemetria RTDE em 300 DPI.")
    parser.add_argument("--csv", type=Path, default=None, help="Caminho para o CSV (padrão: mais recente em data/).")
    parser.add_argument("--out-dir", type=Path, default=FIG_DIR, help="Diretório de saída das figuras (padrão: figures/).")
    args = parser.parse_args()

    csv_path = args.csv if args.csv is not None else find_latest_csv(DATA_DIR)
    data = load_telemetry_csv(csv_path)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    f1 = args.out_dir / "fig1_tcp_trajectory_3d.png"
    f2 = args.out_dir / "fig2_realtime_parameters_states.png"
    f3 = args.out_dir / "fig3_cycle_times_heartbeat.png"

    plot_trajectory(data, f1)
    plot_realtime_params_and_states(data, f2)
    plot_cycles_and_heartbeat(data, f3)
    print_summary(csv_path, data)

    print("[OK] Gráficos gerados em:")
    for p in (f1, f2, f3):
        print(f"  - {p}")


if __name__ == "__main__":
    main()
