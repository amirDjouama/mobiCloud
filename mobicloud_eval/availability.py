"""
Module 1 -- Availability, storage overhead and repair bandwidth.

Closed-form analytical models comparing RS(k,m) erasure coding against
n-way replication. No simulation, no fitted constants: every number this
module produces is a direct consequence of the scheme parameters and the
churn rate, and can be re-derived by hand.

Two availability models are provided, because they answer different
questions and give very different numbers:

  * instantaneous_availability()  -- no repair. Each host is independently
    offline with probability c. This is a strict lower bound and the
    honest answer to "what fraction of files are readable right now if
    nothing is ever repaired".

  * steady_state_availability()   -- with repair. Hosts fail at rate
    lambda and lost fragments are repaired in T_repair. Modelled as a
    birth-death Markov chain on the number of missing fragments. This is
    the realistic operating regime and the standard analysis in the
    erasure-coded storage literature.

Reporting both is deliberate: the gap between them is precisely the value
added by the repair mechanism.
"""

from dataclasses import dataclass
from math import comb, inf
from typing import Sequence

from .calibration import RS_K, RS_M, REPLICATION_FACTOR


# ---------------------------------------------------------------------
#  Scheme description
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class Scheme:
    """A redundancy scheme."""
    label: str
    kind: str          # "erasure" | "replication"
    k: int             # fragments needed to reconstruct (1 for replication)
    n: int             # fragments stored

    @property
    def storage_overhead(self) -> float:
        """Bytes stored per byte of user data."""
        return self.n / self.k

    @property
    def max_simultaneous_failures(self) -> int:
        """Node losses tolerated with certainty."""
        return self.n - self.k

    @property
    def repair_amplification(self) -> float:
        """
        Bytes that must cross the network to restore one lost fragment,
        expressed per byte of restored data.

        Erasure coding: rebuilding one fragment of size |F|/k requires
        reading k fragments, i.e. |F| bytes -> amplification = k.
        Replication: restoring one replica of size |F| requires reading
        one replica -> amplification = 1.
        """
        return float(self.k) if self.kind == "erasure" else 1.0


RS_MOBICLOUD = Scheme("RS(6,4) [MobiCloud]", "erasure", k=RS_K, n=RS_K + RS_M)
RS_9_6       = Scheme("RS(9,6)",             "erasure", k=6,    n=9)
REPLICATION  = Scheme(f"{REPLICATION_FACTOR}-way replication", "replication",
                      k=1, n=REPLICATION_FACTOR)
NO_REDUNDANCY = Scheme("No redundancy", "replication", k=1, n=1)

DEFAULT_SCHEMES = [REPLICATION, RS_MOBICLOUD, RS_9_6, NO_REDUNDANCY]


# ---------------------------------------------------------------------
#  Model A -- instantaneous availability, no repair
# ---------------------------------------------------------------------
def instantaneous_availability(scheme: Scheme, offline_prob: float) -> float:
    """
    P(file readable) when each of the n hosts is independently offline
    with probability `offline_prob`, and no repair has taken place.

        A = P(X >= k),  X ~ Binomial(n, 1 - offline_prob)

    For replication this reduces to 1 - c^n.
    """
    if not 0.0 <= offline_prob <= 1.0:
        raise ValueError("offline_prob must be in [0, 1]")
    p_up = 1.0 - offline_prob
    return sum(
        comb(scheme.n, i) * p_up**i * offline_prob ** (scheme.n - i)
        for i in range(scheme.k, scheme.n + 1)
    )


# ---------------------------------------------------------------------
#  Model B -- steady-state availability with repair
# ---------------------------------------------------------------------
def steady_state_availability(
    scheme: Scheme,
    failure_rate_per_hour: float,
    repair_time_hours: float,
) -> float:
    """
    Birth-death Markov chain on the number of missing fragments.

    State i = number of fragments currently missing, i in [0, n-k+1].
    State n-k+1 is the absorbing-in-spirit "unavailable" state (more
    losses than the code tolerates); we keep the chain ergodic by
    allowing repair out of it, which is the standard treatment.

      birth  (i -> i+1): (n - i) * lambda      -- each surviving host fails
      death  (i -> i-1): mu = 1 / T_repair     -- one repair in flight

    Returns the steady-state probability that at most n-k fragments are
    missing, i.e. that the file is readable.

    Assumes a single repair in flight per file, which is conservative:
    it under-states availability relative to parallel repair.
    """
    if repair_time_hours <= 0:
        raise ValueError("repair_time_hours must be > 0")
    if failure_rate_per_hour < 0:
        raise ValueError("failure_rate_per_hour must be >= 0")
    if failure_rate_per_hour == 0:
        return 1.0

    lam = failure_rate_per_hour
    mu = 1.0 / repair_time_hours
    tolerated = scheme.n - scheme.k          # states 0..tolerated are "up"
    n_states = tolerated + 2                 # + the "down" state

    # Unnormalised stationary probabilities pi_i = pi_0 * prod(birth/death)
    pi = [1.0]
    for i in range(1, n_states):
        birth = (scheme.n - (i - 1)) * lam
        pi.append(pi[-1] * birth / mu)

    total = sum(pi)
    return sum(pi[: tolerated + 1]) / total


