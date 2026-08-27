"""
Module 2 -- Leader election under battery drain.

Discrete-event simulation comparing three coordinator-selection policies
on a cluster of heterogeneous mobile devices:

  * "bully_id"        -- classical Bully: the node with the highest
                         identifier wins. The identifier is uncorrelated
                         with the device's actual condition.
  * "reliability"     -- MobiCloud's criterion: the node with the highest
                         R(v) = w_b*battery + w_u*uptime + w_l*link wins.
                         Three factors, per thesis 5.3.2.
  * "reliability+lease" -- the same criterion plus the bounded rotating
                         mandate: the coordinator steps down after
                         T_lease and a new election is held.

Primary metric: the fraction of sessions in which the coordinator's
battery falls below the exhaustion threshold while in office, forcing an
unplanned re-election. This is the quantity the paper claims to reduce
from 34% to 3%.

IMPORTANT -- this is a SIMULATION, not a measurement. The battery drain
model is a modelling assumption (see calibration.ModelAssumptions) and
has no empirical basis in the thesis. Any figure produced here must be
reported as a simulation result with the drain model stated.
"""

from dataclasses import dataclass, field
from statistics import mean, stdev
from typing import List, Literal, Sequence
import random

from .calibration import ASSUMPTIONS, CLUSTER_SIZE


Policy = Literal["bully_id", "reliability", "reliability+lease"]
POLICIES: tuple = ("bully_id", "reliability", "reliability+lease")


# ---------------------------------------------------------------------
#  Node
# ---------------------------------------------------------------------
@dataclass
class Node:
    node_id: int
    battery: float          # [0, 1]
    uptime_h: float         # hours online so far
    link_quality: float     # [0, 1]
    is_ch: bool = False
    exhausted: bool = False

    def reliability(self, w_b: float, w_u: float, w_l: float,
                    uptime_norm_h: float = 24.0) -> float:
        """R(v) = w_b*B + w_u*U + w_l*L, all terms normalised to [0,1]."""
        u = min(self.uptime_h / uptime_norm_h, 1.0)
        return w_b * self.battery + w_u * u + w_l * self.link_quality


# ---------------------------------------------------------------------
#  One session
# ---------------------------------------------------------------------
@dataclass
class SessionResult:
    ch_exhausted: bool          # did a CH run out of battery in office?
    n_elections: int            # total elections held
    n_unplanned: int            # elections triggered by exhaustion
    battery_spread: float       # max - min final battery (fairness)
    mean_final_battery: float
    ch_service_shares: List[float] = field(default_factory=list)


def _elect(nodes: Sequence[Node], policy: Policy, a) -> Node:
    """Select a coordinator among non-exhausted nodes."""
    alive = [n for n in nodes if not n.exhausted]
    if not alive:
        return None
    if policy == "bully_id":
        return max(alive, key=lambda n: n.node_id)
    return max(alive, key=lambda n: n.reliability(a.w_battery, a.w_uptime, a.w_link))


def simulate_session(
    policy: Policy,
    n_nodes: int = CLUSTER_SIZE,
    rng: random.Random = None,
    a=ASSUMPTIONS,
    dt_h: float = 0.05,
) -> SessionResult:
    """
    Run one participation session.

    Nodes drain at `member_drain_pct_per_hour`; the coordinator drains at
    that rate plus `ch_extra_drain_pct_per_hour`. When the coordinator
    falls below `exhaustion_threshold` an unplanned election is held.
    Under "reliability+lease" a planned election is also held every
    `lease_duration_h`.
    """
    rng = rng or random.Random()
    lo, hi = a.initial_battery_range
    nodes = [
        Node(
            node_id=i,
            battery=rng.uniform(lo, hi),
            uptime_h=rng.uniform(0.0, 12.0),
            link_quality=rng.uniform(0.4, 1.0),
        )
        for i in range(n_nodes)
    ]

    ch = _elect(nodes, policy, a)
    if ch is None:
        raise RuntimeError("no eligible node at session start")
    ch.is_ch = True

    n_elections = 1
    n_unplanned = 0
    ch_exhausted = False
    service = {n.node_id: 0.0 for n in nodes}

    t = 0.0
    since_election = 0.0
    member_rate = a.member_drain_pct_per_hour / 100.0
    ch_rate = (a.member_drain_pct_per_hour + a.ch_extra_drain_pct_per_hour) / 100.0

    while t < a.session_duration_h:
        for n in nodes:
            if n.exhausted:
                continue
            rate = ch_rate if n.is_ch else member_rate
            n.battery = max(0.0, n.battery - rate * dt_h)
            n.uptime_h += dt_h
            if n.battery <= 0.0:
                n.exhausted = True

        if ch is not None:
            service[ch.node_id] += dt_h

        t += dt_h
        since_election += dt_h

        need_election = False

        # Unplanned: the coordinator can no longer sustain the role.
        if ch is not None and ch.battery <= a.exhaustion_threshold:
            ch_exhausted = True
            n_unplanned += 1
            need_election = True

        # Planned: bounded rotating mandate.
        elif policy == "reliability+lease" and since_election >= a.lease_duration_h:
            need_election = True

        if need_election:
            if ch is not None:
                ch.is_ch = False
            ch = _elect(nodes, policy, a)
            if ch is None:
                break
            ch.is_ch = True
            n_elections += 1
            since_election = 0.0

    finals = [n.battery for n in nodes]
    total_service = sum(service.values()) or 1.0
    return SessionResult(
        ch_exhausted=ch_exhausted,
        n_elections=n_elections,
        n_unplanned=n_unplanned,
        battery_spread=max(finals) - min(finals),
        mean_final_battery=mean(finals),
        ch_service_shares=[service[n.node_id] / total_service for n in nodes],
    )


