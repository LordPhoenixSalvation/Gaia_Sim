# Experimental

**This is not the released simulator.** The stable build is [`gaia.py`](../gaia.py)
in the repository root, currently v5.2. Nothing in this folder is supported, and
its behaviour, options and save format may change without notice.

| File | Version | What it is |
|---|---|---|
| `gaia_v6.py` | 6.0 | Phase A — new shocks, new instrumentation, no new genes |
| `gaia_v7.py` | 7.0 | Phase B — three new genome axes, and they change the model |

`gaia_v7.py` is a superset of `gaia_v6.py`: everything Phase A added is in it,
including CMEs, morphology, saves and journals. It also changes the model, so a
v6 seed does not replay the same history.

## 6.0 — Phase A: mechanism and instrumentation

No new genes, and the ecological model deliberately unchanged. Every addition is
a new external shock, a read-only projection of the existing genome, or the
ability to save a world.

- **Coronal mass ejections**, on their own schedule (~1 per 1,250 Myr). They burn
  exposed biomass and raise the *magnitude* of mutation for a decaying window.
  The burn scales with the ozone column, which comes from atmospheric O2 -- so
  the same storm is lethal early and a nuisance late, for a reason the rest of
  the model already computes.
- **Random substreams** for all new draws, so nothing new can shift the random
  sequence of anything old.
- **A morphology vector** derived from a hash of the genome -- twelve body
  parameters, no RNG, for drawing organisms.
- **Saving and resuming**, including the state of every random stream, plus a
  readable markdown journal of the run.

## 7.0 — Phase B: three real axes

Motility, rigidity and plasticity become genes that do work rather than numbers
that sit in the genome. This changes the ecology, so v6 seeds do not survive it.

- **Motility (9)** was already present and half-wired. It now carries a 55%
  substrate advantage for settled cells in the benthos, an O2-gated swimming tax,
  a grazing multiplier, and real biomass migration between adjacent patches
  toward emptier water. Biomass is moved, never created.
- **Rigidity (10)** cuts abiotic losses (bolides, UV, burial, temperature) and
  the chance an impact blanks a patch outright. It costs 0.9 maintenance and 30%
  of growth rate. Deliberately *not* anti-predation -- that stays armour's job.
- **Plasticity (11)** lets a lineage express its genome toward the local thermal
  and redox optimum, switching between oxygenic and fermentative strategies as
  the patch changes. A function of the patch, not stored state. Costs 1.6
  maintenance, and does not go to fixation.
- **Grazing** now reads living biomass in the patch. It previously read the sum
  of other lineages' predation genes, which meant a predator had to already
  exist for predation to pay.
- The maintenance divisor is pinned to `BASE_GENE_N = 10`, so a new gene cannot
  silently tax the planet, and `Genome.distance` is pinned to the ten core genes
  so it cannot silently change what counts as a species.

## Backward compatibility

`gaia_v6.py` reproduces a v5.2 world **byte for byte** over 300 Myr (seed 0) and
400 Myr (seed 3). Because CMEs draw from their own stream, enabling them changes
nothing at all unless one actually fires -- so `--no-cme` is an exact regression
test, not an approximation:

```bash
python3 gaia_v6.py --headless --seed 0 --years 300 --csv v6.csv --no-cme
python3 ../gaia.py  --headless --seed 0 --years 300 --csv v5.csv
cmp v6.csv v5.csv   # identical
```

`gaia_v7.py` has the same property against v6, with the axes switched off. The
first twelve columns are the v6 CSV:

```bash
python3 gaia_v7.py --headless --seed 0 --years 300 --csv v7.csv --no-new-axes
python3 gaia_v6.py --headless --seed 0 --years 300 --csv v6.csv
# first 12 columns identical, row for row
```

## Saves

Format is version 7. `gaia_v7.py` reads a **version-6** save: the two new genes
are zero-filled and the trait stream is reseeded from the seed, so a v6 world
continues forward with the new axes off rather than failing to load.

## New options

| Option | Version | Effect |
|---|---|---|
| `--no-cme` | 6.0+ | Disable coronal mass ejections. A v5.2 run exactly. |
| `--load PATH` | 6.0+ | Resume from a save file. |
| `--save PATH` | 6.0+ | Write a save at the end of a headless run. |
| `--journal PATH` | 6.0+ | Write a readable markdown log of the run. |
| `--morph` | 6.0+ | Print the morphology of the largest living lineages. |
| `--no-new-axes` | 7.0 | Mutate the new genes but give them no effect. Reproduces v6. |

The CSV gains `motility`, `rigidity`, `plasticity` and `migrators` in 7.0. In the
interface, `c` fires a CME and `s` saves the world with its journal.

## A save carries the dice

A save holds the whole planet: reservoirs, every patch pool, every lineage with
its genome and fidelity, the genealogy, and the exact state of every random
stream. Restoring the streams is what makes a resume honest -- a world stopped at
150 Myr, saved, reloaded and run on to 300 is identical, row for row, to the same
world run without interruption.

## Roadmap

The plan the two of us are working to. Nothing here is a promise of a date, and
the "not done yet" items below are the honest gaps rather than a wish list.

