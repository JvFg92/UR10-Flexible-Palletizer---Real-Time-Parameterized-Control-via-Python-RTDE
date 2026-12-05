# Synthetic Technical Report — Flexible & Parameterized UR10 Palletizing via RTDE

**Platform:** Universal Robots UR10 (CB3 / Polyscope 3.15) · URSim Docker  
**Communication Protocol:** RTDE v2 (TCP `30004`) + Secondary Interface (TCP `30002`, optional upload)  
**Stack:** URScript (`.script` / `.urp`) & Python 3.10+ (`uv`)  
**Sphinx Documentation (GitHub Pages):** [https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/)

---

## 1. Objective & System Overview

This project implements and validates a **flexible, parameterized robotic palletizing cell** in URSim capable of executing diverse multi-layer patterns without manual point-by-point reprogramming. Responsibilities are decoupled across two layers:

1. **Robot Controller (`urscript/palletizer.script` / `palletizer.urp`):** dynamically computes pick-and-place trajectories from generic reference poses, validates kinematic safety prior to every move (`is_within_safety_limits`), drives the vacuum gripper (`set_tool_digital_out(0, True/False)`), and runs a dedicated 125 Hz RTDE synchronization thread.
2. **External Supervisor (`src/ur10_palletizer/` + `main.py`):** selects or builds recipes, issues cycle control commands (`START`, `PAUSE`, `STOP`, `APPLY_RECIPE`, `RESET`), tunes operational parameters live without halting motion, and logs real-time telemetry to CSV (`data/*.csv`).

---

## 2. Communication Protocol: RTDE v2

**RTDE (Real-Time Data Exchange, v2)** over TCP port `30004` was chosen over a generic TCP/IP socket for four engineering reasons:

* **Deterministic low-latency synchronization:** RTDE binds directly to the controller's real-time loop (up to 125 Hz on CB3) without text parsing overhead or manual socket framing inside URScript.
* **Non-blocking live parameter tuning:** velocities, accelerations, approach clearance (`folga_z`), vacuum dwell time, and `speed_slider_fraction` are polled in parallel by a background URScript thread and applied seamlessly on the next motion segment.
* **Docker network simplicity:** reuses port `30004` already exposed on `127.0.0.1` by `universalrobots/ursim_cb3`, avoiding container-to-host reverse routing.
* **Conflict-free register allocation:** uses exclusively **General Purpose (GP) registers `24–32`** (within the `24–47` range), preventing collisions with internal Fieldbus registers (`0–23`).

To avoid exclusive register ownership conflicts common in full-control libraries such as `RTDEControlInterface`, a lightweight **pure-Python binary RTDE v2 client** (`src/ur10_palletizer/rtde_client.py`) was implemented so the external supervisor coexists seamlessly with the URScript program running on the controller.

---

## 3. Dynamic Trajectory Calculation from Generic Poses

Building upon the `paletizer.txt` baseline, the planner requires only a minimal set of generic poses: `home`, `ponto_caixa`, `palet_start`, `borda_origem` ($\mathbf{p}_{\text{orig}}$), `borda_eixo_x` ($\mathbf{p}_{x}$), `borda_eixo_y` ($\mathbf{p}_{y}$), and `caixa_0_pos` ($\mathbf{p}_{0}$), with `MODO_ENSINO_MANUAL` preserving Freedrive teaching via `get_tcp()`.

Defining the pallet basis vectors in the $XY$ plane:

```math
\mathbf{v} = \mathbf{p}_{x} - \mathbf{p}_{\text{orig}}, \qquad
\mathbf{u} = \mathbf{p}_{y} - \mathbf{p}_{\text{orig}}
```

The step vectors $(\Delta\mathbf{p}_x, \Delta\mathbf{p}_y)$ depend on the selected spacing mode:

* **Mode `0` (Auto-border):** evenly distributes $N_x \times N_y$ boxes between the taught pallet corners:

```math
\Delta\mathbf{p}_x = \frac{\mathbf{v}}{\max(1, N_x - 1)}, \qquad
\Delta\mathbf{p}_y = \frac{\mathbf{u}}{\max(1, N_y - 1)}
```

* **Mode `1` (Fixed pitch):** projects physical box pitches $(d_x, d_y)$ along the normalized pallet axes:

```math
\Delta\mathbf{p}_x = d_x \frac{\mathbf{v}}{\|\mathbf{v}\|}, \qquad
\Delta\mathbf{p}_y = d_y \frac{\mathbf{u}}{\|\mathbf{u}\|}
```

For each box index $(i, j, k)$ with $i \in [0, N_x-1]$, $j \in [0, N_y-1]$, and layer $k \in [0, N_z-1]$, the target placement pose and interlocking rotation (applied in URScript via `pose_trans()`) are:

```math
\mathbf{p}_{\text{target}}(i,j,k) = \mathbf{p}_{0} + i \Delta\mathbf{p}_x + j \Delta\mathbf{p}_y + k h_{\text{box}} \hat{\mathbf{z}}, \qquad
T_{\text{final}} = T_{\text{target}} \cdot R_z(\theta_k)
```

where $\theta_k = \pi / 2$ on odd layers when `alternar_camada = 1` (90° interlocking + serpentine row order), and the dynamic approach/retract height is $z_{\text{top}} = z_{\text{target}} + z_{\text{clear}}$ (where $z_{\text{clear}}$ maps to RTDE parameter `folga_z`).

---

## 4. RTDE Variable Map & State Machine

### 4.1 RTDE Inputs (Python $\rightarrow$ URSim)

| RTDE Variable / Register | Type | URScript Symbol | Range / Semantics |
| :--- | :---: | :--- | :--- |
| `input_int_register_24` | `INT32` | `cmd` | `0=NOP`, `1=START/RESUME`, `2=PAUSE`, `3=STOP`, `4=APPLY_RECIPE`, `5=RESET`, `6=SHUTDOWN` |
| `input_int_register_25` | `INT32` | `g_recipe_id` | Recipe ID (`1..99`) |
| `input_int_register_26` | `INT32` | `g_qtd_x` | Boxes along X (`1..10`) |
| `input_int_register_27` | `INT32` | `g_qtd_y` | Boxes along Y (`1..10`) |
| `input_int_register_28` | `INT32` | `g_qtd_z` | Vertical layers along Z (`1..10`) |
| `input_int_register_29` | `INT32` | `g_modo_espacamento` | `0=Auto-border`, `1=Fixed pitch` |
| `input_int_register_30` | `INT32` | `g_alternar_camada` | `0=Linear`, `1=Serpentine + 90° interlocking` |
| `input_double_register_24` | `DOUBLE` | `g_vel_j` | Joint speed `movej` (`0.05..1.50 rad/s`) — **live** |
| `input_double_register_25` | `DOUBLE` | `g_acc_j` | Joint acceleration `movej` (`0.10..2.00 rad/s²`) — **live** |
| `input_double_register_26` | `DOUBLE` | `g_vel_l` | Linear speed `movel` (`0.03..0.50 m/s`) — **live** |
| `input_double_register_27` | `DOUBLE` | `g_acc_l` | Linear acceleration `movel` (`0.10..1.50 m/s²`) — **live** |
| `input_double_register_28` | `DOUBLE` | `g_folga_z` | Vertical approach clearance (`0.01..0.20 m`) — **live** |
| `input_double_register_29` | `DOUBLE` | `g_tempo_vacuo` | Vacuum dwell time (`0.05..3.00 s`) — **live** |
| `input_double_register_30` | `DOUBLE` | `g_altura_caixa` | Layer height increment (`0.01..0.25 m`) |
| `input_double_register_31` | `DOUBLE` | `g_passo_x` | Fixed X pitch (`0.01..0.40 m`, mode `1`) |
| `input_double_register_32` | `DOUBLE` | `g_passo_y` | Fixed Y pitch (`0.01..0.40 m`, mode `1`) |
| `speed_slider_mask` / `speed_slider_fraction` | `UINT32` / `DOUBLE` | Native UR | Global speed scale (`mask=1`, `0.10..1.00`) — **live** |

### 4.2 RTDE Outputs (URSim $\rightarrow$ Python)

