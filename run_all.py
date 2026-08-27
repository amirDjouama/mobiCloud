#!/usr/bin/env python3
"""
MobiCloud evaluation framework -- run everything and export results.

    python3 run_all.py

Produces, in output/:
    results.json            all numbers, machine-readable
    report.txt              human-readable report
    fig_availability_model.pdf
    fig_election_policies.pdf
    fig_gossip_traffic.pdf
    fig_placement.pdf

Every figure and table carries a provenance tag: [MEASURED], [ANALYTICAL]
or [SIMULATED]. Nothing here may be reported as a testbed measurement
unless it is tagged [MEASURED].
"""

import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from mobicloud_eval import availability as av
from mobicloud_eval import election as el
from mobicloud_eval import gossip as go
from mobicloud_eval import placement as pl
from mobicloud_eval import validate as va
from mobicloud_eval.calibration import ASSUMPTIONS, PROVENANCE, TEST_CLUSTER


OUT = Path(__file__).parent / "output"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 9, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 7.5,
    "axes.linewidth": 0.8, "lines.linewidth": 1.3,
    "figure.dpi": 300, "savefig.dpi": 300,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
})

FIGSIZE = (3.4, 2.4)
results = {"provenance": PROVENANCE, "assumptions": ASSUMPTIONS.as_dict()}


# =====================================================================
#  1. Availability  [ANALYTICAL]
# =====================================================================
print("[1/4] availability model ...")
churn_pts = (0.10, 0.20, 0.30)
lam = av.churn_to_failure_rate(0.30, 1.0)
table1 = av.comparison_table(
    churn_points=churn_pts,
    failure_rate_per_hour=lam,
    repair_time_hours=ASSUMPTIONS.repair_time_h,
)
results["availability"] = table1

churn_grid = np.linspace(0, 0.5, 101)
fig, ax = plt.subplots(figsize=FIGSIZE)
styles = {"3-way replication": ("r--", 1.3),
          "RS(6,4) [MobiCloud]": ("b-", 1.5),
          "RS(9,6)": ("g:", 1.6),
          "No redundancy": ("k-.", 1.0)}
for s in av.DEFAULT_SCHEMES:
    st, lw = styles.get(s.label, ("-", 1.2))
    ax.plot(churn_grid * 100,
            [av.instantaneous_availability(s, c) * 100 for c in churn_grid],
            st, linewidth=lw, label=s.label)
ax.axhline(95, color="gray", linestyle="-", linewidth=0.7, alpha=0.6)
ax.text(1, 95.6, "95%", fontsize=6.5, color="gray")
ax.set_xlabel("Fraction of hosts offline (%)")
ax.set_ylabel("Instantaneous availability (%)")
ax.set_xlim(0, 50); ax.set_ylim(40, 101)
ax.legend(loc="lower left", fontsize=6.5)
ax.grid(True, alpha=0.3, linewidth=0.5)
fig.savefig(OUT / "fig_availability_model.pdf"); plt.close(fig)


# =====================================================================
#  2. Election  [SIMULATED]
# =====================================================================
print("[2/4] election simulation ...")
elec = el.compare_policies(n_sessions=200, seeds=range(ASSUMPTIONS.n_seeds))
results["election"] = elec

sweep_drain = el.sensitivity_sweep(
    "ch_extra_drain_pct_per_hour", [2, 3, 4, 5, 6, 7, 8],
    n_sessions=150, seeds=range(8))
results["election_sensitivity_drain"] = sweep_drain

fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.4))
names = {"bully_id": "Classical Bully",
         "reliability": "Reliability-aware",
         "reliability+lease": "Reliability + lease"}
cols = ["tab:red", "tab:orange", "tab:blue"]
xs = np.arange(len(el.POLICIES))
vals = [elec[p]["mean_exhaustion_rate"] * 100 for p in el.POLICIES]
errs = [elec[p]["sd_exhaustion_rate"] * 1.96 * 100 for p in el.POLICIES]
a1.bar(xs, vals, yerr=errs, color=cols, capsize=3, width=0.6)
a1.set_xticks(xs)
a1.set_xticklabels([names[p] for p in el.POLICIES], rotation=15, ha="right", fontsize=7)
a1.set_ylabel("Sessions with CH exhaustion (%)")
a1.grid(True, axis="y", alpha=0.3, linewidth=0.5)
for x, v in zip(xs, vals):
    a1.text(x, v + 2, f"{v:.1f}%", ha="center", fontsize=7)

for p, c in zip(el.POLICIES, cols):
    a2.plot([r["value"] for r in sweep_drain],
            [r[p] * 100 for r in sweep_drain], "o-",
            color=c, markersize=3, label=names[p])
a2.set_xlabel("Additional CH battery drain (%/hour)")
a2.set_ylabel("CH exhaustion rate (%)")
a2.legend(loc="upper left", fontsize=6.5)
a2.grid(True, alpha=0.3, linewidth=0.5)
fig.tight_layout()
fig.savefig(OUT / "fig_election_policies.pdf"); plt.close(fig)


# =====================================================================
#  3. Gossip  [ANALYTICAL]
# =====================================================================
print("[3/4] gossip traffic model ...")
gt = go.traffic_table()
results["gossip"] = gt
results["gossip_crossover_entries"] = go.crossover_catalogue_size()