def churn_to_failure_rate(churn_per_period: float, period_hours: float) -> float:
    """
    Convert a per-period churn fraction into a per-hour departure rate.

    `churn_per_period` is the fraction of nodes that depart within one
    period, so the survival probability over that period is
    (1 - churn), giving lambda = -ln(1 - churn) / period.
    """
    if not 0.0 <= churn_per_period < 1.0:
        raise ValueError("churn_per_period must be in [0, 1)")
    if churn_per_period == 0.0:
        return 0.0
    from math import log
    return -log(1.0 - churn_per_period) / period_hours


# ---------------------------------------------------------------------
#  Repair traffic
# ---------------------------------------------------------------------
def repair_traffic_mb(scheme: Scheme, file_size_mb: float,
                      lost_fragments: int = 1) -> float:
    """
    Network bytes required to restore `lost_fragments` fragments of a
    file of `file_size_mb`.

    Erasure: each lost fragment costs a full file read (k fragments).
    Replication: each lost replica costs one replica read.
    """
    if scheme.kind == "erasure":
        return lost_fragments * file_size_mb
    return lost_fragments * file_size_mb


def repair_traffic_per_stored_mb(scheme: Scheme) -> float:
    """
    Repair network traffic per MB of *stored* data lost, which is the
    fair way to compare schemes with different storage footprints.
    """
    fragment_share = 1.0 / scheme.n          # one host holds 1/n of the stored bytes
    stored_per_user_byte = scheme.storage_overhead
    lost_stored = fragment_share * stored_per_user_byte
    traffic = repair_traffic_mb(scheme, 1.0, lost_fragments=1)
    return traffic / lost_stored


# ---------------------------------------------------------------------
#  Comparison table
# ---------------------------------------------------------------------
def comparison_table(
    schemes: Sequence[Scheme] = None,
    churn_points: Sequence[float] = (0.10, 0.20, 0.30),
    file_size_mb: float = 50.0,
    failure_rate_per_hour: float = None,
    repair_time_hours: float = None,
):
    """
    Build the redundancy-scheme comparison.

    Returns a list of dicts, one per scheme, containing storage overhead,
    fault tolerance, repair cost, and availability at each churn point
    under both models.
    """
    schemes = list(schemes) if schemes is not None else list(DEFAULT_SCHEMES)
    rows = []
    for s in schemes:
        row = {
            "scheme": s.label,
            "overhead": s.storage_overhead,
            "max_failures": s.max_simultaneous_failures,
            "repair_amplification": s.repair_amplification,
            "repair_mb_per_fragment": repair_traffic_mb(s, file_size_mb),
        }
        for c in churn_points:
            row[f"avail_norepair_{int(c*100)}"] = instantaneous_availability(s, c)
        if failure_rate_per_hour is not None and repair_time_hours is not None:
            row["avail_steady"] = steady_state_availability(
                s, failure_rate_per_hour, repair_time_hours
            )
        rows.append(row)
    return rows


def format_comparison_table(rows, churn_points=(0.10, 0.20, 0.30)) -> str:
    """Render the comparison as a plain-text table for quick inspection."""
    hdr = f"{'Scheme':<26}{'Overh.':>8}{'MaxF':>6}{'RepAmp':>8}"
    for c in churn_points:
        hdr += f"{'A@'+str(int(c*100))+'%':>10}"
    if rows and "avail_steady" in rows[0]:
        hdr += f"{'A steady':>11}"
    lines = [hdr, "-" * len(hdr)]
    for r in rows:
        line = (f"{r['scheme']:<26}{r['overhead']:>7.2f}x"
                f"{r['max_failures']:>6}{r['repair_amplification']:>7.1f}x")
        for c in churn_points:
            line += f"{r[f'avail_norepair_{int(c*100)}']*100:>9.1f}%"
        if "avail_steady" in r:
            line += f"{r['avail_steady']*100:>10.3f}%"
        lines.append(line)
    return "\n".join(lines)
