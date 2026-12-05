# Relatório Técnico Sintético — Paletização Flexível e Parametrizada no UR10 via RTDE

**Plataforma:** Universal Robots UR10 (CB3 / Polyscope 3.15) · URSim em Docker  
**Protocolo de Comunicação:** RTDE v2 (TCP `30004`) + Secondary Interface (TCP `30002` opcional)  
**Linguagens / Ferramentas:** URScript (`.script` / `.urp`) e Python 3.10+ (`uv`)

---

## 1. Objetivo e Visão Geral da Solução

Este trabalho desenvolve e valida no URSim uma célula de **paletização flexível e parametrizada** capaz de montar diferentes padrões multicamada sem reprogramação manual ponto a ponto. A arquitetura divide responsabilidades em duas camadas desacopladas:

1. **Controlador do Robô (`urscript/palletizer.script` / `palletizer.urp`):** executa o cálculo dinâmico das trajetórias a partir de pontos genéricos de referência, verifica segurança cinemática antes de cada movimento (`is_within_safety_limits`), aciona a ventosa (`set_tool_digital_out(0, True/False)`) e mantém uma thread dedicada a 125 Hz sincronizada com o RTDE.
2. **Supervisor Externo (`src/ur10_palletizer/` + `main.py`):** seleciona ou cria receitas de paletização, envia comandos de ciclo (`START`, `PAUSE`, `STOP`, `APPLY_RECIPE`, `RESET`), ajusta parâmetros operacionais em tempo real durante a execução e registra telemetria em CSV (`data/*.csv`).

---

## 2. Protocolo de Comunicação Escolhido: RTDE v2

Optou-se pelo protocolo **RTDE (Real-Time Data Exchange, v2)** sobre TCP na porta `30004` em vez de Socket TCP/IP genérico pelas seguintes razões técnicas:

* **Determinismo e baixa latência:** o RTDE sincroniza registradores diretamente com o ciclo real do controlador (até 125 Hz no CB3) sem bloqueios de parsing textual ou necessidade de gerenciar reconexões/framing manual dentro do URScript.
* **Ajuste em tempo real sem interromper o movimento:** variáveis operacionais (velocidades, acelerações, folga vertical, tempo de vácuo e `speed_slider_fraction`) são lidas pela thread URScript em paralelo ao planejamento de trajetória.
* **Isolamento de rede no Docker:** utiliza a porta `30004` já exposta em `127.0.0.1` no container `universalrobots/ursim_cb3`, sem exigir roteamento reverso do container para o host.
* **Faixa segura de registradores:** emprega exclusivamente registradores de propósito geral **GP `24–32`** (dentro da faixa `24–47`), evitando qualquer conflito com interfaces Fieldbus internas (GP `0–23`).

Para evitar conflito de propriedade exclusiva de registradores (típico quando se usa `RTDEControlInterface` de bibliotecas que assumem o controle completo do robô), foi implementado um **cliente RTDE v2 binário próprio em Python puro** (`src/ur10_palletizer/rtde_client.py`), garantindo compatibilidade direta com o URScript executando no URSim.

---

## 3. Cálculo Dinâmico de Trajetórias por Pontos Genéricos

A lógica evolui o script base `paletizer.txt` utilizando um conjunto mínimo de poses genéricas: `home`, `ponto_caixa`, `palet_start`, `borda_origem`, `borda_eixo_x`, `borda_eixo_y` e `caixa_0_pos` (com flag `MODO_ENSINO_MANUAL` permitindo reensino via Freedrive `get_tcp()`).

Definindo os vetores diretores do palete no plano $XY$:

$$\mathbf{v} = \text{borda\_eixo\_x}_{xy} - \text{borda\_origem}_{xy}, \qquad \mathbf{u} = \text{borda\_eixo\_y}_{xy} - \text{borda\_origem}_{xy}$$

Os vetores de passo $(\Delta\mathbf{p}_x, \Delta\mathbf{p}_y)$ são calculados conforme o modo selecionado na receita:

* **Modo `0` (Auto-bordas):** distribui $N_x \times N_y$ caixas exatamente entre os cantos do palete:
  $$\Delta\mathbf{p}_x = \frac{\mathbf{v}}{\max(1,\, N_x - 1)}, \qquad \Delta\mathbf{p}_y = \frac{\mathbf{u}}{\max(1,\, N_y - 1)}$$
