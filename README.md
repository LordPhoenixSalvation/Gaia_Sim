# GAIA Sim

An open-ended digital biosphere in a terminal.

There is no finish line and no target outcome — no Great Oxidation Event to reach,
no score. Time runs forward for as long as you let it, and the planet does what
planets do: it cools, the sun brightens, continents emerge, ice advances, volcanoes
erupt, and occasionally something very large hits it.

Life is expected to survive all of that and keep diversifying. Genomes die.
Life as a whole continues.

```
GAIA v5  |  1,400 MYR  |  +31.3C  |  ANOXIC  |  O2  0.11T  CO2 19,739

LIFE  849.4 Gt C   spores  158.2   detritus   536.2   lineages 108   guilds  4   C err +0.00e+00

PATCH      TEMP  LIGHT   BIOMASS      DIC      O2      H2      Fe      DET
VENT        93C   0.00      71.5   4842.4  106.75   119.9    59.7     51.1
DEEP        22C   0.00     150.0  19754.8  106.13     6.9    88.3    111.5
SHELF       29C   0.55     208.9  22866.2  112.47     2.0    39.5    119.3
OCEAN       31C   1.00     255.4  28737.0  110.68     1.0     9.7    131.0
LAND        33C   1.00     163.6   2912.1  109.81     0.4    29.7    123.3
```

## Requirements

Python 3.9 or newer, and nothing else. The whole thing is standard library —
no pip install, no numpy, no display server. The interface uses `curses`, which
ships with Python on Linux and macOS.

On Windows, curses is not in the standard library, so run it under WSL, or use
`--headless` (which does not touch curses at all).

## Running it

Watch it:

```bash
python3 gaia.py
```

Run it without the interface and print a summary:

```bash
python3 gaia.py --headless --seed 3 --years 2000
```

Run it headless and write a time series to CSV:

```bash
python3 gaia.py --headless --seed 3 --years 4000 --csv run.csv
```

Everything is deterministic for a given seed, so a run you like can be reproduced
exactly. `--csv` also implies headless.

### Options

| Option | Default | Meaning |
|---|---|---|
| `--seed N` | `0` | Random seed. Same seed, same planet, every time. |
| `--years MYR` | `4000` | How long to simulate, in millions of years. |
| `--headless` | off | No interface; print a one-line summary at the end. |
| `--csv PATH` | none | Write a sampled time series. Implies headless. |
| `--dt MYR` | `0.25` | Timestep. Smaller is slower and slightly more accurate. |
| `--every MYR` | `10` | CSV sampling interval. Does not affect the simulation. |

A 4000 Myr run takes roughly 30 seconds headless. The interface runs at a
wall-clock speed you control and is much slower per simulated million years,
because it redraws.

### Interface keys

| Key | Action |
|---|---|
| `space` | pause / resume |
| `+` `-` | speed up / slow down (0.2 to 200 Myr per second) |
| `tab` | cycle view: patches → phylogeny → carbon cycle |
| `1` `2` `3` | jump straight to a view |
| `↑` `↓` | move the selection in the phylogeny view |
| `a` | drop an asteroid (impact) |
| `v` | erupt a flood basalt province |
| `f` | solar flare / radiation event |
| `r` | restart with the same seed |
| `q` | quit |

The terminal needs to be at least 74 columns by 22 rows; below that it says so
rather than drawing garbage.

## Reading the CSV

One row per `--every` interval:

| Column | Meaning |
|---|---|
| `myr` | Time in millions of years. Starts at 0. |
| `biomass` | Living biomass, Gt C, whole planet. |
| `lineages` | Lineages currently alive. |
| `guilds` | Feeding strategies currently present, 0–5. |
| `spores` | Carbon in dormant spore banks, Gt C. |
| `detritus` | Dead organic carbon awaiting decomposition, Gt C. |
| `temp` | Global mean surface temperature, °C. |
| `o2` | Atmospheric oxygen. |
| `co2` | Atmospheric carbon dioxide. |
| `carbon_err` | Relative carbon conservation error. |

`carbon_err` is the one to watch if you change the model. It should stay at
machine precision (around `1e-14`). If it drifts, you have invented or destroyed
carbon somewhere.

