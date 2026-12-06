#SCRIPT ΠΟΥ ΔΙΑΒΑΖΕΙ ΤΑ CSV ΚΑΙ ΒΓΑΖΕΙ ΤΑ ΓΡΑΦΗΜΑΤΑ ΚΑΙ ΤΟΥΣ ΠΙΝΑΚΕΣ ΓΙΑ ΤΟ WORD
import csv
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
RESULTS_DIR = Path("results")
PLOTS_DIR = RESULTS_DIR / "plots"
#ΡΥΘΜΙΣΕΙΣ ΓΙΑ ΝΑ ΒΓΟΥΝ ΚΑΘΑΡΑ ΤΑ ΓΡΑΦΗΜΑΤΑ ΣΕ 300 DPI ΧΩΡΙΣ ΠΕΡΙΤΤΑ ΠΛΑΙΣΙΑ
plt.rcParams.update(
    {
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "font.size": 10,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)
#ΔΙΑΒΑΖΕΙ ΕΝΑ CSV ΚΑΙ ΤΟ ΓΥΡΝΑΕΙ ΣΕ ΛΙΣΤΑ ΜΕ ΛΕΞΙΚΑ
def _read_csv(path: Path) -> list[dict]:
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
#ΨΑΧΝΕΙ ΜΕΣΑ ΣΤΟ RESULTS ΠΟΙΑ ΣΕΝΑΡΙΑ ΕΧΟΥΝ AGGREGATED CSV ΚΑΙ ΤΑ ΦΟΡΤΩΝΕΙ
def _load_scenarios() -> dict[str, list[dict]]:
    scenarios = {}
    for sub in sorted(RESULTS_DIR.iterdir()):
        agg = sub / "aggregated.csv"
        if sub.is_dir() and agg.exists():
            scenarios[sub.name] = _read_csv(agg)
    return scenarios
#ΓΡΑΦΗΜΑ 1: THROUGHPUT ΚΑΙ GOODPUT ΓΙΑ ΚΑΘΕ ΜΕΓΕΘΟΣ ΠΑΚΕΤΟΥ ΜΕ ERROR BARS
def plot_throughput_vs_size(scenarios: dict[str, list[dict]]) -> None:
    n = len(scenarios)
    fig, axes = plt.subplots(1, n, figsize=(6.5 * n, 4.6), squeeze=False)
    for ax, (name, rows) in zip(axes[0], scenarios.items()):
        sizes = [int(r["packet_size"]) for r in rows]
        x = np.arange(len(sizes))
        wire = [float(r["wire_mbps_mean"]) for r in rows]
        wire_sd = [float(r["wire_mbps_std"]) for r in rows]
        good = [float(r["goodput_mbps_mean"]) for r in rows]
        good_sd = [float(r["goodput_mbps_std"]) for r in rows]
        ax.errorbar(x, wire, yerr=wire_sd, marker="o", capsize=3, linewidth=2, label="Wire Throughput (L2-L4)")
        ax.errorbar(x, good, yerr=good_sd, marker="s", capsize=3, linewidth=2, linestyle="--", label="UDP Goodput (Payload)")
        #ΒΑΖΕΙ ΚΟΚΚΙΝΗ ΓΡΑΜΜΗ ΣΤΑ 1472 BYTES ΠΟΥ ΕΙΝΑΙ ΤΟ ΟΡΙΟ ΤΟΥ MTU
        if 1472 in sizes:
            mtu_idx = sizes.index(1472)
            ax.axvline(mtu_idx, color="crimson", linestyle=":", linewidth=1.4, label="Ethernet MTU payload (1472 B)")
        ax.set_xticks(x)
        ax.set_xticklabels([str(s) for s in sizes], rotation=35)
        ax.set_xlabel("UDP Payload Size (bytes)")
        ax.set_ylabel("Throughput (Mbits/sec)")
        ax.set_title(f"Throughput vs Packet Size ({name})")
        ax.legend(fontsize=8.5)
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "fig1_throughput_vs_size.png")
    plt.close(fig)
