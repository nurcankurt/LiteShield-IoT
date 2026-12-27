# LiteShield-IoT

**LiteShield-IoT** is a lightweight, Edge-based **Host + Network Intrusion Detection and Active Mitigation System (IDS/IPS)** for constrained MQTT IoT networks, directly implementing and adapting **Alwaisi et al. (2024)** on a **Raspberry Pi 5** Edge Gateway.

Following Alwaisi et al. (2024), LiteShield-IoT monitors the edge device's own **real-time PMIC Energy/Power (`vcgencmd pmic_read_adc`)**, **Mosquitto Broker Memory growth (`psutil`)**, **CPU utilization**, and **MQTT traffic dynamics** in 1-second windows to classify traffic into three classes:
- **`0` — Normal:** Routine smart-home telemetry (1–5 msg/s) + legitimate multi-sensor/single-device bursts (16–36 msg/s).
- **`1` — Energy Attack (Flood / DoS):** Mixed stealth (22–58 msg/s), pulsing, and volumetric (120–188 msg/s) MQTT flooding targeting broker CPU, network, and power consumption.
- **`2` — Memory Attack (Broker Exhaustion):** Moderate-rate (14–54 msg/s, overlapping normal bursts) large-payload (4–14 KB) retained messages across unique topics that steadily exhaust Mosquitto broker RAM (+182.8 KB/s, growing 8.4 → 44.0 MB in 180s).

When an attack is detected, LiteShield-IoT performs **attack-specific active mitigation**: dropping `home/flood/#` on Energy Attacks and **both blocking and actively purging retained `home/mem_attack/#` records** on Memory Attacks (clamping broker RAM at 8.0 MB) while keeping legitimate smart-home sensors flowing uninterrupted to `cloud/forwarded/#`.

---

## 1. Architecture & Hardware Testbed

```text
+-----------------------------------+           Wi-Fi / LAN (TCP 1883)           +-------------------------------------------------+
|   Traffic & Cloud Baseline Host   | =========================================> |   Raspberry Pi 5 Edge Gateway (<PI_IP>)         |
|                                   |                                            |                                                 |
|  - sensor_normal.py   (Class 0)   |   6 smart-home topics (routine + bursts)   |   - Mosquitto MQTT Broker (port 1883)           |
|  - attacker_flood.py  (Class 1)   |   home/flood/* (stealth/pulsing/volumetric)|   - Pi 5 PMIC ADC (vcgencmd pmic_read_adc -> W) |
|  - attacker_memory.py (Class 2)   |   home/mem_attack/* (4-14KB retained)      |   - Mosquitto RSS Monitor (+KB/s growth)        |
|  - cloud_baseline.py  (WAN RTT)   |                                            |   - 3-Class ML Engine (model_dt.pkl, 0.107 ms)  |
|  - generate_plots.py  (300 DPI)   |                                            |   - Active Blocking + Active Retained Purging   |
+-----------------------------------+                                            +-------------------------------------------------+
                                                                                                         |
                                                                           legitimate traffic forwarded  v  (attacks blocked / purged)
                                                                                            cloud/forwarded/home/...
```

### Methodological Safeguards
1. **Realistic Overlapping Rates:** Normal bursts (`1–36 msg/s`), Energy stealth floods (`22–188 msg/s`), and Memory exhaustion (`14–54 msg/s`) overlap heavily in rate space — a tuned single-feature rate threshold (`msg_rate >= 13`) achieves only **89.70%** binary accuracy.
2. **Chronological (Temporal) 70/30 Split:** First 70% of each class for training (`375` windows) and final 30% as unseen future test windows (`165` windows: 55 Normal, 55 Energy, 55 Memory), eliminating temporal autocorrelation leakage.
3. **Drift-Free Host + Network Feature Design (Zero Observer Effect):** Absolute host RAM (`sys_mem_pct`) and cumulative session memory deltas drift when the live IDS (`scikit-learn`) loads or background allocations shift. Using **real PMIC board power (`power_w`)**, **CPU (`cpu_pct`)**, **instantaneous Mosquitto broker RSS growth (`broker_mem_growth_kb_s`)**, and **4 MQTT network features** (`msg_rate`, `avg_payload_bytes`, `mean_inter_arrival_ms`, `unique_topics`) preserves Alwaisi et al. (2024)'s host-centric philosophy with zero live covariate shift.
4. **Retained-Message Hygiene:** `attacker_memory.py` automatically clears created retained topics on clean exit, and Mosquitto's persistence database (`/var/lib/mosquitto/mosquitto.db`) is reset between isolated test sessions to guarantee clean ~7.7 MB RAM baselines.

