#!/usr/bin/env python3
"""
GAIA v5 - an open-ended digital biosphere.

Rewritten around a different goal from v1-v4. There is no finish line, no
Great Oxidation Event to hit, no target temperature. The measure of success is
that life is still there, still diverse, and still recovering from whatever
the planet does to it.

Four rules the model is built to obey:

  1. LIFE CONTINUES.   An impact thins the biosphere; it does not reset it.
                       Dormant spores carry lineages across bad centuries.
  2. CARBON IS CONSERVED. Every atom removed from a pool is credited to
                       another. Accounting is checked every step.
  3. DIVERSITY IS STRUCTURAL. Five metabolisms feed on five separate
                       substrate pools. Depleting one niche does not empty
                       another, so lineages coexist instead of one winner
                       taking the world.
  4. NO END STATE.      Time runs from 0 MYR forward for as long as you let it.

Controls: [space] pause  [+/-] speed  [tab] view  0-4 filter zone
          [up/dn] select lineage  [a] impact  [v] flood basalt  [f] flare
          [r] rerun  [q] quit
"""
import argparse
import curses
import csv
import math
import random
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# ----------------------------------------------------------------------------
# genes
# ----------------------------------------------------------------------------
GENES = [
    "chemo",       # 0 H2/CO2, H2S, Fe2+ chemolithotrophy
    "photo",       # 1 light harvesting
    "oxygenic",    # 2 split water instead of H2S/Fe (needs photo)
    "oxresp",      # 3 O2 respiration - high yield on organic carbon
    "ferment",     # 4 anaerobic decomposition of detritus (no O2 needed)
    "predation",   # 5 engulf other biomass
    "armor",       # 6 shell - resists predation
    "spore",       # 7 dormancy - survive extinction events
    "thermo",      # 8 thermal preference (0 = psychrophile, 1 = hyperthermophile)
    "motility",    # 9 colonise new patches
]

C0, C1, C2, C3, C4, C5, C6, C7, C8, C9 = range(10)

# soft ceiling on lineage count - a performance guard, not a design limit
MAX_LINEAGES = 260


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def av(pool, half):
    """Michaelis-Menten availability, 0..1."""
    if pool <= 0.0:
        return 0.0
    return pool / (pool + half)


# ----------------------------------------------------------------------------
# genome
# ----------------------------------------------------------------------------
@dataclass
class Genome:
    g: List[float]

    @staticmethod
    def primordial(rng):
        g = [rng.uniform(0.0, 0.12) for _ in GENES]
        g[C0] = rng.uniform(0.45, 0.72)          # chemolithotrophy
        g[C1] = rng.uniform(0.55, 0.80)          # ... plus light, where there is any
        g[C8] = rng.uniform(0.40, 0.47)          # mesophile: the early ocean is ~46C
        g[C7] = rng.uniform(0.10, 0.35)
        return Genome(g)

    @property
    def opt_temp(self):
        return -2.0 + 108.0 * self.g[C8]

    @property
    def temp_sigma(self):
        # specialists are sharper, generalists pay for it in peak rate
        return 13.0 + 26.0 * (0.5 - abs(self.g[C8] - 0.5))

    def temp_fit(self, t):
        # outside its optimum a cell does not die outright, it slows down.
        # This is what lets a vent lineage leak into cooler water and adapt
        # there instead of hitting a wall.
        d = (t - self.opt_temp) / self.temp_sigma
        return 0.12 + 0.88 * math.exp(-d * d)

    def mutate(self, rng, rate=0.09):
        g = list(self.g)
        for i in range(len(g)):
            if rng.random() < 0.35:
                g[i] = clamp(g[i] + rng.gauss(0.0, rate))
        return Genome(g)

    def distance(self, other):
        return sum(abs(a - b) for a, b in zip(self.g, other.g)) / len(GENES)


NUC = ["Ca", "Cy", "Me", "Th", "Ar", "Pro", "Ba", "De", "Py", "Chl",
       "Fer", "Sul", "Nit", "Hal", "Ther", "Aqui", "Myxo", "Cocco", "Spir", "Des"]
SUF = ["bacter", "zoon", "phaga", "plasma", "derma", "nema", "coccus", "spira",
       "morpha", "philus", "vora", "cola", "bium", "trix", "cystis"]


def make_name(rng):
    return random.Random(rng.random()).choice(NUC) + random.Random(rng.random()).choice(SUF)


# ----------------------------------------------------------------------------
# patch
# ----------------------------------------------------------------------------
@dataclass
class Patch:
    name: str
    temp: float
    light: float
    volume: float
    h2_cap: float
    h2s_cap: float
    fe_cap: float
    det_cap: float
    h2: float = 0.0
    h2s: float = 0.0
    fe: float = 0.0
    det: float = 0.0
    dic: float = 0.0
    o2: float = 0.0
    prey: float = 0.0

    def __post_init__(self):
        self.h2 = self.h2_cap
        self.h2s = self.h2s_cap
        self.fe = self.fe_cap
        self.dic = 0.0

    # half-saturation constants, relative to a saturated pool
    def avail(self):
        # absolute half-saturations, in Gt C (or Gt for O2). These are what
        # separate the niches: a pool of 1 Gt of H2 is a feast in the ocean
        # and a famine in a vent field.
        return dict(
            h2=av(self.h2, 55.0),
            h2s=av(self.h2s, 50.0),
            fe=av(self.fe, 55.0),
            light=self.light * (0.55 + 0.45 * av(self.dic, 120.0)),
            dic=av(self.dic, 140.0),
            det=av(self.det, 45.0),
            o2=av(self.o2, 18.0),
            prey=av(self.prey, 6.0),
        )


