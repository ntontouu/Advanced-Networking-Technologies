#Ο SERVER ΠΟΥ ΑΚΟΥΕΙ ΣΕ TCP ΓΙΑ ΕΛΕΓΧΟ ΚΑΙ ΣΕ UDP ΓΙΑ ΤΑ ΔΕΔΟΜΕΝΑ
import gc
import socket
import threading
import time
from typing import Any
from stats import StreamStats
from wire import (
    ACK_STRUCT,
    DATA_STRUCT,
    MSG_DATA,
    MSG_PROBE,
    MSG_PROBE_ACK,
    address_family_and_overhead,
    recv_control,
    send_control,
)

#ΑΔΕΙΑΖΕΙ ΟΤΙ ΠΑΛΙΑ ΠΑΚΕΤΑ ΕΧΟΥΝ ΞΕΜΕΙΝΕΙ ΣΤΟ BUFFER ΑΠΟ ΠΡΟΗΓΟΥΜΕΝΕΣ ΔΟΚΙΜΕΣ
def _drain_udp(udp_sock: socket.socket, scratch: bytearray) -> None:
    udp_sock.setblocking(False)
    try:
        while True:
            udp_sock.recvfrom_into(scratch)
    except BlockingIOError:
        pass
    finally:
        udp_sock.setblocking(True)

#ΤΡΕΧΕΙ ΣΤΟ ΠΑΡΑΣΚΗΝΙΟ ΚΑΙ ΠΕΡΙΜΕΝΕΙ ΤΟ ΣΗΜΑ ΑΠΟ ΤΟ TCP ΓΙΑ ΝΑ ΜΗΝ ΚΑΘΥΣΤΕΡΕΙ ΤΟ UDP
def _wait_control_cmd(stream, expected_cmd: str, stop_event: threading.Event, box: dict[str, Any]) -> None:
    try:
        msg = recv_control(stream)
        if msg is None or msg.get("cmd") != expected_cmd:
            box["aborted"] = True
        else:
            box["msg"] = msg
    except OSError:
        box["aborted"] = True
    finally:
        stop_event.set()

