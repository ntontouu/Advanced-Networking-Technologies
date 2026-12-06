#Ο CLIENT ΠΟΥ ΣΤΕΛΝΕΙ ΤΑ UDP ΠΑΚΕΤΑ, ΤΡΕΧΕΙ ΤΑ PROBES ΚΑΙ ΣΩΖΕΙ ΤΑ CSV
import csv
import errno
import gc
from pathlib import Path
import socket
import time

from stats import summarize_probes
from wire import (
    ACK_STRUCT,
    DATA_STRUCT,
    MSG_DATA,
    MSG_PROBE,
    MSG_PROBE_ACK,
    address_family_and_overhead,
    build_prefilled_buffer,
    recv_control,
    send_control,
)
#ΑΠΟΘΗΚΕΥΕΙ ΤΑ ΔΙΑΣΤΗΜΑΤΑ ΚΑΙ ΤΑ PROBES ΣΕ CSV ΓΙΑ ΝΑ ΤΑ ΒΑΛΟΥΜΕ ΜΕΤΑ ΣΤΑ ΓΡΑΦΗΜΑΤΑ
def _export_csv(prefix: str, intervals: list[dict], probes: list[dict]) -> None:
    base = Path(prefix)
    if intervals:
        iv_path = base.with_name(f"{base.name}_intervals.csv")
        with iv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(intervals[0].keys()))
            writer.writeheader()
            writer.writerows(intervals)
        print(f"Saved interval CSV -> {iv_path}")

    if probes:
        pr_path = base.with_name(f"{base.name}_probes.csv")
        with pr_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(probes[0].keys()))
            writer.writeheader()
            writer.writerows(probes)
        print(f"Saved OWD probe CSV -> {pr_path}")

