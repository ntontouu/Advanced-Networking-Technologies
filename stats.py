#ΑΡΧΕΙΟ ΠΟΥ ΥΠΟΛΟΓΙΖΕΙ ΤΑ ΣΤΑΤΙΣΤΙΚΑ ΣΤΟ ΦΤΕΡΟ ΧΩΡΙΣ ΝΑ ΦΟΥΛΑΡΕΙ ΤΗ ΜΝΗΜΗ ΚΑΙ ΒΓΑΖΕΙ ΤΑ PERCENTILES
import math
#ΒΓΑΖΕΙ ΕΚΑΤΟΣΤΗΜΟΡΙΑ ΠΧ P95 ΚΑΙ P99 ΜΕ ΓΡΑΜΜΙΚΗ ΠΑΡΕΜΒΟΛΗ ΟΠΩΣ ΚΑΝΕΙ ΚΑΙ Η NUMPY
def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    k = (n - 1) * (p / 100.0)
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)

#ΚΛΑΣΗ ΠΟΥ ΚΡΑΤΑΕΙ THROUGHPUT ΑΠΩΛΕΙΕΣ ΚΑΙ JITTER ΟΣΟ ΤΡΕΧΟΥΝ ΤΑ UDP ΠΑΚΕΤΑ
class StreamStats:
    #ΑΡΧΙΚΟΠΟΙΗΣΗ ΜΕΤΡΗΤΩΝ ΣΤΟ ΜΗΔΕΝ
    def __init__(self, header_overhead_bytes: int) -> None:
        self.overhead = header_overhead_bytes
        self.rx_packets = 0
        self.rx_payload_bytes = 0
        self.rx_wire_bytes = 0

        self.first_rx_ns: int | None = None
        self.last_rx_ns: int | None = None

        self.prev_rx_ns: int | None = None
        self.prev_tx_ns: int | None = None
        self.prev_iat_ns: int | None = None

        self.iat_sum_ns = 0
        self.iat_count = 0
        self.iat_mad_sum_ns = 0
        self.iat_mad_count = 0
        self.rfc3550_jitter_ns = 0.0

        self.max_seq = -1
        self.out_of_order = 0

    #ΚΑΛΕΙΤΑΙ ΓΙΑ ΚΑΘΕ ΠΑΚΕΤΟ ΠΟΥ ΦΤΑΝΕΙ ΚΑΙ ΕΝΗΜΕΡΩΝΕΙ ΟΛΑ ΤΑ ΜΕΤΡΗΤΙΚΑ
    def record(self, seq: int, tx_ns: int, rx_ns: int, payload_len: int) -> None:
        #ΚΡΑΤΑΕΙ ΠΟΤΕ ΗΡΘΕ ΤΟ ΠΡΩΤΟ ΚΑΙ ΤΟ ΤΕΛΕΥΤΑΙΟ ΠΑΚΕΤΟ
        if self.first_rx_ns is None:
            self.first_rx_ns = rx_ns
        self.last_rx_ns = rx_ns

        self.rx_packets += 1
        self.rx_payload_bytes += payload_len
        self.rx_wire_bytes += payload_len + self.overhead

        #ΤΣΕΚΑΡΕΙ ΑΝ ΗΡΘΕ ΠΑΚΕΤΟ ΕΚΤΟΣ ΣΕΙΡΑΣ
        if seq < self.max_seq:
            self.out_of_order += 1
        else:
            self.max_seq = seq

        #ΥΠΟΛΟΓΙΖΕΙ ΧΡΟΝΟ ΑΝΑΜΕΣΑ ΣΕ ΔΙΑΔΟΧΙΚΑ ΠΑΚΕΤΑ ΚΑΙ JITTER
        if self.prev_rx_ns is not None and self.prev_tx_ns is not None:
            iat = rx_ns - self.prev_rx_ns
            self.iat_sum_ns += iat
            self.iat_count += 1

            #ΑΠΛΟ JITTER ΑΠΟ ΤΗ ΔΙΑΦΟΡΑ ΤΩΝ ΧΡΟΝΩΝ ΑΦΙΞΗΣ
            if self.prev_iat_ns is not None:
                self.iat_mad_sum_ns += abs(iat - self.prev_iat_ns)
                self.iat_mad_count += 1
            self.prev_iat_ns = iat

            #JITTER ΚΑΤΑ RFC 3550 ΠΟΥ ΔΕΝ ΤΟ ΝΟΙΑΖΕΙ ΑΝ ΤΑ ΡΟΛΟΓΙΑ ΕΧΟΥΝ ΔΙΑΦΟΡΑ
            transit_diff = abs(iat - (tx_ns - self.prev_tx_ns))
            self.rfc3550_jitter_ns += (transit_diff - self.rfc3550_jitter_ns) / 16.0

        self.prev_rx_ns = rx_ns
        self.prev_tx_ns = tx_ns

    #ΒΓΑΖΕΙ ΤΑ ΤΕΛΙΚΑ ΣΥΓΚΕΝΤΡΩΤΙΚΑ ΝΟΥΜΕΡΑ ΜΟΛΙΣ ΤΕΛΕΙΩΣΕΙ Η ΡΟΗ
    def summary(self, sent_packets: int) -> dict[str, float | int]:
        #ΠΟΣΟ ΚΡΑΤΗΣΕ ΣΤΑ ΑΛΗΘΕΙΑ Η ΛΗΨΗ ΣΕ ΔΕΥΤΕΡΟΛΕΠΤΑ
        if self.first_rx_ns is None or self.last_rx_ns is None or self.last_rx_ns <= self.first_rx_ns:
            duration_s = 0.0
        else:
            duration_s = (self.last_rx_ns - self.first_rx_ns) / 1e9

        #ΜΕΤΑΤΡΟΠΗ ΣΕ MBPS ΜΕ HEADERS (WIRE) ΚΑΙ ΜΟΝΟ PAYLOAD (GOODPUT)
        wire_mbps = (self.rx_wire_bytes * 8 / duration_s / 1e6) if duration_s > 0 else 0.0
        goodput_mbps = (self.rx_payload_bytes * 8 / duration_s / 1e6) if duration_s > 0 else 0.0

        #ΑΛΛΑΓΗ ΑΠΟ NANOSECONDS ΣΕ MILLISECONDS
        mean_iat_ms = (self.iat_sum_ns / self.iat_count / 1e6) if self.iat_count > 0 else 0.0
        mad_jitter_ms = (
            (self.iat_mad_sum_ns / self.iat_mad_count / 1e6) if self.iat_mad_count > 0 else 0.0
        )
        rfc_jitter_ms = self.rfc3550_jitter_ns / 1e6

        #ΠΟΣΑ ΠΑΚΕΤΑ ΧΑΘΗΚΑΝ ΣΤΟΝ ΔΡΟΜΟ ΚΑΙ ΤΟ ΠΟΣΟΣΤΟ ΤΟΥΣ
        lost = max(0, sent_packets - self.rx_packets) if sent_packets > 0 else 0
        loss_pct = (lost / sent_packets * 100.0) if sent_packets > 0 else 0.0

        return {
            "duration_s": round(duration_s, 4),
            "sent_packets": sent_packets,
            "rx_packets": self.rx_packets,
            "lost_packets": lost,
            "loss_pct": round(loss_pct, 3),
            "out_of_order": self.out_of_order,
            "rx_payload_bytes": self.rx_payload_bytes,
            "rx_wire_bytes": self.rx_wire_bytes,
            "overhead_per_pkt": self.overhead,
            "wire_mbps": round(wire_mbps, 4),
            "goodput_mbps": round(goodput_mbps, 4),
            "mean_iat_ms": round(mean_iat_ms, 5),
            "mad_jitter_ms": round(mad_jitter_ms, 5),
            "rfc3550_jitter_ms": round(rfc_jitter_ms, 5),
        }

