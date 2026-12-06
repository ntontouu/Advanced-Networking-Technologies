# End-to-End Network Performance Measurement Tool

A custom Client–Server active measurement tool written in Python 3 (standard library only for the measurement core) that evaluates end-to-end **Wire Throughput**, **UDP Goodput**, **Packet Loss**, **Jitter** (MAD IAT & RFC 3550), **ACK-Compensated One-Way Delay (OWD)**, and **Tail Latency** ($P50$, $P95$, $P99$, $Max$).

## Architecture & Design Highlights

* **Hybrid TCP/UDP Protocol (Single Port):**
  * **TCP Control Channel (`TCP_NODELAY`, JSON-lines):** Handles parameter negotiation (`START` / `READY`), phase synchronization (`STOP_DATA` / `DATA_DONE`, `START_PROBES` / `PROBES_READY`), and reliable delivery of server-verified metrics (`FINISH` / `SUMMARY`).
  * **UDP Data Plane (Binary `struct`):** Carries the high-rate measurement flood (`DATA_STRUCT`, 16 B) and OWD probe/reply pairs (`ACK_STRUCT`, 24 B) without TCP flow/congestion control interference.
* **L2–L4 Header Accounting:** Automatically detects IPv4 (`+42 B`: 14 B Ethernet II + 20 B IPv4 + 8 B UDP) or IPv6 (`+62 B`) to report both **Wire Throughput** and payload-only **UDP Goodput**.
* **ACK-Compensated OWD:** Instead of relying solely on $\text{RTT}/2$, the server timestamps its internal processing turnaround time ($\Delta t_s = t_{\text{out}} - t_{\text{in}}$) and embeds it in `MSG_PROBE_ACK`, allowing the client to compute:
  $$\text{OWD}_{\text{comp}} = \frac{\text{RTT} - \Delta t_s}{2}$$
* **Low-Noise Measurement Engineering:**
  * Monotonic nanosecond timing via `time.perf_counter_ns()` (immune to wall-clock/NTP jumps and I/O blocking stalls).
  * Zero-allocation hot loops using prefilled `bytearray` buffers, `struct.Struct.pack_into()`, and `socket.recvfrom_into()`.
  * Garbage collector disabled (`gc.disable()`) during active send/receive loops and 4 MB socket buffers (`SO_SNDBUF` / `SO_RCVBUF`).
  * Local TX backpressure handling for OS queue saturation (`WSAENOBUFS` / `WinError 10055` / `ENOBUFS`) on wireless adapters.
  * Server-side measurement duration strictly bounded between the first and last received `MSG_DATA` packet (excluding handshake and trailing socket timeouts).

## Project Files

| File | Description |
|---|---|
| `netperf.py` | Unified CLI entry point (`main()`) parsing and validating server/client flags. |
| `wire.py` | Binary packet framing (`DATA_STRUCT`, `ACK_STRUCT`), L2–L4 overhead detection, buffer pre-allocation, and TCP JSON-line helpers. |
| `stats.py` | $O(1)$-memory streaming statistics (`StreamStats`: throughput, loss, out-of-order, MAD & RFC 3550 jitter) and linear-interpolated percentiles. |
| `server.py` | Hybrid TCP/UDP server with UDP drain, background TCP control watcher thread, final-interval flush, and OWD probe echo with $\Delta t_s$ measurement. |
| `client.py` | Hybrid TCP/UDP client implementing the UDP flood, backpressure handling, serial OWD probing (200 ms timeout), console summary, and CSV export. |
| `run_experiments.py` | Automated runner for UDP payload-size sweeps across multiple repetitions (`raw_runs.csv`, `aggregated.csv`). |
| `plot_results.py` | Generates 300 DPI plots (`fig1`–`fig4`) and Markdown summary tables (`tables_summary.md`) from experiment CSVs. |
| `make_theory_diagrams.py` | Generates 300 DPI protocol sequence, packet layout, and OWD timing diagrams. |

## Requirements

* **Core measurement tool:** Python 3.10+ (standard library only, no external dependencies).
* **Plotting & diagram scripts:** `matplotlib`, `numpy`

```bash
pip install matplotlib numpy
```

## CLI Parameters