#ΓΡΑΦΗΜΑ 2: ΠΩΣ ΠΑΕΙ ΤΟ THROUGHPUT ΣΤΟΝ ΧΡΟΝΟ ΓΙΑ ΕΠΙΛΕΓΜΕΝΑ ΜΕΓΕΘΗ (1Η ΕΠΑΝΑΛΗΨΗ)
def plot_throughput_over_time(scenarios: dict[str, list[dict]]) -> None:
    target_sizes = [64, 512, 1472, 4096]
    n = len(scenarios)
    fig, axes = plt.subplots(1, n, figsize=(6.5 * n, 4.4), squeeze=False)

    for ax, (name, rows) in zip(axes[0], scenarios.items()):
        avail = [int(r["packet_size"]) for r in rows]
        chosen = [s for s in target_sizes if s in avail] or avail[:4]
        #ΔΙΑΒΑΖΕΙ ΤΑ INTERVALS ΑΠΟ ΤΗΝ ΠΡΩΤΗ ΕΠΑΝΑΛΗΨΗ ΚΑΘΕ ΜΕΓΕΘΟΥΣ ΚΑΙ ΤΑ ΣΧΕΔΙΑΖΕΙ
        for size in chosen:
            iv_file = RESULTS_DIR / name / f"l{size}_r1_intervals.csv"
            if not iv_file.exists():
                continue
            iv_rows = _read_csv(iv_file)
            if not iv_rows:
                continue
            t_mid = [(float(r["t_start_s"]) + float(r["t_end_s"])) / 2.0 for r in iv_rows]
            bw = [float(r["wire_mbps"]) for r in iv_rows]
            ax.plot(t_mid, bw, marker="o", linewidth=1.8, label=f"{size} B")
        ax.set_xlabel("Time (sec)")
        ax.set_ylabel("Wire Throughput (Mbits/sec)")
        ax.set_title(f"Throughput over Time ({name}, rep 1)")
        ax.legend(title="UDP Payload", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "fig2_throughput_over_time.png")
    plt.close(fig)
#ΓΡΑΦΗΜΑ 3: ΠΑΝΩ JITTER ΜΕ ΑΠΩΛΕΙΕΣ ΚΑΙ ΚΑΤΩ OWD ΜΕ P99
def plot_jitter_and_owd(scenarios: dict[str, list[dict]]) -> None:
    n = len(scenarios)
    fig, axes = plt.subplots(2, n, figsize=(6.5 * n, 7.6), squeeze=False)
    for col, (name, rows) in enumerate(scenarios.items()):
        sizes = [int(r["packet_size"]) for r in rows]
        x = np.arange(len(sizes))
        #ΠΑΝΩ ΣΕΙΡΑ: JITTER MAD ΚΑΙ RFC 3550 ΜΑΖΙ ΜΕ ΜΠΑΡΕΣ ΓΙΑ ΤΙΣ ΑΠΩΛΕΙΕΣ
        ax_j = axes[0][col]
        mad = [float(r["mad_jitter_ms_mean"]) for r in rows]
        rfc = [float(r["rfc3550_jitter_ms_mean"]) for r in rows]
        loss = [float(r["loss_pct_mean"]) for r in rows]
        ax_j.plot(x, mad, marker="o", linewidth=2, label="Jitter MAD (ms)")
        ax_j.plot(x, rfc, marker="^", linewidth=2, linestyle="--", label="Jitter RFC 3550 (ms)")
        ax_j.set_xticks(x)
        ax_j.set_xticklabels([str(s) for s in sizes], rotation=35)
        ax_j.set_ylabel("Jitter (ms)")
        ax_j.set_title(f"Jitter & Packet Loss ({name})")
        #ΔΕΥΤΕΡΟΣ ΑΞΟΝΑΣ ΔΕΞΙΑ ΓΙΑ ΤΟ ΠΟΣΟΣΤΟ ΑΠΩΛΕΙΩΝ
        ax_loss = ax_j.twinx()
        ax_loss.bar(x, loss, alpha=0.22, color="crimson", width=0.55, label="Packet Loss (%)")
        ax_loss.set_ylabel("Packet Loss (%)", color="crimson")
        ax_loss.set_ylim(0, max(5.0, max(loss) * 1.25))
        ax_loss.grid(False)

        h1, l1 = ax_j.get_legend_handles_labels()
        h2, l2 = ax_loss.get_legend_handles_labels()
        ax_j.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left")
        #ΚΑΤΩ ΣΕΙΡΑ: ΑΠΛΟ OWD, ΔΙΟΡΘΩΜΕΝΟ OWD ΚΑΙ ΤΟ P99
        ax_o = axes[1][col]
        owd_naive = [float(r["owd_naive_mean_ms_mean"]) for r in rows]
        owd_comp = [float(r["owd_comp_mean_ms_mean"]) for r in rows]
        owd_p99 = [float(r["owd_comp_p99_ms_mean"]) for r in rows]

        ax_o.plot(x, owd_naive, marker="s", linewidth=1.8, linestyle="--", label="OWD Naive (RTT/2)")
        ax_o.plot(x, owd_comp, marker="o", linewidth=2, label="OWD Comp ((RTT-Δt)/2)")
        ax_o.plot(x, owd_p99, marker="d", linewidth=1.8, color="darkorange", label="OWD Comp P99")
        ax_o.set_xticks(x)
        ax_o.set_xticklabels([str(s) for s in sizes], rotation=35)
        ax_o.set_xlabel("UDP Payload Size (bytes)")
        ax_o.set_ylabel("One-Way Delay (ms)")
        ax_o.set_title(f"OWD & Tail Latency P99 ({name})")
        ax_o.legend(fontsize=8.5)
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "fig3_jitter_and_owd.png")
    plt.close(fig)