#ΕΞΥΠΗΡΕΤΕΙ ΕΝΑΝ CLIENT ΑΠΟ ΤΗΝ ΑΡΧΗ ΜΕΧΡΙ ΤΟ ΤΕΛΟΣ ΤΗΣ ΜΕΤΡΗΣΗΣ
def _handle_session(
    conn: socket.socket,
    client_addr: tuple,
    udp_sock: socket.socket,
    overhead_bytes: int,
    default_interval: float,
    session_id: int,
) -> None:
    stream = conn.makefile("r", encoding="utf-8", newline="\n")
    #ΕΤΟΙΜΑ BUFFERS ΑΠΟ ΠΡΙΝ ΓΙΑ ΝΑ ΜΗΝ ΔΕΣΜΕΥΕΙ ΜΝΗΜΗ ΚΑΘΕ ΛΙΓΟ
    rx_buf = bytearray(65535)
    ack_buf = bytearray(ACK_STRUCT.size)

    try:
        #ΠΕΡΙΜΕΝΕΙ ΤΟ START ΑΠΟ ΤΟΝ CLIENT ΓΙΑ ΝΑ ΞΕΚΙΝΗΣΕΙ
        start_msg = recv_control(stream)
        if not start_msg or start_msg.get("cmd") != "START":
            return

        interval_s = float(start_msg.get("interval", default_interval))
        interval_ns = int(interval_s * 1e9) if interval_s > 0 else 0
        local_ip, local_port = conn.getsockname()[:2]

        print(
            f"[{session_id}] local {local_ip} port {local_port} "
            f"connected with {client_addr[0]} port {client_addr[1]}"
        )
        print("[ ID] Interval           Transfer       Wire Bandwidth   Goodput")

        #ΦΑΣΗ 1: ΜΑΖΕΥΕΙ ΤΑ UDP ΠΑΚΕΤΑ ΓΙΑ THROUGHPUT ΚΑΙ JITTER
        _drain_udp(udp_sock, rx_buf)
        stop_data = threading.Event()
        stop_box: dict[str, Any] = {}
        #ΣΗΚΩΝΕΙ ΤΟ ΝΗΜΑ ΠΟΥ ΠΕΡΙΜΕΝΕΙ ΤΟ STOP_DATA ΑΠΟ ΤΟ TCP
        watcher = threading.Thread(
            target=_wait_control_cmd,
            args=(stream, "STOP_DATA", stop_data, stop_box),
            daemon=True,
        )
        watcher.start()

        #ΛΕΕΙ ΣΤΟΝ CLIENT ΟΤΙ ΕΙΝΑΙ ΕΤΟΙΜΟΣ ΝΑ ΡΙΞΕΙ ΠΑΚΕΤΑ
        send_control(conn, {"status": "READY"})

        stats = StreamStats(overhead_bytes)
        intervals: list[dict[str, float | int]] = []
        win_start_ns: int | None = None
        win_wire_bytes = 0
        win_payload_bytes = 0
        win_pkts = 0
        next_report_ns = 0

        udp_sock.settimeout(0.05)
        #ΚΛΕΙΝΕΙ ΤΟΝ GARBAGE COLLECTOR ΓΙΑ ΝΑ ΜΗΝ ΚΑΝΕΙ ΚΟΛΛΗΜΑΤΑ ΟΣΟ ΜΕΤΡΑΜΕ
        gc.disable()
        try:
            while True:
                try:
                    nbytes, _ = udp_sock.recvfrom_into(rx_buf)
                except socket.timeout:
                    #ΑΝ ΠΕΡΑΣΕΙ ΤΟ TIMEOUT ΤΣΕΚΑΡΕΙ ΑΝ Ο CLIENT ΕΣΤΕΙΛΕ STOP
                    if stop_data.is_set():
                        break
                    continue

                #ΚΡΑΤΑΕΙ ΤΗΝ ΑΚΡΙΒΗ ΩΡΑ ΠΟΥ ΕΦΤΑΣΕ ΤΟ ΠΑΚΕΤΟ
                rx_ns = time.perf_counter_ns()
                if nbytes < DATA_STRUCT.size or rx_buf[0] != MSG_DATA:
                    continue

                #ΒΓΑΖΕΙ SEQ ΚΑΙ ΧΡΟΝΟ ΑΠΟΣΤΟΛΗΣ ΚΑΙ ΤΑ ΠΕΡΝΑΕΙ ΣΤΑ ΣΤΑΤΙΣΤΙΚΑ
                _, seq, tx_ns = DATA_STRUCT.unpack_from(rx_buf, 0)
                stats.record(seq, tx_ns, rx_ns, nbytes)

                if win_start_ns is None:
                    win_start_ns = rx_ns
                    next_report_ns = rx_ns + interval_ns

                win_pkts += 1
                win_payload_bytes += nbytes
                win_wire_bytes += nbytes + overhead_bytes

                #ΑΝ ΠΕΡΑΣΕ ΤΟ ΔΙΑΣΤΗΜΑ ΠΟΥ ΟΡΙΣΑΜΕ ΤΥΠΩΝΕΙ ΤΗΝ ΠΡΟΟΔΟ
                if interval_ns > 0 and rx_ns >= next_report_ns:
                    t0 = (win_start_ns - stats.first_rx_ns) / 1e9
                    t1 = (rx_ns - stats.first_rx_ns) / 1e9
                    dt = (rx_ns - win_start_ns) / 1e9
                    w_mbps = (win_wire_bytes * 8 / dt / 1e6) if dt > 0 else 0.0
                    g_mbps = (win_payload_bytes * 8 / dt / 1e6) if dt > 0 else 0.0

                    print(
                        f"[{session_id:>3}] {t0:5.1f}-{t1:<5.1f} sec  "
                        f"{win_wire_bytes / 1e6:7.2f} MBytes  "
                        f"{w_mbps:8.2f} Mbits/s  {g_mbps:8.2f} Mbits/s"
                    )
                    intervals.append(
                        {
                            "t_start_s": round(t0, 3),
                            "t_end_s": round(t1, 3),
                            "packets": win_pkts,
                            "wire_bytes": win_wire_bytes,
                            "wire_mbps": round(w_mbps, 4),
                            "goodput_mbps": round(g_mbps, 4),
                        }
                    )
                    win_start_ns = rx_ns
                    win_wire_bytes = 0
                    win_payload_bytes = 0
                    win_pkts = 0
                    next_report_ns = rx_ns + interval_ns
        finally:
            gc.enable()

        #ΤΥΠΩΝΕΙ ΚΑΙ ΤΟ ΤΕΛΕΥΤΑΙΟ ΚΟΜΜΑΤΙ ΠΟΥ ΕΜΕΙΝΕ ΓΙΑ ΝΑ ΜΗΝ ΚΟΠΕΙ ΤΟ ΤΕΛΕΥΤΑΙΟ ΔΕΥΤΕΡΟΛΕΠΤΟ
        if interval_ns > 0 and win_pkts > 0 and win_start_ns is not None and stats.last_rx_ns is not None:
            t0 = (win_start_ns - stats.first_rx_ns) / 1e9
            t1 = (stats.last_rx_ns - stats.first_rx_ns) / 1e9
            dt = (stats.last_rx_ns - win_start_ns) / 1e9
            if dt > 0:
                w_mbps = win_wire_bytes * 8 / dt / 1e6
                g_mbps = win_payload_bytes * 8 / dt / 1e6
                print(
                    f"[{session_id:>3}] {t0:5.1f}-{t1:<5.1f} sec  "
                    f"{win_wire_bytes / 1e6:7.2f} MBytes  "
                    f"{w_mbps:8.2f} Mbits/s  {g_mbps:8.2f} Mbits/s"
                )
                intervals.append(
                    {
                        "t_start_s": round(t0, 3),
                        "t_end_s": round(t1, 3),
                        "packets": win_pkts,
                        "wire_bytes": win_wire_bytes,
                        "wire_mbps": round(w_mbps, 4),
                        "goodput_mbps": round(g_mbps, 4),
                    }
                )

        #ΠΕΡΙΜΕΝΕΙ ΝΑ ΚΛΕΙΣΕΙ ΤΟ ΝΗΜΑ ΚΑΙ ΥΠΟΛΟΓΙΖΕΙ ΤΑ ΤΕΛΙΚΑ ΤΗΣ ΦΑΣΗΣ 1
        watcher.join(timeout=2.0)
        if stop_box.get("aborted"):
            print(f"[{session_id}] Client disconnected unexpectedly during data phase.")
            return

        sent_packets = int(stop_box.get("msg", {}).get("sent_packets", 0))
        data_summary = stats.summary(sent_packets)
        send_control(conn, {"status": "DATA_DONE"})

        #ΦΑΣΗ 2: ΕΠΙΣΤΡΕΦΕΙ ΤΑ PROBES ΓΙΑ ΝΑ ΜΕΤΡΗΘΕΙ ΤΟ OWD ΚΑΙ Ο ΧΡΟΝΟΣ ΕΠΕΞΕΡΓΑΣΙΑΣ ΤΟΥ SERVER
        probe_cmd = recv_control(stream)
        if not probe_cmd or probe_cmd.get("cmd") != "START_PROBES":
            return

        stop_probes = threading.Event()
        finish_box: dict[str, Any] = {}
        probe_watcher = threading.Thread(
            target=_wait_control_cmd,
            args=(stream, "FINISH", stop_probes, finish_box),
            daemon=True,
        )
        probe_watcher.start()

        send_control(conn, {"status": "PROBES_READY"})

        udp_sock.settimeout(0.05)
        gc.disable()
        try:
            while True:
                try:
                    nbytes, peer_udp = udp_sock.recvfrom_into(rx_buf)
                except socket.timeout:
                    if stop_probes.is_set():
                        break
                    continue

                t_in_ns = time.perf_counter_ns()
                if nbytes < DATA_STRUCT.size or rx_buf[0] != MSG_PROBE:
                    continue

                #ΜΕΤΡΑΕΙ ΠΟΣΟ ΑΡΓΗΣΕ Ο ΙΔΙΟΣ Ο SERVER ΝΑ ΑΠΑΝΤΗΣΕΙ ΚΑΙ ΤΟ ΒΑΖΕΙ ΜΕΣΑ ΣΤΟ ACK
                _, seq, client_tx_ns = DATA_STRUCT.unpack_from(rx_buf, 0)
                turnaround_ns = time.perf_counter_ns() - t_in_ns
                ACK_STRUCT.pack_into(ack_buf, 0, MSG_PROBE_ACK, seq, client_tx_ns, turnaround_ns)
                udp_sock.sendto(ack_buf, peer_udp)
        finally:
            gc.enable()

        probe_watcher.join(timeout=2.0)
        probe_summary = finish_box.get("msg", {}).get("probe_stats", {})

        #ΣΤΕΛΝΕΙ ΠΙΣΩ ΣΤΟΝ CLIENT ΟΛΑ ΤΑ ΤΕΛΙΚΑ ΣΤΑΤΙΣΤΙΚΑ ΜΕΣΩ TCP
        send_control(
            conn,
            {
                "status": "SUMMARY",
                "server_stats": data_summary,
                "intervals": intervals,
            },
        )

        #ΤΥΠΩΝΕΙ ΤΗΝ ΤΕΛΙΚΗ ΣΟΥΜΑ ΣΤΗΝ ΟΘΟΝΗ ΤΟΥ SERVER
        print("-" * 74)
        print(
            f"[{session_id:>3}] 0.0-{data_summary['duration_s']:<5.2f} sec  "
            f"{data_summary['rx_wire_bytes'] / 1e6:7.2f} MBytes  "
            f"{data_summary['wire_mbps']:8.2f} Mbits/s  "
            f"{data_summary['goodput_mbps']:8.2f} Mbits/s (TOTAL)"
        )
        print(
            f"      Packets: rx={data_summary['rx_packets']}/{data_summary['sent_packets']} "
            f"(loss={data_summary['loss_pct']}%, ooo={data_summary['out_of_order']}) | "
            f"Jitter MAD={data_summary['mad_jitter_ms']} ms, RFC3550={data_summary['rfc3550_jitter_ms']} ms"
        )
        if probe_summary.get("count", 0) > 0:
            print(
                f"      OWD (comp): mean={probe_summary['owd_comp_mean_ms']} ms, "
                f"P95={probe_summary['owd_comp_p95_ms']} ms, "
                f"P99={probe_summary['owd_comp_p99_ms']} ms, "
                f"max={probe_summary['owd_comp_max_ms']} ms "
                f"(naive RTT/2={probe_summary['owd_naive_mean_ms']} ms, "
                f"Δt_s={probe_summary['turnaround_mean_ms']} ms)"
            )
        print("-" * 74)
    finally:
        stream.close()
        conn.close()