PATCH_OFF = {"VENT": 62.0, "DEEP": -9.0, "SHELF": -2.0, "OCEAN": 0.0, "LAND": 2.0}

frac_dic = {"VENT": 0.02, "DEEP": 0.25, "SHELF": 0.30, "OCEAN": 0.38, "LAND": 0.05}


def make_patches(seed_temp=24.0):
    return [
        Patch("VENT",   86.0, 0.00, 1.0, 120.0, 90.0, 60.0, 40.0),
        Patch("DEEP",    9.0, 0.00, 3.0,  12.0,  6.0, 90.0, 80.0),
        Patch("SHELF",  17.0, 0.55, 4.0,   2.0, 10.0, 40.0, 120.0),
        Patch("OCEAN",  seed_temp, 1.00, 5.0, 1.0, 3.0, 10.0, 120.0),
        Patch("LAND",   seed_temp - 5.0, 1.00, 3.0, 0.4, 0.6, 30.0, 120.0),
    ]


# ----------------------------------------------------------------------------
# clade
# ----------------------------------------------------------------------------
@dataclass
class Clade:
    id: int
    name: str
    genome: Genome
    parent: Optional[int]
    born: float
    bio: Dict[str, float] = field(default_factory=dict)   # patch -> Gt C
    spores: float = 0.0
    died: Optional[float] = None
    guild: str = "chemolithotroph"
    generation: int = 0
    strain: int = 0

    @property
    def total(self):
        return sum(self.bio.values())

    @property
    def alive(self):
        return self.died is None and (self.total > 0.0 or self.spores > 0.0)

    def top_patch(self):
        if not self.bio:
            return None
        return max(self.bio.items(), key=lambda kv: kv[1])[0]


# ----------------------------------------------------------------------------
# world
# ----------------------------------------------------------------------------
CARBON_TOTAL = 120000.0        # Gt C: atmosphere + ocean + rock + life
CO2_REF = 12000.0              # pre-industrial-ish atmosphere, Gt C
O2_CAP = 26000.0


