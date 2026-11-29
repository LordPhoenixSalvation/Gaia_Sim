# GAIA Sim

An open-ended digital biosphere in a terminal.

There is no finish line and no target outcome — no Great Oxidation Event to reach,
no score. Time runs forward for as long as you let it, and the planet does what
planets do: it cools, the sun brightens, continents emerge, ice advances, volcanoes
erupt, and occasionally something very large hits it.

Life is expected to survive all of that and keep diversifying. Genomes die.
Life as a whole continues.

> **Experimental builds** live in [`experimental/`](experimental/).
> `gaia_v6.py` is an addition-only expansion (coronal mass ejections, random
> substreams, a morphology readout, save/resume) that reproduces this build's
> output byte for byte. `gaia_v7.py` adds three genome axes -- motility,
> rigidity, plasticity -- which do change the model. Unsupported, and may
> change.

```
  GAIA v5  open-ended biosphere                                              ANOXIC  1,400 MYR   +30.1°C   O2  0.00T   CO2 18,995
 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
  LIFE 784.5 Gt C   spores 59   complexity 2.8/3.2   fidelity 0.70   lineages 61   guilds 3/5                      C err +0.0e+00
 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
 ┌─ PATCHES ──────────────────────────────────────────────────────────┐ ┌─ WHOLE PLANET ─────────────────────────────────────────┐
 │ PATCH      TEMP LIGHT  BIOMASS            DIC     H₂    Fe    DET  │ │                                                        │
 │ ─────────────────────────────────────────────────────────────────  │ │ ▃▄▄▄▅▅▁▂▃▄▄▅▅▅▅▅▃▁▂▃▄▄▅▅▆▆▆▆▆▆▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇█▇▇▇  │
 │ VENT        92°  0.00      8.6░░░░░      4798  119.7  59.4     38  │ │ peak 855    min 7                                      │
 │ DEEP        21°  0.00    158.9░░█▊      19057   11.3  89.8     75  │ │                                                        │
 │ SHELF       28°  0.55    203.6░███▊     21921    2.0  37.5    135  │ │ now  784.5 Gt C                                        │
 │ OCEAN       30°  1.00    252.2██████    27430    1.0   8.3    141  │ │ ████████████████████████████████████████▍ 92% of peak  │
 │ LAND        32°  1.00    161.1░░█▊       2920    0.4  28.1    120  │ └────────────────────────────────────────────────────────┘
 └────────────────────────────────────────────────────────────────────┘
                                                                        ┌─ GUILDS ───────────────────────────────────────────────┐
 ┌─ LIFE THROUGH TIME ────────────────────────────────────────────────┐ │                                                        │
 │ biomass  ▅▁▂▃▄▄▅▅▅▅▅▃▁▂▃▄▄▅▅▆▆▆▆▆▆▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇█▇▇▇    784   │ │ chemolithotroph ██████████████████████████████    641  │
 │                                                                    │ │ phototroph      ██████▍                           138  │
 │                                                                    │ │ predator        ▎                                   6  │
 │                                                                    │ │                                                        │
 │ lineages █▇▆▆▆▆▆▇▇▇▆▆▆▆▆▅▅▄▄▄▄▄▃▃▂▂▂▂▂▂▂▂▂▁▁▁▁▁▁▁▁▂▁▁▂▁▁▁     61   │ └────────────────────────────────────────────────────────┘
 │                                                                    │
 │                                                                    │ ┌─ SPORES / FIDELITY ────────────────────────────────────┐
 │                                                                    │ │ spores    59                                           │
 │ complexity ▁▃▃▃▃▃▃▃▃▃▃▅▇▆▆▆▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇█▇▇▇▇▇  2.8   │ │ ▇▇▇▇▇█▆▆▆▆▆▆▆▆▆▆▅▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▂▁▁▁  │
 │                                                                    │ │ fidelity  0.70                                         │
 │                                                                    │ │ ▁▁▁▁▁▂▂▂▃▃▄▄▄▅▅▅▅▅▅▅▅▅▅▅▅▅▅▅▅▅▅▅▆▆▆▆▆▆▆▆▆▆▇▇▇▇▇▇▇█▇▇▇  │
 │                                                                    │ │ detritus  508                                          │
 │ fidelity ▁▁▁▂▃▃▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▅▄▄▄▄▅▆▆▆▆▆▆▆▆▆▆▆▇▇▇▇▇▇█▇▇▇   0.70   │ │ █▇▇▆▆▅▇▇▆▆▅▅▄▄▃▃▅▆▆▅▅▅▅▄▄▄▃▃▃▃▃▂▂▂▂▂▂▂▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁  │
 │                                                                    │ │                                                        │
 │                                                                    │ └────────────────────────────────────────────────────────┘
 │                                                                    │
 │ spores   █▆▆▆▆▆▆▆▆▆▆▅▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▂▁▁▁     59   │
 │                                                                    │
 │                                                                    │
 │                                                                    │
 │                                                                    │
 │                                                                    │
 └────────────────────────────────────────────────────────────────────┘
 ┌─ CHRONICLE ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
 │   1,386  Ferplasma buds from Ferbacter (chemolithotroph)                                                                       │
 │   1,386  Coccoderma goes extinct after 106 Myr                                                                                 │
 │   1,388  Arcola buds from Myxocystis (phototroph)                                                                              │
 │   1,392  Arbacter goes extinct after 210 Myr                                                                                   │
 │   1,394  Proplasma goes extinct after 319 Myr                                                                                  │
 └────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  space pause  +/- 4.0 Myr/s  tab view  a impact  v basalt  f flare  r rerun  q quit
```

