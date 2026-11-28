#!/usr/bin/env python3
"""
GAIA-SIM v3: Spatial Planetary Biogeochemistry & Open-Ended Evolution TUI
Zero external dependencies (Python stdlib + curses).
Controls:
  [Space] Pause/Resume   [+/-] Sim Speed     [Tab] Switch View (Planet / Phylo Tree)
  [0-4] Filter Zone      [Up/Dn] Select Clade [M] Radiation Burst
  [V] Flood Basalt       [A] Asteroid Impact  [R] Reset   [Q] Quit
"""

import curses
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


ZONES = ["DEEP_VENT", "ABYSSAL", "PHOTIC", "LAND"]

GENE_NAMES = [
    "methanogenesis",  # 0: CO2 + H2 -> CH4 (anoxic chemotroph)
    "anoxy_photo",     # 1: CO2 + Fe2+/H2S + hv -> biomass
    "oxy_photo",       # 2: CO2 + H2O + hv -> biomass + O2
    "aerobic_resp",    # 3: Organics + O2 -> high ATP yield
    "phagocytosis",    # 4: Engulf smaller cells
    "antioxidant",     # 5: Catalase/SOD enzymes against O2 toxicity
    "cell_size",       # 6: 0.1 (prokaryote) -> 1.0 (macro-organism)
    "motility",        # 7: Flagella / active foraging & zone migration
    "armor",           # 8: Cell wall / cuticle / shell
    "opt_temp_norm",   # 9: 0.0 (-5°C) -> 1.0 (65°C)
    "terrestrial",     # 10: Desiccation & UV pigment tolerance for LAND
    "multicellular",   # 11: Colonial/tissue integration (requires high O2)
]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


@dataclass
class Genome:
    genes: List[float]
    endosymbiont: Optional[str] = None  # None, "Mitochondria", or "Plastid+Mito"

    @staticmethod
    def primordial() -> "Genome":
        return Genome([
            0.70,  # methanogenesis
            0.30,  # anoxy_photo
            0.00,  # oxy_photo
            0.00,  # aerobic_resp
            0.00,  # phagocytosis
            0.06,  # antioxidant
            0.12,  # cell_size
            0.15,  # motility
            0.15,  # armor
            0.78,  # opt_temp_norm (~49°C vent/warm ocean)
            0.00,  # terrestrial
            0.00,  # multicellular
        ])

    def copy_and_mutate(self, rate: float = 0.08) -> Tuple["Genome", float]:
        new_g = list(self.genes)
        drift = 0.0
        for i in range(len(new_g)):
            if random.random() < 0.45:
                delta = random.gauss(0, rate)
                # Rare evolutionary innovation jumps on dormant traits
                if new_g[i] == 0.0 and random.random() < 0.09:
                    if i == 11 and new_g[3] < 0.25:
                        delta = 0.0  # Multicellularity needs aerobic metabolism first
                    else:
                        delta = random.uniform(0.06, 0.20)
                old = new_g[i]
                new_g[i] = clamp(old + delta)
                drift += abs(new_g[i] - old)

        # Metabolic trade-off cap across the 5 primary energy engines
        pathway_sum = sum(new_g[:5])
        max_budget = 1.65 if self.endosymbiont else 1.35
        if pathway_sum > max_budget:
            scale = max_budget / pathway_sum
            for i in range(5):
                new_g[i] *= scale

        # Multicellularity drives larger body size
        if new_g[11] > 0.25:
            new_g[6] = max(new_g[6], clamp(0.45 + new_g[11] * 0.5))

        return Genome(new_g, self.endosymbiont), drift

    def distance(self, other: "Genome") -> float:
        d = math.sqrt(sum((a - b) ** 2 for a, b in zip(self.genes, other.genes)))
        if self.endosymbiont != other.endosymbiont:
            d += 0.35
        return d

    @property
    def opt_temp(self) -> float:
        return -5.0 + self.genes[9] * 70.0

    @property
    def o2_tolerance(self) -> float:
        return 0.08 + (self.genes[5] ** 1.55) * 36.0

    @property
    def maintenance_cost(self) -> float:
        endo_discount = 0.78 if self.endosymbiont else 1.0
        raw = (
            0.016
            + self.genes[2] * 0.013
            + self.genes[3] * 0.009
            + self.genes[4] * 0.020
            + self.genes[5] * 0.014
            + self.genes[6] * 0.018
            + self.genes[7] * 0.014
            + self.genes[8] * 0.011
            + self.genes[10] * 0.013
            + self.genes[11] * 0.024
        )
        return raw * endo_discount

    def dominant_niche(self) -> str:
        if self.genes[11] > 0.45:
            if self.genes[4] > 0.30:
                return "Metazoan-Pred"
            if self.genes[2] > 0.35:
                return "Macro-Flora"
            return "Metazoan-Graze"
        p = self.genes[:5]
        labels = ["Methanotroph", "Anoxy-Photo", "Oxy-Photo", "Aerobe", "Phagocyte"]
        return labels[max(range(5), key=lambda i: p[i])]

    def auto_name(self, clade_id: int) -> str:
        t = self.opt_temp
        prefix = "Cryo" if t < 12 else ("Thermo" if t > 40 else "Meso")
        if self.genes[11] > 0.45:
            root = "zoa" if self.genes[4] > 0.25 else "phyta"
        elif self.genes[4] > 0.35 and self.genes[6] > 0.42:
            root = "vorax"
        elif self.genes[2] > 0.38:
            root = "cyanon"
        elif self.genes[3] > 0.38:
            root = "aeris"
        elif self.genes[1] > 0.38:
            root = "rhodon"
        else:
            root = "methanos"

        if self.genes[10] > 0.45:
            suffix = "terra"
        elif self.genes[8] > 0.55:
            suffix = "lorica"
        elif self.genes[7] > 0.55:
            suffix = "flagella"
        else:
            suffix = "simplex"
        return f"{prefix}{root} {suffix} #{clade_id}"


