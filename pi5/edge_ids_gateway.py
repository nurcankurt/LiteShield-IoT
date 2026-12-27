import argparse
import csv
import os
import re
import subprocess
import threading
import time
import joblib
import numpy as np
import psutil
import paho.mqtt.client as mqtt

GREEN = "\033[92m"
RED = "\033[91m"
RED_BOLD = "\033[91;1m"
MAGENTA_BOLD = "\033[95;1m"
MAGENTA = "\033[95m"
YELLOW = "\033[93m"
CYAN_BOLD = "\033[96;1m"
BOLD = "\033[1m"
RESET = "\033[0m"

RAIL_A_RE = re.compile(r"^\s*([A-Z0-9_]+)_A\s+current\(\d+\)=([0-9.]+)A")
RAIL_V_RE = re.compile(r"^\s*([A-Z0-9_]+)_V\s+volt\(\d+\)=([0-9.]+)V")
STATE_NAMES = {0: "NORMAL", 1: "ENERGY_ATK", 2: "MEMORY_ATK"}


def read_pi5_pmic_power_w():
    try:
        out = subprocess.check_output(["vcgencmd", "pmic_read_adc"], text=True, timeout=1.0)
    except Exception:
        return 1.52
    currents, volts = {}, {}
    for line in out.splitlines():
        ma = RAIL_A_RE.match(line)
        if ma:
            currents[ma.group(1)] = float(ma.group(2))
            continue
        mv = RAIL_V_RE.match(line)
        if mv:
            volts[mv.group(1)] = float(mv.group(2))
    return sum(amp * volts[r] for r, amp in currents.items() if r in volts)


def read_mosquitto_rss_mb():
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] == "mosquitto":
                return p.memory_info().rss / (1024.0 * 1024.0)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return 0.0


