#!/usr/bin/env python3
"""
GAIA-SIM v2: Thermodynamic Planetary Biogeochemistry & Open-Ended Evolution TUI
Zero external dependencies (Python stdlib + curses).
Controls:
  [Space] Pause/Resume   [+/-] Sim Speed     [Tab] Switch View (Planet / Phylo Tree)
  [Up/Dn] Select Clade   [M] Radiation Burst [V] Flood Basalt   [R] Reset   [Q] Quit
"""

import curses
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


GENE_NAMES = [
    "methanogenesis",  # CO2 + H2 -> CH4 (low ATP yield, anoxic)
    "anoxy_photo",     # CO2 + Fe2+/H2S + hv -> biomass (medium yield, needs Fe2+)
    "oxy_photo",       # CO2 + H2O + hv -> biomass + O2 (high yield, produces toxic O2)
    "aerobic_resp",    # Biomass/Organics + O2 -> high ATP (requires O2 > 0.2%)
    "phagocytosis",    # Engulf smaller cells (requires larger size + high ATP)
    "antioxidant",     # Catalase/SOD enzymes (prevents O2 poisoning, costs ATP)
    "cell_size",       # 0.1 (tiny prokaryote) to 1.0 (large eukaryote-scale)
    "motility",        # Flagella/chemotaxis (boosts foraging, high ATP burn)
    "armor",           # Cell wall/silicate shell (resists engulfment, slows division)
    "opt_temp_norm",   # 0.0 (-5°C) to 1.0 (55°C)
]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


@dataclass
class Genome:
    genes: List[float]

    @staticmethod
    def primordial() -> "Genome":
        # Starts purely as primitive anoxic chemotrophs/phototrophs; O2 & predation are 0
        return Genome([
            0.65,  # methanogenesis
            0.35,  # anoxy_photo
            0.00,  # oxy_photo (must evolve!)
            0.00,  # aerobic_resp (must evolve!)
            0.00,  # phagocytosis (must evolve!)
            0.05,  # antioxidant
            0.15,  # cell_size
            0.15,  # motility
            0.15,  # armor
            0.75,  # opt_temp_norm (~40°C warm early ocean)
        ])

    def copy_and_mutate(self, rate: float = 0.08) -> Tuple["Genome", float]:
        new_g = list(self.genes)
        drift = 0.0
        for i in range(len(new_g)):
            if random.random() < 0.45:
                # Occasional catalytic innovation jump vs gradual drift
                delta = random.gauss(0, rate)
                if new_g[i] == 0.0 and random.random() < 0.08:
                    delta = random.uniform(0.05, 0.18)
                old = new_g[i]
                new_g[i] = clamp(old + delta)
                drift += abs(new_g[i] - old)
        # Normalize primary energy pathways so a cell cannot max all 5 simultaneously
        pathway_sum = sum(new_g[:5])
        if pathway_sum > 1.35:
            scale = 1.35 / pathway_sum
            for i in range(5):
                new_g[i] *= scale
        return Genome(new_g), drift

    def distance(self, other: "Genome") -> float:
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(self.genes, other.genes)))

    @property
    def opt_temp(self) -> float:
        return -5.0 + self.genes[9] * 60.0

    @property
    def o2_tolerance(self) -> float:
        # Unprotected cells die above ~0.15% O2; max antioxidant tolerates ~35% O2
        return 0.08 + (self.genes[5] ** 1.6) * 35.0

    @property
    def maintenance_cost(self) -> float:
        # Thermodynamic ATP upkeep per tick for cellular machinery
        return (
            0.018
            + self.genes[2] * 0.014  # Photosystem II repair cost
            + self.genes[3] * 0.010  # Mitochondrial machinery
            + self.genes[4] * 0.022  # Cytoskeleton/engulfment
            + self.genes[5] * 0.016  # Antioxidant enzyme synthesis
            + self.genes[6] * 0.020  # Cell volume upkeep
            + self.genes[7] * 0.015  # Flagellar motor burn
            + self.genes[8] * 0.012  # Thick cell wall synthesis
        )

    def dominant_niche(self) -> str:
        p = self.genes[:5]
        labels = ["Methanotroph", "Anoxy-Photo", "Oxy-Photo", "Aerobe", "Predator"]
        idx = max(range(5), key=lambda i: p[i])
        return labels[idx]

    def auto_name(self, clade_id: int) -> str:
        t = self.opt_temp
        prefix = "Cryo" if t < 12 else ("Thermo" if t > 36 else "Meso")
        if self.genes[4] > 0.35 and self.genes[6] > 0.45:
            root = "vorax"
        elif self.genes[2] > 0.40:
            root = "cyanon"
        elif self.genes[3] > 0.40:
            root = "aeris"
        elif self.genes[1] > 0.40:
            root = "rhodon"
        else:
            root = "methanos"
        suffix = "lorica" if self.genes[8] > 0.55 else ("flagella" if self.genes[7] > 0.55 else "simplex")
        return f"{prefix}{root} {suffix} #{clade_id}"