@dataclass
class Clade:
    clade_id: int
    parent_id: Optional[int]
    name: str
    genome: Genome
    anchor_genome: Genome
    zone_biomass: Dict[str, float]
    born_mya: float
    extinct_mya: Optional[float] = None
    generation: int = 1

    @property
    def total_biomass(self) -> float:
        return sum(self.zone_biomass.values())

    @property
    def primary_zone(self) -> str:
        return max(ZONES, key=lambda z: self.zone_biomass.get(z, 0.0))


@dataclass
class Planet:
    mya: float = 4000.0
    co2: float = 16.0
    ch4: float = 1.1
    o2: float = 0.001
    n2: float = 82.899
    h2: float = 0.5
    ocean_fe: float = 100.0
    ozone: float = 0.0             # 0-100 UV shield built from O2
    temp_c: float = 36.0           # Global surface mean temp
    albedo: float = 0.28
    snowball: bool = False
    volcanism: float = 1.0
    zone_detritus: Dict[str, float] = field(default_factory=lambda: {
        "DEEP_VENT": 12.0, "ABYSSAL": 10.0, "PHOTIC": 14.0, "LAND": 2.0
    })
    next_clade_id: int = 1
    clades: Dict[int, Clade] = field(default_factory=dict)
    events: List[str] = field(default_factory=list)
    hist_o2: List[float] = field(default_factory=list)
    hist_temp: List[float] = field(default_factory=list)
    milestones: set = field(default_factory=set)

    def __post_init__(self):
        if not self.clades:
            g1 = Genome.primordial()
            g2, _ = g1.copy_and_mutate(0.10)
            g2.genes[0], g2.genes[1], g2.genes[9] = 0.20, 0.80, 0.55
            self.spawn_clade(None, g1, {"DEEP_VENT": 12.0, "ABYSSAL": 4.0, "PHOTIC": 1.0, "LAND": 0.0})
            self.spawn_clade(None, g2, {"DEEP_VENT": 1.0, "ABYSSAL": 3.0, "PHOTIC": 12.0, "LAND": 0.0})
            self.log("4000 MYA: Hydrothermal vents & sunlit iron seas seed early life.")

    def spawn_clade(
        self,
        parent_id: Optional[int],
        genome: Genome,
        zone_biomass: Dict[str, float],
        gen: int = 1,
    ) -> Clade:
        cid = self.next_clade_id
        self.next_clade_id += 1
        zb = {z: zone_biomass.get(z, 0.0) for z in ZONES}
        c = Clade(
            clade_id=cid,
            parent_id=parent_id,
            name=genome.auto_name(cid),
            genome=genome,
            anchor_genome=Genome(list(genome.genes), genome.endosymbiont),
            zone_biomass=zb,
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

    def zone_temp(self, zone: str) -> float:
        if zone == "DEEP_VENT":
            # Geothermal vents stay warm even during Snowball Earth!
            return max(28.0, self.temp_c * 0.4 + 34.0)
        if zone == "ABYSSAL":
            return max(-2.0, self.temp_c * 0.35 + 2.0)
        if zone == "PHOTIC":
            return max(-2.0, self.temp_c)
        return self.temp_c + 2.0  # LAND swings hotter/colder directly with air

    def zone_o2(self, zone: str) -> float:
        # Surface ocean & land equilibrate fastest; abyssal lags until O2 is high
        if zone in ("PHOTIC", "LAND"):
            return self.o2
        if zone == "ABYSSAL":
            return self.o2 * 0.45
        return self.o2 * 0.15  # DEEP_VENT stays largely anoxic refugium

    def trigger_asteroid(self):
        self.log(f"{int(self.mya)} MYA: CHICXULUB-SCALE IMPACT! Ejecta blackout & acid rain!")
        self.albedo = 0.62
        self.temp_c -= 18.0
        for c in self.living_clades:
            # Large, specialized surface/land organisms suffer worst; vents & small cells survive
            size_pen = 0.25 if c.genome.genes[6] > 0.5 else 0.70
            c.zone_biomass["LAND"] *= 0.08 * size_pen
            c.zone_biomass["PHOTIC"] *= 0.22 * size_pen
            c.zone_biomass["ABYSSAL"] *= 0.65
            c.zone_biomass["DEEP_VENT"] *= 0.90

    def step(self, dt_myr: float = 4.0):
        self.mya = max(0.0, self.mya - dt_myr)
        living = self.living_clades

        # 1. Solar brightening, volcanism & silicate weathering thermostat
        age_frac = (4000.0 - self.mya) / 4000.0
        solar_forcing = -13.0 + age_frac * 15.0

        self.co2 += 0.022 * self.volcanism * dt_myr
        self.h2 += 0.007 * self.volcanism * dt_myr
        self.volcanism = max(0.45, self.volcanism * 0.9996)

        # Land plants/microbes accelerate silicate weathering CO2 drawdown!
        land_bio = sum(c.zone_biomass["LAND"] for c in living)
        if not self.snowball and self.temp_c > 0.0:
            bio_weather_boost = 1.0 + (land_bio / 25.0)
            weathering = 0.0014 * self.co2 * bio_weather_boost * (1.0 + max(0.0, self.temp_c - 15.0) * 0.05) * dt_myr
            self.co2 = max(0.02, self.co2 - weathering)

        # 2. UV Methane Photolysis & Organic Haze Thermostat + Albedo Climate
        self.ch4 = max(0.001, self.ch4 - (self.ch4 * 0.018 * dt_myr))
        haze_cooling = max(0.0, (self.ch4 / max(0.2, self.co2) - 0.15) * 18.0)

        tot_biomass = sum(c.total_biomass for c in living)
        greenhouse = (12.5 * math.log1p(self.co2 * 2.5)) + (24.0 * math.log1p(self.ch4 * 8.0)) - haze_cooling
        target_albedo = 0.66 if self.temp_c < -11.0 else (0.30 - min(0.07, tot_biomass * 0.00025))
        self.albedo += (target_albedo - self.albedo) * 0.16

        eq_temp = 12.0 + solar_forcing + greenhouse - ((self.albedo - 0.30) * 85.0)
        self.temp_c += (eq_temp - self.temp_c) * 0.18

        if self.temp_c < -12.0 and not self.snowball:
            self.snowball = True
            self.log(f"{int(self.mya)} MYA: SNOWBALL EARTH! Surface oceans freeze; vents shelter life.")
        elif self.temp_c > 2.0 and self.snowball:
            self.snowball = False
            self.log(f"{int(self.mya)} MYA: Volcanic CO2 melts global icehouse!")

        # Ozone shield tracks atmospheric O2 (protects PHOTIC & LAND from lethal UV)
        target_ozone = clamp((self.o2 / 4.0) ** 0.7) * 100.0
        self.ozone += (target_ozone - self.ozone) * 0.25

        # 3. Spatial Zone Ecology, Migration & Endosymbiosis
        o2_prod_total = 0.0
        o2_cons_total = 0.0
        new_clades: List[Clade] = []

        zone_caps = {
            "DEEP_VENT": 35.0,
            "ABYSSAL": 55.0 if self.o2 > 2.0 else 30.0,
            "PHOTIC": 110.0 if self.o2 > 2.0 else 65.0,
            "LAND": 95.0 if self.ozone > 40.0 else 15.0,
        }

        for z in ZONES:
            z_temp = self.zone_temp(z)
            z_o2 = self.zone_o2(z)
            z_tot_bio = sum(c.zone_biomass[z] for c in living)
            z_cap = zone_caps[z]

            # Light & environmental stress per zone
            if z in ("DEEP_VENT", "ABYSSAL"):
                light = 0.0
            elif z == "PHOTIC":
                light = 0.10 if self.snowball else 1.0
            else:  # LAND
                light = 0.15 if self.snowball else 1.15

            uv_hazard = max(0.0, (1.0 - self.ozone / 75.0)) if z == "LAND" else (max(0.0, (1.0 - self.ozone / 40.0)) * 0.25 if z == "PHOTIC" else 0.0)
            vent_h2 = 1.4 if z == "DEEP_VENT" else self.h2

            for c in living:
                bio = c.zone_biomass[z]
                if bio < 0.02:
                    continue

                g = c.genome.genes
                t_fit = max(0.04, math.exp(-((abs(z_temp - c.genome.opt_temp) / 15.0) ** 2)))

                # Desiccation & UV penalty on LAND
                land_penalty = 0.0
                if z == "LAND":
                    desiccation_gap = max(0.0, 0.45 - g[10])
                    uv_gap = max(0.0, uv_hazard - (g[10] * 0.6 + g[8] * 0.4))
                    land_penalty = desiccation_gap * 0.25 + uv_gap * 0.30

                # Oxidative toxicity
                o2_tox = 0.0
                if z_o2 > c.genome.o2_tolerance:
                    excess = (z_o2 - c.genome.o2_tolerance) / max(0.2, c.genome.o2_tolerance)
                    o2_tox = min(0.28, excess * 0.045)

                forage = (1.0 + g[7] * 0.65) / (1.0 + g[6] * 0.30)

                atp_meth = g[0] * 0.045 * min(2.2, (self.co2 / 3.5) * (vent_h2 / 0.3 + 0.35)) * forage
                atp_anoxy = g[1] * 0.072 * light * min(2.0, (self.co2 / 3.0) * (self.ocean_fe / 35.0 + 0.25)) * forage
                atp_oxy = g[2] * 0.098 * light * min(2.2, self.co2 / 1.1) * forage
                atp_aero = g[3] * 0.150 * min(2.5, z_o2 / 1.6) * min(2.0, self.zone_detritus[z] / 14.0) * forage

                atp_pred = 0.0
                if g[4] > 0.12:
                    prey_pool = [
                        p for p in living
                        if p.clade_id != c.clade_id and p.zone_biomass[z] > 0.1 and p.genome.genes[6] < g[6] * 1.18
                    ]
                    prey_bio = sum(p.zone_biomass[z] * (1.15 - p.genome.genes[8] * 0.65) for p in prey_pool)
                    aero_boost = 0.4 + g[3] * 1.7 * min(1.5, z_o2 / 2.5)
                    atp_pred = g[4] * 0.135 * aero_boost * min(2.5, prey_bio / 18.0) * (1.0 + g[7] * 0.8)
                    if atp_pred > 0 and prey_pool:
                        eaten = bio * atp_pred * 0.35 * dt_myr
                        tot_p = sum(p.zone_biomass[z] for p in prey_pool)
                        for p in prey_pool:
                            p.zone_biomass[z] = max(0.0, p.zone_biomass[z] - eaten * (p.zone_biomass[z] / max(0.1, tot_p)))

                gross_atp = (atp_meth + atp_anoxy + atp_oxy + atp_aero + atp_pred) * t_fit
                net_atp = gross_atp - c.genome.maintenance_cost

                # Chemical fluxes
                flux = bio * dt_myr
                if atp_meth > 0:
                    self.ch4 += flux * atp_meth * 0.14
                    self.co2 = max(0.02, self.co2 - flux * atp_meth * 0.07)
                    if z != "DEEP_VENT":
                        self.h2 = max(0.02, self.h2 - flux * atp_meth * 0.04)
                if atp_anoxy > 0:
                    self.co2 = max(0.02, self.co2 - flux * atp_anoxy * 0.08)
                if atp_oxy > 0:
                    self.co2 = max(0.02, self.co2 - flux * atp_oxy * 0.14)
                    o2_prod_total += flux * atp_oxy * 0.44
                if atp_aero > 0:
                    o2_cons_total += flux * atp_aero * 0.21
                    self.co2 += flux * atp_aero * 0.11
                    self.zone_detritus[z] = max(0.5, self.zone_detritus[z] - flux * atp_aero * 0.18)

                crowding = max(0.0, 1.0 - (z_tot_bio / z_cap))
                div_rate = (net_atp * crowding if net_atp > 0 else net_atp * 0.65) - o2_tox - land_penalty
                new_bio = max(0.0, bio + bio * div_rate * dt_myr)
                if new_bio < bio:
                    self.zone_detritus[z] += (bio - new_bio) * 0.75
                c.zone_biomass[z] = new_bio

        # Marine snow sinks detritus from PHOTIC -> ABYSSAL -> DEEP_VENT
        sunk = self.zone_detritus["PHOTIC"] * 0.08 * dt_myr
        self.zone_detritus["PHOTIC"] = max(1.0, self.zone_detritus["PHOTIC"] - sunk)
        self.zone_detritus["ABYSSAL"] = min(60.0, self.zone_detritus["ABYSSAL"] + sunk * 0.7)
        self.zone_detritus["DEEP_VENT"] = min(50.0, self.zone_detritus["DEEP_VENT"] + sunk * 0.3)

                  # 4. Cross-Zone Dispersal, Speciation & Endosymbiosis
        for c in living:
            # Spore/motility dispersal to adjacent zones
            disp_rate = (0.008 + c.genome.genes[7] * 0.018) * dt_myr
            for zi in range(len(ZONES) - 1):
                za, zb = ZONES[zi], ZONES[zi + 1]
                # Land colonization requires at least some terrestrial adaptation
                if zb == "LAND" and c.genome.genes[10] < 0.18:
                    continue
                if c.zone_biomass[za] > 2.0:
                    flow = c.zone_biomass[za] * disp_rate
                    c.zone_biomass[za] -= flow
                    c.zone_biomass[zb] += flow
                if c.zone_biomass[zb] > 2.0:
                    flow = c.zone_biomass[zb] * disp_rate
                    c.zone_biomass[zb] -= flow
                    c.zone_biomass[za] += flow

            # Endosymbiosis check: phagocytic host engulfs aerobe/phototroph in same zone
            if (
                c.genome.genes[4] > 0.25
                and c.genome.endosymbiont is None
                and c.total_biomass > 6.0
                and random.random() < 0.025 * dt_myr
            ):
                pz = c.primary_zone
                partners = [
                    p for p in living
                    if p.clade_id != c.clade_id
                    and p.zone_biomass[pz] > 3.0
                    and (p.genome.genes[3] > 0.25 or p.genome.genes[2] > 0.25)
                ]
                if partners and len(living) + len(new_clades) < 12:
                    symb = random.choice(partners)
                    eg = Genome(list(c.genome.genes), "Plastid+Mito" if symb.genome.genes[2] > 0.25 else "Mitochondria")
                    eg.genes[3] = max(eg.genes[3], symb.genome.genes[3] * 0.85)
                    eg.genes[2] = max(eg.genes[2], symb.genome.genes[2] * 0.85)
                    eg.genes[5] = max(eg.genes[5], symb.genome.genes[5] * 0.85)
                    eg.genes[6] = clamp(eg.genes[6] + 0.15)
                    split_zb = {z: c.zone_biomass[z] * 0.25 for z in ZONES}
                    for z in ZONES:
                        c.zone_biomass[z] *= 0.75
                    euk = self.spawn_clade(c.clade_id, eg, split_zb, c.generation + 1)
                    new_clades.append(euk)
                    if "endo" not in self.milestones:
                        self.milestones.add("endo")
                        self.log(f"{int(self.mya)} MYA: ENDOSYMBIOSIS! #{c.clade_id} + #{symb.clade_id} -> {euk.name}!")

            # Mutation & Speciation
            if c.total_biomass > 6.0 and random.random() < (0.055 * dt_myr):
                mut_g, _ = c.genome.copy_and_mutate(rate=0.075)
                if mut_g.distance(c.anchor_genome) > 0.34 and len(living) + len(new_clades) < 12:
                    split_zb = {z: c.zone_biomass[z] * 0.25 for z in ZONES}
                    for z in ZONES:
                        c.zone_biomass[z] *= 0.75
                    daughter = self.spawn_clade(c.clade_id, mut_g, split_zb, c.generation + 1)
                    new_clades.append(daughter)
                    self.check_innovations(daughter)
                elif mut_g.maintenance_cost <= c.genome.maintenance_cost * 1.15:
                    c.genome = mut_g
                    c.generation += 1

            # Extinction check
            if c.total_biomass < 0.15:
                for z in ZONES:
                    c.zone_biomass[z] = 0.0
                c.extinct_mya = self.mya
                self.log(f"{int(self.mya)} MYA: Clade #{c.clade_id} ({c.name}) went extinct.")

        if not self.living_clades:
            seed = self.spawn_clade(None, Genome.primordial(), {"DEEP_VENT": 8.0})
            self.log(f"{int(self.mya)} MYA: Total surface wipeout! Deep vents reseed #{seed.clade_id}.")

        # 5. Global Oxygen Sinks & Atmospheric Chemistry
        if o2_prod_total > 0:
            if self.ocean_fe > 0.1:
                rusted = min(self.ocean_fe, o2_prod_total * 16.0)
                self.ocean_fe -= rusted
                o2_prod_total *= 0.07
                if self.ocean_fe <= 0.1 and "fe_done" not in self.milestones:
                    self.milestones.add("fe_done")
                    self.log(f"{int(self.mya)} MYA: Ocean Fe2+ rusted out! Banded Iron Formations complete.")
            self.o2 += o2_prod_total

        self.o2 = max(0.0005, self.o2 - o2_cons_total)

        if self.o2 > 0.08 and self.ch4 > 0.001:
            ox_ch4 = min(self.ch4, self.o2 * self.ch4 * 0.036 * dt_myr)
            self.ch4 -= ox_ch4
            self.co2 += ox_ch4 * 0.5

        if self.o2 > 1.0 and "goe" not in self.milestones:
            self.milestones.add("goe")
            self.log(f"{int(self.mya)} MYA: GREAT OXIDATION EVENT! Free O2 floods the sky.")

        self.o2 = min(35.0, self.o2)
        self.co2 = min(45.0, self.co2)
        self.ch4 = min(10.0, self.ch4)
        self.h2 = min(3.0, self.h2)
        self.n2 = max(40.0, 100.0 - (self.o2 + self.co2 + self.ch4 + self.h2))

        self.hist_o2.append(self.o2)
        self.hist_temp.append(self.temp_c)
        if len(self.hist_o2) > 64:
            self.hist_o2.pop(0)
            self.hist_temp.pop(0)

    def check_innovations(self, c: Clade):
        g = c.genome.genes
        if g[2] > 0.25 and "oxy" not in self.milestones:
            self.milestones.add("oxy")
            self.log(f"{int(self.mya)} MYA: #{c.clade_id} evolved water-splitting Oxygenic Photosynthesis!")
        if g[3] > 0.25 and "aero" not in self.milestones:
            self.milestones.add("aero")
            self.log(f"{int(self.mya)} MYA: #{c.clade_id} evolved Aerobic Respiration!")
        if g[4] > 0.25 and "pred" not in self.milestones:
            self.milestones.add("pred")
            self.log(f"{int(self.mya)} MYA: #{c.clade_id} evolved Phagocytosis (active predation)!")
        if g[11] > 0.45 and "multi" not in self.milestones:
            self.milestones.add("multi")
            self.log(f"{int(self.mya)} MYA: CAMBRIAN RADIATION! #{c.clade_id} evolved Multicellularity!")
        if c.zone_biomass["LAND"] > 1.5 and "land" not in self.milestones:
            self.milestones.add("land")
            self.log(f"{int(self.mya)} MYA: TERRESTRIAL COLONIZATION! #{c.clade_id} conquered dry land!")


def sparkline(values: List[float], width: int, min_v: float, max_v: float) -> str:
    blocks = " ▁▂▃▄▅▆▇█"
    if not values:
        return " " * width
    tail = values[-width:]
    span = max(0.001, max_v - min_v)
    return "".join(
        blocks[max(0, min(len(blocks) - 1, int(((v - min_v) / span) * (len(blocks) - 1))))]
        for v in tail
    ).ljust(width)


def bar(pct: float, width: int = 12) -> str:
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
    view_mode = 0       # 0 = Spatial Planet, 1 = Phylo Tree & Genome
    zone_filter = 0     # 0 = ALL, 1..4 = ZONES[0..3]
    selected_idx = 0
    last_tick = time.time()

    while True:
        now = time.time()
        key = stdscr.getch()
        if key in (ord("q"), ord("Q")):
            break
        elif key == ord(" "):
            paused = not paused
        elif key == 9:
            view_mode = 1 - view_mode
        elif key in (ord("0"), ord("1"), ord("2"), ord("3"), ord("4")):
            zone_filter = key - ord("0")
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
            planet.log(f"{int(planet.mya)} MYA: Flood Basalt eruption pumps CO2 & H2!")
        elif key in (ord("a"), ord("A")):
            planet.trigger_asteroid()
        elif key in (ord("m"), ord("M")):
            living = planet.living_clades
            if living:
                parent = random.choice(living)
                mut_g, _ = parent.genome.copy_and_mutate(rate=0.22)
                split_zb = {z: max(1.0, parent.zone_biomass[z] * 0.25) if parent.zone_biomass[z] > 0.2 else 0.0 for z in ZONES}
                child = planet.spawn_clade(parent.clade_id, mut_g, split_zb, parent.generation + 1)
                planet.check_innovations(child)
                planet.log(f"{int(planet.mya)} MYA: Radiation burst -> Clade #{child.clade_id} ({child.name}).")

        if not paused and (now - last_tick) >= (0.25 / speed) and planet.mya > 0:
            planet.step(dt_myr=4.0)
            last_tick = now

        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        w = min(96, max(60, max_x - 2))

        def safe_add(y, x, text, attr=0):
            if 0 <= y < max_y - 1 and 0 <= x < max_x - 1:
                stdscr.addstr(y, x, text[: max_x - x - 1], attr)

        state = "SNOWBALL ICE" if planet.snowball else ("OXIC WORLD" if planet.o2 > 2.0 else "ANOXIC WORLD")
        scol = curses.color_pair(1) if planet.snowball else (curses.color_pair(2) if planet.o2 > 2.0 else curses.color_pair(3))
        tab_lbl = "[1:PLANET] 2:PHYLO" if view_mode == 0 else "1:PLANET [2:PHYLO]"
        header = f" GAIA-SIM v3 | {planet.mya:4.0f} MYA | {planet.temp_c:+5.1f}°C | {state} | {tab_lbl}"
        safe_add(0, 0, header, curses.A_BOLD | scol)
        safe_add(1, 0, "─" * w)

        if view_mode == 0:
            # Atmosphere, Ocean & Ozone
            safe_add(2, 1, f"O2 : {planet.o2:6.3f}% [{bar(planet.o2 * 2.8)}]  Fe2+ Sink: {planet.ocean_fe:5.1f}% [{bar(planet.ocean_fe, 10)}]  O3 Shield: {planet.ozone:4.0f}%", curses.color_pair(1))
            safe_add(3, 1, f"CO2: {planet.co2:6.3f}% [{bar(planet.co2 * 2.2)}]  O2 Trend : {sparkline(planet.hist_o2, 22, 0.0, 28.0)}", curses.color_pair(3))
            safe_add(4, 1, f"CH4: {planet.ch4:6.3f}% [{bar(planet.ch4 * 10.0)}]  Temp     : {sparkline(planet.hist_temp, 22, -25.0, 55.0)}", curses.color_pair(5))
            safe_add(5, 0, "─" * w)

            # Spatial Zones Summary Strip
            z_labels = ["[0:ALL]"] + [
                f"[{i+1}:{z[:4]} {sum(c.zone_biomass[z] for c in planet.living_clades):4.0f}kg]"
                if zone_filter == i + 1
                else f" {i+1}:{z[:4]} {sum(c.zone_biomass[z] for c in planet.living_clades):4.0f}kg "
                for i, z in enumerate(ZONES)
            ]
            safe_add(6, 1, "ZONES: " + "  ".join(z_labels), curses.A_BOLD | curses.color_pair(1))
            safe_add(7, 1, "CLADE                     NICHE           HOME       MASS   O2_TOL  GEN", curses.A_BOLD)

            living = planet.living_clades
            if zone_filter > 0:
                fz = ZONES[zone_filter - 1]
                living = [c for c in living if c.zone_biomass[fz] > 0.2]
                living.sort(key=lambda c: -c.zone_biomass[fz])
            else:
                living.sort(key=lambda c: -c.total_biomass)

            row = 8
            for c in living[: max(3, max_y - 16)]:
                niche = c.genome.dominant_niche()
                mass = c.zone_biomass[ZONES[zone_filter - 1]] if zone_filter > 0 else c.total_biomass
                home = ZONES[zone_filter - 1] if zone_filter > 0 else c.primary_zone
                col = (
                    curses.color_pair(5) if c.genome.genes[11] > 0.45
                    else (curses.color_pair(2) if niche in ("Oxy-Photo", "Aerobe", "Macro-Flora")
                          else (curses.color_pair(4) if "Pred" in niche or "Phago" in niche else curses.color_pair(3)))
                )
                endo_tag = "*" if c.genome.endosymbiont else " "
                line = f"{endo_tag}{c.name:<24} {niche:<14} {home:<9} {mass:6.1f}  {c.genome.o2_tolerance:5.1f}%  G{c.generation}"
                safe_add(row, 1, line, col)
                row += 1

            safe_add(row, 0, "─" * w)
            row += 1
            safe_add(row, 1, "CHRONICLE (* = Endosymbiotic Eukaryote)", curses.A_BOLD)
            row += 1
            for ev in reversed(planet.events):
                if row >= max_y - 2:
                    break
                safe_add(row, 2, f"• {ev}")
                row += 1

        else:
            # Phylogenetic Tree & 12-Gene Inspector
            all_clades = sorted(planet.clades.values(), key=lambda c: c.clade_id)
            selected_idx = min(selected_idx, max(0, len(all_clades) - 1))
            safe_add(2, 1, "PHYLOGENETIC TREE (Up/Down to inspect 12-gene genome)", curses.A_BOLD)

            children_map: Dict[Optional[int], List[Clade]] = {}
            for c in all_clades:
                children_map.setdefault(c.parent_id, []).append(c)

            tree_lines: List[Tuple[Clade, str]] = []

            def walk(pid: Optional[int], prefix: str):
                kids = children_map.get(pid, [])
                for idx, kid in enumerate(kids):
                    is_last = idx == len(kids) - 1
                    branch = "└─" if is_last else "├─"
                    status = f"{kid.total_biomass:4.0f}kg" if kid.extinct_mya is None else f"†{int(kid.extinct_mya)}"
                    tree_lines.append((kid, f"{prefix}{branch}{kid.name} [{status}]"))
                    walk(kid.clade_id, prefix + ("  " if is_last else "│ "))

            walk(None, "")
            split_x = min(46, w // 2 + 1)
            start_idx = max(0, selected_idx - (max_y - 8) // 2)
            for i, (clade_obj, label) in enumerate(tree_lines[start_idx : start_idx + max_y - 5]):
                actual_i = start_idx + i
                attr = curses.A_REVERSE if actual_i == selected_idx else (curses.color_pair(2) if clade_obj.extinct_mya is None else curses.color_pair(4))
                safe_add(3 + i, 1, label[: split_x - 2], attr)

            if tree_lines:
                sc = tree_lines[selected_idx][0]
                endo = sc.genome.endosymbiont or "Prokaryote"
                safe_add(2, split_x, f"GENOME: {sc.name} ({endo})", curses.A_BOLD | curses.color_pair(1))
                z_str = " ".join(f"{z[:4]}:{sc.zone_biomass[z]:.0f}" for z in ZONES)
                safe_add(3, split_x, f"Born:{int(sc.born_mya)}MYA | ATP:{sc.genome.maintenance_cost:.3f} | {z_str}")
                for gi, gname in enumerate(GENE_NAMES):
                    val = sc.genome.genes[gi]
                    g_bar = "█" * int(val * 14) + "░" * (14 - int(val * 14))
                    safe_add(5 + gi, split_x, f"{gname:<14} [{g_bar}] {val:.2f}")

        status_txt = "PAUSE" if paused else f"{speed}x"
        controls = f" [Spc]{status_txt} [Tab]View [0-4]Zone [+/-]Spd [M]Mutate [V]Volcano [A]Asteroid [R]Reset [Q]Quit "
        safe_add(max_y - 1, 0, controls, curses.A_REVERSE)
        stdscr.refresh()
        time.sleep(0.04)


if __name__ == "__main__":
    curses.wrapper(main)