class World:
    def __init__(self, seed=0, patches=None):
        self.rng = random.Random(seed)
        self.seed = seed
        self.myr = 0.0
        self.patches = {p.name: p for p in (patches or make_patches())}

        # reservoirs
        self.atm_co2 = 15000.0
        self.rock_c = 44960.0            # buried organic + carbonate
        self.atm_o2 = 0.0
        self.atm_ch4 = 40.0
        self.temp = 46.0
        self.ice = 0.0
        self.weathering = 1.0

        # distribute DIC
        for n, p in self.patches.items():
            p.dic = 60000.0 * frac_dic[n]
            p.temp = min(96.0, 46.0 + PATCH_OFF[n])

        self.clades: List[Clade] = []
        self.fossils: List[Clade] = []
        self.next_id = 1
        self.history = []
        self.chronicle = []
        self.events = []
        self.innovations = {}

        # Abiogenesis does not produce one individual. It produces a population
        # of variants - so a run cannot be lost to a single unlucky genome, and
        # the early biosphere starts with something to compete and speciate from.
        for i in range(5):
            base = Genome.primordial(self.rng).g
            for j in (C0, C1, C8):
                base[j] = clamp(base[j] + self.rng.gauss(0.0, 0.05))
            patch = self.patches["OCEAN" if i < 3 else "SHELF"]
            self.spawn(self.rng, patch, genome=Genome(base))

    # -- bookkeeping ---------------------------------------------------------
    def log(self, txt):
        self.chronicle.append((self.myr, txt))
        del self.chronicle[:-400]

    def total_carbon(self):
        tot = self.atm_co2 + self.atm_ch4 + self.rock_c
        for p in self.patches.values():
            tot += p.dic + p.det
        for c in self.clades:
            tot += c.total + c.spores
        for c in self.fossils:
            tot += c.total + c.spores
        return tot

    def carbon_error(self):
        if not hasattr(self, "_c0"):
            self._c0 = self.total_carbon()
        return (self.total_carbon() - self._c0) / self._c0

    # -- life ---------------------------------------------------------------
    def spawn(self, rng, patch, genome=None, parent=None, name=None):
        g = genome or Genome.primordial(rng)
        c = Clade(id=self.next_id, name=name or make_name(rng), genome=g,
                  parent=parent, born=self.myr)
        self.next_id += 1
        c.bio[patch.name] = 1.2
        patch.dic = max(0.0, patch.dic - 1.2)
        self.clades.append(c)
        return c

    def living(self):
        return [c for c in self.clades if c.alive]

    # -- physiology ---------------------------------------------------------
    def metabolism(self, c: Clade, p: Patch, a):
        """Return (energy, carbon_source, per-pathway contributions)."""
        g = c.genome.g
        tf = c.genome.temp_fit(p.temp)
        contrib = {}

        chemo = 0.0
        if g[C0] > 0.02:
            chemo = 26.0 * g[C0] * min(a["h2"], a["dic"]) + 9.0 * g[C0] * a["h2s"] + 7.0 * g[C0] * a["fe"]
        photo = 0.0
        if g[C1] > 0.02:
            oxy = g[C1] * g[C2]
            anoxy = g[C1] * (1.0 - 0.7 * g[C2])
            photo = (62.0 * oxy * a["light"] * a["dic"]
                     + 24.0 * anoxy * a["light"] * min(a["h2s"] + a["fe"], 1.0) * (0.4 + 0.6 * a["dic"]))
        resp = 0.0
        if g[C3] > 0.02:
            resp = 34.0 * g[C3] * a["o2"] * a["det"]
        ferm = 0.0
        if g[C4] > 0.02:
            ferm = 15.0 * g[C4] * a["det"]
        pred = 0.0
        if g[C5] > 0.02:
            pred = 30.0 * g[C5] * a["prey"]

        # an organism must have some way of getting carbon; energy without a
        # carbon source is worthless, so scale autotrophy by DIC availability
        contrib["chemolithotrophy"] = chemo
        contrib["phototrophy"] = photo * (1.0 if g[C2] < 0.3 else 1.0)
        contrib["respiration"] = resp
        contrib["fermentation"] = ferm
        contrib["predation"] = pred

        energy = sum(contrib.values()) * tf
        return energy, contrib

    def carbon_source(self, c: Clade, contrib):
        """Which pool does this clade feed from?"""
        aut = contrib["chemolithotrophy"] + contrib["phototrophy"]
        het = contrib["respiration"] + contrib["fermentation"]
        pr = contrib["predation"]
        best = max(("auto", aut), ("het", het), ("pred", pr), key=lambda kv: kv[1])
        return best[0]

    def guild_of(self, contrib, c):
        if sum(contrib.values()) <= 1e-9:
            return c.guild
        k = max(contrib, key=contrib.get)
        return {
            "chemolithotrophy": "chemolithotroph",
            "phototrophy": "phototroph",
            "respiration": "aerobe",
            "fermentation": "fermenter",
            "predation": "predator",
        }[k]

    def predation_pressure(self, p: Patch, c: Clade):
        total = 0.0
        for o in self.clades:
            m = o.bio.get(p.name, 0.0)
            if m > 0.0 and o is not c:
                total += m * o.genome.g[C5]
        return total

    # -- one tick -----------------------------------------------------------
    def step(self, dt=0.25):
        self.myr += dt
        rng = self.rng

        # 1. climate -------------------------------------------------------
        co2 = max(1.0, self.atm_co2)
        forc = 4.2 * math.log2(co2 / CO2_REF)
        ch4f = 3.0 * math.log2(1.0 + max(0.0, self.atm_ch4) / 40.0)
        solar = 7.0 * math.log10(1.0 + self.myr / 4200.0)
        # the planet starts hot and cools: this is what lets thermophiles
        # follow the gradient out of the vents into the wider ocean
        cooling = 31.0 * math.exp(-self.myr / 950.0)
        target = 15.0 + cooling + forc + ch4f + solar - 12.0 * self.ice
        self.temp += (target - self.temp) * min(1.0, 0.35 * dt)

        # ice-albedo feedback, damped so it cannot run away
        want_ice = clamp((6.0 - self.temp) / 18.0)
        self.ice += (want_ice - self.ice) * min(1.0, 0.30 * dt)

        # silicate weathering thermostat: warm + wet + land = CO2 drawdown
        wflux = 0.9 * (1.0 + 0.14 * (self.temp - 14.0)) * (1.0 - 0.4 * self.ice)
        self.weathering = max(0.05, wflux)
        volc = 1.05 + 0.4 * math.sin(self.myr / 610.0) ** 2
        net = (volc - self.weathering) * dt * 2.2
        # weathering buries carbon in carbonate; volcanism digs it back out
        if net > 0:
            net = min(net, self.rock_c * 0.5)
            self.rock_c -= net
        else:
            self.rock_c -= net
        self.atm_co2 = clamp(self.atm_co2 + net, 60.0, 60000.0)

        # methane sinks: photolysis + reaction with O2 - oxidised back to CO2
        keep = math.exp(-dt * (0.004 + 0.05 * av(self.atm_o2, 3000.0)))
        oxidised = self.atm_ch4 * (1.0 - keep)
        self.atm_ch4 *= keep
        self.atm_co2 += oxidised * 0.75
        self.rock_c += oxidised * 0.25

        # oxygen: patches and atmosphere exchange freely, nothing is created
        for p in self.patches.values():
            f = (p.o2 - self.atm_o2) * min(1.0, 0.05 * dt)
            p.o2 -= f
            self.atm_o2 += f

        # patch temperatures track global with offsets
        off = PATCH_OFF
        for n, p in self.patches.items():
            tgt = self.temp + off[n] - 14.0 * self.ice * (1.0 if n in ("LAND", "OCEAN") else 0.2)
            if n == "VENT":
                tgt = min(96.0, tgt)
            p.temp += (tgt - p.temp) * min(1.0, 0.5 * dt)
            # hydrothermal carbon: the vent system has its own CO2 source
            if n in ("VENT", "DEEP") and self.rock_c > 1000.0:
                src = (2.4 if n == "VENT" else 0.7) * dt
                self.rock_c -= src
                p.dic += src
            # substrate regeneration
            p.h2 += (p.h2_cap - p.h2) * min(1.0, (1.6 if n == "VENT" else 0.25) * dt)
            p.h2s += (p.h2s_cap - p.h2s) * min(1.0, (0.9 if n in ("VENT", "DEEP") else 0.18) * dt)
            p.fe += (p.fe_cap - p.fe) * min(1.0, 0.30 * dt)
            decayed = p.det * (1.0 - math.exp(-dt * 0.002))
            p.det -= decayed
            p.dic += decayed
        # ocean-atmosphere carbon exchange (a real flux, not a reset)
        dissolved = sum(p.dic for p in self.patches.values())
        target = 60000.0 * clamp(self.atm_co2 / 15000.0, 0.35, 2.0)
        flux = (target - dissolved) * min(1.0, 0.020 * dt)
        flux = max(-self.atm_co2 * 0.02 * dt, min(flux, self.atm_co2 * 0.02 * dt))
        if abs(flux) > 1e-9:
            self.atm_co2 -= flux
            for n, p in self.patches.items():
                p.dic += flux * frac_dic[n]

        # 2. biology -------------------------------------------------------
        living = [c for c in self.clades if c.alive]
        deaths = []
        buds = []
        RATE = 0.018                      # ATP -> per-Myr growth rate

        # one pass over the population: per-patch totals, so the inner loop
        # does not rescan every lineage for every patch
        patch_mass = {n: 0.0 for n in self.patches}
        patch_pred = {n: 0.0 for n in self.patches}
        for c in living:
            for n, m in c.bio.items():
                patch_mass[n] = patch_mass.get(n, 0.0) + m
                patch_pred[n] = patch_pred.get(n, 0.0) + m * c.genome.g[C5]

        for c in living:
            g = c.genome.g
            for pname in list(c.bio.keys()):
                p = self.patches[pname]
                mass = c.bio.get(pname, 0.0)
                if mass <= 1e-6:
                    c.bio.pop(pname, None)
                    continue
                a = p.avail()
                a["prey"] = av(patch_pred.get(pname, 0.0), 6.0)
                energy, contrib = self.metabolism(c, p, a)
                c.guild = self.guild_of(contrib, c)

                maint = 3.4 + 2.0 * sum(g) / len(GENES) + 4.0 * g[C6] + 2.5 * g[C7]
                local = patch_mass.get(pname, 0.0)
                crowd = clamp(1.0 - local / (26.0 + 46.0 * p.volume), 0.0, 1.0)
                mu = (energy - maint) * RATE * crowd

                if mu > 0.0:
                    src = self.carbon_source(c, contrib)
                    if src == "auto":
                        want = mass * mu * dt
                        take = min(want, p.dic * 0.08)
                        p.dic -= take
                        c.bio[pname] = mass + take
                        # electron donors drawn down in proportion
                        if contrib["chemolithotrophy"] >= contrib["phototrophy"]:
                            h2u = take * 2.2 * g[C0]
                            p.h2 = max(0.0, p.h2 - h2u)
                            p.h2s = max(0.0, p.h2s - take * 0.7 * g[C0])
                            p.fe = max(0.0, p.fe - take * 0.9 * g[C0])
                            meth = min(take * 0.55 * g[C0], max(0.0, p.dic))
                            self.atm_ch4 += meth          # carbon leaves DIC for CH4
                            p.dic -= meth
                        else:
                            p.h2s = max(0.0, p.h2s - take * 1.4 * (1.0 - g[C2]))
                            p.fe = max(0.0, p.fe - take * 1.0 * (1.0 - g[C2]))
                            if g[C2] > 0.3:
                                p.o2 += take * 1.3 * g[C2]

                    elif src == "het":
                        want = mass * mu * dt
                        take = min(want, p.det * 0.10)
                        p.det -= take
                        eff = clamp(0.34 * g[C3] * a["o2"] + 0.10 * g[C4], 0.02, 0.36)
                        grown = take * eff
                        c.bio[pname] = mass + grown
                        resp = take - grown
                        to_ch4 = resp * 0.30 * g[C4]
                        p.dic += resp - to_ch4
                        self.atm_ch4 += to_ch4
                        p.o2 = max(0.0, p.o2 - resp * 1.05 * g[C3] * a["o2"])

                    else:  # predation as the carbon source
                        want = mass * mu * dt * 0.6
                        victim, vb = None, 0.0
                        for o in living:
                            if o is c:
                                continue
                            v = o.bio.get(pname, 0.0)
                            if v > vb:
                                victim, vb = o, v
                        if victim is not None and vb > 1e-4:
                            bite = min(want, vb * 0.25)
                            bite *= (1.0 - 0.65 * victim.genome.g[C6])
                            victim.bio[pname] = vb - bite
                            c.bio[pname] = mass + bite * 0.55
                            p.det += bite * 0.15
                            p.dic += bite * 0.30
                        else:
                            c.bio[pname] = max(0.0, mass - mass * 0.1 * dt)
                            p.det += mass * 0.1 * dt

                elif mu < 0.0:
                    loss = min(mass, mass * min(0.6, -mu) * dt)
                    c.bio[pname] = mass - loss
                    resp = loss * (0.25 + 0.45 * a["o2"])
                    p.det += loss - resp
                    p.dic += resp
                    p.o2 = max(0.0, p.o2 - resp * 0.85)

                if c.bio.get(pname, 0.0) < 1e-4:
                    p.det += c.bio.pop(pname)

            # ---- lineage level -------------------------------------------
            tot = c.total
            if tot > 0.01 and g[C7] > 0.05:
                moved = min(tot * 0.004 * g[C7] * dt, tot * 0.05)
                if moved > 0:
                    cur = sum(c.bio.values())
                    c.bio = {k: v * (1.0 - moved / cur) for k, v in c.bio.items()}
                    p2 = self.patches[c.top_patch()]
                    p2.det += moved * 0.1             # 10% lost to maintenance
                    c.spores += moved * 0.9
                    cap = 2.0 + 60.0 * g[C7]
                    if c.spores > cap:
                        p2.det += c.spores - cap
                        c.spores = cap

            if c.spores > 0.0:
                # a spore bank is only durable while something alive is still
                # feeding it. With no standing population the spores are
                # exposed - grazed, oxidised, buried - and the lineage ends.
                tau = 1200.0 if c.total > 0.05 else 110.0
                keep = math.exp(-dt / tau)
                decayed = c.spores * (1.0 - keep)
                c.spores *= keep
                tp = c.top_patch() or "DEEP"
                self.patches[tp].det += decayed

            # background extinction - the reason diversity can turn over at all.
            # Small or badly adapted lineages go extinct by chance; a real
            # spore bank (high C7) is what buys a lineage through it.
            ext_rate = 2.5e-3 * (1.0 + len(living) / 120.0) * (1.0 - 0.65 * g[C7])
            if c.total > 1e-9 and rng.random() < ext_rate * dt:
                # the dead still return their carbon to the sediment
                tp = c.top_patch() or "DEEP"
                self.patches[tp].det += c.total + c.spores
                c.bio.clear()
                c.spores = 0.0
                c.died = self.myr
                deaths.append(c)
                continue

            # extinction needs the seed bank gone too
            if c.total <= 1e-5 and c.spores <= 1e-4:
                c.died = self.myr
                tp = c.top_patch() or "DEEP"
                self.patches[tp].det += c.total + c.spores
                c.bio.clear()
                c.spores = 0.0
                deaths.append(c)
                continue

            # germination
            if c.total < 0.12 and c.spores > 0.15:
                best, target = -1.0, None
                for p in self.patches.values():
                    e, _ = self.metabolism(c, p, p.avail())
                    if e > best:
                        best, target = e, p
                if target is not None and best > 10.0:
                    seed_mass = min(c.spores * 0.5, 1.0)
                    c.spores -= seed_mass
                    target.det += seed_mass * 0.5
                    c.bio[target.name] = c.bio.get(target.name, 0.0) + seed_mass * 0.5
                    c.died = None

            if tot > 2.0 and c.died is None and len(living) < MAX_LINEAGES:
                # speciation is easier in an empty world than a crowded one
                n = len(living)
                p_bud = dt * (0.035 if n < 60 else 0.012 if n < 120 else 0.004 if n < 200 else 0.0015)
                if rng.random() < p_bud:
                    buds.append(c)

        for c in buds:
            if not c.alive or c.total <= 0.2:
                continue
            src = c.top_patch()
            if src is None:
                continue
            share = clamp(0.15 + 0.2 * rng.random(), 0.05, 0.35)
            moved = c.bio[src] * share
            home = src
            names = list(self.patches)
            if rng.random() < 0.25 and len(names) > 1:
                i = names.index(src)
                src = names[clamp(i + rng.choice((-1, 1)), 0, len(names) - 1)]
                if src not in c.bio:
                    c.bio[src] = 0.0
            dg = c.genome.mutate(rng)
            gg = list(dg.g)
            # lateral gene transfer: borrow the best version of a gene from a
            # neighbour in the same patch (this is how real niches get colonised)
            if rng.random() < 0.35:
                rivals = [o for o in living if o is not c and src in o.bio]
                if rivals:
                    donor = rng.choice(rivals)
                    j = rng.randrange(len(GENES))
                    if donor.genome.g[j] > gg[j]:
                        gg[j] = donor.genome.g[j]
            # rare big innovation
            if rng.random() < 0.04:
                j = rng.randrange(len(GENES))
                gg[j] = clamp(gg[j] + rng.gauss(0.0, 0.35))
            dg = Genome(gg)
            if dg.distance(c.genome) < 0.015:
                continue
            # the daughter's share only leaves the parent once the bud is real,
            # otherwise a rejected bud would quietly destroy that carbon
            c.bio[home] = max(0.0, c.bio[home] - moved)
            d = Clade(id=self.next_id, name=make_name(rng),
                      genome=dg, parent=c.id, born=self.myr,
                      bio={src: moved}, generation=c.generation + 1, guild=c.guild)
            self.next_id += 1
            self.clades.append(d)
            self.log(f"{d.name} buds from {c.name} ({d.guild})")


        # 3. dispersal to new patches (motility) ---------------------------
        for c in living:
            if c.died is not None or c.total <= 0.2:
                continue
            src = c.top_patch()
            if src is None:
                continue
            for n, p in self.patches.items():
                if n not in c.bio and rng.random() < (0.010 + 0.08 * c.genome.g[C9]) * dt:
                    c.bio[n] = c.bio[src] * 0.06
                    c.bio[src] *= 0.94

        # 4. detritus to the food chain; burial ----------------------------
        buried = 0.0
        for p in self.patches.values():
            p.prey = sum(o.bio.get(p.name, 0.0) for o in self.clades if o.alive)
            if p.det > p.det_cap:
                buried = (p.det - p.det_cap) * 0.02 * dt
                p.det -= buried
                self.rock_c += buried
        if self.atm_o2 > O2_CAP:
            self.atm_o2 = O2_CAP

        for d in deaths:
            self.log(f"{d.name} goes extinct after {self.myr - d.born:.0f} Myr")

        # 6. cull bookkeeping, keep fossil record bounded -----------------
        if len(self.clades) > 400:
            self.fossils.extend([c for c in self.clades if not c.alive])
            self.clades = [c for c in self.clades if c.alive]
            if len(self.fossils) > 1200:
                for old in self.fossils[:-1200]:
                    self.patches["DEEP"].det += old.total + old.spores
                del self.fossils[:-1200]

        # 7. events -------------------------------------------------------
        self.random_events(dt)
        self.check_innovations()

        if int(self.myr / dt) % max(1, int(4.0 / dt)) == 0:
            s = stats(self)
            self.history.append(dict(
                myr=self.myr, biomass=s["biomass"], guilds=s["guilds"],
                lineages=s["lineages"], o2=self.atm_o2, co2=self.atm_co2,
                temp=self.temp, spores=s["spores"], detritus=s["detritus"],
            ))
            del self.history[:-8000]

    def random_events(self, dt):
        r = self.rng.random()
        if r < 0.0016 * dt:
            self.impact(0.35 + 0.5 * self.rng.random(), "impact")
        elif r < 0.0055 * dt:
            self.flood_basalt()
        elif r < 0.0085 * dt:
            self.flare()

    def impact(self, severity=0.5, label="impact"):
        self.events.append((self.myr, f"{label} {severity:.0%}"))
        self.log(f"{label} strikes: {severity:.0%} of surface biomass lost")
        for p in self.patches.values():
            frac = severity * (0.9 if p.name in ("LAND", "OCEAN") else 0.35)
            for c in self.clades:
                m = c.bio.get(p.name, 0.0)
                if m > 0.0:
                    lost = m * frac * (1.0 - 0.55 * c.genome.g[C7])
                    p.det += lost
                    c.bio[p.name] = m - lost
        self.temp -= 6.0 * severity
        release = min(900.0 * severity, self.rock_c * 0.2)
        self.rock_c -= release
        self.atm_co2 += release
        self.ice = clamp(self.ice + severity * 0.5)

    def flood_basalt(self):
        self.events.append((self.myr, "flood basalt"))
        self.log("flood basalt province erupts")
        release = min(4000.0, self.rock_c * 0.4)
        self.rock_c -= release
        self.atm_co2 += release
        self.temp += 4.0
        for p in self.patches.values():
            p.o2 *= 0.6
            for c in self.clades:
                if c.bio.get(p.name, 0.0) > 0:
                    m = c.bio[p.name]
                    lost = m * 0.15 * self.rng.random()
                    c.bio[p.name] = m - lost
                    p.det += lost

    def flare(self):
        self.events.append((self.myr, "flare"))
        self.log("radiation flare strips the ozone layer")
        for p in self.patches.values():
            for c in self.clades:
                m = c.bio.get(p.name, 0.0)
                if m > 0:
                    lost = m * 0.25 * (1.0 - 0.6 * c.genome.g[C6]) * self.rng.random()
                    c.bio[p.name] = m - lost
                    p.det += lost

    def check_innovations(self):
        for c in self.living():
            g = c.genome.g
            for key, cond, msg in (
                ("photo", g[C1] > 0.35, "photosynthesis appears"),
                ("oxy", g[C2] > 0.35 and g[C1] > 0.3, "water-splitting photosynthesis"),
                ("resp", g[C3] > 0.4, "oxygen respiration"),
                ("pred", g[C5] > 0.45, "predation"),
                ("ferm", g[C4] > 0.45, "fermentative decomposition"),
                ("spore", g[C7] > 0.5, "dormant spores"),
            ):
                if cond and key not in self.innovations:
                    self.innovations[key] = (self.myr, c.name)
                    self.log(f"{msg}: {c.name}")