| Flag | Mode | Default | Description |
|---|:---:|:---:|---|
| `--S` | Server | — | Run in server mode (mutually exclusive with `--C`). |
| `--C` | Client | — | Run in client mode (mutually exclusive with `--S`). |
| `--a` | Both | *(required)* | Server bind IP (e.g. `127.0.0.1`, `0.0.0.0`) or target server IP. |
| `--p` | Both | `5001` | TCP/UDP port (`1–65535`). |
| `--i` | Both | `1.0` | Periodic reporting interval in seconds (`0` disables periodic output). |
| `--l` | Client | `1024` | UDP payload size in bytes (`16–65507`). |
| `--t` | Client | `10.0` | Data flood duration in seconds. |
| `--probes` | Client | `200` | Number of OWD probes sent in Phase 2. |
| `--out` | Client | `None` | Output prefix for exporting `_intervals.csv` and `_probes.csv`. |

## Usage

### 1. Localhost Test

Start the server:
```bash
python3 netperf.py --S --a 127.0.0.1 --p 5001 --i 1
```

Start the client in a second terminal:
```bash
python3 netperf.py --C --a 127.0.0.1 --p 5001 --i 1 --l 1024 --t 5 --out run_1024
```

### 2. Two-Host LAN / Wi-Fi Test

Ensure inbound **TCP and UDP** traffic on port `5001` is allowed in the server host's firewall, then bind to all interfaces:
```bash
python3 netperf.py --S --a 0.0.0.0 --p 5001 --i 1
```

From the client host, target the server's LAN/Wi-Fi IPv4 address:
```bash
python3 netperf.py --C --a 192.168.2.4 --p 5001 --i 1 --l 1472 --t 10
```

### 3. Automated Sweep & Plotting

Run the full 9-size sweep (`64, 128, 256, 512, 1024, 1400, 1472, 4096, 8192 B`) × 5 repetitions:
```bash
python3 run_experiments.py --scenario localhost --a 127.0.0.1 --p 5001 --t 5 --reps 5 --probes 300
python3 run_experiments.py --scenario wifi --a 192.168.2.4 --p 5001 --t 5 --reps 5 --probes 30
python3 plot_results.py
```

Generated figures and summary tables are saved under `results/plots/`.

## Summary of Experimental Findings

Experiments were conducted across two environments (`localhost` loopback and an IEEE 802.11 `wifi` link between two Windows hosts, 45 runs per scenario):

* **Header Overhead:** At `64 B` payload, L2–L4 headers (`+42 B`) account for **39.6%** of wire traffic (`69.14` vs `41.75 Mbps` on `localhost`; `3.66` vs `2.21 Mbps` on `wifi`), dropping to **2.8%** at `1472 B` and **0.5%** at `8192 B`.
* **MTU Boundary & IP Fragmentation (`wifi`):** Wire throughput peaks at **17.46 Mbps** at the exact IPv4 Ethernet MTU payload (`1472 B`). Above `1472 B`, IP fragmentation degrades throughput (`15.55 Mbps` at `4096 B`), introduces packet loss (`0.01%`), and increases MAD jitter from `1.30 ms` to **4.02 ms** (`4096 B`) and **6.13 ms** (`8192 B`).
* **Tail Latency ($P99$):** On `localhost` ($n = 13{,}500$), latency stays tightly clustered ($P50 = 0.0377\text{ ms}$, $P99 = 0.0701\text{ ms}$). On `wifi` ($n = 1{,}350$), the distribution is heavily right-skewed and bimodal, with $P99 = 15.91\text{ ms}$ (~10× the median of `1.62 ms`) and spikes up to `42.38 ms` caused by 802.11 MAC retransmissions.
* **$\Delta t_s$ Compensation Impact:** Subtracting server turnaround time ($\Delta t_s \approx 1.9\ \mu\text{s}$ on `localhost`) removes a systematic **~2.4%** overestimation compared to $\text{RTT}/2$, whereas on `wifi` (`1.7–7.5 ms` OWD) channel/queuing delay dominates (`<0.5%` adjustment).
* **Observed Anomalies:** Transient OS background scheduling on `localhost` caused a throughput drop and `4.90%` loss at `4096 B`; on `wifi`, `64 B` flooding triggered severe TX/AP bufferbloat (~15 s extra drain time after a 5 s flood) while local backpressure + 802.11 Link-Layer ARQ kept packet loss at `0.00%` up to `1472 B`.
