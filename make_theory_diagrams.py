#!/usr/bin/env python3
"""Generate 300 DPI architecture and theory diagrams matching the experimental plots."""

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle

OUT_DIR = Path("results") / "plots"

plt.rcParams.update(
    {
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "font.size": 9.5,
        "font.family": "DejaVu Sans",
    }
)


def _draw_box(ax, x, y, w, h, text, fc, ec="#2c3e50", text_color="#111111", fontsize=9, weight="normal", hatch=None):
    rect = Rectangle((x, y), w, h, facecolor=fc, edgecolor=ec, linewidth=1.2, hatch=hatch)
    ax.add_patch(rect)
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        color=text_color,
        weight=weight,
    )


def _draw_arrow(ax, x1, y1, x2, y2, label, color, ls="-", lw=1.8, label_offset=0.14):
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, ls=ls, mutation_scale=13),
    )
    ax.text(
        (x1 + x2) / 2,
        (y1 + y2) / 2 + label_offset,
        label,
        ha="center",
        va="bottom",
        fontsize=8.6,
        color=color,
        weight="medium",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85),
    )


def make_protocol_sequence() -> None:
    """Diagram 1: Hybrid TCP Control / UDP Data sequence diagram."""
    fig, ax = plt.subplots(figsize=(9.2, 7.8))
    ax.set_xlim(0.2, 10.6)
    ax.set_ylim(0.0, 12.6)
    ax.axis("off")

    cx, sx = 2.0, 8.0
    tcp_col = "#1f4e79"
    udp_col = "#c0392b"

    ax.text(5.0, 12.25, "Hybrid Client–Server Measurement Protocol (TCP Control + UDP Data)",
            ha="center", va="center", fontsize=11.5, weight="bold", color="#1a1a1a")

    # Lifelines
    ax.plot([cx, cx], [0.55, 11.1], color="#555555", lw=1.6, zorder=1)
    ax.plot([sx, sx], [0.55, 11.1], color="#555555", lw=1.6, zorder=1)

    # Endpoint header boxes
    for x, label in [(cx, "Client\n(netperf.py --C)"), (sx, "Server\n(netperf.py --S)")]:
        box = FancyBboxPatch(
            (x - 1.35, 11.1), 2.7, 0.78,
            boxstyle="round,pad=0.06,rounding_size=0.12",
            facecolor="#e8eef5", edgecolor=tcp_col, linewidth=1.6, zorder=3,
        )
        ax.add_patch(box)
        ax.text(x, 11.49, label, ha="center", va="center", fontsize=9.5, weight="bold", color="#1a1a1a", zorder=4)

    # Phase 1 background band
    p1_band = Rectangle((0.55, 6.05), 9.5, 2.45, facecolor="#fff5f2", edgecolor="#e6b0aa", lw=1.0, ls="--", zorder=0)
    ax.add_patch(p1_band)
    ax.text(0.7, 8.28, "Phase 1: UDP Throughput & Jitter Flood  (gc.disable(), zero-alloc buffers, duration --t)",
            ha="left", va="center", fontsize=8.4, weight="bold", color="#922b21")

    # Phase 2 background band
    p2_band = Rectangle((0.55, 2.25), 9.5, 2.05, facecolor="#f4f9f4", edgecolor="#a9dfbf", lw=1.0, ls="--", zorder=0)
    ax.add_patch(p2_band)
    ax.text(0.7, 4.08, "Phase 2: OWD & Tail Latency Probes  (repeated M times, timeout 200 ms/probe)",
            ha="left", va="center", fontsize=8.4, weight="bold", color="#1e8449")

    # Control handshake
    _draw_arrow(ax, cx, 10.45, sx, 10.45, "TCP connect + START {size, duration, interval, probes}", tcp_col)
    ax.text(
        sx, 9.78, "_drain_udp()\nstart TCP watcher thread",
        ha="center", va="center", fontsize=7.8, color="#333333",
        bbox=dict(boxstyle="round,pad=0.25", fc="#fdfefe", ec="#7f8c8d", lw=0.9), zorder=4,
    )
    _draw_arrow(ax, sx, 9.0, cx, 9.0, "TCP READY", tcp_col)

    # Phase 1 UDP flood
    _draw_arrow(ax, cx, 7.65, sx, 7.45, "UDP MSG_DATA (seq=0, tx_ns)  [L bytes]", udp_col, ls="--")
    _draw_arrow(ax, cx, 7.05, sx, 6.85, "UDP MSG_DATA (seq=1, tx_ns)  ...", udp_col, ls="--")
    _draw_arrow(ax, cx, 6.45, sx, 6.25, "UDP MSG_DATA (seq=N-1, tx_ns)  [backpressure on ENOBUFS]", udp_col, ls="--")

    # Phase 1 termination
    _draw_arrow(ax, cx, 5.45, sx, 5.45, "TCP STOP_DATA {sent_packets: N}", tcp_col)
    _draw_arrow(ax, sx, 4.75, cx, 4.75, "TCP DATA_DONE  (flush final interval)", tcp_col)

    # Phase 2 probes
    _draw_arrow(ax, cx, 3.60, sx, 3.35, "UDP MSG_PROBE (seq, t_send)", "#d35400", ls="--")
    # Turnaround bracket on Server
    ax.plot([sx + 0.15, sx + 0.45, sx + 0.45, sx + 0.15], [3.35, 3.35, 2.75, 2.75], color="#1e8449", lw=1.4)
    ax.text(sx + 0.55, 3.05, "Δt_s = t_out - t_in\n(server turnaround)", ha="left", va="center",
            fontsize=8.0, color="#1e8449", weight="bold")
    _draw_arrow(ax, sx, 2.75, cx, 2.50, "UDP MSG_PROBE_ACK (seq, t_send, Δt_s)", "#d35400", ls="--")

    # Final summary
    _draw_arrow(ax, cx, 1.60, sx, 1.60, "TCP FINISH {probe_stats}", tcp_col)
    _draw_arrow(ax, sx, 0.90, cx, 0.90, "TCP SUMMARY {server_stats, intervals}", tcp_col)

    # Legend
    legend_handles = [
        Line2D([0], [0], color=tcp_col, lw=2.0, ls="-", label="TCP Control Channel (TCP_NODELAY, JSON-lines)"),
        Line2D([0], [0], color=udp_col, lw=2.0, ls="--", label="UDP Data Plane (binary struct, same port)"),
        Line2D([0], [0], color="#d35400", lw=2.0, ls="--", label="UDP OWD Probes & Compensated ACKs"),
    ]
    ax.legend(handles=legend_handles, loc="lower center", bbox_to_anchor=(0.48, -0.01),
              ncol=2, frameon=True, fontsize=8.3, edgecolor="#cccccc")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "theory_fig1_protocol_sequence.png", bbox_inches="tight")
    plt.close(fig)