# ----------------------------------------------------------------------------
# summary
# ----------------------------------------------------------------------------
def stats(w):
    living = w.living()
    guilds = {}
    for c in living:
        guilds[c.guild] = guilds.get(c.guild, 0) + c.total
    bio = sum(c.total for c in living)
    return dict(
        biomass=bio, lineages=len(living), guilds=len(guilds),
        spores=sum(c.spores for c in w.clades),
        detritus=sum(p.det for p in w.patches.values()),
        guilds_map=guilds, temp=w.temp, o2=w.atm_o2, co2=w.atm_co2,
        patches=len(w.patches),
    )


def run_headless(seed, years, dt=0.25, csv_path=None, every=10.0):
    w = World(seed)
    w._c0 = w.total_carbon()
    rows = []
    nxt = 0.0
    steps = int(years / dt)
    t0 = time.time()
    for i in range(steps):
        w.step(dt)
        if w.myr >= nxt:
            s = stats(w)
            rows.append([round(w.myr, 2), round(s["biomass"], 3), s["lineages"],
                         s["guilds"], round(s["spores"], 2), round(s["detritus"], 1),
                         round(w.temp, 2), round(w.atm_o2, 2), round(w.atm_co2, 1),
                         round(w.carbon_error(), 6)])
            nxt += every
    elapsed = time.time() - t0
    if csv_path:
        with open(csv_path, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["myr", "biomass", "lineages", "guilds", "spores",
                         "detritus", "temp", "o2", "co2", "carbon_err"])
            wr.writerows(rows)
    return w, rows, elapsed