#ΜΑΖΕΥΕΙ ΟΛΑ ΤΑ PROBES ΚΑΙ ΒΓΑΖΕΙ ΜΕΣΟΥΣ ΟΡΟΥΣ ΚΑΙ P50 P95 P99 MAX
def summarize_probes(samples: list[dict[str, float]]) -> dict[str, float | int]:
    if not samples:
        return {"count": 0}
    #ΤΑΞΙΝΟΜΗΣΗ ΓΙΑ ΝΑ ΒΓΟΥΝ ΣΩΣΤΑ ΤΑ PERCENTILES ΚΑΙ ΤΟ MAX
    rtts = sorted(s["rtt_ms"] for s in samples)
    owd_comp = sorted(s["owd_comp_ms"] for s in samples)
    owd_naive = sorted(s["owd_naive_ms"] for s in samples)
    turnarounds = sorted(s["turnaround_ms"] for s in samples)

    n = len(samples)
    return {
        "count": n,
        "rtt_mean_ms": round(sum(rtts) / n, 4),
        "rtt_p95_ms": round(percentile(rtts, 95), 4),
        "rtt_p99_ms": round(percentile(rtts, 99), 4),
        "rtt_max_ms": round(rtts[-1], 4),
        "turnaround_mean_ms": round(sum(turnarounds) / n, 5),
        "owd_naive_mean_ms": round(sum(owd_naive) / n, 4),
        "owd_comp_mean_ms": round(sum(owd_comp) / n, 4),
        "owd_comp_p50_ms": round(percentile(owd_comp, 50), 4),
        "owd_comp_p95_ms": round(percentile(owd_comp, 95), 4),
        "owd_comp_p99_ms": round(percentile(owd_comp, 99), 4),
        "owd_comp_max_ms": round(owd_comp[-1], 4),
    }