# ---------------------------------------------------------------------
#  Campaign over many sessions and seeds
# ---------------------------------------------------------------------
@dataclass
class PolicyOutcome:
    policy: str
    n_sessions: int
    exhaustion_rate: float
    exhaustion_ci: tuple
    mean_elections: float
    mean_unplanned: float
    mean_battery_spread: float
    mean_final_battery: float
    gini_service: float


def _wilson_ci(successes: int, n: int, z: float = 1.96) -> tuple:
    """Wilson score interval -- correct for proportions near 0 or 1."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z**2 / (4 * n**2)) ** 0.5) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _gini(values: Sequence[float]) -> float:
    """Gini coefficient -- 0 = perfectly even CH duty sharing."""
    v = sorted(values)
    n = len(v)
    if n == 0 or sum(v) == 0:
        return 0.0
    cum = sum((i + 1) * x for i, x in enumerate(v))
    return (2 * cum) / (n * sum(v)) - (n + 1) / n


def run_campaign(
    policy: Policy,
    n_sessions: int = 200,
    n_nodes: int = CLUSTER_SIZE,
    seed: int = 0,
    a=ASSUMPTIONS,
) -> PolicyOutcome:
    """Run `n_sessions` independent sessions under one policy."""
    rng = random.Random(seed)
    results = [simulate_session(policy, n_nodes, rng, a) for _ in range(n_sessions)]

    n_exh = sum(r.ch_exhausted for r in results)
    shares = [0.0] * n_nodes
    for r in results:
        for i, s in enumerate(r.ch_service_shares):
            shares[i] += s

    return PolicyOutcome(
        policy=policy,
        n_sessions=n_sessions,
        exhaustion_rate=n_exh / n_sessions,
        exhaustion_ci=_wilson_ci(n_exh, n_sessions),
        mean_elections=mean(r.n_elections for r in results),
        mean_unplanned=mean(r.n_unplanned for r in results),
        mean_battery_spread=mean(r.battery_spread for r in results),
        mean_final_battery=mean(r.mean_final_battery for r in results),
        gini_service=_gini(shares),
    )


def compare_policies(
    n_sessions: int = 200,
    n_nodes: int = CLUSTER_SIZE,
    seeds: Sequence[int] = None,
    a=ASSUMPTIONS,
):
    """Run every policy across several seeds and aggregate."""
    seeds = list(seeds) if seeds is not None else list(range(a.n_seeds))
    out = {}
    for policy in POLICIES:
        rates = []
        per_seed = []
        for s in seeds:
            r = run_campaign(policy, n_sessions, n_nodes, seed=s, a=a)
            rates.append(r.exhaustion_rate)
            per_seed.append(r)
        out[policy] = {
            "mean_exhaustion_rate": mean(rates),
            "sd_exhaustion_rate": stdev(rates) if len(rates) > 1 else 0.0,
            "min": min(rates),
            "max": max(rates),
            "mean_elections": mean(r.mean_elections for r in per_seed),
            "mean_battery_spread": mean(r.mean_battery_spread for r in per_seed),
            "mean_final_battery": mean(r.mean_final_battery for r in per_seed),
            "gini_service": mean(r.gini_service for r in per_seed),
            "n_seeds": len(seeds),
            "n_sessions_per_seed": n_sessions,
        }
    return out


def fisher_exact_2x2(a11: int, a12: int, a21: int, a22: int) -> float:
    """
    Two-sided Fisher's exact test on a 2x2 table, computed exactly.
    Returns the p-value. Used to test whether the exhaustion rate
    differs between two policies.
    """
    from math import comb as C

    n = a11 + a12 + a21 + a22
    row1, col1 = a11 + a12, a11 + a21

    def prob(x):
        return C(row1, x) * C(n - row1, col1 - x) / C(n, col1)

    lo = max(0, col1 - (n - row1))
    hi = min(row1, col1)
    p_obs = prob(a11)
    return min(1.0, sum(prob(x) for x in range(lo, hi + 1)
                        if prob(x) <= p_obs * (1 + 1e-9)))


def sensitivity_sweep(
    param: str,
    values: Sequence[float],
    n_sessions: int = 200,
    seeds: Sequence[int] = (0, 1, 2, 3, 4),
):
    """
    Vary one model assumption and report how the exhaustion rates move.
    Essential: the headline result depends on assumed drain rates, so its
    sensitivity must be published alongside it.
    """
    import copy

    rows = []
    for v in values:
        a = copy.copy(ASSUMPTIONS)
        setattr(a, param, v)
        res = compare_policies(n_sessions=n_sessions, seeds=seeds, a=a)
        rows.append({
            "param": param,
            "value": v,
            **{p: res[p]["mean_exhaustion_rate"] for p in POLICIES},
        })
    return rows
