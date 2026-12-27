import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.fontsize": 9,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "grid.linestyle": "--",
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def plot_fig1_resource_usage():
    df = pd.read_csv(os.path.join(RESULTS_DIR, "dataset.csv"))
    t = np.arange(1, len(df) + 1)
    n0 = df[df["label"] == 0]
    n1 = df[df["label"] == 1]
    n2 = df[df["label"] == 2]
    s1 = len(n0)
    s2 = len(n0) + len(n1)

    fig, axes = plt.subplots(4, 1, figsize=(10.5, 9.2), sharex=True)

    def shade(ax):
        ax.axvline(s1 + 0.5, color="#d62728", linestyle="--", linewidth=1.2)
        ax.axvline(s2 + 0.5, color="#8e44ad", linestyle="--", linewidth=1.2)
        ax.axvspan(s1 + 0.5, s2 + 0.5, color="#d62728", alpha=0.07)
        ax.axvspan(s2 + 0.5, len(df), color="#8e44ad", alpha=0.07)

    # Panel 1: MQTT Message Rate
    axes[0].plot(t, df["msg_rate"], color="#1f77b4", linewidth=1.3, label="MQTT Message Rate")
    shade(axes[0])
    axes[0].set_ylabel("Msg / sec")
    axes[0].set_title("Raspberry Pi 5 Host + Network Telemetry: Normal vs. Energy Attack vs. Memory Attack")
    axes[0].text(s1 * 0.5, df["msg_rate"].max() * 0.78, f"Normal\nMean: {n0['msg_rate'].mean():.1f}/s", ha="center", fontsize=9,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#1f77b4", alpha=0.92))
    axes[0].text(s1 + len(n1) * 0.5, df["msg_rate"].max() * 0.80, f"Energy Attack (Flood)\nMean: {n1['msg_rate'].mean():.1f}/s", ha="center", fontsize=9,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#d62728", alpha=0.92))
    axes[0].text(s2 + len(n2) * 0.5, df["msg_rate"].max() * 0.78, f"Memory Attack (Retained)\nMean: {n2['msg_rate'].mean():.1f}/s", ha="center", fontsize=9,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#8e44ad", alpha=0.92))

    # Panel 2: Real Pi 5 PMIC Power (W)
    axes[1].plot(t, df["power_w"], color="#e67e22", linewidth=1.3, label="Pi 5 PMIC Board Power (W)")
    shade(axes[1])
    axes[1].set_ylabel("Power (W)")
    axes[1].set_ylim(max(1.2, df["power_w"].min() - 0.1), df["power_w"].max() + 0.15)
    axes[1].text(s1 * 0.5, df["power_w"].max() + 0.02, f"Mean: {n0['power_w'].mean():.3f} W", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#e67e22", alpha=0.9))
    axes[1].text(s1 + len(n1) * 0.5, df["power_w"].max() + 0.02, f"Mean: {n1['power_w'].mean():.3f} W", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#d62728", alpha=0.9))
    axes[1].text(s2 + len(n2) * 0.5, df["power_w"].max() + 0.02, f"Mean: {n2['power_w'].mean():.3f} W", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#8e44ad", alpha=0.9))
    axes[1].legend(loc="lower left", frameon=True)

    # Panel 3: Pi 5 CPU (%)
    axes[2].plot(t, df["cpu_pct"], color="#2ca02c", linewidth=1.2, label="Pi 5 System CPU (%)")
    shade(axes[2])
    axes[2].set_ylabel("CPU (%)")
    axes[2].text(s1 * 0.5, df["cpu_pct"].max() * 0.82, f"Mean: {n0['cpu_pct'].mean():.2f}%", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#2ca02c", alpha=0.9))
    axes[2].text(s1 + len(n1) * 0.5, df["cpu_pct"].max() * 0.82, f"Mean: {n1['cpu_pct'].mean():.2f}%", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#d62728", alpha=0.9))
    axes[2].text(s2 + len(n2) * 0.5, df["cpu_pct"].max() * 0.82, f"Mean: {n2['cpu_pct'].mean():.2f}%", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#8e44ad", alpha=0.9))
    axes[2].legend(loc="upper left", frameon=True)

    # Panel 4: Mosquitto Broker RSS Memory (MB)
    axes[3].plot(t, df["broker_mem_mb"], color="#8e44ad", linewidth=1.8, label="Mosquitto Broker RSS Memory (MB)")
    shade(axes[3])
    axes[3].set_ylabel("Broker RAM (MB)")
    axes[3].set_xlabel("Collection Window (seconds)")
    axes[3].set_ylim(0, df["broker_mem_mb"].max() * 1.15)
    axes[3].text(s1 * 0.5, df["broker_mem_mb"].max() * 0.45, f"Flat: {n0['broker_mem_mb'].mean():.2f} MB\n(+0.1 KB/s)", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#1f77b4", alpha=0.92))
    axes[3].text(s1 + len(n1) * 0.5, df["broker_mem_mb"].max() * 0.45, f"Flat: {n1['broker_mem_mb'].mean():.2f} MB\n(+0.0 KB/s)", ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#d62728", alpha=0.92))
    axes[3].text(s2 + len(n2) * 0.42, df["broker_mem_mb"].max() * 0.82,
                 f"Exhaustion: {n2['broker_mem_mb'].iloc[0]:.1f} -> {n2['broker_mem_mb'].iloc[-1]:.1f} MB\n(+{n2['broker_mem_growth_kb_s'].mean():.0f} KB/s)",
                 ha="center", fontsize=8.8,
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#8e44ad", alpha=0.92))
    axes[3].legend(loc="upper left", frameon=True)

    plt.tight_layout()
    out_path = os.path.join(RESULTS_DIR, "fig1_resource_usage.png")
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved {out_path}")


def plot_fig2_model_comparison():
    df = pd.read_csv(os.path.join(RESULTS_DIR, "model_metrics.csv"))
    models = df["Model"].tolist()
    x = np.arange(len(models))
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c"]

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.5))

    # Panel A: 3-Class Accuracy & Macro-F1
    width = 0.32
    bars1 = axes[0].bar(x - 0.19, df["Accuracy"] * 100.0, width, label="3-Class Acc (%)", color="#1f77b4")
    bars2 = axes[0].bar(x + 0.19, df["F1_Score"] * 100.0, width, label="Macro-F1 (%)", color="#2ca02c")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(models, rotation=10)
    axes[0].set_ylim(0, 114)
    axes[0].set_ylabel("Score (%)")
    axes[0].set_title("3-Class Detection Quality")
    axes[0].legend(loc="lower right", frameon=True)
    for bar in list(bars1) + list(bars2):
        h = bar.get_height()
        axes[0].annotate(
            f"{h:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=7.8,
            fontweight="bold",
        )

    # Panel B: Training Time (ms)
    train_ms = df["Training_Time_s"] * 1000.0
    bars_t = axes[1].bar(x, train_ms, width=0.52, color=colors)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(models, rotation=10)
    axes[1].set_ylabel("Training Time (ms)")
    axes[1].set_title("On-Device Training Time (Pi 5)")
    axes[1].set_ylim(0, train_ms.max() * 1.25)
    for bar in bars_t:
        h = bar.get_height()
        axes[1].annotate(
            f"{h:.2f} ms",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )

    # Panel C: Single-Window Inference Latency (ms)
    inf_ms = df["Inference_Time_ms"]
    bars_i = axes[2].bar(x, inf_ms, width=0.52, color=colors)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(models, rotation=10)
    axes[2].set_ylabel("Avg Inference Latency (ms)")
    axes[2].set_title("Single-Window Inference Latency")
    axes[2].set_ylim(0, inf_ms.max() * 1.25)
    for bar in bars_i:
        h = bar.get_height()
        axes[2].annotate(
            f"{h:.3f} ms",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )

    fig.suptitle("LiteShield-IoT: 3-Class (Normal / Energy / Memory) ML Benchmark on Pi 5", fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    out_path = os.path.join(RESULTS_DIR, "fig2_model_comparison.png")
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved {out_path}")


def plot_fig3_edge_vs_cloud_latency():
    edge_df = pd.read_csv(os.path.join(RESULTS_DIR, "edge_runtime_log.csv"))
    constrained_df = pd.read_csv(os.path.join(RESULTS_DIR, "edge_constrained_log.csv"))
    cloud_df = pd.read_csv(os.path.join(RESULTS_DIR, "cloud_baseline_log.csv"))

    labels = [
        "Pi 5 Edge IDS\n(4 Cores)",
        "Pi 5 Edge IDS\n(1 Core: taskset -c 0)",
        "Cloud-Style Baseline\n(WAN RTT + Infer)",
    ]
    means = [
        edge_df["e2e_latency_ms"].mean(),
        constrained_df["e2e_latency_ms"].mean(),
        cloud_df["cloud_e2e_latency_ms"].mean(),
    ]
    stds = [
        edge_df["e2e_latency_ms"].std(),
        constrained_df["e2e_latency_ms"].std(),
        cloud_df["cloud_e2e_latency_ms"].std(),
    ]
    colors = ["#2ca02c", "#1f77b4", "#d62728"]

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))

    x = np.arange(len(labels))
    bars = axes[0].bar(x, means, yerr=stds, capsize=5, width=0.52, color=colors, alpha=0.9)
    axes[0].set_yscale("log")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels)
    axes[0].set_ylabel("End-to-End Detection Latency (ms, log scale)")
    axes[0].set_title("Mean End-to-End Detection Latency")
    axes[0].set_ylim(0.01, max(means) * 4.5)
    for bar, m in zip(bars, means):
        axes[0].annotate(
            f"{m:.2f} ms",
            xy=(bar.get_x() + bar.get_width() / 2, m),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
        )

    speedup = means[2] / means[0] if means[0] > 0 else 0
    axes[0].text(
        0.5,
        0.92,
        f"Edge Speedup vs. Cloud: {speedup:.0f}x faster",
        transform=axes[0].transAxes,
        ha="center",
        fontsize=9.5,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#eef8ee", edgecolor="#2ca02c"),
    )

    axes[1].plot(edge_df["window_sec"], edge_df["e2e_latency_ms"], color="#2ca02c", linewidth=1.4, marker="o", markersize=2.5, label="Pi 5 Edge (4 Cores)")
    axes[1].plot(constrained_df["window_sec"], constrained_df["e2e_latency_ms"], color="#1f77b4", linewidth=1.3, marker="s", markersize=2.3, label="Pi 5 Constrained (1 Core)")
    axes[1].plot(cloud_df["window_sec"], cloud_df["cloud_e2e_latency_ms"], color="#d62728", linewidth=1.4, marker="^", markersize=2.5, label="Cloud-Style Baseline")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("Live Test Window (seconds)")
    axes[1].set_ylabel("Detection Latency (ms, log scale)")
    axes[1].set_title("Per-Window Latency Across 90s 3-Class Evaluation")
    axes[1].legend(loc="center right", frameon=True)

    fig.suptitle("Edge vs. Constrained Edge vs. Cloud-Style Detection Latency", fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    out_path = os.path.join(RESULTS_DIR, "fig3_edge_vs_cloud_latency.png")
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved {out_path}")


def plot_fig4_active_blocking():
    df = pd.read_csv(os.path.join(RESULTS_DIR, "edge_runtime_log.csv"))
    ds = pd.read_csv(os.path.join(RESULTS_DIR, "dataset.csv"))
    t = df["window_sec"]

    fig, axes = plt.subplots(2, 1, figsize=(11.0, 6.2), sharex=True, gridspec_kw={"height_ratios": [1.5, 1.0]})

    # Top panel: Traffic incoming vs forwarded vs dropped
    ax = axes[0]
    ax.plot(t, df["msg_rate"], color="#d62728", linewidth=1.6, linestyle="--", label="Incoming Broker Traffic (msg/s)")
    ax.plot(t, df["forwarded_msgs"], color="#1f77b4", linewidth=2.0, label="Forwarded Clean Traffic (msg/s)")
    ax.fill_between(t, 0, df["dropped_msgs"], color="#ff7f0e", alpha=0.28, label="Blocked / Dropped Attack Packets (msg/s)")

    # Shade Energy Attack (t=20..40) and Memory Attack (t=53..71)
    eng_rows = df[(df["prediction"] == 1) & (df["window_sec"] <= 45)]
    mem_rows = df[df["prediction"] == 2]
    if len(eng_rows) > 0:
        e_start, e_end = int(eng_rows["window_sec"].min()), int(eng_rows["window_sec"].max())
        ax.axvspan(e_start - 0.5, e_end + 0.5, color="#d62728", alpha=0.08, label="Energy Attack (Flood)")
        ax.text((e_start + e_end) / 2, df["msg_rate"].max() * 1.06, "Energy Attack\n(Flood Blocked)", ha="center", fontsize=8.8, color="#b02020", fontweight="bold")
    if len(mem_rows) > 0:
        m_start, m_end = int(mem_rows["window_sec"].min()), int(mem_rows["window_sec"].max())
        ax.axvspan(m_start - 0.5, m_end + 0.5, color="#8e44ad", alpha=0.10, label="Memory Attack (Retained)")
        ax.text((m_start + m_end) / 2, df["msg_rate"].max() * 1.06, "Memory Attack\n(Blocked + Purged)", ha="center", fontsize=8.8, color="#6c3483", fontweight="bold")

    ax.set_ylabel("Traffic Rate (msg/s)")
    ax.set_title("LiteShield-IoT 3-Class Live Mitigation: Energy Attack Blocking & Active Broker Memory Protection (90s)")
    ax.set_ylim(-5, df["msg_rate"].max() * 1.38)
    ax.legend(loc="upper center", ncol=3, frameon=True, fontsize=8.4)

    # Bottom panel: Protected Broker RAM vs Unprotected Growth Reference
    ax2 = axes[1]
    ax2.plot(t, df["broker_mem_mb"], color="#2ca02c", linewidth=2.2, label="Protected Mosquitto RAM (Active Retained Purge)")
    if len(eng_rows) > 0:
        ax2.axvspan(e_start - 0.5, e_end + 0.5, color="#d62728", alpha=0.07)
    if len(mem_rows) > 0:
        ax2.axvspan(m_start - 0.5, m_end + 0.5, color="#8e44ad", alpha=0.09)
        # Overlay actual unprotected growth rate from dataset.csv label=2 (+182.8 KB/s)
        unprot_rate_mb_s = ds[ds["label"] == 2]["broker_mem_growth_kb_s"].mean() / 1024.0
        base_ram = float(df.loc[df["window_sec"] == m_start, "broker_mem_mb"].iloc[0])
        unprot_t = np.arange(m_start, m_end + 1)
        unprot_ram = base_ram + (unprot_t - m_start) * unprot_rate_mb_s
        ax2.plot(unprot_t, unprot_ram, color="#8e44ad", linestyle=":", linewidth=2.0,
                 label=f"Unprotected Trajectory (+{unprot_rate_mb_s*1024:.0f} KB/s -> {unprot_ram[-1]:.1f} MB)")
        ax2.annotate(
            f"RAM Clamped at {df.loc[df['window_sec'] == m_end, 'broker_mem_mb'].iloc[0]:.1f} MB\n({int(df['purged_retained'].sum())} retained msgs purged)",
            xy=(m_end, float(df.loc[df["window_sec"] == m_end, "broker_mem_mb"].iloc[0])),
            xytext=(m_end + 3, base_ram + 2.2),
            arrowprops=dict(arrowstyle="->", color="#2ca02c", lw=1.5),
            fontsize=8.8,
            bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#2ca02c", alpha=0.95),
        )

    ax2.set_xlabel("Live Test Time (seconds)")
    ax2.set_ylabel("Mosquitto RAM (MB)")
    ax2.set_xlim(1, int(t.max()))
    ax2.set_ylim(6.5, max(13.0, df["broker_mem_mb"].max() + 4.5))
    ax2.legend(loc="upper left", frameon=True, fontsize=8.8)

    plt.tight_layout()
    out_path = os.path.join(RESULTS_DIR, "fig4_active_blocking.png")
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved {out_path}")


if __name__ == "__main__":
    os.makedirs(RESULTS_DIR, exist_ok=True)
    plot_fig1_resource_usage()
    plot_fig2_model_comparison()
    plot_fig3_edge_vs_cloud_latency()
    plot_fig4_active_blocking()
    print("All 4 updated 3-class publication plots generated successfully.")
