#!/usr/bin/env python3
"""
GAIA-SIM v4: Non-Earth Astrobiology, Multi-Solvent Physics & Open-Ended Evolution TUI
Zero external dependencies (Python stdlib + curses).
Controls:
  [Space] Pause/Resume   [+/-] Sim Speed     [Tab] Switch View (Planet / Phylo Tree)
  [0-5] Filter Zone      [Up/Dn] Select Clade [M] Radiation Burst
  [V] Flood Basalt       [A] Asteroid Impact  [G] Gamma/UV Flare   [R] Reset   [Q] Quit
"""

import curses
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


ZONES = ["DEEP_VENT", "ABYSSAL", "PHOTIC", "LAND", "SKY"]

GENE_NAMES = [
    "chemo_redox",     # 0: H2/CO2/H2S/Acetylene chemical redox
    "phototrophy",     # 1: Visible/IR light harvesting (anoxygenic or oxygenic)
    "o2_evolving",     # 2: Splits H2O for electrons (releases O2; requires liquid H2O)
    "oxidative_resp",  # 3: Uses O2 or sulfates/nitrates for high ATP yield
    "radiotrophy",     # 4: Melanin/metal shielding converts UV/X-ray/cosmic flux -> ATP
    "thermosynth",     # 5: Biological Carnot heat-engine using zone delta-T
    "electrotrophy",   # 6: Conductive nanowires tapping mineral/lightning voltage
    "phagocytosis",    # 7: Engulfing & digesting other clades
    "solvent_shift",   # 8: 0.0 (Cryo CH4/NH3 azotosomes) <-> 0.5 (H2O) <-> 1.0 (Hyper-thermo Si/S)
    "buoyancy_aero",   # 9: H2/CH4 gas bladders -> colonize SKY cloud decks
    "armor_piezo",     # 10: Silica/pyrite shell (blocks predation + harvests wave/quake piezo)
    "colonial_net",    # 11: Multicellular / cross-zone vascular superorganism
]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