* **Modo `1` (Passo fixo):** projeta espaçamentos físicos $(d_x, d_y)$ ao longo dos eixos normalizados do palete:
  $$\Delta\mathbf{p}_x = d_x \frac{\mathbf{v}}{\Vert{}\mathbf{v}\Vert{}}, \qquad \Delta\mathbf{p}_y = d_y \frac{\mathbf{u}}{\Vert{}\mathbf{u}\Vert{}}$$

Para cada caixa $(i, j, k)$, com $i \in [0, N_x-1]$, $j \in [0, N_y-1]$ e camada $k \in [0, N_z-1]$, a pose alvo e a aproximação vertical são dadas por:

$$\mathbf{p}_{\text{alvo}}(i,j,k) = \mathbf{p}_{\text{caixa\_0}} + i\,\Delta\mathbf{p}_x + j\,\Delta\mathbf{p}_y + k\,h_{\text{caixa}}\,\hat{\mathbf{z}}, \qquad T_{\text{final}} = \operatorname{pose\_trans}\!\big(T_{\text{alvo}},\, R_z(\theta_k)\big)$$

onde $\theta_k = \pi/2$ nas camadas ímpares quando `alternar_camada = 1` (amarração estrutural + varredura serpentina), e a pose de aproximação/recuo é atualizada dinamicamente como $z_{\text{topo}} = z_{\text{alvo}} + \text{folga\_z}$.

---

## 4. Mapa de Variáveis RTDE e Máquina de Estados

### 4.1 Entradas RTDE (Python $\rightarrow$ URSim)

| Variável / Registrador RTDE | Tipo | Símbolo no URScript | Faixa / Semântica |
| :--- | :---: | :--- | :--- |
| `input_int_register_24` | `INT32` | `cmd` | `0=NOP`, `1=START/RESUME`, `2=PAUSE`, `3=STOP`, `4=APPLY_RECIPE`, `5=RESET`, `6=SHUTDOWN` |
| `input_int_register_25` | `INT32` | `g_recipe_id` | ID da receita (`1..99`) |
| `input_int_register_26` | `INT32` | `g_qtd_x` | Caixas no eixo X (`1..10`) |
| `input_int_register_27` | `INT32` | `g_qtd_y` | Caixas no eixo Y (`1..10`) |
| `input_int_register_28` | `INT32` | `g_qtd_z` | Camadas verticais em Z (`1..10`) |
| `input_int_register_29` | `INT32` | `g_modo_espacamento` | `0=Auto-bordas`, `1=Passo fixo` |
| `input_int_register_30` | `INT32` | `g_alternar_camada` | `0=Linear`, `1=Serpentina + rotação 90°` |
| `input_double_register_24` | `DOUBLE` | `g_vel_j` | Velocidade articular `movej` (`0.05..1.50 rad/s`) — **tempo real** |
| `input_double_register_25` | `DOUBLE` | `g_acc_j` | Aceleração articular `movej` (`0.10..2.00 rad/s²`) — **tempo real** |
| `input_double_register_26` | `DOUBLE` | `g_vel_l` | Velocidade linear `movel` (`0.03..0.50 m/s`) — **tempo real** |
| `input_double_register_27` | `DOUBLE` | `g_acc_l` | Aceleração linear `movel` (`0.10..1.50 m/s²`) — **tempo real** |
| `input_double_register_28` | `DOUBLE` | `g_folga_z` | Folga vertical de aproximação (`0.01..0.20 m`) — **tempo real** |
| `input_double_register_29` | `DOUBLE` | `g_tempo_vacuo` | Tempo de estabilização da ventosa (`0.05..3.00 s`) — **tempo real** |
| `input_double_register_30` | `DOUBLE` | `g_altura_caixa` | Incremento de altura por camada (`0.01..0.25 m`) |
| `input_double_register_31` | `DOUBLE` | `g_passo_x` | Passo físico em X (`0.01..0.40 m`, modo `1`) |
| `input_double_register_32` | `DOUBLE` | `g_passo_y` | Passo físico em Y (`0.01..0.40 m`, modo `1`) |
| `speed_slider_mask` / `speed_slider_fraction` | `UINT32` / `DOUBLE` | Nativo UR | Escala global de velocidade (`mask=1`, `0.10..1.00`) — **tempo real** |

### 4.2 Saídas RTDE (URSim $\rightarrow$ Python)