### Done

**Phase A — instrumentation (6.0).** Coronal mass ejections on their own stream,
random substreams for every new draw, a deterministic morphology vector, and
save/resume with every random stream in the file.

**Phase B — three genome axes (7.0).** Motility, rigidity and plasticity as genes
that pay for themselves. Maintenance divisor and speciation distance pinned, so
adding a gene cannot silently tax the planet or change what counts as a species.
Grazing now reads living biomass rather than other lineages' predation genes.

**Planetary perturbation hooks.** All four shocks are callable methods on `World`
and every one conserves the 120,000 Gt C invariant: `impact(severity)`,
`flood_basalt()`, `flare()`, `radiation(severity)`. The first three predate this
work; `radiation()` is new in 6.0.

### Next

Worked in this order. The rule behind it: anything that changes the base ecology
lands before anything calibrated against it, and the cheap safety nets go first
because Phase D is large and will be touched for weeks.

**1. A committed stress harness and draw-count lock.** Not glamorous, and first
for a reason. Twice already a change to how many numbers the core stream draws
has silently reshuffled every seed — once when the primordial genome started
drawing, once when `randrange(len(GENES))` grew. Both were caught by hand, hours
apart, by luck. The harness should assert the invariants (carbon error at zero,
complexity only rising where the energy budget supports it, shocks stripping
complexity and the spore bank rebuilding it) across a fixed seed set and report
failing seeds instead of tuning them away. The lock hashes the first N draws of
the core stream and fails if a feature quietly moves them. Everything below is
safer once this exists.

**2. Phototroph shading.** High-complexity, low-motility phototrophs in SHELF and
shallow water should shade out simpler cells below them. There is no canopy term
in the light model at all yet, so this is a real addition to the patch physics
rather than a tuning pass.

It comes before predator economics for a specific reason: shading changes who
wins the light in every sunlit patch, so any calibration of grazing done before
it would have to be redone after. It is also the prerequisite for Phase D —
canopy competition on land and phototroph shading in water are the same physics,
and building them twice would be silly.

**3. Phase C — predator economics.** The open problem, and the smallest of the
three. Grazing is real now, but a generalist carrying both phototrophy and a
predation gene still out-earns a specialist, so `predation` never climbs past
~0.2 and predators are vanishingly rare — 2 lineages of 97 at 4,000 Myr on the
best seed, none on most.

Needs a decision before any code: **a higher yield per bite, or grazing that
reaches biomass the autotrophs cannot use** — deep detritus, dark water. The
second is the more interesting answer because it opens a niche rather than
inflating a number, but it is also more work. Both should be run and their
lineage counts compared before choosing.

**4. Phase D — a terrestrial biosphere.** The largest item on this roadmap, and
the one worth doing slowly. Nothing in it should start until 1–3 are settled.

The problem is not that life fails on land — it is that land is not a different
place. `LAND` is a `Patch` like any other: same fields, same physics, only
`dic` at 5% of the ocean's share and a lower detrital cap. Measured at 4,000 Myr,
seed 1: 118 Gt C on land against 183 on the shelf and 219 in the ocean, so
biomass does sit there, but it is the same two guilds as the shelf —
9 phototrophs and 6 chemolithotrophs, mean motility 0.091 against the ocean's
0.111. Nothing is selected *for* being on land, so nothing becomes a land
organism. What the plan calls land is shallow water with less of everything.

Four pieces, in dependency order:

*Freshwater and runoff.* Rivers and lakes as connectors, with rainfall a
function of temperature and ice cover, and runoff carrying dissolved carbon
and detritus downhill into `OCEAN`/`SHELF`. This is what couples land back into
the carbon cycle instead of making it a one-way sump.

*Soil.* A water-holding reservoir per land patch, separate from the water column,
plus a mineral nutrient pool and a detrital layer that accumulates and decays.
Soil is what makes land habitable between rainfalls — without it every wet period
has to restart colonisation from spores.

*Desiccation as a selection pressure.* Once soil exists and dries out, aridity
becomes a real mortality term, and the existing genes start to mean something on
land: rigidity as desiccation tolerance, sessility as anchorage, plasticity as the
crisis form. This is where the two-state plasticity in *Later* would earn its
keep.

*Plant-grade morphology.* Height and canopy, roots reaching the soil water,
and a growth form that invests biomass in structure rather than turnover.

Constraint that must not slip: soil carbon and soil water are pools inside the
120,000 Gt C budget with the same zero-error invariant as everything else.

### Later

**Two-state plasticity.** The current gene is a continuous blend toward the local
thermal and redox optimum. The original specification was *two discrete states* —
a motile dispersal spore against a sessile adult, or a stress-hardened crisis
form — swapped when conditions swing. That is a different mechanism and would
need per-lineage state in the save. Worth doing only if the continuous version
proves too weak to notice, and best timed with the desiccation work above, where
a crisis form would finally mean something.

## Not done yet

See **Phase C** above. Predators are the clearest gap: the trophic loop is open,
not closed, and closing it needs an economic decision before any code changes.
