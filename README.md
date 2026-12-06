[![University](https://img.shields.io/badge/University-University%20of%20Ioannina-blue.svg)](https://www.uoi.gr)
[![Course](https://img.shields.io/badge/Course-Advanced%20Networking%20Technologies-orange.svg)](https://ecourse.uoi.gr/)
[![Topic](https://img.shields.io/badge/Topic-Network%20Performance%20Measurement-success.svg)]()
[![Language](https://img.shields.io/badge/Language-Python-blueviolet.svg)](https://www.python.org/)

# End-to-End Network Performance Measurement Tool

A custom Python 3 Client–Server active measurement tool using a hybrid **TCP control / UDP data** architecture. Developed for the *Advanced Networking Technologies* course (MSc in Computer Science & Networks) to measure **Wire Throughput**, **UDP Goodput**, **Packet Loss**, **Jitter (MAD & RFC 3550)**, **ACK-Compensated One-Way Delay (OWD)**, and **Tail Latency ($P95$, $P99$)** across loopback and wireless links.

> 🇬🇷 Greek version available in [README-el.md](README-el.md).

## 📚 Table of Contents
- [Overview](#-overview)
- [Theoretical Background & Design](#-theoretical-background--design)
- [Project Structure & Code Architecture](#-project-structure--code-architecture)
- [Experimental Results & Analysis](#-experimental-results--analysis)
- [Getting Started & Execution](#-getting-started--execution)
- [Author & Academic Use](#-author--academic-use)

## 🔍 Overview
This project implements a zero-dependency (stdlib-only) measurement core designed to characterize network performance accurately without interference from TCP congestion control or runtime noise. A dedicated **TCP control channel** (`TCP_NODELAY`, newline-delimited JSON) coordinates session parameters, phase transitions, and reliable summary exchange, while a **UDP data plane** on the same port handles the high-rate measurement flood and OWD probe/ACK packets.

## 📐 Theoretical Background & Design
- **Wire Throughput vs. UDP Goodput:** Accounts for lower-layer framing overhead ($H = +42\text{ B}$ for Ethernet II 14 B + IPv4 20 B + UDP 8 B; $+62\text{ B}$ for IPv6) over the actual server-side reception window $\Delta T = t_{\text{last\_rx}} - t_{\text{first\_rx}}$:
  $$R_{\text{wire}} = \frac{8 \cdot \sum_{i=1}^{N} (L_i + H)}{\Delta T \cdot 10^6}\ \text{(Mbits/s)}, \qquad R_{\text{goodput}} = \frac{8 \cdot \sum_{i=1}^{N} L_i}{\Delta T \cdot 10^6}\ \text{(Mbits/s)}$$
- **Dual Jitter Estimation ($O(1)$ memory):** Computes both Mean Absolute Difference of Inter-Arrival Times ($J_{\text{MAD}}$) and the smoothed **RFC 3550** transit-time jitter estimator, which cancels out static clock offsets between hosts:
  $$J_k = J_{k-1} + \frac{|D(k-1, k)| - J_{k-1}}{16}, \qquad D(k-1,k) = (r_k - r_{k-1}) - (s_k - s_{k-1})$$
- **ACK-Compensated One-Way Delay (OWD):** Improves upon naive $\text{RTT}/2$ by measuring the server's internal turnaround time ($\Delta t_s = t_{\text{out}} - t_{\text{in}}$) with its local monotonic clock and embedding it in `MSG_PROBE_ACK`:
  $$\text{OWD}_{\text{comp}} = \frac{\text{RTT} - \Delta t_s}{2}$$
- **Tail Latency ($P50$, $P95$, $P99$, $Max$):** Computes linear-interpolated percentiles over all compensated OWD probe samples to capture right-skewed delay tails.
- **Measurement Accuracy Engineering:** Uses `time.perf_counter_ns()` monotonic nanosecond timestamps, pre-allocated zero-allocation buffers (`bytearray`, `struct.Struct.pack_into()`, `socket.recvfrom_into()`), temporary Garbage Collector suspension (`gc.disable()`), 4 MB socket buffers, a background TCP control watcher thread, and local TX backpressure handling (`WinError 10055` / `WSAENOBUFS` / `ENOBUFS`).

## 🛠️ Project Structure & Code Architecture

| File | Description |
| :--- | :--- |
| `netperf.py` | Unified CLI entry point (`main()`) parsing and validating `--S`/`--C`, `--a`, `--p`, `--i`, `--l`, `--t`, `--probes`, and `--out`. |
| `wire.py` | Binary UDP framing (`DATA_STRUCT` 16 B, `ACK_STRUCT` 24 B), automatic IPv4/IPv6 header overhead detection, buffer pre-allocation, and TCP JSON-line helpers. |
| `stats.py` | Online $O(1)$-memory `StreamStats` (throughput, loss, out-of-order, MAD & RFC 3550 jitter) and `summarize_probes()` percentile calculations. |
| `server.py` | Hybrid TCP/UDP server with stale-packet drain, background TCP control watcher, final-interval flush, and OWD probe echo with $\Delta t_s$ measurement. |
| `client.py` | Hybrid TCP/UDP client implementing the UDP flood with `WSAENOBUFS` backpressure, serial OWD probing (200 ms timeout), console summary, and CSV export. |
| `run_experiments.py` | Automated experiment runner for 9-size UDP payload sweeps across multiple repetitions, exporting `raw_runs.csv` and `aggregated.csv`. |
| `plot_results.py` | Generates 300 DPI experimental plots (`fig1`–`fig4`) and Markdown summary tables (`tables_summary.md`) via `matplotlib` and `numpy`. |
| `make_theory_diagrams.py` | Generates 300 DPI protocol sequence, frame/MTU layout, and OWD timing diagrams. |
| `results/` | Raw per-run CSVs, aggregated statistics, and 300 DPI plots for `localhost` and `wifi` scenarios. |
| `README.md` / `README-el.md` | Project documentation and execution instructions in English and Greek. |

## 📊 Experimental Results & Analysis
Evaluated across 9 UDP payload sizes (`64, 128, 256, 512, 1024, 1400, 1472, 4096, 8192 B`) × 5 repetitions (`--t 5 s`) on both **`localhost` loopback** ($n = 13{,}500$ probes) and a two-host **IEEE 802.11 `wifi`** link ($n = 1{,}350$ probes, 0% probe loss):

- **Header Overhead (`64 B` vs. `8192 B`):** At `64 B`, L2–L4 headers (`+42 B`) represent **39.6%** of wire traffic (`69.14` vs. `41.75 Mbps` on `localhost`; `3.66` vs. `2.21 Mbps` on `wifi`), falling to **2.8%** at `1472 B` and **0.5%** at `8192 B`.
- **Scaling & MTU Limit (`1472 B`):** On `localhost`, CPU syscall rate governs throughput, scaling almost linearly up to **4740.31 Mbps** at `8192 B`. On `wifi`, wire throughput peaks at **17.46 Mbps** at the exact IPv4 Ethernet MTU payload (`1472 B`); exceeding the MTU triggers **IP Fragmentation**, dropping throughput (`15.55 Mbps` at `4096 B`), introducing packet loss (`0.01%`), and spiking MAD jitter from `1.30 ms` to **4.02 ms** (`4096 B`) and **6.13 ms** (`8192 B`).
- **OWD & $\Delta t_s$ Compensation:** On `localhost`, subtracting server turnaround ($\Delta t_s \approx 1.9\ \mu\text{s}$) systematically removes **~2.4%** overestimation vs. $\text{RTT}/2$ (`0.0404` → `0.0394 ms`). On `wifi` (`1.73–7.49 ms` OWD), wireless channel and queuing delays dominate (`<0.5%` adjustment).
- **Tail Latency ($P99$):**
  - **`localhost` ($n = 13{,}500$):** Tight unimodal distribution — $P50 = 0.0377\text{ ms}$, Mean $= 0.0405\text{ ms}$, $P95 = 0.0472\text{ ms}$, **$P99 = 0.0701\text{ ms}$**, Max $= 2.896\text{ ms}$.
  - **`wifi` ($n = 1{,}350$):** Broad right-skewed bimodal distribution — $P50 = 1.6185\text{ ms}$, Mean $= 3.5408\text{ ms}$, $P95 = 9.3623\text{ ms}$, **$P99 = 15.9080\text{ ms}$** (~10× median), Max $= 42.382\text{ ms}$ (802.11 MAC retransmission spikes).
- **Observed Anomalies:**
  - *`localhost` `4096 B` spike:* Transient OS background scheduling dropped throughput mid-run, causing `4.90%` packet loss and a 10× jump in RFC 3550 jitter (`0.0699 ms`).
  - *`wifi` `64 B` bufferbloat & `0.00%` loss (64–1472 B):* High packet-per-second flooding queued packets in the wireless NIC/AP (~15 s extra drain time after a 5 s flood), while client `WSAENOBUFS` backpressure combined with 802.11 Link-Layer ARQ traded packet loss for increased latency and jitter.

## 🚀 Getting Started & Execution

### Prerequisites
Requires **Python 3.10+**. The core tool uses only the Python standard library; plotting and diagram scripts require:

```bash
pip install matplotlib numpy
```

### Execution

```bash
# 1. Localhost test (start server, then client in a second terminal)
python3 netperf.py --S --a 127.0.0.1 --p 5001 --i 1
python3 netperf.py --C --a 127.0.0.1 --p 5001 --i 1 --l 1024 --t 5 --out run_1024

# 2. Two-host LAN / Wi-Fi test (allow inbound TCP & UDP port 5001 in server firewall)
python3 netperf.py --S --a 0.0.0.0 --p 5001 --i 1
python3 netperf.py --C --a 192.168.2.4 --p 5001 --i 1 --l 1472 --t 10

# 3. Automated 9-size sweeps, 300 DPI plots & theory diagrams
python3 run_experiments.py --scenario localhost --a 127.0.0.1 --p 5001 --t 5 --reps 5 --probes 300
python3 run_experiments.py --scenario wifi --a 192.168.2.4 --p 5001 --t 5 --reps 5 --probes 30
python3 plot_results.py
python3 make_theory_diagrams.py
```

## 📝 Author & Academic Use

**Student:** Maria Alexandra Ntontou (ΜΑΡΙΑ ΑΛΕΞΑΝΔΡΑ ΝΤΟΝΤΟΥ)  
**Student ID:** 263  
**Institution:** University of Ioannina — Department of Informatics and Telecommunications  

*This repository is maintained for academic reference and educational purposes.*