def make_packet_layout() -> None:
    """Diagram 2: L2-L4 headers, MTU boundary, and binary application header layout."""
    fig, ax = plt.subplots(figsize=(10.2, 4.9))
    ax.set_xlim(0.0, 10.2)
    ax.set_ylim(-0.35, 4.75)
    ax.axis("off")

    ax.text(5.1, 4.48, "Wire Frame Accounting (L2–L4 Headers), IPv4 MTU Limit & Binary UDP Framing",
            ha="center", va="center", fontsize=11.3, weight="bold", color="#1a1a1a")

    # Top row: Wire frame blocks
    y_top, h_top = 2.55, 0.98
    _draw_box(ax, 0.3, y_top, 1.55, h_top, "Ethernet II\nHeader\n(14 B)", "#3b6998", text_color="white", weight="bold")
    _draw_box(ax, 1.85, y_top, 1.75, h_top, "IPv4 Header\n(20 B)\n[IPv6: 40 B]", "#2a9d8f", text_color="white", weight="bold")
    _draw_box(ax, 3.6, y_top, 1.25, h_top, "UDP\nHeader\n(8 B)", "#e76f51", text_color="white", weight="bold")
    _draw_box(ax, 4.85, y_top, 1.85, h_top, "App Header\nDATA_STRUCT\n(16 B)", "#f4a261", text_color="#1a1a1a", weight="bold")
    _draw_box(ax, 6.7, y_top, 3.2, h_top, "Prefilled Payload Buffer\n(L - 16 B, pre-allocated bytearray)", "#e8eef5", text_color="#1a1a1a")

    # Top dimension arrows
    ax.annotate("", xy=(0.3, 3.82), xytext=(4.85, 3.82),
                arrowprops=dict(arrowstyle="<->", color="#c0392b", lw=1.5))
    ax.text(2.575, 3.92, "Header Overhead H = +42 B (IPv4)  /  +62 B (IPv6)",
            ha="center", va="bottom", fontsize=8.6, weight="bold", color="#c0392b")

    ax.annotate("", xy=(4.85, 3.82), xytext=(9.9, 3.82),
                arrowprops=dict(arrowstyle="<->", color="#1f4e79", lw=1.5))
    ax.text(7.375, 3.92, "UDP Payload = L bytes  (CLI --l parameter)",
            ha="center", va="bottom", fontsize=8.6, weight="bold", color="#1f4e79")

    # MTU bracket below IPv4 + UDP + Payload
    ax.annotate("", xy=(1.85, 2.25), xytext=(9.9, 2.25),
                arrowprops=dict(arrowstyle="<->", color="#2c3e50", lw=1.4))
    ax.text(5.875, 1.98, "Standard Ethernet MTU = 1500 B  ⇒  Max unfragmented UDP payload: L = 1472 B  (L > 1472 B triggers IP fragmentation)",
            ha="center", va="center", fontsize=8.4, color="#2c3e50", weight="medium")

    # Zoom dashed connectors from App Header to bottom breakdown
    ax.plot([4.85, 1.3], [y_top, 1.35], color="#999999", lw=1.0, ls=":")
    ax.plot([6.70, 8.9], [y_top, 1.35], color="#999999", lw=1.0, ls=":")

    # Bottom row: 16-byte App Header zoom-in
    y_bot, h_bot = 0.45, 0.88
    ax.text(5.1, 1.50, "Zoom-in: Binary Application Header  (DATA_STRUCT = '!B3xIQ', 16 bytes, network byte order)",
            ha="center", va="center", fontsize=8.8, weight="bold", color="#7e5109")

    _draw_box(ax, 1.3, y_bot, 1.3, h_bot, "msg_type\n(1 B, uint8)", "#fad7a0", fontsize=8.4, weight="bold")
    _draw_box(ax, 2.6, y_bot, 1.1, h_bot, "pad\n(3 B)", "#e5e7e9", fontsize=8.2, hatch="///")
    _draw_box(ax, 3.7, y_bot, 2.0, h_bot, "seq\n(4 B, uint32)\nloss & OOO detection", "#f8c471", fontsize=8.3, weight="bold")
    _draw_box(ax, 5.7, y_bot, 3.2, h_bot, "tx_ns\n(8 B, uint64)\nperf_counter_ns() timestamp", "#f5b041", fontsize=8.4, weight="bold")

    # Footnote for ACK_STRUCT
    ax.text(5.1, 0.05,
            "Note: Probe reply packets (ACK_STRUCT = '!B3xIQQ', 24 B) append an 8-byte turnaround_ns (Δt_s) field for OWD compensation.",
            ha="center", va="center", fontsize=8.2, style="italic", color="#444444")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "theory_fig2_packet_layout.png", bbox_inches="tight")
    plt.close(fig)


