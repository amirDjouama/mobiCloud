#!/usr/bin/env python3
"""
Regenerate the measured figures directly from the PeerSim result CSVs
found in the project source tree, rather than from values transcribed
into the thesis.

Source: Code/PFE/simulation/peersim-mobicloud/*.csv

Handles the mixed encodings in those files (some are UTF-16LE with BOM,
some UTF-8 with BOM) and the French-language banner lines.
"""

from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SIM = Path("/sessions/friendly-cool-volta/mnt/MobiCloud/Code/PFE/"
           "simulation/peersim-mobicloud")
OUT = Path("/sessions/friendly-cool-volta/mnt/MobiCloud/overleaf_project/figures")
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 9, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 7.5,
    "axes.linewidth": 0.8, "lines.linewidth": 1.3,
    "figure.dpi": 300, "savefig.dpi": 300,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
})


def read_csv(path: Path):
    """Read a PeerSim result CSV, tolerating UTF-16/UTF-8 BOMs."""
    raw = path.read_bytes()
    for enc in ("utf-16", "utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(enc)
            if text.count(";") > 3:
                break
        except (UnicodeDecodeError, UnicodeError):
            continue
    rows = []
    for line in text.splitlines():
        line = line.strip().replace("\x00", "")
        if not line or not re.match(r"^\d+\s*;", line):
            continue
        parts = [p.strip() for p in line.split(";")]
        try:
            rows.append([float(p) for p in parts])
        except ValueError:
            continue
    return rows


# =====================================================================
#  Fig. convergence -- from results-*.csv
#  columns: cycle ; mean_dht_size ; nodes_converged ; total_nodes
# =====================================================================
sizes = [100, 500, 1000, 5000, 10000]
curves, cycles_to_99 = {}, {}

for n in sizes:
    rows = read_csv(SIM / f"results-{n}.csv")
    cyc = [r[0] for r in rows]
    frac = [r[2] / r[3] * 100 for r in rows]      # % nodes fully converged
    curves[n] = (cyc, frac)
    cycles_to_99[n] = next((int(c) for c, f in zip(cyc, frac) if f >= 99.0), None)

print("Cycles to 99% convergence, read from the result CSVs:")
for n in sizes:
    print(f"   N={n:>5} -> {cycles_to_99[n]} cycles"
          f"   ({curves[n][1][3]:.2f}% at cycle 3)")

fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.4))

cols = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple"]
mks = ["o", "s", "^", "D", "v"]
for (n, c, mk) in zip(sizes, cols, mks):
    cyc, frac = curves[n]
    lim = 11
    a1.plot(cyc[:lim], frac[:lim], color=c, marker=mk, markersize=2.5,
            linewidth=1.1, label=f"$N={n:,}$".replace(",", r"\,"))
a1.axhline(99, color="gray", linestyle=":", linewidth=0.8)
a1.text(7.2, 92, "99%", fontsize=6.5, color="gray")
a1.set_xlabel("Gossip cycles (1 cycle = 2 simulated s)")
a1.set_ylabel("Nodes with complete catalogue (%)")
a1.set_xlim(0, 10)
a1.set_ylim(-3, 105)
a1.legend(loc="lower right", fontsize=6.5)
a1.grid(True, alpha=0.3, linewidth=0.5)

xs = np.array(sizes, dtype=float)
ys = np.array([cycles_to_99[n] for n in sizes], dtype=float)
a2.semilogx(xs, ys, "bo-", markersize=5, linewidth=1.3, label="Measured")
grid = np.logspace(2, 4, 200)
ref = np.log(grid) / np.log(grid[0]) * ys[0]
a2.semilogx(grid, ref, "k--", linewidth=1.0, label=r"$\propto \log N$")
a2.set_xlabel("Cluster size $N$")
a2.set_ylabel("Cycles to 99% convergence")
a2.set_xticks(xs)
a2.set_xticklabels(["100", "500", "1k", "5k", "10k"])
a2.set_yticks([1, 2, 3, 4, 5])
a2.set_ylim(0.5, 5.5)
a2.legend(loc="upper left", fontsize=6.5)
a2.grid(True, alpha=0.3, linewidth=0.5)

fig.tight_layout()
fig.savefig(OUT / "fig_convergence.pdf")
plt.close(fig)
print("v fig_convergence.pdf")


# =====================================================================
#  Fig. churn -- from churn*-results.csv
# =====================================================================
#  IMPORTANT: ChurnControl kills churnRate of the CURRENT population
#  every `step` cycles and revives only reviveRate of the dead, so the
#  live population declines monotonically to zero. The convergence
#  fraction is only meaningful while a population still exists; we plot
#  the surviving population alongside it and truncate accordingly.
churn_files = {0: "churn0-results.csv", 10: "churn10-results.csv",
               20: "churn20-results.csv", 30: "churn30-results.csv"}
fig, (c1, c2) = plt.subplots(1, 2, figsize=(7.0, 2.4))
ccols = ["tab:green", "tab:blue", "tab:orange", "tab:red"]