```bash
# A quick plot if you have pandas/matplotlib
python3 -c "
import pandas as pd, matplotlib.pyplot as plt
d = pd.read_csv('run.csv')
fig, ax = plt.subplots(3, 1, sharex=True)
ax[0].plot(d.myr, d.biomass); ax[0].set_ylabel('Gt C')
ax[1].plot(d.myr, d.lineages); ax[1].set_ylabel('lineages')
ax[2].plot(d.myr, d.o2); ax[2].set_ylabel('O2'); ax[2].set_xlabel('Myr')
plt.show()"
```

## How it works

### Genomes

Ten genes, each a float from 0 to 1:

| Gene | What it buys | What it costs |
|---|---|---|
| `chemo` | chemolithotrophy: H₂/CO₂, H₂S, Fe²⁺ | maintenance |
| `photo` | light harvesting | maintenance |
| `oxygenic` | split water rather than H₂S/Fe — needs `photo` | maintenance, and it makes O₂ |
| `oxresp` | aerobic respiration of organic carbon | maintenance, needs O₂ |
| `ferment` | anaerobic decomposition, works at zero O₂ | low yield |
| `predation` | engulf other biomass | maintenance |
| `armor` | resist being eaten | growth rate |
| `spore` | dormancy — survive catastrophes | maintenance, and mass diverted |
| `thermo` | thermal preference, 0 = psychrophile to 1 = hyperthermophile | narrow tolerance at the extremes |
| `motility` | colonise new patches | maintenance |

Energy yield and upkeep are both derived from the same genome, so no combination
is free. A hyperthermophile pays for its heat tolerance; a spore-former pays an
insurance premium in ordinary times; an armour-plated cell grows slowly.

### The planet

Five patches — `VENT`, `DEEP`, `SHELF`, `OCEAN`, `LAND` — each with its own
temperature, light level, dissolved inorganic carbon, oxygen and substrate pools.

Conditions change over geological time: the planet starts hot and cools (which is
what lets thermophiles follow the gradient out of the vents), the sun brightens,
continents emerge, ice grows and retreats, silicate weathering acts as a
thermostat on CO₂, and volcanism puts it back.

Atmosphere and ocean exchange carbon as a real flux. Nothing is ever reset to a
target value.

### Diversification and death

Five guilds — chemolithotroph, phototroph, aerobe, fermenter, predator — are fed
by genuinely different substrate pools, so lineages can coexist instead of one
winner excluding everything else.

New lineages arise by drift, by lateral gene transfer from a neighbour, and by
rare large mutations. A lineage disappears by background bad luck, by competitive
exclusion, or by catastrophe. Its spore bank is the defence, and a spore bank only
stays viable while something living is still maintaining it — which is why some
lineages survive an impact and others do not.

Diversity therefore settles into an equilibrium and oscillates, rather than
climbing to a hard ceiling or collapsing.

## What to expect

Untouched runs, 3000 Myr, seeds 0–3: biomass 730–860 Gt C, 85–115 lineages,
4–5 of the five guilds, and an oxygenated atmosphere.

Innovation appears on its own, without being scripted in — photosynthesis early,
dormancy around 500 Myr, oxygenic photosynthesis and the rise of oxygen some time
after, then respiration, predation and fermentation in the new world those create.
The exact ordering varies by seed; that is the point.

Catastrophe test, Chicxulub-scale impact at 1200 Myr:

| Seed | Pre-impact | Trough | Back to 70% | 1800 Myr later |
|---|---|---|---|---|
| 0 | 856 Gt C | 40% | 10 Myr | 732 Gt C, 104 lineages |
| 1 | 790 Gt C | 41% | 10 Myr | 735 Gt C, 87 lineages |
| 2 | 850 Gt C | 47% | 10 Myr | 753 Gt C, 112 lineages |

Biomass drops by half and returns within a few million years. Genealogy and guild
structure are changed permanently — different lineages, a different world — but
the biosphere is still there, still diverse, still evolving.

## Changing the model

Everything worth tuning is a named constant or a single method, not a magic
number buried in a loop:

- `GENES`, `C0`…`C9` — the gene list and its indices.
- `MAX_LINEAGES` — a performance guard on lineage count. Not a design limit.
- `Genome.primordial` — what the first cells are.
- `Genome.mutate` — mutation rate and size.
- `World.metabolism` — ATP yield for each pathway.
- `World.guild_of` — how a lineage is classified.
- `World.step` — the tick, in four phases: climate, biology, dispersal, events.
- `World.impact`, `flood_basalt`, `flare` — the catastrophes.

If you change anything that touches carbon, run with `--csv` and watch
`carbon_err`. It is the cheapest regression test in the project.

## Licence

See [LICENSE](LICENSE).
