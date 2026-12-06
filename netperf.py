#ΤΟ ΚΥΡΙΟ ΑΡΧΕΙΟ ΠΟΥ ΤΡΕΧΟΥΜΕ ΑΠΟ ΤΟ ΤΕΡΜΑΤΙΚΟ ΓΙΑ ΝΑ ΣΗΚΩΣΟΥΜΕ SERVER Η CLIENT
import argparse
import sys
from client import run_client
from server import run_server
from wire import MAX_UDP_PAYLOAD_BYTES, MIN_PAYLOAD_BYTES
#ΑΝ ΘΕΛΟΥΜΕ ΑΛΛΟ ΟΝΟΜΑ ΓΙΑ ΤΟ ΜΕΓΕΘΟΣ ΠΑΚΕΤΟΥ ΤΟ ΑΛΛΑΖΟΥΜΕ ΜΟΝΟ ΕΔΩ
PACKET_SIZE_FLAG = "--l"
#ΦΤΙΑΧΝΕΙ ΟΛΑ ΤΑ ΟΡΙΣΜΑΤΑ ΠΟΥ ΔΙΝΟΥΜΕ ΣΤΗ ΓΡΑΜΜΗ ΕΝΤΟΛΩΝ
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netperf.py",
        description="Client-Server network performance tool (Throughput, Jitter, OWD, P99).",
        allow_abbrev=False,
    )
    #ΥΠΟΧΡΕΩΤΙΚΑ Η SERVER (--S) Η CLIENT (--C), ΟΧΙ ΚΑΙ ΤΑ ΔΥΟ ΜΑΖΙ
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--S", dest="server", action="store_true", help="Run in server mode")
    mode.add_argument("--C", dest="client", action="store_true", help="Run in client mode")

    #ΒΑΣΙΚΕΣ ΠΑΡΑΜΕΤΡΟΙ ΓΙΑ IP, ΘΥΡΑ, ΔΙΑΣΤΗΜΑ, ΜΕΓΕΘΟΣ ΠΑΚΕΤΟΥ ΚΑΙ ΔΙΑΡΚΕΙΑ
    parser.add_argument("--a", dest="address", required=True, help="Server bind IP or target IP")
    parser.add_argument("--p", dest="port", type=int, default=5001, help="TCP/UDP port (default: 5001)")
    parser.add_argument("--i", dest="interval", type=float, default=1.0, help="Reporting interval in sec")
    parser.add_argument(
        PACKET_SIZE_FLAG,
        dest="packet_size",
        type=int,
        default=1024,
        help="UDP packet payload size in bytes (client)",
    )
    parser.add_argument("--t", dest="duration", type=float, default=10.0, help="Experiment duration in sec (client)")
    #ΕΞΤΡΑ ΠΑΡΑΜΕΤΡΟΙ ΓΙΑ ΠΟΣΑ PROBES ΘΑ ΣΤΕΙΛΕΙ ΚΑΙ ΑΝ ΘΑ ΣΩΣΕΙ CSV
    parser.add_argument("--probes", type=int, default=200, help="Number of OWD probes (default: 200)")
    parser.add_argument("--out", dest="out_prefix", default=None, help="Export intervals & probes to CSV prefix")
    return parser

#ΔΙΑΒΑΖΕΙ ΤΑ ΟΡΙΣΜΑΤΑ, ΤΣΕΚΑΡΕΙ ΜΗΝ ΕΒΑΛΕ ΚΑΤΙ ΛΑΘΟΣ Ο ΧΡΗΣΤΗΣ ΚΑΙ ΞΕΚΙΝΑΕΙ
def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    #ΕΛΕΓΧΟΣ ΟΤΙ Η ΘΥΡΑ ΚΑΙ ΤΟ ΔΙΑΣΤΗΜΑ ΕΙΝΑΙ ΣΩΣΤΑ ΝΟΥΜΕΡΑ
    if not (1 <= args.port <= 65535):
        parser.error("Port must be between 1 and 65535.")
    if args.interval < 0:
        parser.error("Interval (--i) must be >= 0.")
    #ΑΝ ΕΠΙΛΕΞΑΜΕ SERVER ΤΟΝ ΞΕΚΙΝΑΕΙ ΚΑΙ ΤΕΛΟΣ
    if args.server:
        run_server(args.address, args.port, args.interval)
        return 0
    #ΕΛΕΓΧΟΙ ΜΟΝΟ ΓΙΑ ΤΟΝ CLIENT (ΜΕΓΕΘΟΣ ΠΑΚΕΤΟΥ, ΔΙΑΡΚΕΙΑ, PROBES)
    if not (MIN_PAYLOAD_BYTES <= args.packet_size <= MAX_UDP_PAYLOAD_BYTES):
        parser.error(
            f"Packet size ({PACKET_SIZE_FLAG}) must be between "
            f"{MIN_PAYLOAD_BYTES} and {MAX_UDP_PAYLOAD_BYTES} bytes."
        )
    if args.duration <= 0:
        parser.error("Duration (--t) must be > 0.")
    if args.probes < 1:
        parser.error("Probe count (--probes) must be >= 1.")
    #ΞΕΚΙΝΑΕΙ ΤΟΝ CLIENT ΜΕ ΟΛΕΣ ΤΙΣ ΠΑΡΑΜΕΤΡΟΥΣ
    run_client(
        server_ip=args.address,
        port=args.port,
        interval=args.interval,
        packet_size=args.packet_size,
        duration=args.duration,
        probe_count=args.probes,
        out_prefix=args.out_prefix,
    )
    return 0
#ΑΡΧΗ
if __name__ == "__main__":
    sys.exit(main())