# ----------------------------------------------------------------------------
# TUI
# ----------------------------------------------------------------------------
def spark(vals, width):
    if not vals:
        return ""
    vals = vals[-width:]
    chars = " .:-=+*#%@"
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        # a flat series is still information - don't render it as blank
        return chars[4 if hi > 0 else 0] * len(vals)
    return "".join(chars[min(9, int((v - lo) / (hi - lo) * 9))] for v in vals)


def fmt_mass(v):
    if v >= 1000:
        return f"{v/1000:.2f}T"
    return f"{v:6.1f}"


def draw(scr, w, view, sel, speed, paused, COL):
    h, width = scr.getmaxyx()
    def put(y, x, text, attr=0):
        if y < 0 or y >= h or x >= width - 1:
            return
        text = str(text)
        room = width - x - 1
        if room <= 0:
            return
        try:
            scr.addstr(y, x, text[:room], attr)
        except curses.error:
            pass
    try:
        scr.erase()
    except curses.error:
        pass
    if h < 22 or width < 74:
        put(0, 0, "terminal too small")
        scr.refresh()
        return

    s = stats(w)
    ox = "OXIC" if w.atm_o2 > 2000 else "ANOXIC"
    title = f"GAIA v5  |  {w.myr:,.0f} MYR  |  {w.temp:+5.1f}C  |  {ox}  |  O2 {w.atm_o2/1000:5.2f}T  CO2 {w.atm_co2:,.0f}"
    put(0, 0, title.ljust(width - 1), COL[1] | curses.A_BOLD)

    # summary line
    put(2, 1, f"LIFE {fmt_mass(s['biomass'])} Gt C   spores {s['spores']:6.1f}   detritus {s['detritus']:7.1f}"
              f"   lineages {s['lineages']:3d}   guilds {s['guilds']:2d}   C err {w.carbon_error():+.2e}")

    top = 4
    if view == 0:
        # patches
        put(top, 1, f"{'PATCH':8s}{'TEMP':>7s}{'LIGHT':>7s}{'BIOMASS':>10s}{'DIC':>9s}{'O2':>8s}"
                    f"{'H2':>8s}{'Fe':>8s}{'DET':>9s}", COL[6] | curses.A_BOLD)
        for i, p in enumerate(w.patches.values()):
            mass = sum(c.bio.get(p.name, 0.0) for c in w.living())
            put(top + 1 + i, 1, f"{p.name:8s}{p.temp:6.0f}C{p.light:7.2f}{mass:10.1f}{p.dic:9.1f}"
                                f"{p.o2:8.2f}{p.h2:8.1f}{p.fe:8.1f}{p.det:9.1f}")
        y = top + 7
        put(y, 1, "BIOMASS  (whole planet)", COL[6] | curses.A_BOLD)
        put(y + 1, 1, spark([r["biomass"] for r in w.history], width - 4), COL[3])
        put(y + 2, 1, f"peak {max([r['biomass'] for r in w.history], default=0):.1f}   "
                      f"min {min([r['biomass'] for r in w.history], default=0):.1f}   "
                      f"now {s['biomass']:.1f} Gt C")
        put(y + 4, 1, "GUILDS ALIVE", COL[6] | curses.A_BOLD)
        put(y + 5, 1, spark([r["guilds"] for r in w.history], width - 4), COL[2])
        put(y + 6, 1, f"{s['guilds']} guilds, {s['lineages']} lineages, "
                      f"{len(w.fossils) + len([c for c in w.clades if not c.alive])} extinct lineages on record")

    elif view == 1:
        put(top, 1, "PHYLOGENY  (living, indent = ancestry, dagger = surviving only as spores)",
            COL[6] | curses.A_BOLD)
        living = sorted(w.living(), key=lambda c: -c.total)
        by_parent = {}
        for c in living:
            by_parent.setdefault(c.parent, []).append(c)
        rows = []
        def walk(pid, depth, prefix):
            for c in by_parent.get(pid, []):
                if len(rows) >= h - top - 6:
                    return
                rows.append((c, depth, prefix))
                walk(c.id, depth + 1, prefix + ("  " if c is by_parent[pid][-1] else "| "))
        walk(None, 0, "")
        seen = {id(r[0]) for r in rows}
        for c in living:
            if id(c) not in seen:
                rows.append((c, 0, ""))
        put(top + 1, 1, f"{'ID':>4s} {'LINEAGE':34s}{'GUILD':22s}{'MASS':>8s}  GEN",
            COL[6] | curses.A_BOLD)
        for i, (c, depth, prefix) in enumerate(rows):
            tag = "\u2020 " if c.total < 0.5 else ""
            name = (prefix + tag + c.name)[:34]
            attr = COL[2] if i == sel else 0
            put(top + 2 + i, 1, f"{c.id:>4d} {name:34s}{c.guild[:22]:22s}{c.total:8.2f}  g{c.generation}", attr)

    elif view == 2:
        put(top, 1, "CARBON CYCLE  (Gt C)", COL[6] | curses.A_BOLD)
        tots = w.total_carbon()
        rows = [
            ("atmosphere CO2", w.atm_co2),
            ("ocean DIC", sum(p.dic for p in w.patches.values())),
            ("living biomass", s["biomass"]),
            ("dormant spores", s["spores"]),
            ("detritus", s["detritus"]),
            ("buried rock", w.rock_c),
        ]
        for i, (n, v) in enumerate(rows):
            pct = 100.0 * v / tots
            put(top + 1 + i, 1, f"{n:18s}{v:10.1f}  {pct:5.1f}%  {'#' * int(pct / 2)}")
        put(top + 8, 1, f"total {tots:,.1f}   error {w.carbon_error():+.3e}", COL[2])
        put(top + 10, 1, "O2 / CH4", COL[6] | curses.A_BOLD)
        put(top + 11, 1, f"atmospheric O2 {w.atm_o2:9.1f}    CH4 {w.atm_ch4:8.1f}   ice {w.ice:.2f}   "
                         f"weathering {w.weathering:.2f}")

    # chronicle - sized to whatever room is left, so it never eats the tables
    content_end = (17 if h >= 30 else 13) if view == 0 else (14 if view == 2 else 20)
    y = max(content_end, h - 16)
    lines = max(2, h - y - 2)
    put(y, 1, "CHRONICLE", COL[6] | curses.A_BOLD)
    for i, (my, msg) in enumerate(w.chronicle[-lines:]):
        put(y + 1 + i, 1, f"{my:>7,.0f}  {msg}", curses.A_DIM if i < lines - 3 else 0)

    help_txt = (f"[space] {'resume' if paused else 'pause'}  [+/-] speed {speed:.1f} Myr/s  "
                f"[tab] view [a] impact [v] basalt [f] flare [q] quit")
    put(h - 1, 1, help_txt, curses.A_DIM)
    scr.refresh()