---

## 2. Repository Structure

```text
.
├── requirements.txt          # Python package dependencies for both host and edge gateway
├── sensor_normal.py          # Smart-home MQTT normal traffic generator (Class 0)
├── attacker_flood.py         # Multi-mode MQTT flooding generator (Class 1)
├── attacker_memory.py        # Retained-message broker memory exhaustion generator (Class 2)
├── cloud_baseline.py         # Cloud-style WAN RTT + inference latency baseline
├── generate_plots.py         # 300-DPI figure generator from logged CSV metrics
├── pi5/
│   ├── data_collector.py     # 1s host (PMIC W, CPU, Mosquitto RSS) + MQTT telemetry collector
│   ├── train_evaluate.py     # Chronological 70/30 DT/RF/NB training and benchmarking on Pi 5
│   └── edge_ids_gateway.py   # Real-time 3-class Edge IDS and active mitigation gateway
└── results/                  # Collected dataset, trained models, runtime logs, and figures
```

---

## 3. Installation, Dependencies & Configuration

### 3.1 Raspberry Pi 5 Edge Gateway Setup
1. **Install Eclipse Mosquitto MQTT Broker and client utilities:**
   ```bash
   sudo apt update
   sudo apt install -y mosquitto mosquitto-clients python3-venv
   ```
2. **Configure Mosquitto to listen on LAN port 1883** (for isolated local testbed use):
   ```bash
   sudo tee /etc/mosquitto/conf.d/local_testbed.conf << 'EOF'
   listener 1883 0.0.0.0
   allow_anonymous true
   EOF
   sudo systemctl enable --now mosquitto
   sudo systemctl restart mosquitto
   ```
3. **Create a Python virtual environment and install dependencies:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
   *(On Raspberry Pi 5 OS, `vcgencmd pmic_read_adc` is provided by the system firmware for onboard PMIC power telemetry.)*

### 3.2 Client / Traffic Generator Host Setup
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
Set `export MQTT_BROKER=<PI_IP>` (or pass `--broker <PI_IP>` on the command line) so traffic generators connect to the Raspberry Pi 5 broker.

---

## 4. Reproducing the Experiments

### Step 1 & 2: Collect 3-Class Host + Network Dataset (540 Windows)
Set `export MQTT_BROKER=<PI_IP>` on the traffic generator host (or pass `--broker <PI_IP>`):
```bash
# Phase 1: Normal (label=0, 180s)
# Client host: source venv/bin/activate && python3 sensor_normal.py --broker <PI_IP>
# Pi 5:        source venv/bin/activate && python3 data_collector.py --label 0 --duration 180 --reset

# Phase 2: Energy Attack (label=1, 180s) — keep sensor_normal.py running
# Client host: source venv/bin/activate && python3 attacker_flood.py --broker <PI_IP> --mode mixed
# Pi 5:        python3 data_collector.py --label 1 --duration 180

# Phase 3: Memory Attack (label=2, 180s) — stop flood, keep sensor_normal.py running
# Client host: source venv/bin/activate && python3 attacker_memory.py --broker <PI_IP>
# Pi 5:        python3 data_collector.py --label 2 --duration 180

# Reset Mosquitto retained DB after Memory Attack collection (on Pi 5):
sudo systemctl stop mosquitto && sudo rm -f /var/lib/mosquitto/mosquitto.db && sudo systemctl start mosquitto
```

### Step 3: Train & Benchmark 3-Class Models on Pi 5
```bash
# On Raspberry Pi 5 edge gateway directory:
source venv/bin/activate && python3 train_evaluate.py
```

### Step 4: Live 90s 3-Class Edge IDS & Single-Core Constrained Tests
Run `sensor_normal.py` (0–90s), `attacker_flood.py --mode mixed` (20–42s), and `attacker_memory.py` (55–75s):
```bash
# 4-Core Pi 5 Edge IDS (add --live for live terminal view):
python3 edge_ids_gateway.py --model model_dt.pkl --duration 90 --output edge_runtime_log.csv --live

# 1-Core Constrained Pi 5 Edge IDS:
taskset -c 0 python3 edge_ids_gateway.py --model model_dt.pkl --duration 90 --output edge_constrained_log.csv
```