#ΑΝΟΙΓΕΙ ΤΑ SOCKETS ΚΑΙ ΠΕΡΙΜΕΝΕΙ ΣΥΝΕΧΩΣ ΓΙΑ ΝΕΟΥΣ CLIENTS
def run_server(bind_ip: str, port: int, interval: float) -> None:
    family, overhead = address_family_and_overhead(bind_ip)

    #SOCKET ΓΙΑ ΤΟ ΚΑΝΑΛΙ ΕΛΕΓΧΟΥ TCP
    tcp_sock = socket.socket(family, socket.SOCK_STREAM)
    tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    tcp_sock.bind((bind_ip, port))
    tcp_sock.listen(4)

    #SOCKET ΓΙΑ ΤΑ ΔΕΔΟΜΕΝΑ UDP ΜΕ ΜΕΓΑΛΟ BUFFER 4MB ΓΙΑ ΝΑ ΜΗΝ ΧΑΝΕΙ ΠΑΚΕΤΑ
    udp_sock = socket.socket(family, socket.SOCK_DGRAM)
    udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    except OSError:
        pass
    udp_sock.bind((bind_ip, port))

    print("Server side: Performance test started")
    print("-" * 55)
    print(f"Server listening on TCP/UDP port {port} ({bind_ip})")
    print(f"Header accounting: +{overhead} bytes/datagram (L2+L3+L4)")
    print("-" * 55)

    session_id = 1
    #ΜΕΝΕΙ ΑΝΟΙΧΤΟΣ ΚΑΙ ΠΕΡΙΜΕΝΕΙ ΣΥΝΔΕΣΕΙΣ ΜΕΧΡΙ ΝΑ ΠΑΤΗΣΟΥΜΕ CTRL+C
    try:
        while True:
            conn, client_addr = tcp_sock.accept()
            _handle_session(conn, client_addr, udp_sock, overhead, interval, session_id)
            session_id += 1
    except KeyboardInterrupt:
        print("\nServer shutting down.")
    finally:
        udp_sock.close()
        tcp_sock.close()