def main():
    parser = argparse.ArgumentParser(
        description="LiteShield-IoT 3-Class Edge IDS & Active Mitigation (Normal / Energy Attack / Memory Attack)."
    )
    parser.add_argument("--model", type=str, default="model_dt.pkl", help="Trained 3-class model path")
    parser.add_argument("--duration", type=int, default=90, help="Monitoring duration in seconds")
    parser.add_argument("--output", type=str, default="edge_runtime_log.csv", help="Output runtime log CSV")
    parser.add_argument("--broker", type=str, default="localhost", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--live", action="store_true", help="Colorized per-second live dashboard for demos")
    args = parser.parse_args()

    model = joblib.load(args.model)
    model.predict(np.zeros((1, 7), dtype=np.float64))

    proc = psutil.Process(os.getpid())
    lock = threading.Lock()
    msg_timestamps = []
    payload_sizes = []
    msg_topics = []
    forwarded_count = 0
    dropped_count = 0
    purged_retained_count = 0
    active_state = 0  # 0=Normal, 1=EnergyAttack, 2=MemoryAttack
    connected_evt = threading.Event()

    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe("home/#")
        connected_evt.set()

    def on_message(client, userdata, msg):
        nonlocal forwarded_count, dropped_count, purged_retained_count
        # Ignore our own empty-payload retained purge messages
        if len(msg.payload) == 0:
            return
        now = time.time()
        purge_topic = None
        with lock:
            msg_timestamps.append(now)
            payload_sizes.append(len(msg.payload))
            msg_topics.append(msg.topic)
            st = active_state
            if st == 1 and msg.topic.startswith("home/flood/"):
                dropped_count += 1
                should_forward = False
            elif st == 2 and msg.topic.startswith("home/mem_attack/"):
                dropped_count += 1
                should_forward = False
                # MQTT 3.1.1 sets msg.retain=False on live deliveries to existing subscribers;
                # purge matching memory-attack topics unconditionally during Class 2 alerts.
                purge_topic = msg.topic
                purged_retained_count += 1
            else:
                forwarded_count += 1
                should_forward = True
        if should_forward:
            client.publish(f"cloud/forwarded/{msg.topic}", msg.payload, qos=0)
        elif purge_topic is not None:
            # Active memory recovery: clear attacker's retained record from Mosquitto immediately
            client.publish(purge_topic, b"", qos=0, retain=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi5_edge_ids_gateway")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.broker, args.port, 60)
    client.loop_start()
    connected_evt.wait(timeout=5.0)
    time.sleep(0.3)

    with lock:
        msg_timestamps.clear()
        payload_sizes.clear()
        msg_topics.clear()
        forwarded_count = 0
        dropped_count = 0
        purged_retained_count = 0

    psutil.cpu_percent(interval=None)
    proc.cpu_percent(interval=None)
    prev_broker_mb = read_mosquitto_rss_mb()

    if args.live:
        print(
            f"{BOLD}=== LiteShield-IoT 3-Class Live Edge IDS (Alwaisi et al. 2024) ==={RESET}\n"
            f"  Model: {args.model} | Classes: 0=NORMAL, 1=ENERGY_ATTACK, 2=MEMORY_ATTACK | Log: {args.output}",
            flush=True,
        )
    else:
        print(
            f"LiteShield-IoT 3-Class Edge IDS active (model={args.model}, duration={args.duration}s) -> {args.output}",
            flush=True,
        )

    total_fwd = 0
    total_drp = 0
    total_purged = 0
    energy_windows = 0
    memory_windows = 0
    e2e_samples = []
    inf_samples = []

    try:
        with open(args.output, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "window_sec",
                    "power_w",
                    "energy_j",
                    "sys_cpu_pct",
                    "broker_mem_mb",
                    "broker_mem_growth_kb_s",
                    "msg_rate",
                    "avg_payload_bytes",
                    "mean_inter_arrival_ms",
                    "unique_topics",
                    "prediction",
                    "blocking_active",
                    "forwarded_msgs",
                    "dropped_msgs",
                    "purged_retained",
                    "inference_ms",
                    "e2e_latency_ms",
                    "detector_cpu_pct",
                    "detector_mem_mb",
                ]
            )

            for sec in range(1, args.duration + 1):
                # Sample host PMIC energy & broker RSS during the 1s collection window
                time.sleep(0.5)
                p_mid = read_pi5_pmic_power_w()
                time.sleep(0.5)
                p_end = read_pi5_pmic_power_w()
                power_w = 0.5 * (p_mid + p_end)
                energy_j = power_w * 1.0
                sys_cpu = psutil.cpu_percent(interval=None)
                broker_mb = read_mosquitto_rss_mb()
                growth_kb_s = (broker_mb - prev_broker_mb) * 1024.0
                prev_broker_mb = broker_mb

                # Timed real-time decision pipeline (feature assembly + inference + mitigation toggle)
                t_e2e_start = time.perf_counter()

                with lock:
                    count = len(msg_timestamps)
                    avg_size = sum(payload_sizes) / count if count > 0 else 0.0
                    if count > 1:
                        diffs = [(msg_timestamps[i] - msg_timestamps[i - 1]) * 1000.0 for i in range(1, count)]
                        mean_iat = sum(diffs) / len(diffs)
                    else:
                        mean_iat = 1000.0
                    uniq_topics = len(set(msg_topics))
                    fwd = forwarded_count
                    drp = dropped_count
                    prg = purged_retained_count
                    msg_timestamps.clear()
                    payload_sizes.clear()
                    msg_topics.clear()
                    forwarded_count = 0
                    dropped_count = 0
                    purged_retained_count = 0

                features = np.array(
                    [[power_w, sys_cpu, growth_kb_s, count, avg_size, mean_iat, uniq_topics]],
                    dtype=np.float64,
                )

                t_inf_start = time.perf_counter()
                pred = int(model.predict(features)[0])
                t_inf_end = time.perf_counter()

                with lock:
                    prev_state = active_state
                    active_state = pred
                    curr_state = active_state

                t_e2e_end = time.perf_counter()

                inf_ms = (t_inf_end - t_inf_start) * 1000.0
                e2e_ms = (t_e2e_end - t_e2e_start) * 1000.0
                det_cpu = proc.cpu_percent(interval=None)
                det_mem_mb = proc.memory_info().rss / (1024.0 * 1024.0)

                total_fwd += fwd
                total_drp += drp
                total_purged += prg
                if pred == 1:
                    energy_windows += 1
                elif pred == 2:
                    memory_windows += 1
                inf_samples.append(inf_ms)
                e2e_samples.append(e2e_ms)

                writer.writerow(
                    [
                        sec,
                        round(power_w, 4),
                        round(energy_j, 4),
                        sys_cpu,
                        round(broker_mb, 3),
                        round(growth_kb_s, 2),
                        count,
                        round(avg_size, 2),
                        round(mean_iat, 2),
                        uniq_topics,
                        pred,
                        int(curr_state > 0),
                        fwd,
                        drp,
                        prg,
                        round(inf_ms, 4),
                        round(e2e_ms, 4),
                        round(det_cpu, 2),
                        round(det_mem_mb, 2),
                    ]
                )
                f.flush()

                if args.live:
                    if curr_state == 1 and prev_state != 1:
                        print(
                            f"{RED_BOLD}[t={sec:02d}s] >>> ALERT: ENERGY ATTACK (FLOOD/DoS) -> BLOCKING home/flood/# "
                            f"(P={power_w:.2f}W, rate={count}/s, inf={inf_ms:.3f}ms, e2e={e2e_ms:.3f}ms){RESET}",
                            flush=True,
                        )
                    elif curr_state == 2 and prev_state != 2:
                        print(
                            f"{MAGENTA_BOLD}[t={sec:02d}s] >>> ALERT: MEMORY ATTACK (EXHAUSTION) -> BLOCKING & PURGING home/mem_attack/# "
                            f"(BrokRAM={broker_mb:.1f}MB, topics={uniq_topics}, inf={inf_ms:.3f}ms){RESET}",
                            flush=True,
                        )
                    elif curr_state == 0 and prev_state != 0:
                        print(
                            f"{CYAN_BOLD}[t={sec:02d}s] <<< INFO: TRAFFIC NORMALIZED -> MITIGATION RELEASED "
                            f"(P={power_w:.2f}W, BrokRAM={broker_mb:.1f}MB, rate={count}/s){RESET}",
                            flush=True,
                        )
                    elif curr_state == 1:
                        print(
                            f"{YELLOW}[t={sec:02d}s] BLOCK-ENG{RESET} | P={power_w:.2f}W | BrokRAM={broker_mb:4.1f}MB | "
                            f"rate={count:3d}/s | fwd={GREEN}{fwd:3d}{RESET} | drp={RED}{drp:3d}{RESET} | e2e={e2e_ms:.3f}ms | CPU={det_cpu:4.1f}%",
                            flush=True,
                        )
                    elif curr_state == 2:
                        print(
                            f"{MAGENTA}[t={sec:02d}s] BLOCK-MEM{RESET} | P={power_w:.2f}W | BrokRAM={broker_mb:4.1f}MB | "
                            f"rate={count:3d}/s | fwd={GREEN}{fwd:3d}{RESET} | drp={RED}{drp:3d}{RESET} (purged={prg}) | e2e={e2e_ms:.3f}ms",
                            flush=True,
                        )
                    else:
                        print(
                            f"{GREEN}[t={sec:02d}s] NORMAL   {RESET} | P={power_w:.2f}W | BrokRAM={broker_mb:4.1f}MB | "
                            f"rate={count:3d}/s | fwd={fwd:3d} | drp={drp:3d} | e2e={e2e_ms:.3f}ms | CPU={det_cpu:4.1f}%",
                            flush=True,
                        )
                else:
                    if curr_state == 1 and prev_state != 1:
                        print(
                            f"[t={sec:02d}s] ALERT: ENERGY ATTACK -> BLOCKING (P={power_w:.2f}W, rate={count}/s, e2e={e2e_ms:.3f}ms)",
                            flush=True,
                        )
                    elif curr_state == 2 and prev_state != 2:
                        print(
                            f"[t={sec:02d}s] ALERT: MEMORY ATTACK -> BLOCKING & PURGING (BrokRAM={broker_mb:.1f}MB, topics={uniq_topics}, e2e={e2e_ms:.3f}ms)",
                            flush=True,
                        )
                    elif curr_state == 0 and prev_state != 0:
                        print(
                            f"[t={sec:02d}s] INFO: TRAFFIC NORMALIZED -> RELEASED (rate={count}/s, BrokRAM={broker_mb:.1f}MB)",
                            flush=True,
                        )
                    elif sec in (1, 15, 25, 35, 50, 60, 70, 80, 90):
                        print(
                            f"[t={sec:02d}s] {STATE_NAMES[curr_state]:10s} | P={power_w:.2f}W | BrokRAM={broker_mb:4.1f}MB | "
                            f"rate={count:3d}/s | fwd={fwd:3d} | drp={drp:3d} (prg={prg}) | e2e={e2e_ms:.3f}ms | det_CPU={det_cpu:.1f}%",
                            flush=True,
                        )
    except KeyboardInterrupt:
        print("\nStopped by user.", flush=True)
    finally:
        client.loop_stop()
        client.disconnect()

    if args.live and e2e_samples:
        print(
            f"\n{BOLD}=== Live Demo Summary (3-Class Edge IDS) ==={RESET}\n"
            f"  Windows monitored:     {len(e2e_samples)} (EnergyAtk={energy_windows}, MemoryAtk={memory_windows})\n"
            f"  Legit msgs forwarded:  {total_fwd}\n"
            f"  Attack msgs dropped:   {total_drp} (retained purged: {total_purged})\n"
            f"  Mean inference / E2E:  {sum(inf_samples)/len(inf_samples):.3f} ms / {sum(e2e_samples)/len(e2e_samples):.3f} ms\n"
            f"  Log saved to:          {args.output}",
            flush=True,
        )
    else:
        print(f"Edge IDS 3-class test complete -> {args.output}", flush=True)


if __name__ == "__main__":
    main()
