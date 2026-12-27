import argparse
import json
import random
import time
import joblib
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(
        description="Cloud-style 3-class IDS baseline comparing WAN RTT + inference latency against Pi 5 Edge IDS."
    )
    parser.add_argument("--input", type=str, default="results/edge_runtime_log.csv", help="Edge runtime telemetry CSV")
    parser.add_argument("--model", type=str, default="results/model_dt.pkl", help="Trained 3-class model .pkl path")
    parser.add_argument("--output", type=str, default="results/cloud_baseline_log.csv", help="Output CSV path")
    parser.add_argument("--rtt-min", type=float, default=80.0, help="Min simulated WAN RTT (ms)")
    parser.add_argument("--rtt-max", type=float, default=120.0, help="Max simulated WAN RTT (ms)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible WAN RTT")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    df = pd.read_csv(args.input)
    model = joblib.load(args.model)
    model.predict(np.zeros((1, 7), dtype=np.float64))

    rows = []
    print(
        f"Running Cloud-style 3-class baseline over {len(df)} windows "
        f"(simulated WAN RTT: {args.rtt_min:.0f}-{args.rtt_max:.0f} ms)...",
        flush=True,
    )

    for _, row in df.iterrows():
        window_sec = int(row["window_sec"])
        payload_dict = {
            "power_w": float(row["power_w"]),
            "cpu_pct": float(row["sys_cpu_pct"]),
            "broker_mem_growth_kb_s": float(row["broker_mem_growth_kb_s"]),
            "msg_rate": float(row["msg_rate"]),
            "avg_payload_bytes": float(row["avg_payload_bytes"]),
            "mean_inter_arrival_ms": float(row["mean_inter_arrival_ms"]),
            "unique_topics": float(row["unique_topics"]),
        }

        t_start = time.perf_counter()

        encoded = json.dumps(payload_dict).encode("utf-8")
        simulated_rtt_ms = rng.uniform(args.rtt_min, args.rtt_max)
        time.sleep(simulated_rtt_ms / 1000.0)

        decoded = json.loads(encoded.decode("utf-8"))
        features = np.array(
            [[
                decoded["power_w"],
                decoded["cpu_pct"],
                decoded["broker_mem_growth_kb_s"],
                decoded["msg_rate"],
                decoded["avg_payload_bytes"],
                decoded["mean_inter_arrival_ms"],
                decoded["unique_topics"],
            ]],
            dtype=np.float64,
        )

        t_inf_start = time.perf_counter()
        pred = int(model.predict(features)[0])
        t_inf_end = time.perf_counter()

        t_end = time.perf_counter()

        cloud_inf_ms = (t_inf_end - t_inf_start) * 1000.0
        total_e2e_ms = (t_end - t_start) * 1000.0
        measured_wan_ms = max(0.0, total_e2e_ms - cloud_inf_ms)

        rows.append(
            {
                "window_sec": window_sec,
                "wan_rtt_ms": round(measured_wan_ms, 3),
                "cloud_inference_ms": round(cloud_inf_ms, 4),
                "cloud_e2e_latency_ms": round(total_e2e_ms, 3),
                "prediction": pred,
            }
        )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(args.output, index=False)

    print(
        f"Cloud baseline finished -> {args.output}\n"
        f"  Mean WAN RTT:        {out_df['wan_rtt_ms'].mean():.2f} ms\n"
        f"  Mean Cloud Infer:    {out_df['cloud_inference_ms'].mean():.4f} ms\n"
        f"  Mean Cloud E2E:      {out_df['cloud_e2e_latency_ms'].mean():.2f} ms "
        f"(std={out_df['cloud_e2e_latency_ms'].std():.2f} ms)",
        flush=True,
    )


if __name__ == "__main__":
    main()