### Step 5 & 6: Sync Artifacts, Cloud Baseline & Plots
```bash
# On client host (repository root):
scp "<PI_USER>@<PI_IP>:<EDGE_DIR>/*.csv" "<PI_USER>@<PI_IP>:<EDGE_DIR>/*.pkl" results/
source venv/bin/activate
python3 cloud_baseline.py
python3 generate_plots.py
```

---

## 5. Summary of Experimental Results

### 5.1 Collected 3-Class Telemetry Profile (`dataset.csv`, N = 540)

| Traffic Class | Windows | PMIC Power (W) | Pi 5 CPU (%) | Mosquitto RAM (MB) | RAM Growth (KB/s) | Msg Rate [Min–Max] | Avg Payload (B) | Unique Topics |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **0: Normal** | 180 | 1.551 ± 0.150 | 0.82% | 8.42 → 8.44 | +0.1 | 7.7 [1–36] | 110.3 | 2.47 |
| **1: Energy Attack (Flood)** | 180 | 1.560 ± 0.211 | 1.01% | 8.44 → 8.44 | +0.0 | 88.8 [22–188] | 242.2 | 4.02 |
| **2: Memory Attack (Retained)** | 180 | 1.550 ± 0.105 | 0.92% | **12.14 → 44.05** | **+182.8** | 27.5 [14–54] | **7,104.8** | **21.72** |

### 5.2 3-Class ML Model Benchmark on Raspberry Pi 5 (`model_metrics.csv`, Chronological 70/30 Split: 375 Train / 165 Test)

| Model | 3-Class Acc | Stage-1 Binary Acc | Macro Precision | Macro Recall | Macro F1 | Binary FPR | Binary FNR | Train (ms) | Avg Inference (ms) | Size (KB) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| *Simple Rate Threshold (`>= 13/s`)* | *—* | *0.8970* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| **Naive Bayes (GaussianNB)** | 0.9394 | 0.9394 | 0.9487 | 0.9394 | 0.9389 | 0.1818 | **0.0000** | 1.75 | 0.1655 | **1.12** |
| **Decision Tree (DT)** | **0.9818** | **0.9818** | **0.9828** | **0.9818** | **0.9818** | **0.0000** | 0.0273 | **1.60** | **0.1067** | 4.56 |
| **Random Forest (RF)** | **0.9818** | **0.9818** | **0.9828** | **0.9818** | **0.9818** | **0.0000** | 0.0273 | 135.92 | 5.8209 | 395.03 |

*Decision Tree (`model_dt.pkl`) matches Random Forest's **98.18% 3-class accuracy** and **0.00% FPR** while executing **54.6× faster** (`0.1067 ms` vs. `5.8209 ms`), training **85× faster** (`1.60 ms`, enabling rapid on-device adaptive retraining), and occupying **86.6× less storage** (`4.56 KB`).*

### 5.3 Live 90s 3-Class Mitigation, Real Power/Memory Overhead & Edge vs. Cloud Latency

| Deployment Mode | Mean Infer (ms) | Mean E2E (ms) | P95 E2E (ms) | Pi 5 Power / 90s Energy | Detector CPU / RAM | Attack Dropped (Retained Purged) | Broker RAM (Start → End) | Speedup vs. Cloud |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Pi 5 Edge (4 Cores)** | 0.4683 | **0.5178** (±0.045) | 0.5936 | 1.550 W / 139.5 J | 1.43% / 127.93 MB | 1,749 dropped (**327 purged**) | **7.67 → 8.00 MB** | **199.2×** |
| **Pi 5 Constrained (1 Core: `taskset -c 0`)** | 0.4744 | **0.5222** (±0.040) | 0.5604 | 1.541 W / 138.7 J | 1.46% / 127.77 MB | 1,201 dropped (**285 purged**) | **7.67 → 7.95 MB** | **197.5×** |
| **Cloud-Style Baseline (80–120 ms WAN)** | 0.5113 | **103.14** (±11.47) | 121.38 | — | — | — | — | 1.0× |

- **Active Memory Protection Verified:** Without mitigation, 180s of Memory Attack grew Mosquitto RSS from **8.4 MB → 44.05 MB** (+182.8 KB/s). With LiteShield-IoT active retained purging enabled, broker RAM remained **clamped at 7.95–8.00 MB** across both 4-core and single-core live runs while preserving all concurrent legitimate smart-home sensor streams.
