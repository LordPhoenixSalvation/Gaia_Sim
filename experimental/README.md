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

## Not done yet

**Predators barely appear.** Grazing is real now, but a generalist carrying both
phototrophy and a predation gene still out-earns a specialist, so `predation`
never climbs past about 0.2. At 4,000 Myr the best seed has 2 predator lineages
out of 97; most have none. Making specialist grazing pay needs a decision: more
yield per bite, or grazing that reaches biomass autotrophs cannot use.