@dataclass
class Clade:
    clade_id: int
    parent_id: Optional[int]
    name: str
    genome: Genome
    anchor_genome: Genome
    biomass: float
    born_mya: float
    extinct_mya: Optional[float] = None
    generation: int = 1


@dataclass
class Planet:
    mya: float = 4000.0
    co2: float = 18.0
    ch4: float = 1.4
    o2: float = 0.001
    n2: float = 80.599
    h2: float = 0.5
    ocean_fe: float = 100.0
    detritus: float = 20.0
    temp_c: float = 39.0
    albedo: float = 0.28
    snowball: bool = False
    volcanism: float = 1.0
    next_clade_id: int = 1
    clades: Dict[int, Clade] = field(default_factory=dict)
    events: List[str] = field(default_factory=list)
    hist_o2: List[float] = field(default_factory=list)
    hist_temp: List[float] = field(default_factory=list)
    hist_div: List[float] = field(default_factory=list)
    milestones: set = field(default_factory=set)

    def __post_init__(self):
        if not self.clades:
            g1 = Genome.primordial()
            g2, _ = g1.copy_and_mutate(0.12)
            g2.genes[0], g2.genes[1] = 0.25, 0.75
            self.spawn_clade(None, g1, 16.0)
            self.spawn_clade(None, g2, 14.0)
            self.log("4000 MYA: Primordial anoxic ocean seeded with chemotrophic & phototrophic clades.")

    def spawn_clade(self, parent_id: Optional[int], genome: Genome, biomass: float, gen: int = 1) -> Clade:
        cid = self.next_clade_id
        self.next_clade_id += 1
        c = Clade(
            clade_id=cid,
            parent_id=parent_id,
            name=genome.auto_name(cid),
            genome=genome,
            anchor_genome=Genome(list(genome.genes)),
            biomass=biomass,
            born_mya=self.mya,
            generation=gen,
        )
        self.clades[cid] = c
        return c

    def log(self, msg: str):
        self.events.append(msg)
        if len(self.events) > 16:
            self.events.pop(0)

    @property
    def living_clades(self) -> List[Clade]:
        return [c for c in self.clades.values() if c.extinct_mya is None]

    def step(self, dt_myr: float = 4.0):
        self.mya = max(0.0, self.mya - dt_myr)

        # 1. Solar brightening + volcanic outgassing + silicate weathering thermostat
        age_frac = (4000.0 - self.mya) / 4000.0
        solar_forcing = -13.0 + age_frac * 15.0

        self.co2 += 0.022 * self.volcanism * dt_myr
        self.h2 += 0.006 * self.volcanism * dt_myr
        self.volcanism = max(0.45, self.volcanism * 0.9996)

        if not self.snowball and self.temp_c > 0.0:
            weathering = 0.0014 * self.co2 * (1.0 + max(0.0, self.temp_c - 15.0) * 0.05) * dt_myr
            self.co2 = max(0.02, self.co2 - weathering)

        # 2. Radiative balance & ice-albedo feedback
        living = self.living_clades
        tot_biomass = sum(c.biomass for c in living)
        greenhouse = (12.5 * math.log1p(self.co2 * 2.5)) + (29.0 * math.log1p(self.ch4 * 12.0))
        target_albedo = 0.66 if self.temp_c < -11.0 else (0.30 - min(0.07, tot_biomass * 0.00035))
        self.albedo += (target_albedo - self.albedo) * 0.16

        eq_temp = 12.0 + solar_forcing + greenhouse - ((self.albedo - 0.30) * 85.0)
        self.temp_c += (eq_temp - self.temp_c) * 0.18

        if self.temp_c < -12.0 and not self.snowball:
            self.snowball = True
            self.log(f"{int(self.mya)} MYA: SNOWBALL EARTH! Albedo runaway freezes global oceans.")
        elif self.temp_c > 2.0 and self.snowball:
            self.snowball = False
            self.log(f"{int(self.mya)} MYA: Volcanic CO2 breaks Snowball Earth icehouse!")

        # 3. Thermodynamic ATP yield & natural selection across living clades
        light_avail = 0.12 if self.snowball else 1.0
        o2_prod_total = 0.0
        o2_cons_total = 0.0
        new_clades: List[Clade] = []

        for c in living:
            g = c.genome.genes
            # Thermal fitness
            t_diff = abs(self.temp_c - c.genome.opt_temp)
            t_fit = max(0.05, math.exp(-((t_diff / 14.0) ** 2)))

            # Oxidative stress damage if O2 exceeds antioxidant defense
            o2_tox = 0.0
            if self.o2 > c.genome.o2_tolerance:
                excess = (self.o2 - c.genome.o2_tolerance) / max(0.2, c.genome.o2_tolerance)
                o2_tox = min(0.25, excess * 0.04)

            # Foraging boost from motility, penalized by large size drag
            forage = (1.0 + g[7] * 0.65) / (1.0 + g[6] * 0.35)

            # Calculate ATP harvested from each active biochemical pathway
            # 0: Methanogenesis (CO2 + H2 -> CH4)
            atp_meth = g[0] * 0.042 * min(2.0, (self.co2 / 4.0) * (self.h2 / 0.3 + 0.3)) * forage
            # 1: Anoxygenic photosynthesis (needs light + Fe2+/volcanic reductants)
            atp_anoxy = g[1] * 0.068 * light_avail * min(2.0, (self.co2 / 3.0) * (self.ocean_fe / 35.0 + 0.25)) * forage
            # 2: Oxygenic photosynthesis (splits H2O -> high yield, limitless electron donor)
            atp_oxy = g[2] * 0.095 * light_avail * min(2.2, self.co2 / 1.2) * forage
            # 3: Aerobic respiration (burns detritus/organics with O2 -> massive ATP multiplier)
            atp_aero = g[3] * 0.145 * min(2.5, self.o2 / 1.8) * min(2.0, self.detritus / 18.0) * forage
            # 4: Phagocytosis (engulfs smaller, less-armored cells)
            atp_pred = 0.0
            if g[4] > 0.12:
                prey_pool = [
                    p for p in living
                    if p.clade_id != c.clade_id and p.genome.genes[6] < g[6] * 1.15
                ]
                prey_bio = sum(p.biomass * (1.1 - p.genome.genes[8] * 0.6) for p in prey_pool)
                # Predation scales strongly with aerobic ATP availability
                aero_boost = 0.4 + g[3] * 1.6 * min(1.5, self.o2 / 3.0)
                atp_pred = g[4] * 0.13 * aero_boost * min(2.5, prey_bio / 25.0) * (1.0 + g[7] * 0.8)
                if atp_pred > 0 and prey_pool:
                    eaten = c.biomass * atp_pred * 0.35 * dt_myr
                    tot_p = sum(p.biomass for p in prey_pool)
                    for p in prey_pool:
                        p.biomass = max(0.0, p.biomass - eaten * (p.biomass / max(0.1, tot_p)))

            gross_atp = (atp_meth + atp_anoxy + atp_oxy + atp_aero + atp_pred) * t_fit
            net_atp = gross_atp - c.genome.maintenance_cost

            # Environmental chemical fluxes from metabolism
            scale_flux = c.biomass * dt_myr
            if atp_meth > 0:
                self.ch4 += scale_flux * atp_meth * 0.14
                self.co2 = max(0.02, self.co2 - scale_flux * atp_meth * 0.07)
                self.h2 = max(0.02, self.h2 - scale_flux * atp_meth * 0.05)
            if atp_anoxy > 0:
                self.co2 = max(0.02, self.co2 - scale_flux * atp_anoxy * 0.08)
            if atp_oxy > 0:
                self.co2 = max(0.02, self.co2 - scale_flux * atp_oxy * 0.14)
                o2_prod_total += scale_flux * atp_oxy * 0.42
            if atp_aero > 0:
                o2_cons_total += scale_flux * atp_aero * 0.22
                self.co2 += scale_flux * atp_aero * 0.12
                self.detritus = max(1.0, self.detritus - scale_flux * atp_aero * 0.18)

            # Carrying capacity & biomass update
            carrying_cap = 180.0 if self.o2 > 4.0 else 85.0
            crowding = max(0.0, 1.0 - (tot_biomass / carrying_cap))
            div_rate = (net_atp * crowding if net_atp > 0 else net_atp * 0.6) - o2_tox
            old_bio = c.biomass
            c.biomass = max(0.0, c.biomass + c.biomass * div_rate * dt_myr)
            if c.biomass < old_bio:
                self.detritus += (old_bio - c.biomass) * 0.7

            # Continuous genetic drift & speciation check
            if c.biomass > 8.0 and random.random() < (0.045 * dt_myr):
                mut_g, _ = c.genome.copy_and_mutate(rate=0.07)
                # Successful mutant shifts clade average slightly or buds a new species
                if mut_g.distance(c.anchor_genome) > 0.34 and len(living) + len(new_clades) < 10:
                    daughter = self.spawn_clade(c.clade_id, mut_g, c.biomass * 0.22, c.generation + 1)
                    c.biomass *= 0.78
                    new_clades.append(daughter)
                    self.check_innovations(daughter)
                else:
                    # Gradual directional selection toward fitter mutant
                    if mut_g.maintenance_cost <= c.genome.maintenance_cost * 1.15:
                        c.genome = mut_g
                        c.generation += 1

            # Extinction check
            if c.biomass < 0.2:
                c.biomass = 0.0
                c.extinct_mya = self.mya
                self.log(f"{int(self.mya)} MYA: Clade #{c.clade_id} ({c.name}) went extinct.")

        # Vent refugium failsafe if biosphere collapses completely
        if not self.living_clades:
            seed = self.spawn_clade(None, Genome.primordial(), 6.0, 1)
            self.log(f"{int(self.mya)} MYA: Mass extinction! Deep-vent refugium reseeds #{seed.clade_id}.")

        # 4. Global Oxygen Sinks (Ocean Iron Rusting & Methane Oxidation)
        if o2_prod_total > 0:
            if self.ocean_fe > 0.1:
                rusted = min(self.ocean_fe, o2_prod_total * 16.0)
                self.ocean_fe -= rusted
                o2_prod_total *= 0.07
                if self.ocean_fe <= 0.1 and "fe_done" not in self.milestones:
                    self.milestones.add("fe_done")
                    self.log(f"{int(self.mya)} MYA: Dissolved ocean Fe2+ exhausted! Banded Iron Formations complete.")
            self.o2 += o2_prod_total

        self.o2 = max(0.0005, self.o2 - o2_cons_total)

        if self.o2 > 0.08 and self.ch4 > 0.001:
            ox_ch4 = min(self.ch4, self.o2 * self.ch4 * 0.038 * dt_myr)
            self.ch4 -= ox_ch4
            self.co2 += ox_ch4 * 0.5

        if self.o2 > 1.0 and "goe" not in self.milestones:
            self.milestones.add("goe")
            self.log(f"{int(self.mya)} MYA: GREAT OXIDATION EVENT! Free O2 floods the atmosphere.")

        self.o2 = min(35.0, self.o2)
        self.co2 = min(45.0, self.co2)
        self.ch4 = min(10.0, self.ch4)
        self.h2 = min(3.0, self.h2)
        self.n2 = max(40.0, 100.0 - (self.o2 + self.co2 + self.ch4 + self.h2))

        self.hist_o2.append(self.o2)
        self.hist_temp.append(self.temp_c)
        self.hist_div.append(float(len(self.living_clades)))
        if len(self.hist_o2) > 64:
            self.hist_o2.pop(0)
            self.hist_temp.pop(0)
            self.hist_div.pop(0)

    def check_innovations(self, c: Clade):
        g = c.genome.genes
        if g[2] > 0.25 and "oxy" not in self.milestones:
            self.milestones.add("oxy")
            self.log(f"{int(self.mya)} MYA: Clade #{c.clade_id} evolved water-splitting Oxygenic Photosynthesis!")
        if g[3] > 0.25 and "aero" not in self.milestones:
            self.milestones.add("aero")
            self.log(f"{int(self.mya)} MYA: Clade #{c.clade_id} evolved Aerobic Respiration!")
        if g[4] > 0.25 and "pred" not in self.milestones:
            self.milestones.add("pred")
            self.log(f"{int(self.mya)} MYA: Clade #{c.clade_id} evolved Phagocytosis (active predation)!")


