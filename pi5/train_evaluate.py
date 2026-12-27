import os
import time
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.naive_bayes import GaussianNB
from sklearn.tree import DecisionTreeClassifier, export_text

# 7 drift-free Alwaisi et al. (2024) Host + Network features:
# Host-centric: PMIC Energy (power_w), CPU (cpu_pct), Broker Memory Growth (broker_mem_growth_kb_s)
# Network-centric: msg_rate, avg_payload_bytes, mean_inter_arrival_ms, unique_topics
FEATURE_COLS = [
    "power_w",
    "cpu_pct",
    "broker_mem_growth_kb_s",
    "msg_rate",
    "avg_payload_bytes",
    "mean_inter_arrival_ms",
    "unique_topics",
]


def temporal_stratified_split(df, test_ratio=0.30):
    """Chronological per-class split: first 70% train, last 30% unseen future test."""
    train_parts = []
    test_parts = []
    for cls in sorted(df["label"].unique()):
        cls_df = df[df["label"] == cls].reset_index(drop=True)
        split_idx = int(len(cls_df) * (1.0 - test_ratio))
        train_parts.append(cls_df.iloc[:split_idx])
        test_parts.append(cls_df.iloc[split_idx:])
    return pd.concat(train_parts, ignore_index=True), pd.concat(test_parts, ignore_index=True)


def main():
    df = pd.read_csv("dataset.csv")
    print(f"Dataset shape: {df.shape} | Nulls: {int(df.isna().sum().sum())} | Features ({len(FEATURE_COLS)}): {FEATURE_COLS}")

    train_df, test_df = temporal_stratified_split(df, test_ratio=0.30)
    X_train = train_df[FEATURE_COLS].to_numpy(dtype=np.float64)
    y_train = train_df["label"].to_numpy(dtype=np.int64)
    X_test = test_df[FEATURE_COLS].to_numpy(dtype=np.float64)
    y_test = test_df["label"].to_numpy(dtype=np.int64)
    print(f"Chronological 70/30 split -> Train: {len(X_train)}, Unseen Future Test: {len(X_test)}")

    y_train_bin = (y_train > 0).astype(int)
    y_test_bin = (y_test > 0).astype(int)
    best_th, best_f1 = 0, -1.0
    for th in range(5, 80):
        f1_th = f1_score(y_train_bin, (X_train[:, 3] >= th).astype(int))
        if f1_th > best_f1:
            best_f1, best_th = f1_th, th
    th_pred = (X_test[:, 3] >= best_th).astype(int)
    print(
        f"Simple Rate Threshold Baseline (Normal vs Abnormal, msg_rate >= {best_th}): "
        f"Binary Acc={accuracy_score(y_test_bin, th_pred):.4f}, Binary F1={f1_score(y_test_bin, th_pred):.4f}"
    )

    models = [
        ("Decision Tree", DecisionTreeClassifier(max_depth=10, random_state=42), "model_dt.pkl"),
        ("Random Forest", RandomForestClassifier(n_estimators=100, max_depth=15, random_state=42), "model_rf.pkl"),
        ("Naive Bayes", GaussianNB(), "model_nb.pkl"),
    ]

    results = []
    n_repeats = 10

    for name, clf, pkl_name in models:
        t0 = time.perf_counter()
        clf.fit(X_train, y_train)
        train_time_s = time.perf_counter() - t0

        y_pred = clf.predict(X_test)
        acc_3c = accuracy_score(y_test, y_pred)
        prec_m = precision_score(y_test, y_pred, average="macro", zero_division=0)
        rec_m = recall_score(y_test, y_pred, average="macro", zero_division=0)
        f1_m = f1_score(y_test, y_pred, average="macro", zero_division=0)

        y_pred_bin = (y_pred > 0).astype(int)
        bin_acc = accuracy_score(y_test_bin, y_pred_bin)
        tn, fp, fn, tp = confusion_matrix(y_test_bin, y_pred_bin, labels=[0, 1]).ravel()
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0

        for i in range(min(5, len(X_test))):
            clf.predict(X_test[i : i + 1])

        t_inf_start = time.perf_counter()
        total_calls = 0
        for _ in range(n_repeats):
            for i in range(len(X_test)):
                clf.predict(X_test[i : i + 1])
                total_calls += 1
        inf_time_ms = ((time.perf_counter() - t_inf_start) / total_calls) * 1000.0

        joblib.dump(clf, pkl_name)
        size_kb = os.path.getsize(pkl_name) / 1024.0

        print(f"\n--- {name} ---")
        print(f"Stage-1 Binary (Normal vs Abnormal): Acc={bin_acc:.4f}, FPR={fpr:.4f}, FNR={fnr:.4f} (TN={tn}, FP={fp}, FN={fn}, TP={tp})")
        print(f"Stage-2 3-Class (Normal/Energy/Memory): Acc={acc_3c:.4f}, Macro-F1={f1_m:.4f}")
        print("3x3 Confusion Matrix (rows=true, cols=pred [Normal, Energy, Memory]):")
        print(confusion_matrix(y_test, y_pred, labels=[0, 1, 2]))
        if name == "Decision Tree":
            print("\nDecision Tree Rules:")
            print(export_text(clf, feature_names=FEATURE_COLS))

        results.append(
            {
                "Model": name,
                "Accuracy": round(acc_3c, 6),
                "Binary_Acc": round(bin_acc, 6),
                "Precision": round(prec_m, 6),
                "Recall": round(rec_m, 6),
                "F1_Score": round(f1_m, 6),
                "FPR": round(fpr, 6),
                "FNR": round(fnr, 6),
                "Training_Time_s": round(train_time_s, 6),
                "Inference_Time_ms": round(inf_time_ms, 4),
                "Model_Size_KB": round(size_kb, 2),
            }
        )

    metrics_df = pd.DataFrame(results)
    metrics_df.to_csv("model_metrics.csv", index=False)
    print("\n=== 3-Class Model Benchmark Results (Pi 5, 7 Drift-Free Host+Network Features) ===")
    print(metrics_df.to_string(index=False))


if __name__ == "__main__":
    main()
