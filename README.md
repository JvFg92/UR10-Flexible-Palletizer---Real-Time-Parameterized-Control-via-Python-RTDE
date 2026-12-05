# UR10 Flexible Palletizer — Real-Time Parameterized Control via Python RTDE

[![Sphinx Docs](https://img.shields.io/badge/docs-Sphinx%20GitHub%20Pages-blue)](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/)
[![Technical Report](https://img.shields.io/badge/report-REPORT.md-green)](REPORT.md)
[![Protocol](https://img.shields.io/badge/protocol-RTDE%20v2%20(TCP%2030004)-informational)](REPORT.md#2-communication-protocol-rtde-v2)
[![Robot](https://img.shields.io/badge/URSim-UR10%20CB3-orange)](https://hub.docker.com/r/universalrobots/ursim_cb3)
[![Python](https://img.shields.io/badge/managed%20by-uv%20%7C%20Python%203.10%2B-purple)](pyproject.toml)

Complete **flexible and parameterized industrial palletizing** application developed and validated in **URSim (Universal Robots UR10 CB3 / Polyscope 3.15)**. Dynamic multi-layer trajectory computation runs natively in **URScript** from generic reference poses, while an external **Python** supervisor (managed with `uv`) selects recipes and tunes operational parameters in real time over **RTDE v2** (TCP port `30004`).

* **[Browse the Sphinx Documentation & Embedded Video (GitHub Pages)](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/)**
* **[Read the Synthetic Technical Report (`REPORT.md`)](REPORT.md)**
* **[View the Parameterized URScript (`urscript/palletizer.script`)](urscript/palletizer.script)**

---

## Video Demonstration (URSim + Real-Time RTDE)

[![Watch UR10 Palletizer Simulation in URSim](media/palletizer_preview.png)](media/palletizer_demo.mp4)

> **[Open / download full video (`media/palletizer_demo.mp4`)](media/palletizer_demo.mp4)** — live validation of **Recipe #3** (`3×2×2`, fixed pitch `100×110 mm`, serpentine sweep + 90° interlocking rotation on Layer 2), showcasing real-time updates to `folga_z` (`0.060 → 0.080 m`), `speed_slider` (`100% → 90%`), and `PAUSE` / `RESUME` commands from the Python CLI.  
> *(An embedded HTML5 video player is also available on the [Sphinx Validation & Demo Page](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/validation.html).)*

---

## System Architecture

```text
+-------------------------------------------------------------------------+
|                  External Application — Python 3.10+ (uv)               |
|                                                                         |
|  [main.py / cli.py]    ---> Interactive CLI (recipes, set, pause/stop)  |
|         |                                                               |
|  [supervisor.py]       ---> Command state machine, recipes & bounds     |
|         +---> [recipes.py]      (Recipe catalog + safe clamping bounds) |
|         +---> [csv_logger.py]   (Continuous telemetry to data/*.csv)    |
|         +---> [rtde_client.py]  (Pure Python RTDE v2 + upload :30002)   |
+-------------------------------------------------------------------------+
                 ^                                       |
  output GP 24-32|         RTDE v2 — TCP :30004          | input GP 24-32
  TCP pose,      |         (25–125 Hz bidirectional)     | + speed_slider
  speed_scaling  |                                       v
+-------------------------------------------------------------------------+
|              Docker Container: universalrobots/ursim_cb3                |
|                  UR10 CB3 — Polyscope 3.15 (noVNC :6080)                |
|                                                                         |
|  [palletizer.script / palletizer.urp]                                   |
|   ├── RTDE Thread (125 Hz): reads commands/params & publishes telemetry |
|   ├── Dynamic Vector Planner: target pose (i, j, k) + 90° interlocking  |
|   └── Safety Layer: is_within_safety_limits() + vacuum gripper DO[0]    |
+-------------------------------------------------------------------------+
```

### Key Features

* **Dynamic trajectory calculation from generic poses:** eliminates point-by-point teaching; every box pose $(i, j, k)$ is derived from `borda_origem`, `borda_eixo_x`, `borda_eixo_y`, and `caixa_0_pos` (with optional Freedrive teaching via `get_tcp()`).
* **Dual geometric spacing modes:**
  * `mode = 0` (**Auto-border**): evenly distributes the `qtd_x × qtd_y` grid across the taught pallet corners.
  * `mode = 1` (**Fixed pitch**): projects physical spacings `(passo_x, passo_y)` [m] along the pallet's unit basis vectors.
* **Multi-layer stacking with structural interlocking:** vertical layer offset via `altura_caixa`, optional serpentine sweep, and automatic $+90^\circ$ TCP rotation on odd layers using `pose_trans()`.
* **Live runtime parameter tuning (no cycle stop):** on-the-fly updates to `vel_j`, `acc_j`, `vel_l`, `acc_l`, `folga_z`, `tempo_vacuo`, and `speed_slider_fraction`, plus `PAUSE` / `RESUME` / `STOP` / `RESET`.
* **Zero C++ driver conflicts:** pure-Python binary RTDE v2 client (`socket` + `struct`) operating exclusively on **GP registers `24–32`** (conflict-free range on CB3 controllers).

---

## Telemetry Results & Figures

The figures below are generated directly from real URSim telemetry logs (`data/palletizer_*.csv`) via `scripts/plot_telemetry.py`:

### 1. 3D Cartesian TCP Trajectory & Top-Down (X, Y) Projection
![3D TCP Trajectory and XY Projection](figures/fig1_tcp_trajectory_3d.png)

### 2. Real-Time RTDE Parameter Updates, Vacuum State & State Machine
![Real-Time RTDE Parameters and State Machine](figures/fig2_realtime_parameters_states.png)

### 3. Pick-and-Place Cycle Time per Box & RTDE Heartbeat Integrity
![Cycle Times per Box and RTDE Heartbeat](figures/fig3_cycle_times_heartbeat.png)

---

## Repository Structure

```text
ur10-palletizer-rtde/
├── .github/workflows/docs.yml      # CI/CD: builds Sphinx with uv and deploys to GitHub Pages
├── pyproject.toml                  # Project metadata, runtime & dev dependencies (uv)
├── uv.lock                         # Lockfile for reproducible environments
├── README.md                       # Project overview, video, plots, and execution guide
├── REPORT.md                       # Synthetic Technical Report (protocol, RTDE map, validation)
├── main.py                         # External application entry point (RTDE CLI)
├── urscript/
│   ├── palletizer.script           # Complete parameterized URScript logic
│   ├── palletizer.urp              # URSim program referencing palletizer.script
│   └── test_handshake.script       # Minimal RTDE channel verification script
├── src/ur10_palletizer/
│   ├── __init__.py
│   ├── registers.py                # GP 24-32 register map, Command & PalletizerState enums
│   ├── rtde_client.py              # Pure Python RTDE v2 client (:30004) + URScript upload (:30002)
│   ├── recipes.py                  # PalletRecipe dataclass, safe bounds & default catalog
│   ├── supervisor.py               # RTDE orchestration, commands, runtime tuning & safe stop
│   ├── cli.py                      # Interactive terminal interface
│   └── csv_logger.py               # Asynchronous CSV telemetry logger
├── scripts/
│   ├── test_rtde_handshake.py      # Phase 2 test: bidirectional RTDE handshake
│   ├── test_palletizer_cycle.py    # Phase 3 test: automated 2x2x2 cycle + pause/live boost
│   └── plot_telemetry.py           # 300 DPI telemetry plotting script from data/*.csv
├── data/                           # Real CSV telemetry recorded during URSim tests
├── figures/                        # High-resolution plots generated by plot_telemetry.py
├── media/                          # Simulation demo video and thumbnail preview
└── docs/                           # Sphinx documentation source
    └── source/
        ├── conf.py
        ├── index.rst
        ├── validation.rst
        └── api.rst
```

---

## Pre-Configured Recipe Catalog

| ID | Name | Grid `(X×Y×Z)` | Boxes | Spacing Mode | Pattern | `vel_l` [m/s] | `folga_z` [m] |
| :-: | :--- | :---: | :---: | :--- | :--- | :---: | :---: |
| `1` | `multicamada_2x2x2` | `2×2×2` | 8 | Auto-border (`0`) | Serpentine + 90° | `0.22` | `0.050` |
| `2` | `base_4x4x1` | `4×4×1` | 16 | Auto-border (`0`) | Linear | `0.15` | `0.050` |
| `3` | `passo_fixo_3x2x2` | `3×2×2` | 12 | Fixed pitch `100×110 mm` (`1`) | Serpentine + 90° | `0.28` | `0.060` |
| `4` | `alta_velocidade_3x3x2` | `3×3×2` | 18 | Auto-border (`0`) | Serpentine + 90° | `0.35` | `0.040` |

> Arbitrary custom recipes can also be created at runtime using the `custom` command in the CLI.

---

## Step-by-Step Setup & Execution

### 1. Launch URSim (UR10 CB3) via Docker

```bash
mkdir -p ~/projetos_ur

docker run -d \
  --name ursim_ur10 \
  -e ROBOT_MODEL=UR10 \
  -p 5900:5900 \
  -p 6080:6080 \
  -p 29999:29999 \
  -p 30001:30001 \
  -p 30002:30002 \
  -p 30003:30003 \
  -p 30004:30004 \
  -v ~/projetos_ur:/ursim/programs \
  universalrobots/ursim_cb3
```

Open `http://localhost:6080/vnc.html`, initialize the robot (**ON → Start**) until status turns **Normal (green)**, and switch to the **Move** tab to watch the 3D manipulator.

### 2. Clone and Sync the Environment with `uv`

```bash
git clone [https://github.com/JvFg92/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE.git](https://github.com/JvFg92/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE.git)
cd UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE
uv sync
```

### 3. Run the External RTDE Supervisor

```bash
# Default mode: uploads urscript/palletizer.script via port 30002 and starts RTDE CLI
uv run main.py --host 127.0.0.1 --log

# Polyscope .urp mode (when palletizer.urp is already running in URSim):
uv run main.py --host 127.0.0.1 --no-upload --log
```

### 4. Interactive CLI Commands (`ur10-palletizer>`)

| Command | Action |
| :--- | :--- |
| `recipes` | Lists all available recipes in the catalog |
| `load <id>` | Selects and loads a recipe into URScript (e.g., `load 3`) |
| `custom` | Interactively creates and uploads a custom recipe |
| `start` / `pause` / `stop` / `reset` | Controls the palletizer state machine |
| `set <param> <value>` | Live runtime tuning (`vel_j`, `acc_j`, `vel_l`, `acc_l`, `folga_z`, `tempo_vacuo`, `slider`) |
| `status` | Prints full real-time telemetry snapshot (state, box progress, vacuum, TCP, heartbeat) |
| `watch` | Streams live telemetry (`Ctrl+C` returns to prompt without stopping the robot) |
| `log on` / `log off` | Starts or stops CSV logging to `data/palletizer_*.csv` |
| `quit` | Sends safe `STOP` + `SHUTDOWN` and cleanly closes the RTDE session |

### 5. Automated Validation & Telemetry Plots

```bash
# Bidirectional RTDE handshake test (GP registers 24-32)
uv run python scripts/test_rtde_handshake.py --host 127.0.0.1

# Automated 2x2x2 cycle + pause/resume + live vel_l/folga_z/slider updates
uv run python scripts/test_palletizer_cycle.py --host 127.0.0.1

# Regenerate 300 DPI telemetry figures from the latest CSV in data/
uv run python scripts/plot_telemetry.py
```

---

## Creating the Polyscope `.urp` Program

1. Copy `urscript/palletizer.script` to the container's shared volume:
   ```bash
   cp urscript/palletizer.script ~/projetos_ur/palletizer.script
   ```
2. In Polyscope (`http://localhost:6080/vnc.html`), navigate to **Program Robot → Empty Program → Structure → Advanced → Script → File** and select `/ursim/programs/palletizer.script`.
3. Save the program as **`palletizer.urp`**, press **Play**, and connect the Python supervisor using `--no-upload`.

---

## Sphinx Documentation (Online & Local Build)

* **Online Portal (GitHub Pages):** [https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/](https://jvfg92.github.io/UR10-Flexible-Palletizer---Real-Time-Parameterized-Control-via-Python-RTDE/)

To build and preview the Sphinx HTML site locally:

```bash
uv run sphinx-build -b html docs/source docs/build/html
uv run python -m http.server 8000 --directory docs/build/html
```