#ΚΥΡΙΑ ΣΥΝΑΡΤΗΣΗ ΤΟΥ CLIENT ΠΟΥ ΤΡΕΧΕΙ ΟΛΗ ΤΗ ΜΕΤΡΗΣΗ
def run_client(
    server_ip: str,
    port: int,
    interval: float,
    packet_size: int,
    duration: float,
    probe_count: int = 200,
    out_prefix: str | None = None,
) -> dict:
    family, overhead = address_family_and_overhead(server_ip)
    server_addr = (server_ip, port)

    print(f"Client connecting to server {server_ip}, TCP/UDP port {port}")
    #ΣΥΝΔΕΕΤΑΙ ΣΤΟ TCP ΚΑΝΑΛΙ ΕΛΕΓΧΟΥ ΚΑΙ ΚΛΕΙΝΕΙ ΤΟ NAGLE ΓΙΑ ΝΑ ΦΕΥΓΟΥΝ ΑΜΕΣΩΣ ΤΑ ΜΗΝΥΜΑΤΑ
    tcp_sock = socket.socket(family, socket.SOCK_STREAM)
    tcp_sock.connect(server_addr)
    tcp_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    stream = tcp_sock.makefile("r", encoding="utf-8", newline="\n")
    #ΑΝΟΙΓΕΙ ΤΟ UDP SOCKET ΜΕ ΜΕΓΑΛΟ BUFFER 4MB ΓΙΑ ΤΗΝ ΑΠΟΣΤΟΛΗ
    udp_sock = socket.socket(family, socket.SOCK_DGRAM)
    try:
        udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
    except OSError:
        pass

    local_ip, local_port = tcp_sock.getsockname()[:2]
    print(f"[ 1] local {local_ip} port {local_port} connected with {server_ip} port {port}")
    print(f"     UDP payload={packet_size} B (+{overhead} B L2-L4), duration={duration} s, probes={probe_count}")
    #ΦΤΙΑΧΝΕΙ ΤΑ BUFFERS ΑΠΟ ΠΡΙΝ ΓΙΑ ΝΑ ΜΗΝ ΔΕΣΜΕΥΕΙ ΜΝΗΜΗ ΜΕΣΑ ΣΤΑ LOOPS
    tx_buf = build_prefilled_buffer(packet_size)
    probe_buf = bytearray(DATA_STRUCT.size)
    ack_buf = bytearray(ACK_STRUCT.size)

    try:
        #ΣΤΕΛΝΕΙ START ΣΤΟΝ SERVER ΜΕ ΤΙΣ ΠΑΡΑΜΕΤΡΟΥΣ ΚΑΙ ΠΕΡΙΜΕΝΕΙ ΤΟ READY
        send_control(
            tcp_sock,
            {
                "cmd": "START",
                "packet_size": packet_size,
                "duration": duration,
                "interval": interval,
                "probes": probe_count,
            },
        )
        ready = recv_control(stream)
        if not ready or ready.get("status") != "READY":
            raise RuntimeError("Server did not acknowledge START")

        #ΦΑΣΗ 1: ΡΙΧΝΕΙ UDP ΠΑΚΕΤΑ ΣΥΝΕΧΕΙΑ ΓΙΑ ΟΣΑ ΔΕΥΤΕΡΟΛΕΠΤΑ ΟΡΙΣΑΜΕ
        duration_ns = int(duration * 1e9)
        interval_ns = int(interval * 1e9) if interval > 0 else 0
        seq = 0
        win_pkts = 0
        tx_backpressure = 0
        start_ns = time.perf_counter_ns()
        end_ns = start_ns + duration_ns
        win_start_ns = start_ns
        next_report_ns = start_ns + interval_ns
        print("[ ID] Interval           Sent Packets    Offered Wire Rate")
        #ΚΛΕΙΝΕΙ ΤΟΝ GARBAGE COLLECTOR ΓΙΑ ΝΑ ΜΗΝ ΚΑΝΕΙ ΚΟΛΛΗΜΑΤΑ ΟΣΟ ΣΤΕΛΝΕΙ
        gc.disable()
        try:
            while True:
                now_ns = time.perf_counter_ns()
                if now_ns >= end_ns:
                    break
                #ΓΡΑΦΕΙ ΤΟ HEADER ΠΑΝΩ ΣΤΟ ΕΤΟΙΜΟ BUFFER ΚΑΙ ΡΙΧΝΕΙ ΤΟ ΠΑΚΕΤΟ
                DATA_STRUCT.pack_into(tx_buf, 0, MSG_DATA, seq, now_ns)
                try:
                    udp_sock.sendto(tx_buf, server_addr)
                except OSError as exc:
                    #ΑΝ ΦΟΥΛΑΡΕΙ Η ΟΥΡΑ ΤΗΣ ΚΑΡΤΑΣ ΔΙΚΤΥΟΥ (ΠΧ ΣΤΟ WIFI) ΠΕΡΙΜΕΝΕΙ ΜΙΣΟ MS ΚΑΙ ΞΑΝΑΔΟΚΙΜΑΖΕΙ
                    if getattr(exc, "winerror", None) == 10055 or exc.errno in (
                        errno.ENOBUFS,
                        errno.EAGAIN,
                        errno.EWOULDBLOCK,
                    ):
                        tx_backpressure += 1
                        time.sleep(0.0005)
                        continue
                    raise
                seq += 1
                win_pkts += 1
                #ΤΥΠΩΝΕΙ ΤΗΝ ΠΡΟΟΔΟ ΚΑΘΕ ΦΟΡΑ ΠΟΥ ΠΕΡΝΑΕΙ ΤΟ ΔΙΑΣΤΗΜΑ ΠΟΥ ΟΡΙΣΑΜΕ
                if interval_ns > 0 and now_ns >= next_report_ns:
                    t0 = (win_start_ns - start_ns) / 1e9
                    t1 = (now_ns - start_ns) / 1e9
                    dt = (now_ns - win_start_ns) / 1e9
                    offered_mbps = (win_pkts * (packet_size + overhead) * 8 / dt / 1e6) if dt > 0 else 0.0
                    print(f"[  1] {t0:5.1f}-{t1:<5.1f} sec  {win_pkts:12d}    {offered_mbps:8.2f} Mbits/s")
                    win_start_ns = now_ns
                    win_pkts = 0
                    next_report_ns = now_ns + interval_ns
        finally:
            gc.enable()

        #ΛΕΕΙ ΣΤΟΝ SERVER ΟΤΙ ΤΕΛΕΙΩΣΕ Η ΡΟΗ ΚΑΙ ΠΟΣΑ ΠΑΚΕΤΑ ΕΣΤΕΙΛΕ ΣΥΝΟΛΙΚΑ
        send_control(tcp_sock, {"cmd": "STOP_DATA", "sent_packets": seq})
        done = recv_control(stream)
        if not done or done.get("status") != "DATA_DONE":
            raise RuntimeError("Server did not finish data phase cleanly")

        #ΦΑΣΗ 2: ΣΤΕΛΝΕΙ PROBES ΕΝΑ ΕΝΑ ΓΙΑ ΝΑ ΜΕΤΡΗΣΕΙ RTT ΚΑΙ OWD
        send_control(tcp_sock, {"cmd": "START_PROBES", "count": probe_count})
        p_ready = recv_control(stream)
        if not p_ready or p_ready.get("status") != "PROBES_READY":
            raise RuntimeError("Server did not acknowledge START_PROBES")
        udp_sock.settimeout(0.2)
        probe_samples: list[dict[str, float]] = []
        lost_probes = 0
        gc.disable()
        try:
            for p_seq in range(probe_count):
                #ΣΤΕΛΝΕΙ ΤΟ PROBE ΚΑΙ ΚΡΑΤΑΕΙ ΤΗΝ ΩΡΑ ΑΠΟΣΤΟΛΗΣ
                t_send_ns = time.perf_counter_ns()
                DATA_STRUCT.pack_into(probe_buf, 0, MSG_PROBE, p_seq, t_send_ns)
                udp_sock.sendto(probe_buf, server_addr)

                matched = False
                deadline_ns = t_send_ns + 200_000_000  #ΠΕΡΙΜΕΝΕΙ ΜΕΧΡΙ 200 MS ΓΙΑ ΚΑΘΕ PROBE
                while time.perf_counter_ns() < deadline_ns:
                    try:
                        nbytes, _ = udp_sock.recvfrom_into(ack_buf)
                    except socket.timeout:
                        break
                    t_recv_ns = time.perf_counter_ns()
                    if nbytes < ACK_STRUCT.size or ack_buf[0] != MSG_PROBE_ACK:
                        continue
                    #ΤΣΕΚΑΡΕΙ ΑΝ Η ΑΠΑΝΤΗΣΗ ΕΙΝΑΙ ΓΙΑ ΑΥΤΟ ΤΟ PROBE ΚΑΙ ΥΠΟΛΟΓΙΖΕΙ ΤΟ ΔΙΟΡΘΩΜΕΝΟ OWD
                    _, ack_seq, _, turnaround_ns = ACK_STRUCT.unpack_from(ack_buf, 0)
                    if ack_seq == p_seq:
                        rtt_ns = t_recv_ns - t_send_ns
                        owd_naive_ns = rtt_ns / 2.0
                        owd_comp_ns = max(0.0, (rtt_ns - turnaround_ns) / 2.0)
                        probe_samples.append(
                            {
                                "seq": p_seq,
                                "rtt_ms": round(rtt_ns / 1e6, 5),
                                "turnaround_ms": round(turnaround_ns / 1e6, 5),
                                "owd_naive_ms": round(owd_naive_ns / 1e6, 5),
                                "owd_comp_ms": round(owd_comp_ns / 1e6, 5),
                            }
                        )
                        matched = True
                        break
                if not matched:
                    lost_probes += 1
        finally:
            gc.enable()
        #ΒΓΑΖΕΙ ΤΑ ΣΤΑΤΙΣΤΙΚΑ ΤΩΝ PROBES ΚΑΙ ΖΗΤΑΕΙ ΑΠΟ ΤΟΝ SERVER ΤΗΝ ΤΕΛΙΚΗ ΣΟΥΜΑ
        probe_summary = summarize_probes(probe_samples)
        probe_summary["lost_probes"] = lost_probes
        send_control(tcp_sock, {"cmd": "FINISH", "probe_stats": probe_summary})
        final_msg = recv_control(stream)
        if not final_msg or final_msg.get("status") != "SUMMARY":
            raise RuntimeError("Did not receive final summary from server")
        s = final_msg["server_stats"]
        intervals = final_msg["intervals"]
        #ΤΥΠΩΝΕΙ ΟΛΑ ΤΑ ΤΕΛΙΚΑ ΝΟΥΜΕΡΑ ΣΤΗΝ ΟΘΟΝΗ
        print("\n" + "=" * 72)
        print("MEASUREMENT SUMMARY (Server-Verified Data + ACK-Compensated OWD)")
        print("=" * 72)
        print(f"Duration (actual rx) : {s['duration_s']} s")
        print(f"Packets              : {s['rx_packets']} / {s['sent_packets']} received (loss {s['loss_pct']}%, out-of-order {s['out_of_order']})")
        if tx_backpressure:
            print(f"OS TX backpressure   : {tx_backpressure} ENOBUFS pauses")
        print(f"Wire Throughput      : {s['wire_mbps']} Mbits/sec  (includes +{s['overhead_per_pkt']} B L2-L4 headers)")
        print(f"UDP Goodput          : {s['goodput_mbps']} Mbits/sec  (payload only)")
        print(f"Jitter (MAD IAT)     : {s['mad_jitter_ms']} ms   (mean IAT: {s['mean_iat_ms']} ms)")
        print(f"Jitter (RFC 3550)    : {s['rfc3550_jitter_ms']} ms")
        if probe_summary.get("count", 0) > 0:
            print("-" * 72)
            print(f"Probes completed     : {probe_summary['count']} / {probe_count} (lost {lost_probes})")
            print(f"Server ACK Δt_s mean : {probe_summary['turnaround_mean_ms']} ms")
            print(f"OWD naive (RTT/2)    : mean={probe_summary['owd_naive_mean_ms']} ms")
            print(
                f"OWD comp ((RTT-Δt)/2): mean={probe_summary['owd_comp_mean_ms']} ms | "
                f"P50={probe_summary['owd_comp_p50_ms']} ms | "
                f"P95={probe_summary['owd_comp_p95_ms']} ms | "
                f"P99={probe_summary['owd_comp_p99_ms']} ms | "
                f"Max={probe_summary['owd_comp_max_ms']} ms"
            )
        print("=" * 72)
        #ΑΝ ΟΝΟΜΑ ΑΡΧΕΙΟΥ ΣΩΖΕΙ ΚΑΙ ΤΑ CSV
        if out_prefix:
            _export_csv(out_prefix, intervals, probe_samples)
        return {
            "server_stats": s,
            "probe_stats": probe_summary,
            "intervals": intervals,
            "probes": probe_samples,
        }
    finally:
        #ΚΛΕΙΝΕΙ ΤΑ SOCKETS ΓΙΑ ΝΑ ΜΗΝ ΜΕΙΝΟΥΝ ΑΝΟΙΧΤΑ
        stream.close()
        tcp_sock.close()
        udp_sock.close()