# Experimental

**This is not the released simulator.** The stable build is [`gaia.py`](../gaia.py)
in the repository root, currently v5.2. Nothing in this folder is supported, and
its behaviour, options and save format may change without notice.

`gaia_v6.py` — v6.0, Phase A of a planned expansion of the model.

## What Phase A is

Mechanism and instrumentation only. **No new genes**, and the ecological model is
deliberately unchanged: every addition is either a new external shock, a
read-only projection of the existing genome, or the ability to save a world.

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

## New options

| Option | Effect |
|---|---|
| `--no-cme` | Disable coronal mass ejections. Reproduces a v5.2 run exactly. |
| `--load PATH` | Resume from a save file. |
| `--save PATH` | Write a save at the end of a headless run. |
| `--journal PATH` | Write a readable markdown log of the run. |
| `--morph` | Print the morphology of the largest living lineages. |

In the interface, `c` fires a CME and `s` saves the world with its journal.

## A save carries the dice

A save holds the whole planet: reservoirs, every patch pool, every lineage with
its genome and fidelity, the genealogy, and the exact state of all three random
streams. Restoring the streams is what makes a resume honest -- a world stopped at
150 Myr, saved, reloaded and run on to 300 is identical, row for row, to the same
world run without interruption.

## Not done yet

The genes are still ten. Phase B adds motility, rigidity and plasticity as real
axes, which needs the maintenance divisor at `len(GENES)` pinned to a constant
first -- otherwise every organism on the planet silently becomes more expensive to
run for no ecological reason.
