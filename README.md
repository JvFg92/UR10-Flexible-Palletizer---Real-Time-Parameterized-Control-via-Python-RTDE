# UR10 Flexible Palletizer — Real-Time Parameterized Control via Python RTDE

[![Technical Report](https://img.shields.io/badge/report-REPORT.md-green)](REPORT.md)
[![Protocol](https://img.shields.io/badge/protocol-RTDE%20v2%20(TCP%2030004)-blue)](REPORT.md#2-protocolo-de-comunicação-escolhido-rtde-v2)
[![Robot](https://img.shields.io/badge/URSim-UR10%20CB3-orange)](https://hub.docker.com/r/universalrobots/ursim_cb3)
[![Python](https://img.shields.io/badge/managed%20by-uv%20%7C%20Python%203.10%2B-purple)](pyproject.toml)

Aplicação completa de **paletização industrial flexível e parametrizada** desenvolvida e validada no **URSim (Universal Robots UR10 CB3 / Polyscope 3.15)**. O cálculo dinâmico de trajetórias multicamada é executado em **URScript** a partir de pontos genéricos de referência, enquanto uma aplicação externa em **Python** (gerenciada com `uv`) seleciona receitas e ajusta parâmetros operacionais em tempo real via protocolo **RTDE v2** (porta TCP `30004`).

* **[Ler o Relatório Técnico Sintético (`REPORT.md`)](REPORT.md)**
* **[Código URScript Parametrizado (`urscript/palletizer.script`)](urscript/palletizer.script)**
* **Documentação da API (Sphinx):** build local em `docs/build/html/index.html`

---

## Arquitetura do Sistema

```text
+-------------------------------------------------------------------------+
|                  Aplicação Externa — Python 3.10+ (uv)                  |
|                                                                         |
|  [main.py / cli.py]    ---> CLI interativa (receitas, set, pause/stop)  |
|         |                                                               |
|  [supervisor.py]       ---> Máquina de comandos, receitas & validações  |
|         +---> [recipes.py]      (Catálogo de receitas + bounds seguros) |
|         +---> [csv_logger.py]   (Telemetria contínua em data/*.csv)     |
|         +---> [rtde_client.py]  (Cliente RTDE v2 puro + upload :30002)  |
+-------------------------------------------------------------------------+
                 ^                                       |
  output GP 24-32|         RTDE v2 — TCP :30004          | input GP 24-32
  TCP pose,      |         (25–125 Hz bidirecional)      | + speed_slider
  speed_scaling  |                                       v
+-------------------------------------------------------------------------+
|              Container Docker: universalrobots/ursim_cb3                |
|                  UR10 CB3 — Polyscope 3.15 (noVNC :6080)                |
|                                                                         |
|  [palletizer.script / palletizer.urp]                                   |
|   ├── Thread RTDE (125 Hz): lê comandos/parâmetros e publica telemetria |
|   ├── Cálculo Vetorial Dinâmico: pose alvo (i, j, k) + amarração 90°    |
|   └── Segurança: is_within_safety_limits() + controle da ventosa DO[0]  |
+-------------------------------------------------------------------------+
```

### Principais Funcionalidades

* **Cálculo dinâmico por pontos genéricos:** dispensa o ensino caixa a caixa; todas as poses $(i, j, k)$ são derivadas de `borda_origem`, `borda_eixo_x`, `borda_eixo_y` e `caixa_0_pos` (com suporte opcional a ensino guiado via Freedrive `get_tcp()`).
* **Dois modos geométricos de distribuição:**
  * `modo = 0` (**Auto-bordas**): distribui automaticamente a grade `qtd_x × qtd_y` entre os cantos do palete.
  * `modo = 1` (**Passo fixo**): projeta os espaçamentos físicos `(passo_x, passo_y)` [m] sobre os vetores unitários do palete.
* **Multicamadas com amarração estrutural:** empilhamento em $Z$ por `altura_caixa`, padrão serpentina opcional e rotação automática de $+90^\circ$ no TCP nas camadas ímpares via `pose_trans()`.
* **Ajuste operacional em tempo real (sem interromper o ciclo):** alteração instantânea de `vel_j`, `acc_j`, `vel_l`, `acc_l`, `folga_z`, `tempo_vacuo` e `speed_slider_fraction`, além de `PAUSE` / `RESUME` / `STOP` / `RESET`.
* **Zero dependências C++ externas:** cliente RTDE v2 binário implementado em Python puro (`socket` + `struct`) usando exclusivamente os registradores **GP `24–32`** (livres de conflitos com Fieldbus no CB3).

---

## Estrutura do Repositório

```text
ur10-palletizer-rtde/
├── pyproject.toml                  # Configuração do projeto e grupos de dependências (uv)
├── uv.lock                         # Lockfile para reprodutibilidade exata
├── README.md                       # Visão geral e guia de reprodução (este arquivo)
├── REPORT.md                       # Relatório Técnico Sintético (protocolo, mapa RTDE e validação)
├── main.py                         # Ponto de entrada da aplicação externa (CLI RTDE)
├── urscript/
│   ├── palletizer.script           # Lógica parametrizada completa em URScript
│   ├── palletizer.urp              # Programa URSim (salvo no Polyscope referenciando o .script)
│   └── test_handshake.script       # Script mínimo de validação do canal RTDE
├── src/ur10_palletizer/
│   ├── __init__.py
│   ├── registers.py                # Mapa de registradores GP 24-32, Command e PalletizerState
│   ├── rtde_client.py              # Cliente RTDE v2 puro (TCP 30004) + envio URScript (30002)
│   ├── recipes.py                  # Dataclass PalletRecipe, limites seguros e catálogo padrão
│   ├── supervisor.py               # Orquestração RTDE, comandos, runtime params e parada segura
│   ├── cli.py                      # Interface interativa de linha de comando
│   └── csv_logger.py               # Gravador assíncrono de telemetria em CSV
├── scripts/
│   ├── test_rtde_handshake.py      # Validação da Fase 2 (handshake bidirecional RTDE)
│   └── test_palletizer_cycle.py    # Validação automatizada da Fase 3 (ciclo 2x2x2 + pause/boost)
├── data/                           # Logs CSV coletados durante as validações no URSim
└── docs/                           # Documentação técnica em Sphinx
    └── source/
        ├── conf.py
        ├── index.rst
        └── api.rst
```

---

## Catálogo de Receitas Pré-Configuradas

| ID | Nome | Grade `(X×Y×Z)` | Caixas | Modo Geométrico | Padrão | `vel_l` [m/s] | `folga_z` [m] |
| :-: | :--- | :---: | :---: | :--- | :--- | :---: | :---: |
| `1` | `multicamada_2x2x2` | `2×2×2` | 8 | Auto-bordas (`0`) | Serpentina + 90° | `0.22` | `0.050` |
| `2` | `base_4x4x1` | `4×4×1` | 16 | Auto-bordas (`0`) | Linear | `0.15` | `0.050` |
| `3` | `passo_fixo_3x2x2` | `3×2×2` | 12 | Passo fixo `100×110 mm` (`1`) | Serpentina + 90° | `0.28` | `0.060` |
| `4` | `alta_velocidade_3x3x2` | `3×3×2` | 18 | Auto-bordas (`0`) | Serpentina + 90° | `0.35` | `0.040` |

> Também é possível criar receitas arbitrárias em tempo de execução pelo comando `custom` na CLI.

---

## Pré-Requisitos e Execução Passo a Passo

### 1. Subir o URSim (UR10 CB3) no Docker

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

1. Acesse `http://localhost:6080/vnc.html`.
2. Inicialize o robô (**ON → Start**) até o indicador ficar **Normal (verde)**.
3. Abra a aba **Move** para acompanhar o manipulador UR10 em 3D.

### 2. Sincronizar o Repositório com `uv`

```bash
git clone <URL-DO-SEU-REPOSITORIO>
cd ur10-palletizer-rtde
uv sync
```

### 3. Executar a Aplicação Externa (Supervisor RTDE)

* **Modo padrão** (envia automaticamente `urscript/palletizer.script` pela porta `30002` e conecta ao RTDE na `30004`):

  ```bash
  uv run main.py --host 127.0.0.1 --log
  ```

* **Modo Polyscope `.urp`** (quando o programa `palletizer.urp` já foi iniciado manualmente no Polyscope):

  ```bash
  uv run main.py --host 127.0.0.1 --no-upload --log
  ```

### 4. Comandos Interativos da CLI (`ur10-palletizer>`)

| Comando | Ação |
| :--- | :--- |
| `recipes` | Lista o catálogo de receitas disponíveis |
| `load <id>` | Carrega uma receita do catálogo no URScript (ex.: `load 3`) |
| `custom` | Cria e envia uma receita personalizada interativamente |
| `start` / `pause` / `stop` / `reset` | Controla a máquina de estados da paletização |
| `set <param> <valor>` | Ajusta em tempo real (`vel_j`, `acc_j`, `vel_l`, `acc_l`, `folga_z`, `tempo_vacuo`, `slider`) |
| `status` | Exibe telemetria completa atual (estado, progresso, ventosa, TCP, heartbeat) |
| `watch` | Monitoramento contínuo ao vivo (`Ctrl+C` retorna ao prompt sem parar o robô) |
| `log on` / `log off` | Inicia ou encerra a gravação em `data/palletizer_*.csv` |
| `quit` | Encerra com parada segura (`STOP` + `SHUTDOWN`) e fecha a sessão RTDE |

### 5. Scripts de Validação Automatizada

```bash
# Validação do handshake bidirecional RTDE (registradores GP 24-32)
uv run python scripts/test_rtde_handshake.py --host 127.0.0.1

# Validação completa de ciclo 2x2x2 + pause/resume + ajuste ao vivo de vel_l/folga_z/slider
uv run python scripts/test_palletizer_cycle.py --host 127.0.0.1
```

---

## Gerando e Executando o Programa `.urp` no Polyscope

1. Copie `urscript/palletizer.script` para o volume compartilhado do container:
   ```bash
   cp urscript/palletizer.script ~/projetos_ur/palletizer.script
   ```
2. No Polyscope (`http://localhost:6080/vnc.html`), acesse **Program Robot → Empty Program**.
3. Em **Structure → Advanced → Script**, selecione **File**, escolha `/ursim/programs/palletizer.script` e salve o programa como **`palletizer.urp`**.
4. Inicie o programa pelo botão **Play** no Polyscope e conecte o supervisor Python com `--no-upload`.

---

## Documentação da API (Sphinx)

```bash
uv run sphinx-build -b html docs/source docs/build/html
uv run python -m http.server 8000 --directory docs/build/html
```

Acesse `http://localhost:8000` no navegador para consultar a referência de módulos e docstrings.
