import argparse
import json
import os
import random
import string
import time
import paho.mqtt.client as mqtt

DEFAULT_BROKER = os.environ.get("MQTT_BROKER", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("MQTT_PORT", "1883"))

TOPICS = [
    "home/livingroom/temp",
    "home/kitchen/humidity",
    "home/door/motion",
    "home/bedroom/light",
    "home/garage/status",
    "home/hvac/telemetry",
]


def make_payload(topic, rich=False):
    sensor = topic.split("/")[-1]
    data = {
        "sensor": sensor,
        "value": round(random.uniform(18.0, 28.0), 2),
        "battery": random.randint(60, 100),
        "ts": round(time.time(), 3),
    }
    if rich:
        # Realistic smart-home state sync / diagnostic / motion metadata burst
        pad_len = random.randint(40, 190)
        data["event"] = random.choice(["sync", "motion_burst", "diag", "state_dump"])
        data["meta"] = "".join(random.choices(string.ascii_lowercase + string.digits, k=pad_len))
    return json.dumps(data)


def main():
    parser = argparse.ArgumentParser(description="Smart-home MQTT normal traffic generator (routine and burst regimes).")
    parser.add_argument("--broker", type=str, default=DEFAULT_BROKER, help="MQTT broker host (or set MQTT_BROKER)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="MQTT broker port (or set MQTT_PORT)")
    args = parser.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="normal_sensors")
    client.connect(args.broker, args.port, 60)
    client.loop_start()

    print("Realistic normal smart-home traffic started... Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            # Choose between routine idle smart-home traffic and legitimate activity bursts
            regime = random.choices(
                ["routine", "multi_sensor_burst", "single_device_burst"],
                weights=[0.62, 0.28, 0.10],
            )[0]

            if regime == "routine":
                duration = random.uniform(4.0, 10.0)
                end_t = time.time() + duration
                while time.time() < end_t:
                    topic = random.choice(TOPICS)
                    payload = make_payload(topic, rich=(random.random() < 0.15))
                    client.publish(topic, payload)
                    time.sleep(random.uniform(0.18, 0.85))  # ~1-5 msg/s

            elif regime == "multi_sensor_burst":
                # Home arrival / automation scene / status sync across multiple sensors
                duration = random.uniform(3.0, 7.0)
                rate = random.uniform(16.0, 44.0)  # Overlaps low-rate flood traffic
                end_t = time.time() + duration
                while time.time() < end_t:
                    topic = random.choice(TOPICS)
                    payload = make_payload(topic, rich=(random.random() < 0.65))
                    client.publish(topic, payload)
                    jitter = random.uniform(0.5, 1.5)
                    time.sleep(max(0.004, (1.0 / rate) * jitter))

            else:
                # Single-device high-frequency legitimate telemetry (e.g. door/HVAC event burst)
                duration = random.uniform(2.5, 5.5)
                rate = random.uniform(18.0, 38.0)
                subset = random.sample(TOPICS, k=random.choice([1, 2]))
                end_t = time.time() + duration
                while time.time() < end_t:
                    topic = random.choice(subset)
                    payload = make_payload(topic, rich=(random.random() < 0.50))
                    client.publish(topic, payload)
                    jitter = random.uniform(0.6, 1.4)
                    time.sleep(max(0.005, (1.0 / rate) * jitter))

    except KeyboardInterrupt:
        print("\nNormal traffic stopped.", flush=True)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