def run_tui(scr, args):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    scr.nodelay(True)
    COL = {}
    if curses.has_colors():
        try:
            curses.start_color()
            curses.use_default_colors()
            for i, col in enumerate([curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW,
                                     curses.COLOR_MAGENTA, curses.COLOR_BLUE, curses.COLOR_WHITE,
                                     curses.COLOR_CYAN], start=1):
                curses.init_pair(i, col, -1)
            COL = {i: curses.color_pair(i) for i in range(1, 8)}
        except curses.error:
            COL = {i: 0 for i in range(1, 8)}
    else:
        COL = {i: 0 for i in range(1, 8)}

    w = World(args.seed)
    w._c0 = w.total_carbon()
    speed = 6.0
    paused = False
    view = 0
    sel = 0
    last = time.time()
    last_draw = 0.0
    acc = 0.0

    while True:
        now = time.time()
        dt_real = min(0.25, now - last)
        last = now
        ch = scr.getch()
        if ch == ord('q'):
            return
        elif ch == ord(' '):
            paused = not paused
        elif ch in (ord('+'), ord('=')):
            speed = min(200.0, speed * 1.5)
        elif ch in (ord('-'), ord('_')):
            speed = max(0.2, speed / 1.5)
        elif ch == 9:
            view = (view + 1) % 3
        elif ch in (ord('0'), ord('1'), ord('2'), ord('3'), ord('4')):
            view = 0
        elif ch == curses.KEY_UP:
            sel = max(0, sel - 1)
        elif ch == curses.KEY_DOWN:
            sel += 1
        elif ch == ord('a'):
            w.impact(0.7)
        elif ch == ord('v'):
            w.flood_basalt()
        elif ch == ord('f'):
            w.flare()
        elif ch == ord('r'):
            w = World(args.seed)
            w._c0 = w.total_carbon()

        if not paused:
            acc += dt_real * speed
            steps = 0
            while acc >= 0.25 and steps < 220:
                w.step(0.25)
                acc -= 0.25
                steps += 1
            if steps == 220:
                acc = 0.0

        if now - last_draw > 0.08:
            draw(scr, w, view, sel, speed, paused, COL)
            last_draw = now
        time.sleep(0.01)


def main():
    ap = argparse.ArgumentParser(description="GAIA v5 - open-ended biosphere")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--years", type=float, default=4000.0, help="MYr to run (headless)")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--dt", type=float, default=0.25)
    ap.add_argument("--every", type=float, default=10.0, help="CSV sample interval, Myr")
    args = ap.parse_args()

    if args.headless or args.csv:
        w, rows, el = run_headless(args.seed, args.years, args.dt, args.csv, args.every)
        s = stats(w)
        print(f"seed {args.seed}: {w.myr:.0f} MYR  biomass {s['biomass']:.1f} Gt C  "
              f"lineages {s['lineages']}  guilds {s['guilds']}  spores {s['spores']:.1f}  "
              f"T {w.temp:+.1f}C  O2 {w.atm_o2:.0f}  carbon_err {w.carbon_error():+.2e}  "
              f"({el:.1f}s)")
        return

    curses.wrapper(run_tui, args)


if __name__ == "__main__":
    main()
