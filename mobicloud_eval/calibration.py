"""
Calibration constants for the MobiCloud evaluation framework.

EVERY value in this file is traceable to a measurement or an explicit design
decision in the Master's thesis (NEMIRI & NAOUI, ESST, June 2026). The
`SOURCE` field of each block gives the section number.

Values that are NOT in the thesis are collected in MODEL_ASSUMPTIONS at the
bottom and are clearly flagged as modelling choices. They must be reported as
such in the paper.
"""

from dataclasses import dataclass, field


# =====================================================================
#  1. Erasure coding scheme            SOURCE: thesis 5.4.7, 5.5
# =====================================================================
RS_K = 4          # data fragments
RS_M = 2          # parity fragments
RS_N = RS_K + RS_M  # total fragments = 6

REPLICATION_FACTOR = 3   # baseline: 3-way replication


# =====================================================================
#  2. Test cluster                     SOURCE: thesis Table 5.1
#     NOTE: these are the CORRECT specifications. The current paper
#     draft (Table 2) contains 7 errors against this table.
# =====================================================================
@dataclass(frozen=True)
class Device:
    name: str
    soc: str
    cores: str
    ram_gb: int
    storage_gb: int
    android: int
    role: str


TEST_CLUSTER = [
    Device("Oppo Reno 12",         "Dimensity 7300E", "Octa-core 2.0 GHz", 8, 256, 14, "Cluster head"),
    Device("Oppo F9",              "Helio P60",       "Octa-core 2.0 GHz", 6, 128, 10, "Active member"),
    Device("Samsung Galaxy A11",   "Helio G25",       "Octa-core 2.0 GHz", 3,  32, 11, "Active member"),
    Device("Benco V80s",           "Helio A22",       "Quad-core 2.0 GHz", 4,  64, 12, "Active member"),
    Device("Samsung Galaxy M17",   "Snapdragon 439",  "Octa-core 2.0 GHz", 4,  64, 11, "Active member"),
    Device("Xiaomi Redmi Note 10", "Snapdragon 678",  "Octa-core 2.2 GHz", 4,  64, 11, "Active member"),
    Device("Infinix Hot 11S",      "Helio G88",       "Octa-core 2.0 GHz", 4,  64, 11, "Active member"),
]

CLUSTER_SIZE = len(TEST_CLUSTER)   # 7 = 1 CH + 6 members


# =====================================================================
#  3. Network conditions               SOURCE: thesis 5.5.1
# =====================================================================
WIFI_MBPS          = 100.0   # 802.11ac home network, measured throughput
LTE_DOWNLINK_MBPS  =  15.0   # Djezzy, average
LTE_UPLINK_MBPS    =   5.0   # Djezzy, measured during the 50 MB test
                             # -> this is the value the thesis uses to
                             #    explain the 42 s / 47 s figures

RELAY_LOCATION = "Render, Frankfurt (DE)"
# SOURCE: thesis 5.5.4 -- "all communication in MobiCloud is routed
# through the single Render relay server". The relay IS on the data
# path. Direct D2D is listed as future work (thesis, Perspectives).
RELAY_ON_DATA_PATH = True


# =====================================================================
#  4. Measured file-transfer latencies  SOURCE: thesis Table 5.3
#     Only THREE measurements exist. One network condition per file.
#     These are the ground-truth points used to validate the model.
# =====================================================================
MEASURED_TRANSFERS = [
    # (size_MB, network, distribution_s, retrieval_s)
    (1,  "wifi", 1.4, 1.1),
    (10, "wifi", 5.3, 4.0),
    (50, "lte",  42.0, 47.0),
]


# =====================================================================
#  5. Failover                          SOURCE: thesis 5.5.4
# =====================================================================
FAILOVER_TOTAL_S       = 97.0   # measured average, real cluster
FAILOVER_DETECT_TIMEOUT_S = 90.0  # configured detection timeout
# The thesis attributes the 97 s almost entirely to the 90 s detection
# timeout plus election message exchange -- NOT to fragment repair.
# During failover "all 6 fragments remained accessible and file
# retrieval continued uninterrupted".
FRAGMENTS_REMAIN_AVAILABLE_DURING_FAILOVER = True


