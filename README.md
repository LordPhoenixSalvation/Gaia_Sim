# Gaia Sim

An open-ended digital biosphere. There is no finish line, no target temperature,
no Great Oxidation Event to reach. The measure of success is that **life is still
there, still diverse, and recovers from whatever the planet does to it.**

## Run it

```bash
python3 gaia.py                                   # watch it
python3 gaia.py --headless --seed 3 --years 3000 --csv run.csv
```

Keys: `space` pause · `+/-` speed · `tab` view (patches / phylogeny / carbon cycle)
· `a` impact · `v` flood basalt · `f` solar flare · `q` quit.

## What the model guarantees

1. **Life continues.** An impact thins the biosphere; it does not reset it. Dormant
   spores carry lineages across bad centuries.
2. **Carbon is conserved.** Every atom removed from a pool is credited to another,
   checked every step (`C err` on screen, `carbon_err` in the CSV). Measured drift
   after 3000 Myr is below 1e-13 relative.
3. **Diversity is structural.** Five guilds fed by separate substrate pools, so
   lineages coexist instead of one winner taking the world.
4. **No end state.** Time runs forward for as long as you let it.

## How it works

Ten genes: chemolithotrophy, light harvesting, oxygenic water-splitting, O2
respiration, fermentation, predation, armour, dormancy, thermal preference,
motility. Energy and maintenance both come out of the same genome, so there is no
free lunch: a hyperthermophile pays for its heat tolerance, a spore-former pays
for its insurance.

Five patches (vent, deep, shelf, ocean, land) with their own temperature, light,
DIC, and substrate pools. Patch conditions evolve over geological time: the
planet cools, the sun brightens, continents emerge, ice waxes.

Speciation is genetic drift plus lateral gene transfer plus rare large mutations.
Extinction is background bad luck, competitive exclusion, and catastrophe -
spore banks are the defence, and lineages with empty spore banks stay dead. Diversity
therefore reaches an equilibrium (roughly 80-120 lineages) rather than climbing to
a ceiling or collapsing.

## Measured behaviour

Four seeds, 3000 Myr, no intervention: biomass 730-830 Gt C, 90-120 lineages,
4-5 of 5 guilds, oxygenated atmosphere.

Catastrophe test (seed 0-2, Chicxulub-scale impact at 1200 Myr): biomass falls to
40-47% of pre-impact level, recovers to 70% in about 10 Myr, and the biosphere is
still diverse 1800 Myr later. Genealogy and guild structure shift permanently;
life does not.

## Legacy

`gaia_sim.py` (v1), `gaia_sim_exp.py` (v3), `gaia_sim_non_earth.py` (v4) are the
earlier versions, kept for reference. `gaia.py` is v5.
