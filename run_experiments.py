#!/usr/bin/env python3
#ΑΥΤΟΜΑΤΟ SCRIPT ΠΟΥ ΤΡΕΧΕΙ ΟΛΑ ΤΑ ΠΕΙΡΑΜΑΤΑ ΜΟΝΟ ΤΟΥ ΓΙΑ ΔΙΑΦΟΡΑ ΜΕΓΕΘΗ ΚΑΙ ΕΠΑΝΑΛΗΨΕΙΣ
import argparse
import csv
from pathlib import Path
import statistics
import time
from client import run_client
#ΤΑ ΜΕΓΕΘΗ ΠΑΚΕΤΩΝ ΠΟΥ ΔΟΚΙΜΑΖΕΙ ΑΝ ΔΕΝ ΔΩΣΟΥΜΕ ΔΙΚΑ ΜΑΣ
DEFAULT_SIZES = [64, 128, 256, 512, 1024, 1400, 1472, 4096, 8192]
#ΟΙ ΣΤΗΛΕΣ ΠΟΥ ΘΑ ΓΡΑΨΕΙ ΣΤΟ CSV ΜΕ ΟΛΑ ΤΑ ΑΚΑΤΕΡΓΑΣΤΑ ΑΠΟΤΕΛΕΣΜΑΤΑ
RAW_FIELDS = [
    "scenario",
    "packet_size",
    "rep",
    "duration_s",
    "sent_packets",
    "rx_packets",
    "lost_packets",
    "loss_pct",
    "out_of_order",
    "wire_mbps",
    "goodput_mbps",
    "mean_iat_ms",
    "mad_jitter_ms",
    "rfc3550_jitter_ms",
    "turnaround_mean_ms",
    "owd_naive_mean_ms",
    "owd_comp_mean_ms",
    "owd_comp_p50_ms",
    "owd_comp_p95_ms",
    "owd_comp_p99_ms",
    "owd_comp_max_ms",
]
#ΠΟΙΕΣ ΜΕΤΡΙΚΕΣ ΘΑ ΜΑΖΕΨΕΙ ΓΙΑ ΝΑ ΒΓΑΛΕΙ ΜΕΣΟ ΟΡΟ ΚΑΙ ΤΥΠΙΚΗ ΑΠΟΚΛΙΣΗ
AGG_METRICS = [
    "wire_mbps",
    "goodput_mbps",
    "loss_pct",
    "mad_jitter_ms",
    "rfc3550_jitter_ms",
    "turnaround_mean_ms",
    "owd_naive_mean_ms",
    "owd_comp_mean_ms",
    "owd_comp_p95_ms",
    "owd_comp_p99_ms",
]
#ΜΑΖΕΥΕΙ ΤΙΣ ΕΠΑΝΑΛΗΨΕΙΣ ΑΝΑ ΜΕΓΕΘΟΣ ΠΑΚΕΤΟΥ ΚΑΙ ΒΓΑΖΕΙ ΜΕΣΟ ΟΡΟ ΚΑΙ STD
def _aggregate(rows: list[dict], scenario: str) -> list[dict]:
    by_size: dict[int, list[dict]] = {}
    for r in rows:
        by_size.setdefault(int(r["packet_size"]), []).append(r)
    summary_rows = []
    for size in sorted(by_size):
        group = by_size[size]
        out: dict[str, str | int | float] = {
            "scenario": scenario,
            "packet_size": size,
            "reps": len(group),
        }
        #ΓΙΑ ΚΑΘΕ ΜΕΤΡΙΚΗ ΥΠΟΛΟΓΙΖΕΙ ΜΕΣΟ ΟΡΟ ΚΑΙ ΑΠΟΚΛΙΣΗ (ΑΝ ΕΧΕΙ ΠΑΝΩ ΑΠΟ 1 ΕΠΑΝΑΛΗΨΗ)
        for m in AGG_METRICS:
            vals = [float(r[m]) for r in group]
            out[f"{m}_mean"] = round(statistics.mean(vals), 5)
            out[f"{m}_std"] = round(statistics.stdev(vals), 5) if len(vals) > 1 else 0.0
        summary_rows.append(out)
    return summary_rows
