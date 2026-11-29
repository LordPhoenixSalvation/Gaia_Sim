# Changelog

All notable changes to Gaia Sim. Times are the model's own; dates are real.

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
