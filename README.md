# MobiCloud — Framework d'évaluation

Modèles analytiques et simulations comparant MobiCloud à la réplication 3×
et au Bully classique, plus les données brutes PeerSim et les scripts qui
régénèrent toutes les figures de l'article.

Calibré sur le code de production (`ReliabilityScoreProviderImpl.kt`,
`SelectOptimalPeersUseCase.kt`) et sur les mesures du mémoire PFE
(NEMIRI & NAOUI, ESST, juin 2026).

## Reproduire les résultats de l'article

```bash
pip install -r requirements.txt
python3 run_all.py            # résultats analytiques et simulés
python3 regen_from_source.py  # figures mesurées, depuis les CSV bruts
```

`run_all.py` écrit `output/report.txt`, `output/results.json` et quatre
figures PDF. `regen_from_source.py` relit les CSV de `raw_data/peersim/`
et régénère les figures étiquetées MEASURED.

## Contenu

| Chemin | Rôle |
|---|---|
| `mobicloud_eval/` | modules analytiques et de simulation |
| `raw_data/peersim/` | CSV bruts, configurations et sources Java des campagnes PeerSim |
| `run_all.py` | régénère tout ce qui est ANALYTICAL ou SIMULATED |
| `regen_from_source.py` | régénère tout ce qui est MEASURED |

## Principe de traçabilité

Chaque nombre produit porte une étiquette de provenance :

| Étiquette | Signification |
|---|---|
| `[MEASURED]` | mesuré sur le banc 7 appareils ou en PeerSim par les étudiants |
| `[ANALYTICAL]` | forme fermée, re-dérivable à la main |
| `[SIMULATED]` | sortie de modèle, dépend d'hypothèses explicitées |

**Rien de ce que produit ce framework ne peut être présenté comme une mesure
de banc d'essai.** Les sorties analytiques et simulées sont publiables, mais
étiquetées comme telles et accompagnées de leurs hypothèses.

## Utilisation

```bash
python3 run_all.py
```

Produit dans `output/` : `report.txt`, `results.json` et quatre figures PDF
vectorielles prêtes pour LaTeX.

## Modules

| Fichier | Contenu | Nature |
|---|---|---|
| `calibration.py` | toutes les constantes, avec section du mémoire en référence | — |
| `availability.py` | disponibilité, surcoût, bande passante de réparation | analytique |
| `election.py` | Bully classique vs fiabilité-conscient vs mandat tournant | simulation |
| `gossip.py` | Bloom-delta vs full-state, dimensionnement du filtre | analytique |
| `placement.py` | placement fiabilité-conscient vs aléatoire | simulation |
| `validate.py` | validation croisée + audit des claims du brouillon | — |

## Résultats principaux

**Redondance** (analytique, exact) — RS(6,4) divise le stockage par deux
face à la réplication 3× mais paie 4× en trafic de réparation. Sans
réparation active, sa disponibilité à 30 % de churn est de 74,4 %, pas
95,4 % ; avec réparation, elle atteint 99,9 %. L'écart entre les deux
chiffre exactement l'apport du mécanisme de réparation.

**Élection** (simulation, 30 graines × 200 sessions) — le Bully classique
provoque l'épuisement du coordinateur dans 53,6 % des sessions, contre
8,1 % avec le critère de fiabilité et le mandat tournant. Le mandat
tournant apporte peu en régime modéré et beaucoup sous contrainte. Il
égalise aussi la charge de coordination (Gini 0,80 → 0,07), résultat que
le brouillon actuel ne revendiquait pas.

**Gossip** (analytique) — avec un filtre dimensionné correctement (1918
bits pour 200 entrées à p = 0,01, et non 8192), la réduction de trafic est
de 26× à 50× selon ce qu'on compte, et non 6,4×.

**Placement** (simulation) — le placement fiabilité-conscient gagne 16 à
23 points de disponibilité selon la taille du cluster, au prix d'une
concentration totale de la charge sur les meilleurs nœuds.

## Points à trancher avec les étudiants

Deux incohérences internes au mémoire, révélées par la validation croisée :

1. **Débit 4G.** Le mémoire explique les 42 s du transfert 50 MB par un
   uplink de 5 Mbps. Or 50 MB en 42 s exige au moins 9,5 Mbps, et 14,3 Mbps
   si les six fragments transitent par l'uplink de la source. L'explication
   ne tient pas arithmétiquement.

2. **Fan-out du gossip.** Le mémoire annonce un fan-out de 2. Les cycles de
   convergence mesurés (2 à N=100, 5 à N=10 000) impliquent un fan-out
   effectif de 5 à 9. Soit la configuration PeerSim diffère, soit la
   métrique de convergence n'est pas la couverture complète.

3. **Cycles à N = 10 000.** La Table 5.2 indique 5 cycles pour 99 % ; la
   Figure 5.10 montre 100 % au cycle 4.

## Ce qui reste inaccessible sans les appareils

Le speedup NDK vs JVM, la latence d'élection, le comportement du circuit
breaker et la consommation électrique ne se simulent pas de façon crédible.
Ces quatre points exigent le banc physique.