#ΔΙΑΒΑΖΕΙ ΤΑ ΟΡΙΣΜΑΤΑ, ΤΡΕΧΕΙ ΤΟΝ CLIENT ΞΑΝΑ ΚΑΙ ΞΑΝΑ ΚΑΙ ΣΩΖΕΙ ΤΑ CSV
def main() -> None:
    parser = argparse.ArgumentParser(description="Run automated netperf sweeps.")
    parser.add_argument("--scenario", required=True, help="Label e.g. localhost, wifi, lan")
    parser.add_argument("--a", dest="address", required=True, help="Server IP address")
    parser.add_argument("--p", dest="port", type=int, default=5001, help="Server port")
    parser.add_argument("--i", dest="interval", type=float, default=1.0, help="Interval in sec")
    parser.add_argument("--t", dest="duration", type=float, default=5.0, help="Duration per run (s)")
    parser.add_argument("--reps", type=int, default=5, help="Repetitions per packet size")
    parser.add_argument("--probes", type=int, default=300, help="OWD probes per run")
    parser.add_argument("--sizes", type=int, nargs="+", default=DEFAULT_SIZES, help="UDP payload sizes")
    parser.add_argument("--outdir", default="results", help="Root output directory")
    args = parser.parse_args()

    #ΦΤΙΑΧΝΕΙ ΤΟΝ ΦΑΚΕΛΟ ΤΟΥ ΣΕΝΑΡΙΟΥ ΑΝ ΔΕΝ ΥΠΑΡΧΕΙ ΗΔΗ
    scen_dir = Path(args.outdir) / args.scenario
    scen_dir.mkdir(parents=True, exist_ok=True)

    raw_rows: list[dict] = []
    total_runs = len(args.sizes) * args.reps
    idx = 0
    #ΛΟΥΠΑΡΕΙ ΟΛΑ ΤΑ ΜΕΓΕΘΗ ΚΑΙ ΟΛΕΣ ΤΙΣ ΕΠΑΝΑΛΗΨΕΙΣ ΚΑΙ ΚΑΛΕΙ ΤΟΝ CLIENT
    for size in args.sizes:
        for rep in range(1, args.reps + 1):
            idx += 1
            print(f"\n>>> [{idx}/{total_runs}] scenario={args.scenario} | size={size} B | rep={rep}/{args.reps}")
            prefix = str(scen_dir / f"l{size}_r{rep}")
            res = run_client(
                server_ip=args.address,
                port=args.port,
                interval=args.interval,
                packet_size=size,
                duration=args.duration,
                probe_count=args.probes,
                out_prefix=prefix,
            )
            s = res["server_stats"]
            p = res["probe_stats"]
            #ΚΡΑΤΑΕΙ ΤΑ ΝΟΥΜΕΡΑ ΤΗΣ ΣΥΓΚΕΚΡΙΜΕΝΗΣ ΕΚΤΕΛΕΣΗΣ ΣΤΗ ΛΙΣΤΑ
            raw_rows.append(
                {
                    "scenario": args.scenario,
                    "packet_size": size,
                    "rep": rep,
                    "duration_s": s["duration_s"],
                    "sent_packets": s["sent_packets"],
                    "rx_packets": s["rx_packets"],
                    "lost_packets": s["lost_packets"],
                    "loss_pct": s["loss_pct"],
                    "out_of_order": s["out_of_order"],
                    "wire_mbps": s["wire_mbps"],
                    "goodput_mbps": s["goodput_mbps"],
                    "mean_iat_ms": s["mean_iat_ms"],
                    "mad_jitter_ms": s["mad_jitter_ms"],
                    "rfc3550_jitter_ms": s["rfc3550_jitter_ms"],
                    "turnaround_mean_ms": p.get("turnaround_mean_ms", 0.0),
                    "owd_naive_mean_ms": p.get("owd_naive_mean_ms", 0.0),
                    "owd_comp_mean_ms": p.get("owd_comp_mean_ms", 0.0),
                    "owd_comp_p50_ms": p.get("owd_comp_p50_ms", 0.0),
                    "owd_comp_p95_ms": p.get("owd_comp_p95_ms", 0.0),
                    "owd_comp_p99_ms": p.get("owd_comp_p99_ms", 0.0),
                    "owd_comp_max_ms": p.get("owd_comp_max_ms", 0.0),
                }
            )
            time.sleep(0.5)  #ΚΑΝΕΙ ΜΙΣΟ ΔΕΥΤΕΡΟΛΕΠΤΟ ΠΑΥΣΗ ΓΙΑ ΝΑ ΑΔΕΙΑΣΟΥΝ ΤΑ BUFFERS ΑΝΑΜΕΣΑ ΣΤΑ RUNS
    #ΣΩΖΕΙ ΟΛΑ ΤΑ ΑΚΑΤΕΡΓΑΣΤΑ RUNS ΣΕ ΕΝΑ CSV
    raw_path = scen_dir / "raw_runs.csv"
    with raw_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        w.writeheader()
        w.writerows(raw_rows)
    #ΥΠΟΛΟΓΙΖΕΙ ΤΟΥΣ ΜΕΣΟΥΣ ΟΡΟΥΣ ΚΑΙ ΤΟΥΣ ΣΩΖΕΙ ΣΤΟ ΣΥΓΚΕΝΤΡΩΤΙΚΟ CSV
    agg_rows = _aggregate(raw_rows, args.scenario)
    agg_path = scen_dir / "aggregated.csv"
    with agg_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(agg_rows[0].keys()))
        w.writeheader()
        w.writerows(agg_rows)

    print(f"\nDone! Saved:\n  - {raw_path}\n  - {agg_path}")

#ΞΕΚΙΝΑΕΙ ΤΟ SCRIPT
if __name__ == "__main__":
    main()