# =====================================================================
#  6. PeerSim simulation setup          SOURCE: thesis 5.5.3
# =====================================================================
PEERSIM_VERSION   = "1.0.5"
PEERSIM_SEED      = 1234567890   # a SINGLE fixed seed was used
CYCLE_DURATION_S  = 2.0          # 1 cycle = 2 simulated seconds
GOSSIP_FANOUT     = 2            # fan-out used in the thesis runs
CATALOGUE_BLOCKS  = 100          # "100 blocks" in the thesis runs

# Measured convergence, thesis Table 5.2
# N -> (cycles to 99% convergence, nodes converged at cycle 3)
MEASURED_CONVERGENCE = {
    100:   (2, 1.000),
    500:   (3, 1.000),
    1000:  (3, 0.991),
    5000:  (4, 0.827),
    10000: (5, 0.916),
}
# NOTE: the thesis is internally inconsistent here -- Table 5.2 reports
# 5 cycles for N=10000 while Figure 5.10 shows 100% at cycle 4. Flagged
# in the audit; to be resolved with the students.

CHURN_RATES_TESTED = [0.0, 0.10, 0.20, 0.30]   # thesis 5.5.3.3


# =====================================================================
#  7. Security                          SOURCE: thesis 5.3.7
# =====================================================================
EC_CURVE          = "secp256r1"      # NOT Curve25519
KEY_STORAGE       = "software, encrypted at rest under a hardware-backed master key"
# The thesis EXPLICITLY rejects a strictly hardware-backed private key
# because it prevents export, which conflicts with account recovery on
# device change. The paper's "StrongBox" claim contradicts this.
AEAD              = "AES-256-GCM"
KEY_AGREEMENT     = "ECDH + HKDF"
KEY_HIERARCHY_LEVELS = 2             # per-file master key -> per-fragment keys


# =====================================================================
#  8. Reliability score
#     SOURCE: ReliabilityScoreProviderImpl.kt (production source)
#     Three factors with REAL weights read from the implementation:
#         score = 0.4*battery + 0.4*uptime + 0.2*network
# =====================================================================
RELIABILITY_FACTORS = ("battery", "uptime", "network")
W_BATTERY = 0.4
W_UPTIME  = 0.4
W_NETWORK = 0.2
UPTIME_SATURATION_H = 24.0     # UPTIME_MAX_MS = 86_400_000 ms

# Network score is discrete, not continuous:
NETWORK_SCORE = {
    "wifi_validated": 1.0,   # Wi-Fi with NET_CAPABILITY_VALIDATED
    "cellular":       0.7,
    "other":          0.3,   # unvalidated Wi-Fi / captive portal
}


# =====================================================================
#  9. Redundancy policy
#     SOURCE: SelectOptimalPeersUseCase.kt (production source)
#     Parity IS adaptive, but by a three-tier threshold on the weakest
#     reliability score among the k best peers -- not by a closed-form
#     availability target.
# =====================================================================
REDUNDANCY_POLICY = "adaptive-threshold"
BASE_K = 4
ADAPTIVE_PARITY_RULE = [
    # (weakest reliability score >= threshold, parity count n)
    (0.8, 1),   # very stable network
    (0.5, 2),   # normal network
    (0.0, 4),   # unstable network: maximise redundancy
]
# n is further capped by the number of available peers:
#   n_final = min(n, available_peers - k)
# On the 7-device testbed (6 members) this yields n <= 2.


# =====================================================================
#  10. Gossip energy cost
#      SOURCE: BatteryProtocol.java + mobicloud-battery-fanout*.txt
#      Real simulation parameters, and real result CSVs exist.
# =====================================================================
GOSSIP_COST_SEND_PCT    = 0.5   # battery % per gossip transmission
GOSSIP_COST_RECEIVE_PCT = 0.3   # battery % per gossip reception
BATTERY_SIM_CYCLES      = 120   # 240 simulated seconds
BATTERY_SIM_N           = 1000

# Measured outcome at cycle 119 (from battery-fanout*.csv):
#   fan-out 2 -> 273/1000 nodes alive (27.3%), mean battery 12.69%
#   fan-out 3 -> (see CSV)
#   fan-out 5 -> 217/1000 nodes alive (21.7%), mean battery 12.87%
# NOTE: the project README claims "fan-out 2 keeps 80%+ of nodes
# alive". The project's own CSV contradicts this. Flagged.


