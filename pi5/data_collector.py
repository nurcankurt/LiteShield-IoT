import argparse
import csv
import json
import os
import re
import subprocess
import threading
import time
import psutil
import paho.mqtt.client as mqtt

RAIL_A_RE = re.compile(r"^\s*([A-Z0-9_]+)_A\s+current\(\d+\)=([0-9.]+)A")
RAIL_V_RE = re.compile(r"^\s*([A-Z0-9_]+)_V\s+volt\(\d+\)=([0-9.]+)V")
BASELINE_FILE = "session_baseline.json"


def read_pi5_pmic_power_w():
    """Read real instantaneous board power (W) from Raspberry Pi 5 PMIC ADC rails."""
    try:
        out = subprocess.check_output(["vcgencmd", "pmic_read_adc"], text=True, timeout=1.0)
    except Exception:
        return 0.0
    currents = {}
    volts = {}
    for line in out.splitlines():
        ma = RAIL_A_RE.match(line)
        if ma:
            currents[ma.group(1)] = float(ma.group(2))
            continue
        mv = RAIL_V_RE.match(line)
        if mv:
            volts[mv.group(1)] = float(mv.group(2))
    return sum(amp * volts[rail] for rail, amp in currents.items() if rail in volts)


def read_mosquitto_rss_mb():
    """Read Mosquitto broker process RSS memory in MB (observer-effect invariant)."""
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] == "mosquitto":
                return p.memory_info().rss / (1024.0 * 1024.0)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return 0.0


def main():
    parser = argparse.ArgumentParser(
        description="Alwaisi et al. (2024) Host+Network Telemetry Collector (Energy PMIC, Broker Memory, CPU, MQTT)."
    )
    parser.add_argument("--label", type=int, required=True, choices=[0, 1, 2], help="0=Normal, 1=EnergyAttack, 2=MemoryAttack")
    parser.add_argument("--duration", type=int, default=180, help="Collection duration in seconds")
    parser.add_argument("--output", type=str, default="dataset.csv", help="Output CSV filename")
    parser.add_argument("--reset", action="store_true", help="Overwrite output CSV and save fresh idle baseline")
    args = parser.parse_args()

    lock = threading.Lock()
    msg_timestamps = []
    payload_sizes = []
    msg_topics = []
    connected_evt = threading.Event()

    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe("home/#")
        connected_evt.set()

    def on_message(client, userdata, msg):
        now = time.time()
        with lock:
            msg_timestamps.append(now)
            payload_sizes.append(len(msg.payload))
            msg_topics.append(msg.topic)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi5_collector")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect("localhost", 1883, 60)
    client.loop_start()
    connected_evt.wait(timeout=5.0)
    time.sleep(0.5)

    with lock:
        msg_timestamps.clear()
        payload_sizes.clear()
        msg_topics.clear()

    if args.reset or not os.path.isfile(BASELINE_FILE):
        samples = [read_pi5_pmic_power_w() for _ in range(5)]
        base_power_w = sum(samples) / len(samples)
        base_broker_mb = read_mosquitto_rss_mb()
        with open(BASELINE_FILE, "w") as bf:
            json.dump({"base_power_w": base_power_w, "base_broker_mb": base_broker_mb}, bf)
    else:
        with open(BASELINE_FILE) as bf:
            bdata = json.load(bf)
        base_power_w = float(bdata["base_power_w"])
        base_broker_mb = float(bdata["base_broker_mb"])

    prev_broker_mb = read_mosquitto_rss_mb()

    mode = "w" if args.reset else "a"
    file_exists = (not args.reset) and os.path.isfile(args.output) and os.path.getsize(args.output) > 0

    with open(args.output, mode, newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(
                [
                    "power_w",
                    "delta_power_w",
                    "energy_j",
                    "cpu_pct",
                    "broker_mem_mb",
                    "delta_broker_mem_mb",
                    "broker_mem_growth_kb_s",
                    "sys_mem_pct",
                    "msg_rate",
                    "avg_payload_bytes",
                    "mean_inter_arrival_ms",
                    "unique_topics",
                    "label",
                ]
            )

        print(
            f"Collecting Host+Network telemetry (label={args.label}, duration={args.duration}s, "
            f"ref_P={base_power_w:.3f}W, ref_broker_RAM={base_broker_mb:.2f}MB) -> {args.output}",
            flush=True,
        )
        psutil.cpu_percent(interval=None)

        for sec in range(args.duration):
            time.sleep(0.5)
            p_mid = read_pi5_pmic_power_w()
            time.sleep(0.5)
            p_end = read_pi5_pmic_power_w()
            power_w = 0.5 * (p_mid + p_end)
            delta_power_w = power_w - base_power_w
            energy_j = power_w * 1.0

            with lock:
                count = len(msg_timestamps)
                avg_size = sum(payload_sizes) / count if count > 0 else 0.0
                if count > 1:
                    diffs = [(msg_timestamps[i] - msg_timestamps[i - 1]) * 1000.0 for i in range(1, count)]
                    mean_iat = sum(diffs) / len(diffs)
                else:
                    mean_iat = 1000.0
                uniq_topics = len(set(msg_topics))
                msg_timestamps.clear()
                payload_sizes.clear()
                msg_topics.clear()

            cpu = psutil.cpu_percent(interval=None)
            sys_mem = psutil.virtual_memory().percent
            broker_mb = read_mosquitto_rss_mb()
            delta_broker_mb = max(0.0, broker_mb - base_broker_mb)
            growth_kb_s = (broker_mb - prev_broker_mb) * 1024.0
            prev_broker_mb = broker_mb

            writer.writerow(
                [
                    round(power_w, 4),
                    round(delta_power_w, 4),
                    round(energy_j, 4),
                    cpu,
                    round(broker_mb, 3),
                    round(delta_broker_mb, 3),
                    round(growth_kb_s, 2),
                    sys_mem,
                    count,
                    round(avg_size, 2),
                    round(mean_iat, 2),
                    uniq_topics,
                    args.label,
                ]
            )
            f.flush()
            if (sec + 1) % 30 == 0 or sec == 0 or (sec + 1) == args.duration:
                print(
                    f"[{sec + 1:3d}/{args.duration}] P={power_w:.3f}W (dP={delta_power_w:+.3f}W) | "
                    f"CPU={cpu:4.1f}% | BrokRAM={broker_mb:5.2f}MB (+{growth_kb_s:5.1f}KB/s) | "
                    f"rate={count:3d}/s | size={avg_size:6.1f}B | topics={uniq_topics:2d} | lbl={args.label}",
                    flush=True,
                )

    client.loop_stop()
    client.disconnect()
    print(f"Data collection finished -> {args.output}", flush=True)


if __name__ == "__main__":
    main()
