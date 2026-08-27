"""
Module 3 -- Gossip traffic: Bloom-filter delta vs full-state.

Analytical model of per-round and per-hour gossip traffic, as a function
of catalogue size, fan-out and gossip period. Everything here is closed
form; the only empirical inputs are the fan-out (2) and cycle duration
(2 s) actually used in the thesis simulations.

The model also accounts for the cost that the paper draft ignored: a
Bloom filter has false positives, and each false positive suppresses a
catalogue entry that the peer actually needed, delaying convergence. The
net saving must be reported against that cost, not in isolation.
"""

from dataclasses import dataclass
from math import ceil, exp, log
from typing import Sequence

from .calibration import ASSUMPTIONS, CYCLE_DURATION_S, GOSSIP_FANOUT


SHA256_BYTES = 32          # a catalogue entry is keyed by a SHA-256 fid
ENTRY_METADATA_BYTES = 48  # name, size, k, m, ts, hash -- conservative
FULL_ENTRY_BYTES = SHA256_BYTES + ENTRY_METADATA_BYTES


# ---------------------------------------------------------------------
#  Bloom filter sizing
# ---------------------------------------------------------------------
def optimal_bloom_bits(n_items: int, target_fp: float) -> int:
    """
    Minimum filter size m (bits) for n items at a target false-positive
    rate:  m = -n ln(p) / (ln 2)^2
    """
    if n_items <= 0:
        return 0
    if not 0 < target_fp < 1:
        raise ValueError("target_fp must be in (0, 1)")
    return ceil(-n_items * log(target_fp) / (log(2) ** 2))


def optimal_hash_count(m_bits: int, n_items: int) -> int:
    """Optimal number of hash functions:  h = (m/n) ln 2."""
    if n_items <= 0:
        return 1
    return max(1, round((m_bits / n_items) * log(2)))


def false_positive_rate(m_bits: int, h: int, n_items: int) -> float:
    """Actual FP rate for a filter of m bits, h hashes, n inserted items."""
    if m_bits <= 0:
        return 1.0
    return (1 - exp(-h * n_items / m_bits)) ** h


# ---------------------------------------------------------------------
#  Traffic model
# ---------------------------------------------------------------------
@dataclass
class GossipCost:
    catalogue_entries: int
    strategy: str
    bytes_per_message: float
    bytes_per_round_per_node: float
    bytes_per_hour_per_node: float
    false_positive_rate: float = 0.0
    entries_suppressed_per_round: float = 0.0


def full_state_cost(
    catalogue_entries: int,
    fanout: int = GOSSIP_FANOUT,
    cycle_s: float = CYCLE_DURATION_S,
) -> GossipCost:
    """Every round, transmit the entire catalogue to each selected peer."""
    msg = catalogue_entries * FULL_ENTRY_BYTES
    per_round = msg * fanout
    return GossipCost(
        catalogue_entries=catalogue_entries,
        strategy="full-state",
        bytes_per_message=msg,
        bytes_per_round_per_node=per_round,
        bytes_per_hour_per_node=per_round * (3600.0 / cycle_s),
    )


def bloom_delta_cost(
    catalogue_entries: int,
    fanout: int = GOSSIP_FANOUT,
    cycle_s: float = CYCLE_DURATION_S,
    target_fp: float = None,
    steady_state_delta: int = 1,
) -> GossipCost:
    """
    Every round, transmit a Bloom digest of the local catalogue; the peer
    replies with only the entries the digest says we are missing.

    `steady_state_delta` is the number of genuinely new entries per round
    in steady state -- 1 by default, i.e. a slowly-growing catalogue.
    """
    target_fp = target_fp if target_fp is not None else ASSUMPTIONS.target_false_positive_rate
    m = optimal_bloom_bits(catalogue_entries, target_fp)
    h = optimal_hash_count(m, catalogue_entries)
    fp = false_positive_rate(m, h, catalogue_entries)

    digest_bytes = m / 8.0
    reply_bytes = steady_state_delta * FULL_ENTRY_BYTES
    msg = digest_bytes + reply_bytes
    per_round = msg * fanout

    return GossipCost(
        catalogue_entries=catalogue_entries,
        strategy="bloom-delta",
        bytes_per_message=msg,
        bytes_per_round_per_node=per_round,
        bytes_per_hour_per_node=per_round * (3600.0 / cycle_s),
        false_positive_rate=fp,
        # Each missing entry is suppressed with probability fp, delaying
        # its propagation by one round.
        entries_suppressed_per_round=steady_state_delta * fp,
    )


def crossover_catalogue_size(
    fanout: int = GOSSIP_FANOUT,
    target_fp: float = None,
    steady_state_delta: int = 1,
    max_entries: int = 100_000,
) -> int:
    """
    Smallest catalogue size at which Bloom-delta becomes cheaper than
    full-state. Below this point the digest costs more than the data.
    """
    target_fp = target_fp if target_fp is not None else ASSUMPTIONS.target_false_positive_rate
    for n in range(1, max_entries):
        f = full_state_cost(n, fanout).bytes_per_round_per_node
        b = bloom_delta_cost(n, fanout, target_fp=target_fp,
                             steady_state_delta=steady_state_delta).bytes_per_round_per_node
        if b < f:
            return n
    return -1


def traffic_table(
    catalogue_sizes: Sequence[int] = (50, 100, 200, 500, 1000, 5000),
    fanout: int = GOSSIP_FANOUT,
    cycle_s: float = CYCLE_DURATION_S,
    target_fp: float = None,
    steady_state_delta: int = 1,
):
    """Side-by-side comparison across catalogue sizes."""
    rows = []
    for n in catalogue_sizes:
        f = full_state_cost(n, fanout, cycle_s)
        b = bloom_delta_cost(n, fanout, cycle_s, target_fp, steady_state_delta)
        rows.append({
            "entries": n,
            "full_msg_kb": f.bytes_per_message / 1024,
            "bloom_msg_kb": b.bytes_per_message / 1024,
            "reduction": (f.bytes_per_message / b.bytes_per_message
                          if b.bytes_per_message else float("inf")),
            "full_mb_per_hour": f.bytes_per_hour_per_node / 1024**2,
            "bloom_mb_per_hour": b.bytes_per_hour_per_node / 1024**2,
            "bloom_bits": optimal_bloom_bits(n, target_fp or ASSUMPTIONS.target_false_positive_rate),
            "fp_rate": b.false_positive_rate,
        })
    return rows


def format_traffic_table(rows) -> str:
    hdr = (f"{'Entries':>8}{'Full/msg':>11}{'Bloom/msg':>11}{'Ratio':>8}"
           f"{'Full MB/h':>11}{'Bloom MB/h':>12}{'m (bits)':>10}{'FP':>8}")
    lines = [hdr, "-" * len(hdr)]
    for r in rows:
        lines.append(
            f"{r['entries']:>8}{r['full_msg_kb']:>10.2f}K{r['bloom_msg_kb']:>10.2f}K"
            f"{r['reduction']:>7.2f}x{r['full_mb_per_hour']:>11.1f}"
            f"{r['bloom_mb_per_hour']:>12.2f}{r['bloom_bits']:>10}{r['fp_rate']:>8.4f}"
        )
    return "\n".join(lines)