| RTDE Variable / Register | Type | Telemetry Field | Semantics / Unit |
| :--- | :---: | :--- | :--- |
| `output_int_register_24` | `INT32` | `g_state` | `0=IDLE`, `1=RUNNING`, `2=PAUSED`, `3=COMPLETED`, `4=ERROR_SAFETY`, `5=STOPPED` |
| `output_int_register_25` | `INT32` | `g_recipe_id` | Active recipe ID confirmation |
| `output_int_register_26` | `INT32` | `g_current_box` | Completed box counter |
| `output_int_register_27` | `INT32` | `g_total_boxes` | Total boxes in recipe (`qtd_x * qtd_y * qtd_z`) |
| `output_int_register_28..30` | `INT32` | `g_current_i/j/k` | Active box indices `(i, j, k)` |
| `output_int_register_31` | `INT32` | `g_vacuum_active` | Vacuum gripper digital output `DO[0]` (`0=OFF`, `1=ON`) |
| `output_int_register_32` | `INT32` | `g_heartbeat` | Incremental RTDE thread counter (liveness check) |
| `output_double_register_24` | `DOUBLE` | `g_last_cycle_s` | Last box cycle duration [s] |
| `output_double_register_25` | `DOUBLE` | `g_vel_l` | Applied linear velocity echo [m/s] |
| `output_double_register_26` | `DOUBLE` | `g_folga_z` | Applied vertical clearance echo [m] |
| `timestamp`, `actual_TCP_pose`, `speed_scaling`, `target_speed_fraction`, `runtime_state` | Native | UR Controller | Global robot telemetry (25 Hz client stream) |

---

## 5. Validation Results, Telemetry Plots & Video

The complete system was validated across three progressive test stages inside `ursim_ur10` (`127.0.0.1`):

| Stage / Test | Configuration | Observed Evidence |
| :--- | :--- | :--- |
| **1. RTDE Handshake** (`scripts/test_rtde_handshake.py`) | Live update of recipe (`7 → 12`), `vel_l` (`0.250 → 0.350 m/s`), and `folga_z` (`0.060 → 0.080 m`) | Exact GP output echo, continuous heartbeat increment (`4 → 15`), and clean shutdown to `STOPPED`. |
| **2. Automated Cycle** (`scripts/test_palletizer_cycle.py`) | Recipe #1 (`2×2×2`, 8 boxes, Auto-border, Serpentine + 90°) with `PAUSE`/`RESUME` at box 2 and live boost at box 4 | `8/8` boxes placed (`COMPLETED`, `heartbeat=11897`), clean `RUNNING → PAUSED → RUNNING` transition, live update of `vel_l` (`0.220 → 0.350 m/s`), `folga_z` (`0.050 → 0.080 m`), and slider (`100% → 85%`). |
| **3. Interactive Supervisor + CSV** (`main.py --log`) | Recipe #3 (`3×2×2`, 12 boxes, Fixed pitch `100×110 mm`, Serpentine + 90°) + live CLI commands | Recipe switched without restarting URScript, live update of `folga_z` (`0.060 → 0.080 m`) and slider (`100% → 90%`), clean pause/resume, 90° interlocking confirmed on Layer 2, full telemetry saved in `data/palletizer_20261205_155759.csv`. |

### 5.1 Telemetry Analysis Plots

The 300 DPI plots generated by `uv run python scripts/plot_telemetry.py` verify the Cartesian pick-and-place trajectory, vacuum actuation (`DO[0]`), live RTDE parameter changes, cycle duration stability, and 125 Hz thread integrity:

![Figure 1 — 3D TCP Trajectory and XY Projection](figures/fig1_tcp_trajectory_3d.png)

![Figure 2 — Z(t), Live RTDE Parameters and State Machine](figures/fig2_realtime_parameters_states.png)

![Figure 3 — Cycle Time per Box and RTDE Heartbeat Integrity](figures/fig3_cycle_times_heartbeat.png)

### 5.2 Simulation Video

[![Watch URSim Validation Video](media/palletizer_preview.png)](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/validation.html)

* **Embedded player:** [Watch directly on the Sphinx Validation & Demo Page](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/validation.html).

---

## 6. Quick Execution Instructions

1. **Start the UR10 CB3 simulator container:**
   ```bash
   docker start ursim_ur10   # or docker run as detailed in README.md
   ```
   Open `http://localhost:6080/vnc.html`, click **ON → Start** until **Normal (green)**, and open the **Move** tab.

2. **Sync the Python environment with `uv`:**
   ```bash
   uv sync
   ```

3. **Launch the external RTDE supervisor with CSV logging:**
   ```bash
   uv run main.py --host 127.0.0.1 --log
   ```
   *(Pass `--no-upload` when executing `palletizer.urp` directly from Polyscope.)*

4. **Regenerate telemetry figures from the latest CSV log:**
   ```bash
   uv run python scripts/plot_telemetry.py
   ```