fig, ax = plt.subplots(figsize=FIGSIZE)
ns = [r["entries"] for r in gt]
ax.loglog(ns, [r["full_mb_per_hour"] for r in gt], "r--o",
          markersize=3, label="Full-state gossip")
ax.loglog(ns, [r["bloom_mb_per_hour"] for r in gt], "b-o",
          markersize=3, label="Bloom-filter delta")
ax.set_xlabel("Catalogue entries")
ax.set_ylabel("Gossip traffic (MB/hour/node)")
ax.legend(loc="upper left", fontsize=6.5)
ax.grid(True, which="both", alpha=0.3, linewidth=0.5)
fig.savefig(OUT / "fig_gossip_traffic.pdf"); plt.close(fig)


# =====================================================================
#  4. Placement  [SIMULATED]
# =====================================================================
print("[4/4] placement simulation ...")
pt = pl.compare_placement(cluster_sizes=(7, 10, 20, 50, 100),
                          n_files=300, seeds=range(10))
results["placement"] = pt
results["placement_noise_sweep"] = pl.score_noise_sweep(n_files=200, seeds=range(6))

fig, ax = plt.subplots(figsize=FIGSIZE)
sizes = [r["cluster_size"] for r in pt]
ax.plot(sizes, [r["random_avail"] * 100 for r in pt], "r--s",
        markersize=3, label="Random placement")
ax.plot(sizes, [r["reliability-aware_avail"] * 100 for r in pt], "b-o",
        markersize=3, label="Reliability-aware")
ax.set_xscale("log")
ax.set_xlabel("Cluster size $N$")
ax.set_ylabel("Mean file availability (%)")
ax.set_xticks(sizes); ax.set_xticklabels([str(s) for s in sizes])
ax.legend(loc="lower right", fontsize=6.5)
ax.grid(True, alpha=0.3, linewidth=0.5)
fig.savefig(OUT / "fig_placement.pdf"); plt.close(fig)


# =====================================================================
#  Report
# =====================================================================
lines = []
w = lines.append
w("=" * 78)
w("MobiCloud -- evaluation framework results")
w("=" * 78)
w("")
w("PROVENANCE OF EVERY NUMBER IN THIS REPORT")
w("  [MEASURED]   from the thesis testbed / PeerSim runs")
w("  [ANALYTICAL] closed-form, re-derivable by hand")
w("  [SIMULATED]  model output, depends on stated assumptions")
w("")
w("-" * 78)
w("1. REDUNDANCY SCHEMES  [ANALYTICAL]")
w("-" * 78)
w(av.format_comparison_table(table1, churn_pts))
w("")
w("  Storage overhead and fault tolerance follow directly from (k, n).")
w("  Availability without repair is exact (binomial).")
w("  'A steady' assumes lambda from 30%/h churn and T_repair = "
  f"{ASSUMPTIONS.repair_time_h*60:.0f} min.")
w("  Repair amplification: erasure coding reads k fragments to rebuild")
w("  one, so RS(6,4) costs 4x the repaired volume against 1x for")
w("  replication. RS halves storage and pays for it in repair traffic.")
w("")
w("-" * 78)
w("2. LEADER ELECTION  [SIMULATED]")
w("-" * 78)
w(f"{'Policy':<24}{'Exhaustion':>12}{'sd':>8}{'Elections':>11}{'Gini':>8}")
w("-" * 63)
for p in el.POLICIES:
    r = elec[p]
    w(f"{names[p]:<24}{r['mean_exhaustion_rate']*100:>11.1f}%"
      f"{r['sd_exhaustion_rate']*100:>7.1f}%{r['mean_elections']:>11.1f}"
      f"{r['gini_service']:>8.2f}")
w("")
w(f"  {ASSUMPTIONS.n_seeds} seeds x 200 sessions, {ASSUMPTIONS.session_duration_h:.0f} h sessions.")
w("  Gini = inequality of cluster-head duty across devices (0 = even).")
w("  The rotating mandate's benefit is small at moderate drain and")
w("  large under stress -- see the sensitivity panel.")
w("")
w("  Sensitivity to the assumed CH drain overhead:")
for r in sweep_drain:
    w(f"    +{r['value']}%/h : Bully {r['bully_id']*100:5.1f}%   "
      f"rel {r['reliability']*100:5.1f}%   rel+lease {r['reliability+lease']*100:5.1f}%")
w("")
w("-" * 78)
w("3. GOSSIP TRAFFIC  [ANALYTICAL]")
w("-" * 78)
w(go.format_traffic_table(gt))
w("")
w(f"  Bloom-delta becomes cheaper from {results['gossip_crossover_entries']} entries onward.")
w("  Filter sized optimally per catalogue size at p_fp = "
  f"{ASSUMPTIONS.target_false_positive_rate}.")
w("")
w("-" * 78)
w("4. FRAGMENT PLACEMENT  [SIMULATED]")
w("-" * 78)
w(pl.format_placement_table(pt))
w("")
w("  Load spread is the cost: reliability-aware placement concentrates")
w("  every fragment on the same top-n nodes.")
w("")
w(va.format_validation_report())

report = "\n".join(lines)
(OUT / "report.txt").write_text(report)
(OUT / "results.json").write_text(json.dumps(results, indent=2, default=str))

print(report)
print(f"\nWritten to {OUT}/")