# =====================================================================
#  11. Gossip protocol mechanics
#      SOURCE: MobiCloudGossipDht.java + config/mobicloud-*.txt
# =====================================================================
GOSSIP_FANOUT_CONFIGURED = 2      # protocol.dht.fanout
NEIGHBOUR_DEGREE         = 5      # init.wire.k (WireKOut)
GOSSIP_IS_PUSH_PULL      = True   # bidirectional merge each exchange
SIMULATION_USES_BLOOM    = False  # "pas de Bloom filter -- exchange complet"
# The simulator is cycle-driven and merges in place, so a node informed
# early in a cycle can inform others within the SAME cycle. Convergence
# cycle counts therefore reflect push-pull gossip WITH intra-cycle
# chaining, not a synchronous round model. This must be stated.

# Bully election simulation, SOURCE: MobiCloudBullyElection.java
BULLY_SIM_USES_RANDOM_SCORE = True
# score = CommonState.r.nextDouble() -- an ABSTRACT random value, not a
# reliability score. The PeerSim Bully runs therefore do NOT compare
# reliability-aware election against classical Bully. They show only
# that leaderless local-maximum election reconverges after failure.
BULLY_SIM_NEIGHBOUR_DEGREE = 10   # init.wire.k in bully-churn-1000.txt


# =====================================================================
#  MODEL ASSUMPTIONS -- NOT from the thesis.
#  Everything below is a modelling choice made for this framework.
#  It MUST be reported explicitly in the paper's methodology section.
# =====================================================================
@dataclass
class ModelAssumptions:
    """Parameters with no empirical basis in the thesis."""

    # --- Reliability score weights -----------------------------------
    # NO LONGER an assumption: these are the weights implemented in
    # ReliabilityScoreProviderImpl.kt. Kept here so the simulation can
    # sweep them, but the defaults are the production values.
    w_battery: float = 0.4
    w_uptime: float = 0.4
    w_link: float = 0.2

    # --- Battery model -----------------------------------------------
    # Typical smartphone battery capacities for the tested price range.
    battery_capacity_mah: float = 4000.0
    # Baseline drain for an active member running the app in the
    # background: gossip round + heartbeat + storage I/O.
    member_drain_pct_per_hour: float = 3.0
    # Additional drain borne by the cluster head: it initiates gossip,
    # tracks membership, and computes fragment placement.
    ch_extra_drain_pct_per_hour: float = 4.0
    # Initial battery levels are drawn uniformly from this range.
    initial_battery_range: tuple = (0.15, 1.00)
    # A CH is considered exhausted below this level.
    exhaustion_threshold: float = 0.05

    # --- Session / mandate -------------------------------------------
    session_duration_h: float = 8.0     # a working day of participation
    lease_duration_h: float = 1.0       # bounded rotating mandate

    # --- Repair ------------------------------------------------------
    # Time to repair one lost fragment, dominated by fetching k
    # fragments over the network.
    repair_time_h: float = 0.05         # ~3 min for a 50 MB file on Wi-Fi

    # --- Bloom filter -------------------------------------------------
    target_false_positive_rate: float = 0.01

    # --- Simulation ---------------------------------------------------
    n_seeds: int = 30                   # real replication, unlike the thesis
    confidence_level: float = 0.95

    def as_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


ASSUMPTIONS = ModelAssumptions()


# =====================================================================
#  Provenance helper
# =====================================================================
PROVENANCE = {
    "measured": [
        "RS(4+2) scheme", "7-device cluster specifications",
        "Wi-Fi 100 Mbps / LTE 15 down / 5 up",
        "3 file-transfer latencies", "97 s failover with 90 s timeout",
        "gossip convergence per N (single seed)",
        "churn robustness 0-30% (single seed)",
    ],
    "analytical": [
        "availability vs churn", "storage overhead",
        "repair bandwidth and amplification",
        "Bloom filter sizing and gossip traffic",
    ],
    "simulated": [
        "election under battery drain",
        "reliability-aware vs random placement",
    ],
    "assumed": list(ASSUMPTIONS.as_dict().keys()),
}
