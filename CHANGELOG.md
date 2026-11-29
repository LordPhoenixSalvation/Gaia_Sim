# Changelog

All notable changes to Gaia Sim. Times are the model's own; dates are real.

## [5.2] — 2026-11-29

The mechanics release. v5.1 made catastrophes *look* survivable. This makes
them cost something, so "life continues" is a result the sim has to earn
rather than a property of the code.

### Added

- **Fidelity** (`Clade.fidelity`, 0..1). Genetic integrity of a lineage's
  standing population and spore bank. Starts at 1.0 and is repaired whenever
  the lineage is alive and growing, at a time constant `REPAIR_TAU` (90 Myr).
- **Bottlenecks.** A catastrophe severe enough to kill more than
  `BOTTLENECK_SOFT` (50%) of a lineage strips fidelity in proportion to how
  much more it lost, reaching zero damage at 50% killed and complete
  stripping at 90%. A lineage reduced to a remnant cannot hold on to its
  specialisations, which is the whole mechanism.
- **Genetic erosion** (`Genome.eroded`). Lost fidelity pulls genes back toward
  the ancestral form at `EROSION_RATE`, and a spore bank with nothing alive
  repairing it fades toward the ancestor on its own. Damage degrades the
  *standing* genome continuously, not only at germination, so a long bottleneck
  is expensive.
- **Costly germination.** A lineage that comes back from a damaged bank
  germinates as a simpler cell — the genome is eroded toward `World.genesis`
  and the guild is re-derived from what is left. Life continues, but as less
  than it was, and the chronicle says so.
- **Severity-scaled refugia.** The deep-ocean refuge is no longer absolute: a
  large enough bolide sterilises it too. A 75% impact is survivable; repeated
  100% impacts are not free.
- **Complexity as capability count.** `World.complexity(c)` counts the
  metabolic capabilities a lineage actually expresses (chemotrophy,
  photography, oxygenic photosynthesis, O2 respiration, fermentation,
  predation, armour, spores, motility), not gene values. Drift cannot inflate
  it; only adaptations that were found and are still maintained count.
- **`peak_complexity`.** The highest biomass-weighted complexity reached so
  far. The status line now reads `complexity / peak` rather than
  `complexity / 9`, because the theoretical maximum is meaningless here —
  what matters is what this world built and then lost.
- **Tunable constants** for all of the above at module level, so the strength
  of the effect can be swept rather than guessed.

### Measured

Six seeds, 2,000 Myr, `dt=0.5`: 75–117 lineages, biomass 730–790 Gt C,
complexity peak 2.4–3.2, carbon error +1e-14 to +2e-13.

Five 100% impacts 8 Myr apart at 1,000 Myr:

| after | fidelity | lineages | complexity |
|---|---|---|---|
| +100 Myr | 0.14 | 83 | 2.69 |
| +300 Myr | 0.24 | 77 | 2.55 |
| +600 Myr | 0.60 | 70 | 3.00 |
| +1,500 Myr | 0.65 | 62 | 2.56 |

Second seed rebuilds past its pre-catastrophe complexity (2.01 → 2.76 over
1,500 Myr). Life is stripped to chemotrophy and photography, survives, and
re-derives over hundreds of millions of years.

### Fixed

- The `impact()` path now damages the seed bank instead of only scaling
  standing biomass, which is what previously made any severity harmless. A 95%
  impact used to halve biomass and return to pre-impact levels within 5 Myr
  without a single extinction.

## [5.1] — 2026-11-29

Presentation release. The model is unchanged: same genes, same patches, same
extinction dynamics. Everything here is either a view, a colour, or a bug found
while looking closely enough to draw it.

### Added

- **Real phylogeny.** The genealogy is now recorded permanently in
  `World.genealogy` (`id -> parent, name, guild, born, died`) instead of being
  discarded when a lineage is culled. The phylogeny view builds the tree from
  that, so a lineage whose parent died still hangs off the branch it came from,
  and extinct forks appear dimmed with a `†` as the branches that led to the
  survivors. Before this, every row was a root and the view was a flat list.
- **Tracked bars** (`tracked_bar`) — bars now sit on a dim `░` track. Solid
  blocks in adjacent rows merged into one green blob; the track makes each row
  a separate reading and shows the unused part of the scale.
- **Composition strip** on the carbon view: every reservoir as one 100% bar, so
  the shape of the planet's carbon is visible in one glance.
- **More climate series.** `ice`, `ch4` and `weathering` are now saved in
  `World.history`, and the climate panel plots five series instead of two.
- **`A LIFE THROUGH TIME` panel** on the patches view: biomass, lineages,
  guilds and spores as four sparklines with current values, filling what was
  ten empty rows.
- **Event banner** on `a`/`v`/`f`/`r`, so a catastrophe is acknowledged rather
  than silently applied.
- `--ascii` flag, for terminals that mangle box-drawing characters.
- This changelog.

### Changed

- Panel borders, a reverse-video nameplate and status bar, and a key strip
  along the bottom.
- 256-colour palette with guild colours that are identical in every view;
  falls back to 8 colours, then to no colour. Sparklines use fractional block
  glyphs (`▁▂▃▄▅▆▇█`) instead of `" .:-=+*#%@"`, which doubles the usable
  vertical resolution — the old leading space rendered low values as nothing.
- Chronicle is colour-coded by event type.
- Single-column layout below 108 columns; a clear message below 76×22.
- Deep phylogeny branches clamp their indentation so they cannot crowd out the
  lineage name.

### Fixed

- The `1`–`4` number keys all set `view = 0`, so only the patches view was
  reachable by number. They now map to `1` patches, `2` phylogeny, `3` carbon.
- Phylogeny column headers were misaligned by one character against the rows.
- Header row was not drawn on terminals where the nameplate is wider than the
  screen.

## [5.0.1] — 2026-11-29

### Fixed

Three carbon leaks. The audit was reporting them; they had been read past.
Cumulative drift was **−8.3% over 3,000 Myr**, not the ~1e-6 claimed.

- Background extinction cleared `bio` and `spores` with nothing credited back.
- `flood_basalt` scaled biomass down 15% with no destination for the carbon.
- A **rejected** speciation event moved the daughter's share out of the parent
  and then `continue`d, destroying it — about 0.4% per 600 Myr.

`carbon_err` is now ≈ `-2e-14` after 3,000 Myr, i.e. floating-point noise.

## [5.0] — 2026-11-29

Rewrite around open-ended survival rather than a target outcome.

- Time runs forward indefinitely; no Great Oxidation Event to reach, no score.
- Conserved carbon: a fixed 120,000 Gt C budget, audited every step.
- Partitioned resources across five patches (vent, deep, shelf, ocean, land)
  with absolute half-saturation constants, so niches cannot be satisfied
  everywhere at once by one metabolism.
- Dormancy instead of reset: spores carry a lineage through an impact.
- Catastrophes thin the biosphere rather than resetting it.
- Superseded `gaia_sim.py` (v1), `gaia_sim_exp.py` (v3) and
  `gaia_sim_non_earth.py` (v4) removed; they remain in git history.

## [4.0] and earlier

Pre-history. v4 added the ozone/UV coupling; v3 was the experimental branch;
v1 was the first trait-vector biosphere with a fixed 4 Gyr countdown and a BIF
milestone on Fe²⁺ exhaustion.