## What life is up against

The sim is built so that a catastrophe costs something real. Two numbers, both
shown in the status line, carry that:

**Complexity** is how many distinct metabolic capabilities the biosphere is
running — chemotrophy, photography, oxygenic photosynthesis, O2 respiration,
fermentation, predation, armour, spores, motility — weighted by biomass. It is
a count of things lineages actually express, not gene values, so ordinary
genetic drift cannot inflate it. The denominator is the **peak** this world has
ever reached, not the theoretical maximum, because what matters is what the
biosphere built and then lost.

**Fidelity** is the genetic integrity of the standing population and its spore
bank, from 1.0 (intact) down to 0. A lineage that loses more than half its
biomass in one catastrophe starts to shed fidelity, and a badly damaged one
germinates from the spore bank as *something simpler*: genes relax toward the
ancestral form and whatever metabolic capability that removes has to be
re-derived by mutation.

So the biosphere can fall back to bare chemotrophy and photography and still be
alive, with a few tens of lineages and a functioning carbon cycle. That is
success here. On a 75% impact, biomass drops to about a quarter and returns to
70% of its old level in 20–40 Myr. On repeated 100% impacts complexity is
stripped to the floor and takes hundreds of millions of years to build back —
one seed ends up *more* complex than before (2.01 → 2.76) after 1,500 Myr of
recovery.

## Requirements

Python 3.9 or newer, and nothing else. The whole thing is standard library —
no pip install, no numpy, no display server. The interface uses `curses`, which
ships with Python on Linux and macOS.

You do not need `rich`, `textual`, or any other TUI library. There are no
dependencies at all.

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
| `--ascii` | off | Plain ASCII instead of box-drawing and block characters. |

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

The terminal needs to be at least 76 columns by 22 rows; below that it says so
rather than drawing garbage. Below about 108 columns the layout collapses to a
single column instead of squeezing the panels.

On a 256-colour terminal the interface uses a muted palette (teal headers,
green biomass, amber warnings, red extremes) with guild colours that stay
consistent across views. On an 8-colour terminal it falls back to the basic
eight without complaint; with no colour at all it still reads fine. `--ascii`
forces plain characters, for terminals that mangle box drawing.

### Screenshots

Taken from a live run at seed 3, 2,000 Myr, rendered at 132x46 in a
256-colour terminal.

**Patches** — the five zones side by side: temperature, light, every substrate
pool, and a biomass meter for each. Below, life through time; right, the
biomass and guild breakdown beside the spore and detritus reservoirs.

![Patches view](screenshots/01-patches.png)

**Phylogeny** — a real tree built from the permanent genealogy. Living lineages
coloured by guild, extinct forks dimmed with a `†`, each row carrying its zone
and generation count.

![Phylogeny view](screenshots/02-phylogeny.png)

**Carbon cycle** — every reservoir with its share of the 120,000 Gt C budget, a
composition strip, and five climate series over geological time. `C err` at top
right is the conservation check.

![Carbon cycle view](screenshots/03-carbon-cycle.png)

**Catastrophe** — a 75% impact at 1,400 Myr, six million years on. The event
banner is shown while the biosphere recovers.

![Catastrophe view](screenshots/04-impact.png)

### What the views show

**Patches** (default) — the five zones with temperature, light and every
substrate pool, plus a biomass meter for each. Vents stay hot and sulphidic,
the shelf gets light but not much iron, land is dry and oxidising: the point
is that they are different, which is what keeps the guilds apart. Below it,
biomass, lineage count and guild count as sparklines over the whole run. On
the right: whole-planet biomass against its peak, the guild breakdown as bars,
and the spore and detritus reservoirs.

**Phylogeny** — a real tree, built from a permanently recorded genealogy.
Surviving lineages are coloured by guild; extinct forks are dimmed with a `†`,
so you can see the branches that led to what is alive now. Each row carries its
zone and generation. `↑`/`↓` moves the highlight.

**Carbon cycle** — every reservoir with its share of the 120,000 Gt C total,
a conservation check that should sit at zero, atmospheric O₂, CH₄, ice and
weathering, a 100% composition strip, and five climate series over geological
time (temperature, O₂, CH₄, ice, silicate weathering).

The chronicle at the bottom is the event log: speciations, extinctions, impacts,
and each extinction reports how long the lineage lasted.

Press `a` in any view to drop an asteroid and watch it recover — a banner
confirms the event, biomass falls off a cliff, and within ten to twenty million
years the sparkline is back at its old level with a different cast of lineages.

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