def sparkline(values: List[float], width: int, min_v: float, max_v: float) -> str:
    blocks = " ▁▂▃▄▅▆▇█"
    if not values:
        return " " * width
    tail = values[-width:]
    span = max(0.001, max_v - min_v)
    out = []
    for v in tail:
        idx = int(((v - min_v) / span) * (len(blocks) - 1))
        out.append(blocks[max(0, min(len(blocks) - 1, idx))])
    return "".join(out).ljust(width)


def bar(pct: float, width: int = 14) -> str:
    filled = int(clamp(pct / 100.0) * width)
    return "█" * filled + "░" * (width - filled)


def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_GREEN, -1)
    curses.init_pair(3, curses.COLOR_YELLOW, -1)
    curses.init_pair(4, curses.COLOR_RED, -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)

    planet = Planet()
    paused = False
    speed = 1.0
    view_mode = 0  # 0 = Planetary Dashboard, 1 = Phylogenetic Tree & Genome Inspector
    selected_idx = 0
    last_tick = time.time()

    while True:
        now = time.time()
        key = stdscr.getch()
        if key in (ord("q"), ord("Q")):
            break
        elif key == ord(" "):
            paused = not paused
        elif key == 9:  # Tab key
            view_mode = 1 - view_mode
        elif key == curses.KEY_UP:
            selected_idx = max(0, selected_idx - 1)
        elif key == curses.KEY_DOWN:
            selected_idx += 1
        elif key in (ord("+"), ord("=")):
            speed = min(8.0, speed * 2.0)
        elif key in (ord("-"), ord("_")):
            speed = max(0.25, speed / 2.0)
        elif key in (ord("r"), ord("R")):
            planet = Planet()
            selected_idx = 0
        elif key in (ord("v"), ord("V")):
            planet.volcanism += 1.6
            planet.log(f"{int(planet.mya)} MYA: Flood Basalt eruption injects CO2 & H2!")
        elif key in (ord("m"), ord("M")):
            living = planet.living_clades
            if living:
                parent = random.choice(living)
                mut_g, _ = parent.genome.copy_and_mutate(rate=0.22)
                child = planet.spawn_clade(parent.clade_id, mut_g, max(3.0, parent.biomass * 0.2), parent.generation + 1)
                planet.check_innovations(child)
                planet.log(f"{int(planet.mya)} MYA: Radiation burst -> Clade #{child.clade_id} ({child.name}).")

        if not paused and (now - last_tick) >= (0.25 / speed) and planet.mya > 0:
            planet.step(dt_myr=4.0)
            last_tick = now

        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        w = min(92, max(60, max_x - 2))

        def safe_add(y, x, text, attr=0):
            if 0 <= y < max_y - 1 and 0 <= x < max_x - 1:
                stdscr.addstr(y, x, text[: max_x - x - 1], attr)

        state = "SNOWBALL ICEHOUSE" if planet.snowball else ("OXIC BIOSPHERE" if planet.o2 > 2.0 else "ANOXIC GREENHOUSE")
        scol = curses.color_pair(1) if planet.snowball else (curses.color_pair(2) if planet.o2 > 2.0 else curses.color_pair(3))
        tab_lbl = "[1:PLANET]  2:PHYLO/GENOME" if view_mode == 0 else " 1:PLANET  [2:PHYLO/GENOME]"
        header = f" GAIA-SIM v2 | {planet.mya:5.0f} MYA | {planet.temp_c:+5.1f}°C | {state} | {tab_lbl}"
        safe_add(0, 0, header, curses.A_BOLD | scol)
        safe_add(1, 0, "─" * w)

        if view_mode == 0:
            # VIEW 1: Planetary Geochemistry & Active Clades
            safe_add(2, 1, f"O2 : {planet.o2:6.3f}% [{bar(planet.o2 * 2.8)}]  Ocean Fe2+: {planet.ocean_fe:5.1f}% [{bar(planet.ocean_fe, 12)}]", curses.color_pair(1))
            safe_add(3, 1, f"CO2: {planet.co2:6.3f}% [{bar(planet.co2 * 2.2)}]  O2 Curve  : {sparkline(planet.hist_o2, 24, 0.0, 28.0)}", curses.color_pair(3))
            safe_add(4, 1, f"CH4: {planet.ch4:6.3f}% [{bar(planet.ch4 * 10.0)}]  Temp Curve: {sparkline(planet.hist_temp, 24, -25.0, 50.0)}", curses.color_pair(5))
            safe_add(5, 0, "─" * w)

            safe_add(6, 1, "LIVING CLADES             NICHE         MASS   OPT_T  O2_TOL  ATP_COST  GEN", curses.A_BOLD)
            living = sorted(planet.living_clades, key=lambda c: -c.biomass)
            row = 7
            for c in living:
                niche = c.genome.dominant_niche()
                col = curses.color_pair(2) if niche in ("Oxy-Photo", "Aerobe") else (curses.color_pair(4) if niche == "Predator" else curses.color_pair(3))
                line = f" {c.name:<24} {niche:<12} {c.biomass:6.1f}  {c.genome.opt_temp:4.1f}°C  {c.genome.o2_tolerance:5.1f}%   {c.genome.maintenance_cost:.3f}   G{c.generation}"
                safe_add(row, 1, line, col)
                row += 1

            row += 1
            safe_add(row, 0, "─" * w)
            row += 1
            safe_add(row, 1, "GEOLOGICAL & EVOLUTIONARY CHRONICLE", curses.A_BOLD)
            row += 1
            for ev in reversed(planet.events):
                if row >= max_y - 2:
                    break
                safe_add(row, 2, f"• {ev}")
                row += 1

        else:
            # VIEW 2: Phylogenetic Tree & 10-Gene Vector Inspector
            all_clades = sorted(planet.clades.values(), key=lambda c: c.clade_id)
            selected_idx = min(selected_idx, max(0, len(all_clades) - 1))
            safe_add(2, 1, "PHYLOGENETIC LINEAGE TREE (Up/Down to inspect genome)", curses.A_BOLD)

            # Build parent->children map
            children_map: Dict[Optional[int], List[Clade]] = {}
            for c in all_clades:
                children_map.setdefault(c.parent_id, []).append(c)

            tree_lines: List[Tuple[Clade, str]] = []

            def walk(pid: Optional[int], prefix: str):
                kids = children_map.get(pid, [])
                for idx, kid in enumerate(kids):
                    is_last = idx == len(kids) - 1
                    branch = "└─" if is_last else "├─"
                    status = f"{kid.biomass:5.1f}kg" if kid.extinct_mya is None else f"†{int(kid.extinct_mya)}MYA"
                    tree_lines.append((kid, f"{prefix}{branch} {kid.name} [{status}]"))
                    walk(kid.clade_id, prefix + ("  " if is_last else "│ "))

            walk(None, "")
            # Render scrollable tree on left, selected genome details on right
            split_x = min(48, w // 2 + 2)
            start_idx = max(0, selected_idx - (max_y - 8) // 2)
            for i, (clade_obj, label) in enumerate(tree_lines[start_idx : start_idx + max_y - 5]):
                actual_i = start_idx + i
                is_sel = actual_i == selected_idx
                attr = curses.A_REVERSE if is_sel else (curses.color_pair(2) if clade_obj.extinct_mya is None else curses.color_pair(4))
                safe_add(3 + i, 1, label[: split_x - 2], attr)

            if tree_lines:
                sel_clade = tree_lines[selected_idx][0]
                safe_add(2, split_x, f"GENOME INSPECTOR: {sel_clade.name}", curses.A_BOLD | curses.color_pair(1))
                safe_add(3, split_x, f"Origin: {int(sel_clade.born_mya)} MYA | Parent: #{sel_clade.parent_id or 'LUCA'} | ATP Cost: {sel_clade.genome.maintenance_cost:.3f}")
                for gi, gname in enumerate(GENE_NAMES):
                    val = sel_clade.genome.genes[gi]
                    g_bar = "█" * int(val * 16) + "░" * (16 - int(val * 16))
                    safe_add(5 + gi, split_x, f"{gname:<15} [{g_bar}] {val:.2f}")

        status_txt = "PAUSED" if paused else f"{speed}x"
        controls = f" [Space] {status_txt} | [Tab] View | [+/-] Speed | [M] Mutate | [V] Volcano | [R] Reset | [Q] Quit "
        safe_add(max_y - 1, 0, controls, curses.A_REVERSE)
        stdscr.refresh()
        time.sleep(0.04)


if __name__ == "__main__":
    curses.wrapper(main)