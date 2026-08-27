"""
Module 4 -- Fragment placement: reliability-aware vs random.

The thesis (5.3.5) retains reliability-aware placement with a diversity
constraint: candidate nodes are ranked by reliability score, fragments go
to the most stable nodes, and no node receives more than one fragment of
the same file. This module quantifies what that buys over random
placement.

Availability of a placement is a Poisson-binomial: the n chosen hosts
have heterogeneous online probabilities p_i, and the file is readable iff
at least k of them are up. Computed exactly by dynamic programming, not
by Monte Carlo, so results are deterministic given the node population.
"""

from dataclasses import dataclass
from statistics import mean, stdev
from typing import List, Sequence
import random

from .calibration import ASSUMPTIONS, RS_K, RS_M


# ---------------------------------------------------------------------
#  Poisson-binomial
# ---------------------------------------------------------------------
def poisson_binomial_pmf(probs: Sequence[float]) -> List[float]:
    """
    Exact PMF of the number of successes among independent Bernoulli
    trials with heterogeneous probabilities. O(n^2) dynamic programming.
    """
    pmf = [1.0]
    for p in probs:
        new = [0.0] * (len(pmf) + 1)
        for i, acc in enumerate(pmf):
            new[i] += acc * (1 - p)
            new[i + 1] += acc * p
        pmf = new
    return pmf


def availability_of_placement(probs: Sequence[float], k: int) -> float:
    """P(at least k of the chosen hosts are online)."""
    pmf = poisson_binomial_pmf(probs)
    return sum(pmf[k:])


# ---------------------------------------------------------------------
#  Node population
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class StorageNode:
    node_id: int
    reliability: float     # score in [0, 1], as computed by the cluster head
    availability: float    # true probability of being online


def sample_population(
    n_nodes: int,
    rng: random.Random,
    score_noise: float = 0.10,
) -> List[StorageNode]:
    """
    Draw a heterogeneous node population.

    True availability is drawn from a Beta distribution skewed towards
    reasonably reliable nodes. The reliability *score* observed by the
    cluster head is a noisy estimate of it -- the score is computed from
    battery, uptime and link quality, which correlate with, but do not
    perfectly determine, whether a node will stay online.
    """
    nodes = []
    for i in range(n_nodes):
        true_avail = rng.betavariate(5, 2)          # mean ~0.71
        observed = min(1.0, max(0.0, true_avail + rng.gauss(0, score_noise)))
        nodes.append(StorageNode(i, observed, true_avail))
    return nodes


# ---------------------------------------------------------------------
#  Placement strategies
# ---------------------------------------------------------------------
def place_random(nodes: Sequence[StorageNode], n_fragments: int,
                 rng: random.Random) -> List[StorageNode]:
    """Uniformly random hosts, one fragment each (diversity constraint)."""
    return rng.sample(list(nodes), n_fragments)


def place_reliability_aware(nodes: Sequence[StorageNode], n_fragments: int,
                            rng: random.Random = None) -> List[StorageNode]:
    """Top-n by observed reliability score, one fragment each."""
    return sorted(nodes, key=lambda x: x.reliability, reverse=True)[:n_fragments]


STRATEGIES = {
    "random": place_random,
    "reliability-aware": place_reliability_aware,
}


# ---------------------------------------------------------------------
#  Comparison
# ---------------------------------------------------------------------
def compare_placement(
    cluster_sizes: Sequence[int] = (7, 10, 20, 50, 100),
    k: int = RS_K,
    m: int = RS_M,
    n_files: int = 500,
    seeds: Sequence[int] = None,
    score_noise: float = 0.10,
):
    """
    For each cluster size, place `n_files` files under each strategy and
    report the mean exact availability.

    Note the asymmetry: reliability-aware placement concentrates load on
    the best nodes, so we also report the load spread, which is the cost
    side of the trade-off the thesis acknowledges.
    """
    seeds = list(seeds) if seeds is not None else list(range(ASSUMPTIONS.n_seeds))
    n_frag = k + m
    out = []

    for size in cluster_sizes:
        if size < n_frag:
            continue
        per_strategy = {name: [] for name in STRATEGIES}
        per_strategy_load = {name: [] for name in STRATEGIES}

        for seed in seeds:
            rng = random.Random(seed * 7919 + size)
            nodes = sample_population(size, rng, score_noise)

            for name, fn in STRATEGIES.items():
                avails = []
                load = [0] * size
                for _ in range(n_files):
                    chosen = fn(nodes, n_frag, rng)
                    avails.append(
                        availability_of_placement([c.availability for c in chosen], k)
                    )
                    for c in chosen:
                        load[c.node_id] += 1
                per_strategy[name].append(mean(avails))
                mx, mn = max(load), min(load)
                per_strategy_load[name].append((mx - mn) / n_files)

        row = {"cluster_size": size}
        for name in STRATEGIES:
            row[f"{name}_avail"] = mean(per_strategy[name])
            row[f"{name}_sd"] = (stdev(per_strategy[name])
                                 if len(per_strategy[name]) > 1 else 0.0)
            row[f"{name}_load_spread"] = mean(per_strategy_load[name])
        row["gain_pp"] = (row["reliability-aware_avail"] - row["random_avail"]) * 100
        out.append(row)

    return out


def format_placement_table(rows) -> str:
    hdr = (f"{'N':>5}{'Random':>10}{'Rel-aware':>12}{'Gain':>9}"
           f"{'Load spread (rand)':>20}{'(rel-aware)':>14}")
    lines = [hdr, "-" * len(hdr)]
    for r in rows:
        lines.append(
            f"{r['cluster_size']:>5}{r['random_avail']*100:>9.2f}%"
            f"{r['reliability-aware_avail']*100:>11.2f}%"
            f"{r['gain_pp']:>+8.2f}p"
            f"{r['random_load_spread']:>19.2f}"
            f"{r['reliability-aware_load_spread']:>14.2f}"
        )
    return "\n".join(lines)


def score_noise_sweep(
    noises: Sequence[float] = (0.0, 0.05, 0.10, 0.20, 0.40),
    cluster_size: int = 20,
    n_files: int = 300,
    seeds: Sequence[int] = (0, 1, 2, 3, 4, 5, 6, 7),
):
    """
    How much does placement quality degrade as the reliability score
    becomes a poorer predictor of actual availability? At high noise the
    advantage over random should vanish -- a useful sanity check that the
    model is not manufacturing an effect.
    """
    rows = []
    for noise in noises:
        res = compare_placement(
            cluster_sizes=(cluster_size,), n_files=n_files,
            seeds=seeds, score_noise=noise,
        )[0]
        rows.append({
            "score_noise": noise,
            "random": res["random_avail"],
            "reliability_aware": res["reliability-aware_avail"],
            "gain_pp": res["gain_pp"],
        })
    return rows