for (rate, fname), c in zip(churn_files.items(), ccols):
    p = SIM / fname
    if not p.exists():
        continue
    rows = [r for r in read_csv(p) if len(r) >= 4]
    cyc = [r[0] for r in rows]
    alive = [r[3] for r in rows]
    frac = [(r[2] / r[3] * 100) if r[3] > 0 else float("nan") for r in rows]
    lbl = "No churn" if rate == 0 else f"Churn {rate}%"
    c1.plot(cyc, frac, color=c, linewidth=1.1, label=lbl)
    c2.plot(cyc, alive, color=c, linewidth=1.1, label=lbl)

c1.axhline(95, color="gray", linestyle="--", linewidth=0.9,
           label="95% threshold")
c1.set_xlabel("Gossip cycles (1 cycle = 2 simulated s)")
c1.set_ylabel("Live nodes with complete catalogue (%)")
c1.set_ylim(0, 105)
c1.set_xlim(0, 60)
c1.legend(loc="lower left", fontsize=6.5)
c1.grid(True, alpha=0.3, linewidth=0.5)

c2.set_xlabel("Gossip cycles (1 cycle = 2 simulated s)")
c2.set_ylabel("Live node population")
c2.set_xlim(0, 120)
c2.legend(loc="upper right", fontsize=6.5)
c2.grid(True, alpha=0.3, linewidth=0.5)

fig.tight_layout()
fig.savefig(OUT / "fig_churn.pdf")
plt.close(fig)
print("v fig_churn.pdf  (with population panel -- net attrition is visible)")


# =====================================================================
#  Fig. battery vs fan-out -- from battery-fanout*.csv
#  columns: cycle ; mean_battery ; nodes_alive ; nodes_dead ; total
# =====================================================================
fanouts = [2, 3, 5]
fig, (b1, b2) = plt.subplots(1, 2, figsize=(7.0, 2.4))
bcols = ["tab:blue", "tab:orange", "tab:red"]

summary = {}
for phi, c in zip(fanouts, bcols):
    p = SIM / f"battery-fanout{phi}.csv"
    if not p.exists():
        continue
    rows = read_csv(p)
    cyc = [r[0] for r in rows]
    batt = [r[1] for r in rows]
    alive = [r[2] / r[4] * 100 for r in rows]
    b1.plot(cyc, batt, color=c, linewidth=1.2, label=rf"$\phi={phi}$")
    b2.plot(cyc, alive, color=c, linewidth=1.2, label=rf"$\phi={phi}$")
    summary[phi] = (batt[-1], alive[-1])

b1.set_xlabel("Gossip cycles (1 cycle = 2 simulated s)")
b1.set_ylabel("Mean battery level (%)")
b1.set_ylim(0, 105)
b1.legend(loc="upper right", fontsize=6.5)
b1.grid(True, alpha=0.3, linewidth=0.5)

b2.set_xlabel("Gossip cycles (1 cycle = 2 simulated s)")
b2.set_ylabel("Nodes still active (%)")
b2.set_ylim(0, 105)
b2.legend(loc="upper right", fontsize=6.5)
b2.grid(True, alpha=0.3, linewidth=0.5)

fig.tight_layout()
fig.savefig(OUT / "fig_battery_fanout.pdf")
plt.close(fig)
print("v fig_battery_fanout.pdf")
print("   final state (cycle 119):")
for phi, (batt, alive) in summary.items():
    print(f"     fan-out {phi}: mean battery {batt:.2f}%, {alive:.1f}% nodes alive")


# =====================================================================
#  Fig. failover -- from bully-churn-results.csv
# =====================================================================
#  columns: cycle ; n_super_peers ; max_super_peer_score ; total_nodes
#
#  NOTE: the observer samples once per cycle, AFTER the controls have
#  run. The kill at cycle 20 and the subsequent re-election therefore
#  both complete between two samples, and the transient loss of
#  coordination is NOT observable at this granularity. The series steps
#  from 82 to 85 with no intervening zero. Any claim of a dip to zero
#  is not supported by this data.
rows = read_csv(SIM / "bully-churn-results.csv")
if rows:
    cyc = [r[0] for r in rows]
    sp = [r[1] for r in rows]
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    ax.step(cyc, sp, where="post", color="tab:blue", linewidth=1.4,
            label="Active super-peers")
    ax.axvline(20, color="red", linestyle="--", linewidth=1.0,
               label="All super-peers killed (cycle 20)")
    ax.annotate("re-election completes\nwithin one cycle",
                xy=(21, 85), xytext=(24, 83.4),
                arrowprops=dict(arrowstyle="->", color="darkgreen", lw=0.8),
                fontsize=6.5, color="darkgreen")
    ax.set_xlabel("Election cycles (1 cycle = 2 simulated s)")
    ax.set_ylabel("Active super-peers")
    ax.set_xlim(10, 35)
    ax.set_ylim(80, 87)
    ax.legend(loc="lower right", fontsize=6.5)
    ax.grid(True, alpha=0.3, linewidth=0.5)
    fig.savefig(OUT / "fig_failover.pdf")
    plt.close(fig)
    print("v fig_failover.pdf  (82 -> 85 step, NO dip -- matches the data)")
    print("   around the kill:",
          [(int(c), int(s)) for c, s in zip(cyc, sp) if 18 <= c <= 23])
