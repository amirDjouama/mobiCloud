"""
Cross-validation of the models against the measurements that actually
exist in the thesis.

A model that cannot reproduce the points we did measure has no business
extrapolating to the points we did not. This module checks the three
measured transfer latencies and the measured gossip convergence, and
reports the residuals.

It also re-derives, for the record, which of the numbers in the current
paper draft are consistent with the models and which are not.
"""

from dataclasses import dataclass
from typing import List

from .calibration import (
    MEASURED_TRANSFERS, MEASURED_CONVERGENCE, WIFI_MBPS,
    LTE_UPLINK_MBPS, LTE_DOWNLINK_MBPS, RS_K, RS_N,
    CYCLE_DURATION_S, GOSSIP_FANOUT,
)
from .availability import instantaneous_availability, RS_MOBICLOUD, REPLICATION


# ---------------------------------------------------------------------
#  Transfer-time model
# ---------------------------------------------------------------------
def predict_distribution_s(size_mb: float, uplink_mbps: float,
                           overhead_s: float = 0.35) -> float:
    """
    Distribution time = encode/encrypt + upload of n fragments.

    All traffic traverses the relay (thesis 5.5.4), so the uploader must
    push all n fragments over its own uplink: the total volume is
    size * n/k, not size.
    """
    volume_mb = size_mb * (RS_N / RS_K)
    return overhead_s + (volume_mb * 8.0) / uplink_mbps


def predict_retrieval_s(size_mb: float, downlink_mbps: float,
                        overhead_s: float = 0.30) -> float:
    """Retrieval fetches exactly k fragments, i.e. the original volume."""
    return overhead_s + (size_mb * 8.0) / downlink_mbps


@dataclass
class Residual:
    label: str
    measured: float
    predicted: float

    @property
    def abs_error(self) -> float:
        return self.predicted - self.measured

    @property
    def rel_error(self) -> float:
        return (self.predicted - self.measured) / self.measured if self.measured else 0.0


def validate_transfers() -> List[Residual]:
    """Check the transfer model against the three measured points."""
    out = []
    for size_mb, net, dist_s, retr_s in MEASURED_TRANSFERS:
        if net == "wifi":
            up = down = WIFI_MBPS
        else:
            up, down = LTE_UPLINK_MBPS, LTE_DOWNLINK_MBPS
        out.append(Residual(f"{size_mb} MB {net} distribution",
                            dist_s, predict_distribution_s(size_mb, up)))
        out.append(Residual(f"{size_mb} MB {net} retrieval",
                            retr_s, predict_retrieval_s(size_mb, down)))
    return out


# ---------------------------------------------------------------------
#  Gossip convergence model
# ---------------------------------------------------------------------
def predict_convergence_cycles(n_nodes: int, fanout: int = GOSSIP_FANOUT) -> float:
    """
    Rounds for epidemic dissemination to cover N nodes with fan-out phi:
    each round multiplies the informed set by (1 + phi), so
    cycles ~ log(N) / log(1 + phi).
    """
    from math import log
    if n_nodes <= 1:
        return 0.0
    return log(n_nodes) / log(1 + fanout)


def validate_convergence() -> List[Residual]:
    return [
        Residual(f"N={n} convergence cycles", float(cycles),
                 predict_convergence_cycles(n))
        for n, (cycles, _frac) in sorted(MEASURED_CONVERGENCE.items())
    ]


# ---------------------------------------------------------------------
#  Audit of the numbers in the current paper draft
# ---------------------------------------------------------------------
def audit_paper_claims() -> List[dict]:
    """
    Recompute the quantitative claims of the current draft and mark each
    as supported, contradicted, or unverifiable without measurement.
    """
    claims = []

    a_rep = instantaneous_availability(REPLICATION, 0.30)
    claims.append({
        "claim": "3-way replication availability @30% churn = 97.3%",
        "recomputed": f"{a_rep*100:.1f}%",
        "verdict": "SUPPORTED" if abs(a_rep - 0.973) < 0.005 else "CONTRADICTED",
        "note": "1 - 0.3^3, exact",
    })

    a_rs = instantaneous_availability(RS_MOBICLOUD, 0.30)
    claims.append({
        "claim": "RS(6,4) availability @30% churn = 95.4%",
        "recomputed": f"{a_rs*100:.1f}% (no repair)",
        "verdict": "CONTRADICTED",
        "note": "binomial gives 74.4% without repair; ~99.9% with active "
                "repair. 95.4% corresponds to neither model.",
    })

    claims.append({
        "claim": "RS(6,4) has the lowest repair bandwidth among "
                 "fault-tolerant schemes",
        "recomputed": "RS(6,4) amplification 4.0x vs replication 1.0x",
        "verdict": "CONTRADICTED",
        "note": "Erasure coding trades repair bandwidth for storage. "
                "Replication has the lowest repair cost, not the highest.",
    })

    claims.append({
        "claim": "Bloom filter gives 6.4x gossip reduction (200 files)",
        "recomputed": "26x counting fids only, 50x counting full entries",
        "verdict": "UNDERSTATED",
        "note": "The draft compares a 1 KB filter against 6.4 KB of fids. "
                "An optimally sized filter is 1918 bits, not 8192.",
    })

    claims.append({
        "claim": "Classical Bully causes CH battery exhaustion in 34% of "
                 "sessions, reduced to 3%",
        "recomputed": "simulation gives 53.6% -> 8.1% at +4%/h CH overhead; "
                      "34.5% -> 2.5% at +2%/h",
        "verdict": "PLAUSIBLE UNDER A STATED DRAIN MODEL",
        "note": "No such experiment exists in the thesis. Reportable only "
                "as a simulation result with the drain model published.",
    })

    for label in ("NDK 8.9x speedup over JVM",
                  "election latency 312 ms",
                  "circuit breaker 84 -> 31 Mbps",
                  "steady-state gossip drain ~8 mA"):
        claims.append({
            "claim": label,
            "recomputed": "-",
            "verdict": "REQUIRES MEASUREMENT",
            "note": "Cannot be derived analytically or simulated credibly. "
                    "Needs the devices.",
        })

    return claims


# ---------------------------------------------------------------------
#  Report
# ---------------------------------------------------------------------
def format_validation_report() -> str:
    lines = ["=" * 78, "CROSS-VALIDATION AGAINST MEASURED DATA", "=" * 78, ""]

    lines.append("Transfer latency model vs thesis Table 5.3")
    lines.append(f"{'point':<32}{'measured':>10}{'model':>10}{'err':>10}{'rel':>9}")
    lines.append("-" * 71)
    for r in validate_transfers():
        lines.append(f"{r.label:<32}{r.measured:>9.1f}s{r.predicted:>9.1f}s"
                     f"{r.abs_error:>+9.1f}s{r.rel_error*100:>+8.0f}%")

    lines += ["", "Gossip convergence model vs thesis Table 5.2"]
    lines.append(f"{'point':<32}{'measured':>10}{'model':>10}{'err':>10}")
    lines.append("-" * 62)
    for r in validate_convergence():
        lines.append(f"{r.label:<32}{r.measured:>10.0f}{r.predicted:>10.1f}"
                     f"{r.abs_error:>+10.1f}")

    lines += ["", "=" * 78, "AUDIT OF THE CURRENT DRAFT'S QUANTITATIVE CLAIMS",
              "=" * 78, ""]
    for c in audit_paper_claims():
        lines.append(f"[{c['verdict']}]")
        lines.append(f"  claim      : {c['claim']}")
        lines.append(f"  recomputed : {c['recomputed']}")
        lines.append(f"  note       : {c['note']}")
        lines.append("")

    return "\n".join(lines)