#ΓΡΑΦΗΜΑ 4: ΙΣΤΟΓΡΑΜΜΑ ΚΑΙ ECDF ΓΙΑ ΤΗΝ ΚΑΤΑΝΟΜΗ ΚΑΘΥΣΤΕΡΗΣΗΣ ΚΑΙ ΤΟ P99
def plot_tail_latency_distribution(scenarios: dict[str, list[dict]]) -> None:
    n = len(scenarios)
    fig, axes = plt.subplots(2, n, figsize=(6.5 * n, 7.4), squeeze=False)
    for col, name in enumerate(scenarios):
        #ΜΑΖΕΥΕΙ ΟΛΑ ΤΑ ΔΕΙΓΜΑΤΑ PROBES ΑΠΟ ΟΛΑ ΤΑ ΑΡΧΕΙΑ ΤΟΥ ΣΕΝΑΡΙΟΥ
        samples = []
        for pfile in sorted((RESULTS_DIR / name).glob("*_probes.csv")):
            for r in _read_csv(pfile):
                samples.append(float(r["owd_comp_ms"]))
        if not samples:
            continue
        arr = np.array(samples, dtype=float)
        mean_v = float(np.mean(arr))
        p50 = float(np.percentile(arr, 50))
        p95 = float(np.percentile(arr, 95))
        p99 = float(np.percentile(arr, 99))
        max_v = float(np.max(arr))
        #ΚΟΒΕΙ ΤΟ ΑΚΡΑΙΟ 0.2% ΜΟΝΟ ΣΤΗΝ ΕΙΚΟΝΑ ΓΙΑ ΝΑ ΜΗΝ ΧΑΛΑΕΙ Ο ΑΞΟΝΑΣ, ΤΑ ΚΑΝΟΝΙΚΑ ΝΟΥΜΕΡΑ ΜΕΝΟΥΝ ΣΤΑ LABELS
        upper_clip = float(np.percentile(arr, 99.8))
        clipped = arr[arr <= max(upper_clip, p99 * 1.1)]
        #ΠΑΝΩ ΣΕΙΡΑ: ΙΣΤΟΓΡΑΜΜΑ ΜΕ ΓΡΑΜΜΕΣ ΓΙΑ ΜΕΣΟ ΟΡΟ, P95 ΚΑΙ P99
        ax_h = axes[0][col]
        ax_h.hist(clipped, bins=60, density=True, alpha=0.65, color="steelblue", edgecolor="white")
        ax_h.axvline(mean_v, color="black", linestyle="-", linewidth=1.5, label=f"Mean = {mean_v:.4f} ms")
        ax_h.axvline(p95, color="darkorange", linestyle="--", linewidth=1.6, label=f"P95 = {p95:.4f} ms")
        ax_h.axvline(p99, color="crimson", linestyle="-.", linewidth=1.8, label=f"P99 = {p99:.4f} ms")
        ax_h.set_xlabel("Compensated OWD (ms)")
        ax_h.set_ylabel("Density")
        ax_h.set_title(f"OWD Distribution ({name}, n={len(arr)}, Max={max_v:.3f} ms)")
        ax_h.legend(fontsize=8.5)
        #ΚΑΤΩ ΣΕΙΡΑ: ΑΘΡΟΙΣΤΙΚΗ ΚΑΤΑΝΟΜΗ (ECDF) ΜΕ ΣΗΜΑΔΙΑ ΣΤΟ P50 ΚΑΙ P99
        ax_c = axes[1][col]
        sorted_arr = np.sort(arr)
        cdf = np.arange(1, len(sorted_arr) + 1) / len(sorted_arr) * 100.0
        ax_c.plot(sorted_arr, cdf, linewidth=2, color="navy")
        ax_c.axhline(99, color="crimson", linestyle=":", linewidth=1.3)
        ax_c.axvline(p99, color="crimson", linestyle="-.", linewidth=1.5, label=f"P99 = {p99:.4f} ms")
        ax_c.axvline(p50, color="seagreen", linestyle="--", linewidth=1.4, label=f"P50 = {p50:.4f} ms")
        ax_c.set_xlim(left=0, right=max(upper_clip, p99 * 1.15))
        ax_c.set_ylim(0, 101)
        ax_c.set_xlabel("Compensated OWD (ms)")
        ax_c.set_ylabel("Cumulative Percentage (%)")
        ax_c.set_title(f"OWD Empirical CDF ({name})")
        ax_c.legend(fontsize=8.5, loc="lower right")

    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "fig4_tail_latency_distribution.png")
    plt.close(fig)