@dataclass
class Genome:
    genes: List[float]
    symbiosis: Optional[str] = None  # None, "Electro-Symbiont", "Photo-Chimera", "Radio-Core"

    @staticmethod
    def primordial(start_temp: float = 36.0) -> "Genome":
        # Tune initial membrane solvent affinity to starting planetary temperature
        solv = clamp((start_temp + 160.0) / 360.0)
        return Genome([
            0.72,  # chemo_redox
            0.25,  # phototrophy
            0.00,  # o2_evolving
            0.00,  # oxidative_resp
            0.08,  # radiotrophy
            0.12,  # thermosynth
            0.10,  # electrotrophy
            0.00,  # phagocytosis
            solv,  # solvent_shift
            0.00,  # buoyancy_aero
            0.12,  # armor_piezo
            0.00,  # colonial_net
        ])

    def copy_and_mutate(self, rate: float = 0.085) -> Tuple["Genome", float]:
        new_g = list(self.genes)
        drift = 0.0
        for i in range(len(new_g)):
            if random.random() < 0.48:
                delta = random.gauss(0, rate)
                if new_g[i] == 0.0 and random.random() < 0.11:
                    delta = random.uniform(0.06, 0.22)
                old = new_g[i]
                new_g[i] = clamp(old + delta)
                drift += abs(new_g[i] - old)

        # Thermodynamic energy-transduction budget across the 8 harvesting engines
        engines = [0, 1, 2, 3, 4, 5, 6, 7]
        eng_sum = sum(new_g[i] for i in engines)
        max_budget = 1.85 if self.symbiosis else 1.45
        if eng_sum > max_budget:
            scale = max_budget / eng_sum
            for i in engines:
                new_g[i] *= scale

        return Genome(new_g, self.symbiosis), drift

    def distance(self, other: "Genome") -> float:
        d = math.sqrt(sum((a - b) ** 2 for a, b in zip(self.genes, other.genes)))
        if self.symbiosis != other.symbiosis:
            d += 0.35
        return d

    @property
    def opt_temp(self) -> float:
        # Maps solvent_shift 0.0..1.0 across -160°C (cryo-methane) to +200°C (hyperthermal)
        return -160.0 + self.genes[8] * 360.0

    @property
    def rad_tolerance(self) -> float:
        # Radiotrophs and thick-shelled organisms thrive in ionizing radiation
        return clamp(0.15 + self.genes[4] * 1.1 + self.genes[10] * 0.45, 0.1, 1.5)

    @property
    def o2_tolerance(self) -> float:
        # Oxidative respiration, radiotrophic melanin, and armor protect against O2 radicals
        base = 0.25 + (self.genes[3] ** 1.3) * 32.0 + self.genes[4] * 14.0 + self.genes[10] * 8.0
        return base

    @property
    def maintenance_cost(self) -> float:
        sym_disc = 0.78 if self.symbiosis else 1.0
        raw = (
            0.015
            + self.genes[1] * 0.010
            + self.genes[2] * 0.014
            + self.genes[3] * 0.009
            + self.genes[4] * 0.011
            + self.genes[5] * 0.008
            + self.genes[6] * 0.009
            + self.genes[7] * 0.020
            + self.genes[9] * 0.013
            + self.genes[10] * 0.011
            + self.genes[11] * 0.022
        )
        return raw * sym_disc

    def dominant_niche(self) -> str:
        if self.genes[9] > 0.45:
            return "Aero-Floater"
        if self.genes[11] > 0.45:
            return "Hive-Network" if self.genes[6] > 0.35 else "Macro-Clade"
        if self.genes[4] > 0.36:
            return "Radiotroph"
        if self.genes[5] > 0.36:
            return "Thermosynth"
        if self.genes[6] > 0.36:
            return "Electrotroph"
        if self.genes[7] > 0.35:
            return "Phagocyte"
        if self.genes[2] > 0.32 and self.genes[1] > 0.25:
            return "Oxy-Photo"
        if self.genes[1] > 0.35:
            return "Anoxy-Photo"
        if self.genes[3] > 0.35:
            return "Oxidizer"
        return "Chemotroph"

    def auto_name(self, clade_id: int) -> str:
        t = self.opt_temp
        prefix = "Cryo" if t < -25 else ("Hyper" if t > 85 else ("Thermo" if t > 42 else "Meso"))
        niche = self.dominant_niche()
        root_map = {
            "Aero-Floater": "aeron",
            "Hive-Network": "nexus",
            "Macro-Clade": "zoa",
            "Radiotroph": "radion",
            "Thermosynth": "carnot",
            "Electrotroph": "voltan",
            "Phagocyte": "vorax",
            "Oxy-Photo": "cyanon",
            "Anoxy-Photo": "rhodon",
            "Oxidizer": "aeris",
            "Chemotroph": "lithos",
        }
        root = root_map.get(niche, "bion")
        if self.genes[10] > 0.50:
            suffix = "silic"
        elif self.genes[8] < 0.25:
            suffix = "azoto"
        elif self.genes[11] > 0.40:
            suffix = "plex"
        else:
            suffix = "morph"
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
    co2: float = 15.0
    ch4: float = 1.4
    o2: float = 0.001
    n2: float = 83.099
    h2: float = 0.5
    ocean_fe: float = 100.0
    ozone: float = 0.0
    rad_flux: float = 1.0          # Cosmic + stellar ionizing radiation multiplier
    temp_c: float = 34.0
    albedo: float = 0.28
    volcanism: float = 1.0
    zone_detritus: Dict[str, float] = field(default_factory=lambda: {
        "DEEP_VENT": 12.0, "ABYSSAL": 10.0, "PHOTIC": 14.0, "LAND": 3.0, "SKY": 1.0
    })
    next_clade_id: int = 1
    clades: Dict[int, Clade] = field(default_factory=dict)
    events: List[str] = field(default_factory=list)
    hist_o2: List[float] = field(default_factory=list)
    hist_temp: List[float] = field(default_factory=list)
    milestones: set = field(default_factory=set)

    def __post_init__(self):
        if not self.clades:
            g1 = Genome.primordial(self.temp_c)
            g2, _ = g1.copy_and_mutate(0.12)
            g2.genes[0], g2.genes[1], g2.genes[4] = 0.25, 0.65, 0.25
            self.spawn_clade(None, g1, {"DEEP_VENT": 12.0, "ABYSSAL": 4.0, "PHOTIC": 1.0})
            self.spawn_clade(None, g2, {"DEEP_VENT": 1.0, "ABYSSAL": 3.0, "PHOTIC": 11.0})
            self.log("4000 MYA: Primordial vents & mineral seas ignite chemical/radiotrophic life.")

    @property
    def solvent_phase(self) -> str:
        t = self.temp_c
        if t < -85.0:
            return "CRYO-METHANE SEA"
        if t < -25.0:
            return "LIQUID AMMONIA SEA"
        if t < 0.0:
            return "ICE-CRUST / BRINE"
        if t <= 115.0:
            return "LIQUID WATER OCEAN"
        return "SUPERCRITICAL STEAM"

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
            anchor_genome=Genome(list(genome.genes), genome.endosymbiont if hasattr(genome, "endosymbiont") else genome.symbiosis),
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

    def era_str(self) -> str:
        return f"{int(abs(self.mya))} {'MYA' if self.mya >= 0 else 'MYF'}"

    def zone_temp(self, zone: str) -> float:
        if zone == "DEEP_VENT":
            return self.temp_c * 0.35 + 48.0
        if zone == "ABYSSAL":
            return self.temp_c * 0.55 - 4.0
        if zone == "PHOTIC":
            return self.temp_c
        if zone == "LAND":
            return self.temp_c + 3.0
        return self.temp_c - 18.0  # SKY upper cloud deck is cooler

    def zone_o2(self, zone: str) -> float:
        if zone in ("PHOTIC", "LAND", "SKY"):
            return self.o2
        if zone == "ABYSSAL":
            return self.o2 * 0.45
        return self.o2 * 0.15

    def trigger_asteroid(self):
        self.log(f"{self.era_str()}: ASTEROID IMPACT! Global ejecta winter & seismic shock!")
        self.albedo = 0.64
        self.temp_c -= 22.0
        for c in self.living_clades:
            # Piezo-shelled organisms actually harvest seismic shock; others suffer
            piezo_save = 0.4 + c.genome.genes[10] * 0.5
            c.zone_biomass["SKY"] *= 0.15 * piezo_save
            c.zone_biomass["LAND"] *= 0.12 * piezo_save
            c.zone_biomass["PHOTIC"] *= 0.25 * piezo_save
            c.zone_biomass["ABYSSAL"] *= 0.70
            c.zone_biomass["DEEP_VENT"] *= 0.92

    def trigger_flare(self):
        self.rad_flux = 3.8
        self.ozone *= 0.25
        self.log(f"{self.era_str()}: STELLAR SUPERFLARE! Ozone stripped; ionizing flux surges!")

    def step(self, dt_myr: float = 4.0):
        self.mya -= dt_myr
        living = self.living_clades
        era_t = self.era_str()

        # 1. Solar brightening, volcanism & weathering
        age_frac = (4000.0 - self.mya) / 4000.0
        solar_forcing = -13.0 + age_frac * 15.0

        self.co2 += 0.022 * self.volcanism * dt_myr
        self.h2 += 0.008 * self.volcanism * dt_myr
        self.volcanism = max(0.45, self.volcanism * 0.9996)
        self.rad_flux = max(1.0, self.rad_flux * 0.92)

        land_bio = sum(c.zone_biomass["LAND"] for c in living)
        if -10.0 < self.temp_c < 110.0:
            bio_weather_boost = 1.0 + (land_bio / 22.0)
            weathering = 0.0014 * self.co2 * bio_weather_boost * (1.0 + max(0.0, self.temp_c - 15.0) * 0.05) * dt_myr
            self.co2 = max(0.02, self.co2 - weathering)

        # 2. UV Methane Photolysis & Organic Haze Thermostat + Climate
        self.ch4 = max(0.001, self.ch4 - (self.ch4 * 0.018 * self.rad_flux * dt_myr))
        haze_cooling = max(0.0, (self.ch4 / max(0.2, self.co2) - 0.15) * 18.0)

        tot_biomass = sum(c.total_biomass for c in living)
        greenhouse = (12.5 * math.log1p(self.co2 * 2.5)) + (24.0 * math.log1p(self.ch4 * 8.0)) - haze_cooling
        target_albedo = 0.64 if self.temp_c < -11.0 else (0.30 - min(0.08, tot_biomass * 0.00025))
        self.albedo += (target_albedo - self.albedo) * 0.16

        eq_temp = 12.0 + solar_forcing + greenhouse - ((self.albedo - 0.30) * 85.0)
        self.temp_c += (eq_temp - self.temp_c) * 0.18

        target_ozone = clamp((self.o2 / 4.0) ** 0.7) * 100.0
        self.ozone += (target_ozone - self.ozone) * 0.22

        # 3. Spatial Zone Ecology & Exotic Physics Engines
        o2_prod_total = 0.0
        o2_cons_total = 0.0
        new_clades: List[Clade] = []

        zone_caps = {
            "DEEP_VENT": 40.0,
            "ABYSSAL": 55.0,
            "PHOTIC": 115.0,
            "LAND": 95.0,
            "SKY": 65.0,
        }

        for z in ZONES:
            z_temp = self.zone_temp(z)
            z_o2 = self.zone_o2(z)
            z_tot_bio = sum(c.zone_biomass[z] for c in living)
            z_cap = zone_caps[z]

            # Zone physical gradients
            light = 0.0 if z in ("DEEP_VENT", "ABYSSAL") else (1.35 if z == "SKY" else (1.15 if z == "LAND" else 1.0))
            if -85.0 < self.temp_c < -11.0 and z == "PHOTIC":
                light *= 0.18  # Ice lid dims photic sea, though cryo-solvents can form below/above

            # Ionizing radiation (highest in SKY and unshielded LAND)
            shield = self.ozone / 100.0
            zone_rad = self.rad_flux * (
                1.6 * (1.0 - shield * 0.65) if z == "SKY"
                else (1.1 * (1.0 - shield * 0.85) if z == "LAND"
                      else (0.35 * (1.0 - shield * 0.9) if z == "PHOTIC" else 0.08))
            )

            # Thermal gradient delta-T (Carnot engine fuel: vents & cloud-convection zones)
            delta_t = 42.0 if z == "DEEP_VENT" else (24.0 if z == "SKY" else (14.0 if z == "PHOTIC" else 8.0))

            # Electrochemical / mineral voltage gradient
            voltage = 1.3 if z == "DEEP_VENT" else (0.9 if z in ("ABYSSAL", "LAND") else 0.35)
            chem_fuel = 1.5 if z == "DEEP_VENT" else (self.h2 + self.ch4 * 0.4 + 0.25)

            for c in living:
                bio = c.zone_biomass[z]
                if bio < 0.02:
                    continue

                g = c.genome.genes
                # Wide thermal/solvent envelope so life adapts across cryo-methane to supercritical steam
                t_fit = max(0.05, math.exp(-((abs(z_temp - c.genome.opt_temp) / 34.0) ** 2)))

                # Zone structural requirements
                zone_pen = 0.0
                if z == "SKY" and g[9] < 0.35:
                    zone_pen += (0.35 - g[9]) * 0.45  # Need buoyancy bladders to stay aloft
                if z == "LAND" and (g[10] + g[9] * 0.5 + g[4] * 0.4) < 0.30:
                    zone_pen += 0.12

                # Radiation stress vs. radiotrophic harvesting
                rad_stress = max(0.0, (zone_rad - c.genome.rad_tolerance) * 0.14)

                # Oxidative toxicity
                o2_tox = 0.0
                if z_o2 > c.genome.o2_tolerance:
                    excess = (z_o2 - c.genome.o2_tolerance) / max(0.25, c.genome.o2_tolerance)
                    o2_tox = min(0.24, excess * 0.04)

                # 8 Physics-Grounded Energy Pathways
                atp_chemo = g[0] * 0.055 * min(2.2, (self.co2 / 3.0 + 0.3) * chem_fuel)
                atp_photo = g[1] * 0.078 * light * min(2.0, self.co2 / 2.2 + 0.35)
                # Oxygenic photosynthesis only works where liquid water exists (0..115°C)
                h2o_liquid = 1.0 if 0.0 <= z_temp <= 115.0 else 0.0
                atp_oxy = g[2] * g[1] * 0.115 * light * h2o_liquid * min(2.2, self.co2 / 1.0)
                atp_oxid = g[3] * 0.145 * min(2.5, z_o2 / 1.5) * min(2.0, self.zone_detritus[z] / 12.0)
                atp_radio = g[4] * 0.110 * min(2.8, zone_rad)
                atp_therm = g[5] * 0.095 * (delta_t / 25.0)
                atp_elec = g[6] * 0.090 * voltage * (1.0 + g[10] * 0.5)

                atp_pred = 0.0
                if g[7] > 0.12:
                    prey_pool = [
                        p for p in living
                        if p.clade_id != c.clade_id and p.zone_biomass[z] > 0.1
                    ]
                    prey_bio = sum(p.zone_biomass[z] * (1.15 - p.genome.genes[10] * 0.65) for p in prey_pool)
                    atp_pred = g[7] * 0.145 * min(2.5, prey_bio / 16.0)
                    if atp_pred > 0 and prey_pool:
                        eaten = bio * atp_pred * 0.35 * dt_myr
                        tot_p = sum(p.zone_biomass[z] for p in prey_pool)
                        for p in prey_pool:
                            p.zone_biomass[z] = max(0.0, p.zone_biomass[z] - eaten * (p.zone_biomass[z] / max(0.1, tot_p)))

                gross_atp = (atp_chemo + atp_photo + atp_oxy + atp_oxid + atp_radio + atp_therm + atp_elec + atp_pred) * t_fit
                net_atp = gross_atp - c.genome.maintenance_cost

                # Chemical fluxes
                flux = bio * dt_myr
                if atp_chemo > 0:
                    self.ch4 += flux * atp_chemo * 0.12
                    self.co2 = max(0.02, self.co2 - flux * atp_chemo * 0.06)
                if atp_oxy > 0:
                    self.co2 = max(0.02, self.co2 - flux * atp_oxy * 0.14)
                    o2_prod_total += flux * atp_oxy * 0.45
                if atp_oxid > 0:
                    o2_cons_total += flux * atp_oxid * 0.20
                    self.co2 += flux * atp_oxid * 0.10
                    self.zone_detritus[z] = max(0.5, self.zone_detritus[z] - flux * atp_oxid * 0.18)

                crowding = max(0.0, 1.0 - (z_tot_bio / z_cap))
                div_rate = (net_atp * crowding if net_atp > 0 else net_atp * 0.60) - o2_tox - rad_stress - zone_pen
                new_bio = max(0.0, bio + bio * div_rate * dt_myr)
                if new_bio < bio:
                    self.zone_detritus[z] += (bio - new_bio) * 0.75
                c.zone_biomass[z] = new_bio

        # Detritus fallout from SKY -> LAND/PHOTIC -> ABYSSAL -> DEEP_VENT
        sky_fall = self.zone_detritus["SKY"] * 0.12 * dt_myr
        self.zone_detritus["SKY"] = max(0.5, self.zone_detritus["SKY"] - sky_fall)
        self.zone_detritus["PHOTIC"] += sky_fall * 0.6
        self.zone_detritus["LAND"] += sky_fall * 0.4

        sunk = self.zone_detritus["PHOTIC"] * 0.08 * dt_myr
        self.zone_detritus["PHOTIC"] = max(1.0, self.zone_detritus["PHOTIC"] - sunk)
        self.zone_detritus["ABYSSAL"] = min(60.0, self.zone_detritus["ABYSSAL"] + sunk * 0.7)
        self.zone_detritus["DEEP_VENT"] = min(50.0, self.zone_detritus["DEEP_VENT"] + sunk * 0.3)

        # 4. Cross-Zone Dispersal, Symbiogenesis & Open-Ended Speciation
        for c in living:
            # Colonial networks equalize biomass smoothly across all occupied zones
            if c.genome.genes[11] > 0.45 and c.genome.genes[6] > 0.30:
                avg_b = c.total_biomass / len(ZONES)
                for z in ZONES:
                    if c.zone_biomass[z] > 0.1:
                        c.zone_biomass[z] += (avg_b - c.zone_biomass[z]) * 0.08 * dt_myr

            disp_rate = (0.010 + c.genome.genes[9] * 0.025) * dt_myr
            for zi in range(len(ZONES) - 1):
                za, zb = ZONES[zi], ZONES[zi + 1]
                if zb == "SKY" and c.genome.genes[9] < 0.25:
                    continue
                if c.zone_biomass[za] > 1.8:
                    flow = c.zone_biomass[za] * disp_rate
                    c.zone_biomass[za] -= flow
                    c.zone_biomass[zb] += flow
                if c.zone_biomass[zb] > 1.8:
                    flow = c.zone_biomass[zb] * disp_rate
                    c.zone_biomass[zb] -= flow
                    c.zone_biomass[za] += flow

            # Symbiogenesis: two distinct specialists fuse into a chimeric clade
            if (
                c.genome.symbiosis is None
                and c.total_biomass > 6.0
                and random.random() < 0.028 * dt_myr
            ):
                pz = c.primary_zone
                partners = [
                    p for p in living
                    if p.clade_id != c.clade_id and p.zone_biomass[pz] > 3.0
                ]
                if partners and len(living) + len(new_clades) < 12:
                    symb = random.choice(partners)
                    tag = "Radio-Core" if symb.genome.genes[4] > 0.3 else ("Photo-Chimera" if symb.genome.genes[1] > 0.3 else "Electro-Symbiont")
                    eg = Genome([max(a, b * 0.85) for a, b in zip(c.genome.genes, symb.genome.genes)], tag)
                    split_zb = {z: c.zone_biomass[z] * 0.25 for z in ZONES}
                    for z in ZONES:
                        c.zone_biomass[z] *= 0.75
                    chimera = self.spawn_clade(c.clade_id, eg, split_zb, c.generation + 1)
                    new_clades.append(chimera)
                    if "symbio" not in self.milestones:
                        self.milestones.add("symbio")
                        self.log(f"{era_t}: SYMBIOGENESIS! #{c.clade_id} + #{symb.clade_id} -> {chimera.name} ({tag})!")

            # Mutation & Speciation
            if c.total_biomass > 5.5 and random.random() < (0.06 * dt_myr):
                mut_g, _ = c.genome.copy_and_mutate(rate=0.085)
                if mut_g.distance(c.anchor_genome) > 0.34 and len(living) + len(new_clades) < 12:
                    split_zb = {z: c.zone_biomass[z] * 0.25 for z in ZONES}
                    for z in ZONES:
                        c.zone_biomass[z] *= 0.75
                    daughter = self.spawn_clade(c.clade_id, mut_g, split_zb, c.generation + 1)
                    new_clades.append(daughter)
                    self.check_innovations(daughter)
                elif mut_g.maintenance_cost <= c.genome.maintenance_cost * 1.18:
                    c.genome = mut_g
                    c.generation += 1

            # Extinction check
            if c.total_biomass < 0.15:
                for z in ZONES:
                    c.zone_biomass[z] = 0.0
                c.extinct_mya = self.mya
                self.log(f"{era_t}: Clade #{c.clade_id} ({c.name}) went extinct.")

        if not self.living_clades:
            seed = self.spawn_clade(None, Genome.primordial(self.temp_c), {"DEEP_VENT": 8.0})
            self.log(f"{era_t}: Extremophile abiogenesis! Deep vents birth #{seed.clade_id} ({seed.name}).")

        # 5. Global Oxygen Sinks & Atmospheric Chemistry
        if o2_prod_total > 0:
            if self.ocean_fe > 0.1:
                rusted = min(self.ocean_fe, o2_prod_total * 16.0)
                self.ocean_fe -= rusted
                o2_prod_total *= 0.07
            self.o2 += o2_prod_total

        self.o2 = max(0.0005, self.o2 - o2_cons_total)

        if self.o2 > 0.08 and self.ch4 > 0.001:
            ox_ch4 = min(self.ch4, self.o2 * self.ch4 * 0.036 * dt_myr)
            self.ch4 -= ox_ch4
            self.co2 += ox_ch4 * 0.5

        if self.o2 > 1.0 and "goe" not in self.milestones:
            self.milestones.add("goe")
            self.log(f"{era_t}: OXYGENATION EVENT! Free O2 transforms atmospheric chemistry.")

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
        era_t = self.era_str()
        if g[4] > 0.36 and "radio" not in self.milestones:
            self.milestones.add("radio")
            self.log(f"{era_t}: #{c.clade_id} evolved Radiotrophy—feeding on ionizing radiation!")
        if g[5] > 0.36 and "thermo" not in self.milestones:
            self.milestones.add("thermo")
            self.log(f"{era_t}: #{c.clade_id} evolved Carnot Thermosynthesis from thermal gradients!")
        if g[6] > 0.36 and "electro" not in self.milestones:
            self.milestones.add("electro")
            self.log(f"{era_t}: #{c.clade_id} evolved Electrotrophic nanowire grids!")
        if g[9] > 0.45 and "sky" not in self.milestones:
            self.milestones.add("sky")
            self.log(f"{era_t}: AEROPLANKTON! #{c.clade_id} inflated gas bladders to colonize SKY!")
        if g[8] < 0.22 and "cryo" not in self.milestones:
            self.milestones.add("cryo")
            self.log(f"{era_t}: #{c.clade_id} evolved cryogenic azotosome membranes!")
        if g[11] > 0.45 and "hive" not in self.milestones:
            self.milestones.add("hive")
            self.log(f"{era_t}: #{c.clade_id} formed a cross-zone colonial superorganism!")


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
    zone_filter = 0     # 0 = ALL, 1..5 = ZONES[0..4]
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
        elif key in (ord("0"), ord("1"), ord("2"), ord("3"), ord("4"), ord("5")):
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
            planet.log(f"{planet.era_str()}: Flood Basalt eruption pumps CO2 & H2!")
        elif key in (ord("a"), ord("A")):
            planet.trigger_asteroid()
        elif key in (ord("g"), ord("G")):
            planet.trigger_flare()
        elif key in (ord("m"), ord("M")):
            living = planet.living_clades
            if living:
                parent = random.choice(living)
                mut_g, _ = parent.genome.copy_and_mutate(rate=0.24)
                split_zb = {z: max(1.0, parent.zone_biomass[z] * 0.25) if parent.zone_biomass[z] > 0.2 else 0.0 for z in ZONES}
                child = planet.spawn_clade(parent.clade_id, mut_g, split_zb, parent.generation + 1)
                planet.check_innovations(child)
                planet.log(f"{planet.era_str()}: Mutation surge -> Clade #{child.clade_id} ({child.name}).")

        if not paused and (now - last_tick) >= (0.25 / speed):
            planet.step(dt_myr=4.0)
            last_tick = now

        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        w = min(98, max(60, max_x - 2))

        def safe_add(y, x, text, attr=0):
            if 0 <= y < max_y - 1 and 0 <= x < max_x - 1:
                stdscr.addstr(y, x, text[: max_x - x - 1], attr)

        phase = planet.solvent_phase
        scol = curses.color_pair(1) if "CRYO" in phase or "ICE" in phase else (curses.color_pair(4) if "STEAM" in phase else curses.color_pair(2))
        tab_lbl = "[1:PLANET] 2:PHYLO" if view_mode == 0 else "1:PLANET [2:PHYLO]"
        header = f" GAIA-SIM v4 | {planet.era_str():>8} | {planet.temp_c:+6.1f}°C | {phase} | {tab_lbl}"
        safe_add(0, 0, header, curses.A_BOLD | scol)
        safe_add(1, 0, "─" * w)

        if view_mode == 0:
            safe_add(2, 1, f"O2 : {planet.o2:6.3f}% [{bar(planet.o2 * 2.8)}]  O3 Shield: {planet.ozone:4.0f}%  Rad Flux: {planet.rad_flux:4.2f}x", curses.color_pair(1))
            safe_add(3, 1, f"CO2: {planet.co2:6.3f}% [{bar(planet.co2 * 2.2)}]  O2 Trend : {sparkline(planet.hist_o2, 22, 0.0, 28.0)}", curses.color_pair(3))
            safe_add(4, 1, f"CH4: {planet.ch4:6.3f}% [{bar(planet.ch4 * 10.0)}]  Temp     : {sparkline(planet.hist_temp, 22, -120.0, 140.0)}", curses.color_pair(5))
            safe_add(5, 0, "─" * w)

            z_short = ["VENT", "ABYS", "PHOT", "LAND", "SKY"]
            z_labels = ["[0:ALL]"] + [
                f"[{i+1}:{z_short[i]} {sum(c.zone_biomass[z] for c in planet.living_clades):4.0f}kg]"
                if zone_filter == i + 1
                else f" {i+1}:{z_short[i]} {sum(c.zone_biomass[z] for c in planet.living_clades):4.0f}kg "
                for i, z in enumerate(ZONES)
            ]
            safe_add(6, 1, " ".join(z_labels), curses.A_BOLD | curses.color_pair(1))
            safe_add(7, 1, "CLADE                     NICHE           HOME       MASS   OPT_T   GEN", curses.A_BOLD)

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
                    curses.color_pair(5) if niche in ("Radiotroph", "Aero-Floater", "Hive-Network")
                    else (curses.color_pair(1) if niche in ("Thermosynth", "Electrotroph")
                          else (curses.color_pair(4) if niche == "Phagocyte" else curses.color_pair(2)))
                )
                sym_tag = "*" if c.genome.symbiosis else " "
                line = f"{sym_tag}{c.name:<24} {niche:<14} {home:<9} {mass:6.1f}  {c.genome.opt_temp:+5.0f}°C  G{c.generation}"
                safe_add(row, 1, line, col)
                row += 1

            safe_add(row, 0, "─" * w)
            row += 1
            safe_add(row, 1, "CHRONICLE (* = Chimeric Symbiote)", curses.A_BOLD)
            row += 1
            for ev in reversed(planet.events):
                if row >= max_y - 2:
                    break
                safe_add(row, 2, f"• {ev}")
                row += 1

        else:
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
                    status = f"{kid.total_biomass:4.0f}kg" if kid.extinct_mya is None else f"†{int(abs(kid.extinct_mya))}"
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
                sym = sc.genome.symbiosis or "Single-Core"
                born_era = "MYA" if sc.born_mya >= 0 else "MYF"
                safe_add(2, split_x, f"GENOME: {sc.name} ({sym})", curses.A_BOLD | curses.color_pair(1))
                z_str = " ".join(f"{z[:4]}:{sc.zone_biomass[z]:.0f}" for z in ZONES)
                safe_add(3, split_x, f"Born:{int(abs(sc.born_mya))}{born_era} | Opt:{sc.genome.opt_temp:+.0f}°C | {z_str}")
                for gi, gname in enumerate(GENE_NAMES):
                    val = sc.genome.genes[gi]
                    g_bar = "█" * int(val * 14) + "░" * (14 - int(val * 14))
                    safe_add(5 + gi, split_x, f"{gname:<14} [{g_bar}] {val:.2f}")

        status_txt = "PAUSE" if paused else f"{speed}x"
        controls = f" [Spc]{status_txt} [Tab]View [0-5]Zone [+/-]Spd [M]Mut [V]Volc [A]Ast [G]Flare [R]Rst [Q]Quit "
        safe_add(max_y - 1, 0, controls, curses.A_REVERSE)
        stdscr.refresh()
        time.sleep(0.04)


if __name__ == "__main__":
    curses.wrapper(main)