def make_owd_timing() -> None:
    """Diagram 3: OWD timing diagram with server ACK turnaround compensation."""
    fig, ax = plt.subplots(figsize=(8.8, 5.4))
    ax.set_xlim(0.2, 10.2)
    ax.set_ylim(-0.2, 5.4)
    ax.axis("off")

    cx, sx = 2.8, 6.8
    t_send, t_in, t_out, t_recv = 4.15, 3.05, 2.35, 1.25

    ax.text(5.1, 5.15, "ACK-Compensated One-Way Delay (OWD) Timing Model",
            ha="center", va="center", fontsize=11.5, weight="bold", color="#1a1a1a")

    # Vertical time axes with arrows pointing down
    for x, title in [(cx, "Client\n(Local Monotonic Clock)"), (sx, "Server\n(Local Monotonic Clock)")]:
        ax.annotate("", xy=(x, 0.75), xytext=(x, 4.55),
                    arrowprops=dict(arrowstyle="-|>", color="#2c3e50", lw=2.2, mutation_scale=14))
        ax.text(x, 4.72, title, ha="center", va="bottom", fontsize=9.3, weight="bold", color="#1a1a1a")

    ax.text(cx, 0.58, "Time", ha="center", va="top", fontsize=8.5, style="italic", color="#555555")
    ax.text(sx, 0.58, "Time", ha="center", va="top", fontsize=8.5, style="italic", color="#555555")

    # Highlight server processing interval Δt_s on Server axis
    ax.plot([sx, sx], [t_in, t_out], color="#c0392b", lw=5.5, solid_capstyle="butt", zorder=3)

    # Horizontal projection reference lines
    ax.plot([cx, sx + 0.55], [t_send, t_send], color="#95a5a6", lw=0.9, ls=":")
    ax.plot([sx, sx + 0.55], [t_in, t_in], color="#95a5a6", lw=0.9, ls=":")
    ax.plot([sx, sx + 0.55], [t_out, t_out], color="#95a5a6", lw=0.9, ls=":")
    ax.plot([cx, sx + 0.55], [t_recv, t_recv], color="#95a5a6", lw=0.9, ls=":")

    # Timestamp markers & labels
    for x, y, lbl, dx, ha in [
        (cx, t_send, r"$t_{\mathrm{send}}$", -0.18, "right"),
        (cx, t_recv, r"$t_{\mathrm{recv}}$", -0.18, "right"),
        (sx, t_in, r"$t_{\mathrm{in}}$", -0.18, "right"),
        (sx, t_out, r"$t_{\mathrm{out}}$", -0.18, "right"),
    ]:
        ax.plot(x, y, "o", color="#2c3e50", markersize=5.5, zorder=5)
        ax.text(x + dx, y, lbl, ha=ha, va="center", fontsize=10.5, weight="bold", color="#1a1a1a",
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))

    # Forward & Return packet arrows
    ax.annotate("", xy=(sx - 0.05, t_in), xytext=(cx + 0.05, t_send),
                arrowprops=dict(arrowstyle="-|>", color="#1f4e79", lw=2.2, mutation_scale=15))
    ax.text(4.8, 3.72, "MSG_PROBE (seq, t_send)", ha="center", va="bottom",
            fontsize=8.8, color="#1f4e79", weight="bold", rotation=-14)

    ax.annotate("", xy=(cx + 0.05, t_recv), xytext=(sx - 0.05, t_out),
                arrowprops=dict(arrowstyle="-|>", color="#d35400", lw=2.2, ls="--", mutation_scale=15))
    ax.text(4.8, 1.92, "MSG_PROBE_ACK (seq, t_send, Δt_s)", ha="center", va="bottom",
            fontsize=8.8, color="#d35400", weight="bold", rotation=14)

    # Left bracket: RTT
    ax.annotate("", xy=(1.65, t_recv), xytext=(1.65, t_send),
                arrowprops=dict(arrowstyle="<->", color="#1f4e79", lw=1.7))
    ax.text(1.50, (t_send + t_recv) / 2, r"$\mathrm{RTT} =$" + "\n" + r"$t_{\mathrm{recv}} - t_{\mathrm{send}}$",
            ha="right", va="center", fontsize=9.5, color="#1f4e79", weight="bold")

    # Right brackets: OWD_fwd, Δt_s, OWD_rev
    rx = 7.45
    ax.annotate("", xy=(rx, t_in), xytext=(rx, t_send),
                arrowprops=dict(arrowstyle="<->", color="#1e8449", lw=1.6))
    ax.text(rx + 0.16, (t_send + t_in) / 2, r"$\mathrm{OWD}_{\mathrm{fwd}}$" + "\n(Client → Server)",
            ha="left", va="center", fontsize=8.8, color="#1e8449", weight="bold")

    ax.annotate("", xy=(rx, t_out), xytext=(rx, t_in),
                arrowprops=dict(arrowstyle="<->", color="#c0392b", lw=1.8))
    ax.text(rx + 0.16, (t_in + t_out) / 2, r"$\Delta t_s = t_{\mathrm{out}} - t_{\mathrm{in}}$" + "\n(ACK turnaround)",
            ha="left", va="center", fontsize=8.8, color="#c0392b", weight="bold")

    ax.annotate("", xy=(rx, t_recv), xytext=(rx, t_out),
                arrowprops=dict(arrowstyle="<->", color="#1e8449", lw=1.6))
    ax.text(rx + 0.16, (t_out + t_recv) / 2, r"$\mathrm{OWD}_{\mathrm{rev}}$" + "\n(Server → Client)",
            ha="left", va="center", fontsize=8.8, color="#1e8449", weight="bold")

    # Formula box at bottom
    formula_text = (
        r"Naive estimate:  $\mathrm{OWD}_{\mathrm{naive}} = \frac{\mathrm{RTT}}{2}$"
        "        |        "
        r"ACK-Compensated estimate:  $\mathrm{OWD}_{\mathrm{comp}} = \frac{\mathrm{RTT} - \Delta t_s}{2}$"
    )
    ax.text(
        5.1, 0.08, formula_text, ha="center", va="center", fontsize=9.8, color="#1a1a1a",
        bbox=dict(boxstyle="round,pad=0.45", fc="#f8f9fa", ec="#2c3e50", lw=1.1),
    )

    fig.tight_layout()
    fig.savefig(OUT_DIR / "theory_fig3_owd_timing.png", bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_protocol_sequence()
    make_packet_layout()
    make_owd_timing()
    print(f"Saved 3 theory diagrams in: {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()