#ΦΤΙΑΧΝΕΙ ΕΤΟΙΜΟΥΣ ΠΙΝΑΚΕΣ ΣΕ MARKDOWN ΓΙΑ ΝΑ ΤΟΥΣ ΠΕΡΑΣΟΥΜΕ ΣΤΟ WORD
def export_markdown_tables(scenarios: dict[str, list[dict]]) -> None:
    lines = ["# Συγκεντρωτικοί Πίνακες Μετρήσεων\n"]
    for name, rows in scenarios.items():
        lines.append(f"## Σενάριο: {name}\n")
        lines.append(
            "| Payload (B) | Wire (Mbps) | Goodput (Mbps) | Loss (%) | "
            "Jitter MAD (ms) | Jitter RFC3550 (ms) | OWD Naive (ms) | "
            "OWD Comp (ms) | Δt_s (ms) | P95 (ms) | P99 (ms) |"
        )
        lines.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in rows:
            lines.append(
                f"| {r['packet_size']} "
                f"| {float(r['wire_mbps_mean']):.2f} ± {float(r['wire_mbps_std']):.2f} "
                f"| {float(r['goodput_mbps_mean']):.2f} "
                f"| {float(r['loss_pct_mean']):.2f} "
                f"| {float(r['mad_jitter_ms_mean']):.4f} "
                f"| {float(r['rfc3550_jitter_ms_mean']):.4f} "
                f"| {float(r['owd_naive_mean_ms_mean']):.4f} "
                f"| {float(r['owd_comp_mean_ms_mean']):.4f} "
                f"| {float(r['turnaround_mean_ms_mean']):.5f} "
                f"| {float(r['owd_comp_p95_ms_mean']):.4f} "
                f"| {float(r['owd_comp_p99_ms_mean']):.4f} |"
            )
        lines.append("")

    out_md = PLOTS_DIR / "tables_summary.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved tables -> {out_md}")
#ΦΤΙΑΧΝΕΙ ΤΟΝ ΦΑΚΕΛΟ PLOTS, ΦΟΡΤΩΝΕΙ ΤΑ ΔΕΔΟΜΕΝΑ ΚΑΙ ΒΓΑΖΕΙ ΟΛΑ ΤΑ ΓΡΑΦΗΜΑΤΑ ΚΑΙ ΤΟΥΣ ΠΙΝΑΚΕΣ
def main() -> None:
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = _load_scenarios()
    if not scenarios:
        print("No scenario data found under results/<scenario>/aggregated.csv")
        return
    plot_throughput_vs_size(scenarios)
    plot_throughput_over_time(scenarios)
    plot_jitter_and_owd(scenarios)
    plot_tail_latency_distribution(scenarios)
    export_markdown_tables(scenarios)
    print(f"All 4 figures saved in: {PLOTS_DIR.resolve()}")

#ΑΡΧΗ
if __name__ == "__main__":
    main()