| Variável / Registrador RTDE | Tipo | Telemetria | Semântica / Unidade |
| :--- | :---: | :--- | :--- |
| `output_int_register_24` | `INT32` | `g_state` | `0=IDLE`, `1=RUNNING`, `2=PAUSED`, `3=COMPLETED`, `4=ERROR_SAFETY`, `5=STOPPED` |
| `output_int_register_25` | `INT32` | `g_recipe_id` | Confirmação do ID da receita ativa |
| `output_int_register_26` | `INT32` | `g_current_box` | Quantidade de caixas já depositadas |
| `output_int_register_27` | `INT32` | `g_total_boxes` | Total da receita (`qtd_x * qtd_y * qtd_z`) |
| `output_int_register_28..30` | `INT32` | `g_current_i/j/k` | Índices da caixa em execução |
| `output_int_register_31` | `INT32` | `g_vacuum_active` | Estado da saída digital da ventosa `DO[0]` (`0=OFF`, `1=ON`) |
| `output_int_register_32` | `INT32` | `g_heartbeat` | Contador incremental da thread RTDE (prova de vida) |
| `output_double_register_24` | `DOUBLE` | `g_last_cycle_s` | Duração da última caixa depositada [s] |
| `output_double_register_25` | `DOUBLE` | `g_vel_l` | Eco da velocidade linear aplicada [m/s] |
| `output_double_register_26` | `DOUBLE` | `g_folga_z` | Eco da folga vertical aplicada [m] |
| `timestamp`, `actual_TCP_pose`, `speed_scaling`, `target_speed_fraction`, `runtime_state` | Nativo | Controlador UR | Telemetria global do manipulador (25 Hz no cliente) |

---

## 5. Resultados da Validação no URSim

A solução foi validada em três etapas progressivas no container `ursim_ur10` (`127.0.0.1`):

| Etapa / Ensaio | Configuração Testada | Evidências Coletadas |
| :--- | :--- | :--- |
| **1. Handshake RTDE** (`scripts/test_rtde_handshake.py`) | Troca ao vivo de receita (`7 → 12`), `vel_l` (`0.250 → 0.350 m/s`) e `folga_z` (`0.060 → 0.080 m`) | Eco exato nos registradores GP de saída, `heartbeat` contínuo (`4 → 15`) e parada controlada em `STOPPED`. |
| **2. Ciclo Automatizado** (`scripts/test_palletizer_cycle.py`) | Receita #1 (`2×2×2`, 8 caixas, Auto-bordas, Serpentina + 90°) com `PAUSE`/`RESUME` na caixa 2 e ajuste ao vivo na caixa 4 | Conclusão de `8/8` caixas (`COMPLETED`, `heartbeat=11897`), transição `RUNNING → PAUSED → RUNNING`, atualização instantânea de `vel_l` (`0.220 → 0.350 m/s`), `folga_z` (`0.050 → 0.080 m`) e slider (`100% → 85%`). |
| **3. Supervisor Interativo + CSV** (`main.py --log`) | Seleção da Receita #3 (`3×2×2`, 12 caixas, Passo fixo `100×110 mm`, Serpentina + 90°) + alterações via CLI | Aplicação da receita sem reiniciar o URScript, atualização ao vivo de `folga_z` (`0.060 → 0.080 m`) e slider (`100% → 90%`), pausa/retomada limpa (`ciclo = 8.06 s`), amarração de 90° validada na Camada 2 e log completo salvo em `data/palletizer_20261205_155759.csv`. |

---

## 6. Instruções Sintéticas de Execução

1. **Iniciar o simulador UR10 CB3:**
   ```bash
   docker start ursim_ur10   # ou docker run conforme README.md
   ```
   Abra `http://localhost:6080/vnc.html`, clique em **ON → Start** até o status **Normal (verde)** e selecione a aba **Move**.

2. **Preparar o ambiente Python com `uv`:**
   ```bash
   cd ur10-palletizer-rtde
   uv sync
   ```

3. **Executar o supervisor externo (com upload automático do URScript e log CSV):**
   ```bash
   uv run main.py --host 127.0.0.1 --log
   ```
   *(Para executar a partir do programa `.urp` aberto no Polyscope, adicione a flag `--no-upload`.)*

4. **Fluxo típico na CLI (`ur10-palletizer>`):**
   ```text
   recipes
   load 3
   start
   set vel_l 0.35
   set folga_z 0.08
   set slider 0.90
   pause
   status
   start
   watch
   quit
   ```
