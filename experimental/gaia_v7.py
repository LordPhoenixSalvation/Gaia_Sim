#!/usr/bin/env python3
"""
GAIA v5 - an open-ended digital biosphere.

Rewritten around a different goal from v1-v4. There is no finish line, no
Great Oxidation Event to hit, no target temperature. The measure of success is
that life is still there, still diverse, and still recovering from whatever
the planet does to it.

Four rules the model is built to obey:

  1. LIFE CONTINUES, BUT NOT NECESSARILY AS WHAT IT WAS.
                       An impact thins the biosphere rather than resetting it,
                       and dormant spores carry lineages across bad centuries.
                       Those spores can be destroyed, and what germinates from
                       a damaged bank is simpler than what went in. Biomass
                       comes back in a few tens of Myr; complexity can take
                       hundreds, and sometimes never returns to its old peak.
  2. CARBON IS CONSERVED. Every atom removed from a pool is credited to
                       another. Accounting is checked every step.
  3. DIVERSITY IS STRUCTURAL. Five metabolisms feed on five separate
                       substrate pools. Depleting one niche does not empty
                       another, so lineages coexist instead of one winner
                       taking the world.
  4. CATASTROPHE COSTS STRUCTURE, NOT JUST LIFE.  A lineage reduced by most
                       of its numbers cannot keep a genome's worth of
                       adaptations; the survivors regress toward the
                       ancestral form and have to re-derive them.
  5. NO END STATE.      Time runs from 0 MYR forward for as long as you let it.

Controls: [space] pause  [+/-] speed  [tab] cycle view  1/2/3 jump to view
          [up/dn] select lineage  [a] impact  [v] flood basalt  [f] flare
          [r] rerun  [q] quit.  Run with --ascii on a terminal that cannot
          draw box characters or 256 colours.
"""
import argparse
import hashlib
import json
import os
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
    "motility",    # 9 swim vs. settle: dispersal, grazing, an O2-gated tax
    "rigidity",    # 10 cell wall / carapace: abiotic tolerance, slow breeding
    "plasticity",  # 11 hold two expression states and switch between them
]

C0, C1, C2, C3, C4, C5, C6, C7, C8, C9, C10, C11 = range(12)

# The maintenance term divides by this, not by len(GENES). A gene added to the
# genome must not silently make every organism on the planet more expensive to
# run - that would move biomass, complexity and extinction rates with no
# ecological cause behind it. New genes pay for themselves explicitly, below.
BASE_GENE_N = 10.0
CORE_GENES = range(10)

# soft ceiling on lineage count - a performance guard, not a design limit
MAX_LINEAGES = 260

# How catastrophe turns into lost structure. A lineage reduced below a viable
# population loses fidelity; lost fidelity is then expressed as a genome that
# relaxes toward the ancestral form, at EROSION_RATE while it fades and back
# toward intact at 1/REPAIR_TAU while the lineage is healthy and growing.
EROSION_RATE = 0.008
REPAIR_TAU = 90.0
BOTTLENECK_SOFT = 0.5     # a lineage must lose this fraction before it counts
BOTTLENECK_SPAN = 0.4     # ... and this much more to be stripped completely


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
        # drawn for the ten core genes only: a twelfth uniform() here would
        # shift the core stream and change every world ever made from a seed
        g = [rng.uniform(0.0, 0.12) for _ in CORE_GENES]
        g += [0.0, 0.0]
        g[C0] = rng.uniform(0.45, 0.72)          # chemolithotrophy
        g[C1] = rng.uniform(0.55, 0.80)          # ... plus light, where there is any
        g[C8] = rng.uniform(0.40, 0.47)          # mesophile: the early ocean is ~46C
        g[C7] = rng.uniform(0.10, 0.35)
        # The new axes are set, not drawn: drawing for them here would shift the
        # core stream and change every world ever generated from a given seed.
        g[C10] = 0.08
        g[C11] = 0.0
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

    def mutate(self, rng, rate=0.09, trait_rng=None):
        g = list(self.g)
        # the ten original genes, drawn exactly as before from the core stream
        for i in CORE_GENES:
            if rng.random() < 0.35:
                g[i] = clamp(g[i] + rng.gauss(0.0, rate))
        # the new axes draw from their own stream, so they cannot move it
        tr = trait_rng or rng
        for i in (C10, C11):
            if tr.random() < 0.35:
                g[i] = clamp(g[i] + tr.gauss(0.0, rate))
        return Genome(g)

    def eroded(self, rng, amount, baseline, rate=0.16):
        """Fidelity lost. Genes relax back toward the ancestral form.

        This is the only way complexity can go down. A lineage that sheds
        fidelity does not die - it becomes something simpler, and has to
        re-derive its specialisations by ordinary mutation from there.
        """
        g = list(self.g)
        for i in range(len(g)):
            pull = amount * rate * (1.0 + rng.random())
            g[i] = clamp(g[i] + (baseline[i] - g[i]) * clamp(pull))
        return Genome(g)

    def distance(self, other):
        """Genetic distance, measured on the ten core genes.

        The divisor is pinned, and the Phase B axes are excluded, so that adding
        a gene cannot silently change what counts as a new species. Speciation
        should move when the ecology moves, not when the data structure grows.
        """
        return sum(abs(self.g[j] - other.g[j]) for j in CORE_GENES) / BASE_GENE_N

    # -- morphology ---------------------------------------------------------
    # A genome is a set of metabolic numbers, not a body plan. This projects
    # those numbers into a body: deterministic, so a lineage looks the same in
    # every run, every save and on every machine, and related genomes look
    # related. No RNG is involved - the hash is of the gene values only, so
    # nothing here can move the world's dice.
    def morph_seed(self):
        key = ",".join(f"{v:.6f}" for v in self.g).encode()
        return int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big")

    def morphology(self):
        g = self.g
        h = self.morph_seed()

        def unit(shift, span):
            # splitmix-ish fold of the hash: cheap, stable, well spread
            x = (h >> shift) & 0xFFFFFFFF
            x ^= x >> 16
            x = (x * 0x7FEB352D) & 0xFFFFFFFF
            x ^= x >> 15
            return (x % 10007) / 10006.0 * span

        complexity = sum(g) / len(GENES)
        size = clamp(0.15 + 1.7 * complexity + 0.25 * unit(0, 1.0), 0.0, 1.0)
        # radial when sessile, bilateral once it can swim
        symmetry = 1 if g[C9] < 0.30 else 2
        segments = 2 + int(8 * g[C9] * unit(8, 1.0))
        appendages = 0 if g[C9] < 0.22 else 1 + int(7 * g[C9])
        append_len = clamp(g[C9] * (0.4 + 0.9 * unit(16, 1.0)), 0.0, 1.0)
        plating = clamp(0.75 * g[C6] + 0.25 * unit(24, 1.0), 0.0, 1.0)
        outline = clamp(0.55 * g[C6] + 0.45 * unit(32, 1.0), 0.0, 1.0)
        casing = clamp(0.15 + 0.85 * g[C7], 0.0, 1.0)       # dormancy form
        # colour is a readout of metabolism, so a planet can be read by eye
        hue = (0.28 * g[C0] + 0.06 * g[C1] + 0.50 * g[C2]
               + 0.58 * g[C3] + 0.09 * g[C5])
        hue = (hue + 0.12 * unit(40, 1.0)) % 1.0
        sat = clamp(0.30 + 0.55 * (1.0 - abs(g[C8] - 0.5) * 2.0) + 0.15 * unit(48, 1.0), 0.0, 1.0)
        val = clamp(0.45 + 0.5 * complexity + 0.2 * unit(56, 1.0), 0.0, 1.0)
        opacity = clamp(0.55 + 0.45 * g[C6], 0.0, 1.0)
        return dict(size=size, symmetry=symmetry, segments=segments,
                    appendages=appendages, append_len=append_len,
                    plating=plating, outline=outline, casing=casing,
                    hue=hue, sat=sat, val=val, opacity=opacity,
                    seed=h & 0xFFFF)

    def morph_vector(self):
        m = self.morphology()
        return [m["size"], m["symmetry"] / 2.0, m["segments"] / 9.0,
                m["appendages"] / 7.0, m["append_len"], m["plating"],
                m["outline"], m["casing"], m["hue"], m["sat"],
                m["val"], m["opacity"]]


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
    fidelity: float = 1.0       # genetic integrity of the spore bank, 0..1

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


def _clade_from(raw, legacy=False):
    g = list(raw["g"])
    if legacy:                     # v6 saves carry the ten core genes only
        g += [0.0] * (len(GENES) - len(g))
    c = Clade(id=raw["id"], name=raw["name"], genome=Genome(g),
              parent=raw["parent"], born=raw["born"], bio=dict(raw["bio"]),
              spores=raw["spores"], died=raw["died"], guild=raw["guild"],
              generation=raw["generation"], strain=raw["strain"],
              fidelity=raw["fidelity"])
    return c


# ----------------------------------------------------------------------------
# world
# ----------------------------------------------------------------------------
CARBON_TOTAL = 120000.0        # Gt C: atmosphere + ocean + rock + life
CO2_REF = 12000.0              # pre-industrial-ish atmosphere, Gt C
O2_CAP = 26000.0


class World:
    def __init__(self, seed=0, patches=None, cme=True):
        # The core stream. Every draw that existed before v6 still comes from
        # here, in the same order, so an old seed replays the same world.
        self.rng = random.Random(seed)
        # All new draws live on their own streams, derived from the seed. Adding
        # a feature that needs a die-roll can then never shift the sequence of
        # anything that already existed.
        self.rng_shock = random.Random(f"gaia:{seed}:shock")
        self.rng_morph = random.Random(f"gaia:{seed}:morph")
        # the new trait axes have their own stream, for the same reason
        self.rng_trait = random.Random(f"gaia:{seed}:trait")
        self.seed = seed
        self.cme_enabled = cme
        # Phase B axes. Off means: mutate the genes, but give them no effect,
        # which reproduces a v6 world exactly.
        self.axes_enabled = True
        # radiation window: a CME raises the *magnitude* of mutation for a
        # while. It must not raise the *probability* of a gene mutating, because
        # that changes how many gauss() draws a budding makes and would move
        # every downstream roll in the core stream.
        self.mut_boost = 1.0
        self.mut_boost_until = 0.0
        self.ozone = 0.0
        # what the player did, distinct from what the world did
        self.session: List[dict] = []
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
        # permanent, tiny genealogy: id -> (parent, name, guild, born, died).
        # Kept even after a lineage is culled, so the phylogeny view can show
        # the branches that led to the survivors rather than a flat list.
        self.genealogy = {}
        self.next_id = 1
        self.history = []
        # the highest complexity the biosphere has ever reached. Complexity is
        # shown against this rather than against the theoretical maximum,
        # because what matters is what this world built and then lost.
        self.peak_complexity = 0.0
        self.chronicle = []
        self.events = []
        self.innovations = {}
        self.n_extinct = 0
        self.genesis: List[float] = [0.06] * len(GENES)

        # Abiogenesis does not produce one individual. It produces a population
        # of variants - so a run cannot be lost to a single unlucky genome, and
        # the early biosphere starts with something to compete and speciate from.
        for i in range(5):
            base = Genome.primordial(self.rng).g
            for j in (C0, C1, C8):
                base[j] = clamp(base[j] + self.rng.gauss(0.0, 0.05))
            patch = self.patches["OCEAN" if i < 3 else "SHELF"]
            self.spawn(self.rng, patch, genome=Genome(base))

        # the ancestral form, against which derived complexity is measured
        self.genesis = [sum(c.genome.g[k] for c in self.clades) / len(self.clades)
                        for k in range(len(GENES))]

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

    # -- persistence ---------------------------------------------------------
    # A save is the whole world: reservoirs, patches, every lineage and its
    # spores, the genealogy, and the exact state of all three random streams.
    # Restoring the streams matters more than anything else - without them a
    # loaded world diverges from the one that was saved within a few steps, and
    # a save file becomes a lie about the planet it describes.
    SAVE_VERSION = 7
    READS_VERSIONS = (6, 7)

    @staticmethod
    def _rng_state(r):
        v, internal, gauss = r.getstate()
        return dict(v=v, internal=list(internal), gauss=gauss)

    @staticmethod
    def _set_rng_state(r, d):
        r.setstate((d["v"], tuple(d["internal"]), d["gauss"]))

    def to_dict(self):
        return dict(
            version=self.SAVE_VERSION, seed=self.seed, myr=round(self.myr, 4),
            reservoirs=dict(atm_co2=self.atm_co2, rock_c=self.rock_c,
                            atm_o2=self.atm_o2, atm_ch4=self.atm_ch4,
                            temp=self.temp, ice=self.ice,
                            weathering=self.weathering),
            c0=getattr(self, "_c0", None),
            cme=dict(enabled=self.cme_enabled, boost=self.mut_boost,
                     until=self.mut_boost_until, ozone=self.ozone),
            patches=[dict(name=p.name, temp=p.temp, light=p.light,
                          volume=p.volume, h2_cap=p.h2_cap, h2s_cap=p.h2s_cap,
                          fe_cap=p.fe_cap, det_cap=p.det_cap, h2=p.h2,
                          h2s=p.h2s, fe=p.fe, det=p.det, dic=p.dic,
                          o2=p.o2, prey=p.prey)
                     for p in self.patches.values()],
            clades=[dict(id=c.id, name=c.name, g=c.genome.g, parent=c.parent,
                         born=c.born, bio=c.bio, spores=c.spores, died=c.died,
                         guild=c.guild, generation=c.generation,
                         strain=c.strain, fidelity=c.fidelity)
                    for c in self.clades],
            fossils=[dict(id=c.id, name=c.name, g=c.genome.g, parent=c.parent,
                          born=c.born, bio=c.bio, spores=c.spores, died=c.died,
                          guild=c.guild, generation=c.generation,
                          strain=c.strain, fidelity=c.fidelity)
                     for c in self.fossils],
            genealogy={str(k): v for k, v in self.genealogy.items()},
            next_id=self.next_id, peak_complexity=self.peak_complexity,
            genesis=self.genesis, innovations=self.innovations,
            n_extinct=self.n_extinct,
            chronicle=[[round(t, 2), x] for t, x in self.chronicle],
            events=[[round(t, 2), x] for t, x in self.events],
            history=self.history[-4000:],
            session=self.session,
            axes=self.axes_enabled,
            rng=dict(core=self._rng_state(self.rng),
                     shock=self._rng_state(self.rng_shock),
                     morph=self._rng_state(self.rng_morph),
                     trait=self._rng_state(self.rng_trait)),
        )

    def save(self, path):
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.to_dict(), f, separators=(",", ":"))
        os.replace(tmp, path)          # never leave a half-written save
        self.note("saved", os.path.basename(path))
        return path

    @classmethod
    def load(cls, path):
        with open(path) as f:
            d = json.load(f)
        if d.get("version") not in cls.READS_VERSIONS:
            raise SystemExit(f"{path}: save is version {d.get('version')}, "
                             f"this build reads {cls.SAVE_VERSION}")
        legacy = d.get("version") == 6   # 10-gene clades, no axes
        patches = [Patch(p["name"], p["temp"], p["light"], p["volume"],
                         p["h2_cap"], p["h2s_cap"], p["fe_cap"], p["det_cap"])
                   for p in d["patches"]]
        w = cls(d["seed"], patches=patches, cme=d["cme"]["enabled"])
        # __init__ does its own abiogenesis and redistributes DIC, so every
        # pool has to be put back from the save *after* construction. Patch's
        # __post_init__ also refills pools from capacity, hence restoring here
        # rather than before.
        for patch, raw in zip(w.patches.values(), d["patches"]):
            for k in ("h2", "h2s", "fe", "det", "dic", "o2", "prey", "temp",
                      "light", "volume", "h2_cap", "h2s_cap", "fe_cap", "det_cap"):
                setattr(patch, k, raw[k])
        w.clades = []
        w.fossils = []
        for raw in d["clades"]:
            w.clades.append(_clade_from(raw, legacy=legacy))
        for raw in d["fossils"]:
            w.fossils.append(_clade_from(raw, legacy=legacy))
        r = d["reservoirs"]
        w.atm_co2, w.rock_c, w.atm_o2 = r["atm_co2"], r["rock_c"], r["atm_o2"]
        w.atm_ch4, w.temp, w.ice = r["atm_ch4"], r["temp"], r["ice"]
        w.weathering = r["weathering"]
        w.myr = d["myr"]
        w._c0 = d["c0"] if d["c0"] is not None else w.total_carbon()
        w.mut_boost = d["cme"]["boost"]
        w.mut_boost_until = d["cme"]["until"]
        w.ozone = d["cme"]["ozone"]
        w.genealogy = {int(k): tuple(v) for k, v in d["genealogy"].items()}
        w.next_id = d["next_id"]
        w.peak_complexity = d["peak_complexity"]
        w.genesis = list(d["genesis"])
        if legacy:
            w.genesis += [0.06] * (len(GENES) - len(w.genesis))
        w.innovations = d["innovations"]
        w.n_extinct = d["n_extinct"]
        w.chronicle = [(t, x) for t, x in d["chronicle"]]
        w.events = [(t, x) for t, x in d["events"]]
        w.history = d["history"]
        w.session = d["session"]
        cls._set_rng_state(w.rng, d["rng"]["core"])
        cls._set_rng_state(w.rng_shock, d["rng"]["shock"])
        cls._set_rng_state(w.rng_morph, d["rng"]["morph"])
        if "trait" in d["rng"]:      # v6 saves predate the trait stream
            cls._set_rng_state(w.rng_trait, d["rng"]["trait"])
        w.axes_enabled = d.get("axes", not legacy)
        return w

    def journal(self, path):
        """Write what happened as a readable record - the player's log."""
        with open(path, "w") as f:
            f.write(f"# Gaia journal - seed {self.seed}\n\n")
            f.write(f"Position: {self.myr:,.0f} Myr\n\n")
            what = {}
            for t, x in self.events:
                what[round(t, 2)] = x
            f.write("## Player actions\n\n")
            if not self.session:
                f.write("_none yet_\n")
            for a in self.session:
                f.write(f"- **{a['myr']:,.0f} Myr** - {a['action']}"
                        + (f" ({a['detail']})" if a["detail"] else "")
                        + f" - biomass {a['biomass']:,.1f} Gt C, "
                          f"{a['lineages']} lineages\n")
            f.write("\n## Events\n\n")
            if not self.events:
                f.write("_none yet_\n")
            for t, x in self.events:
                f.write(f"- **{t:,.0f} Myr** - {x}\n")
            f.write("\n## Chronicle (last 120)\n\n")
            for t, x in self.chronicle[-120:]:
                f.write(f"- {t:,.0f} Myr - {x}\n")
            f.write("\n## Lineages alive at save\n\n")
            f.write("| id | name | guild | born | Gt C | spores | fidelity | genome |\n")
            f.write("|---|---|---|---|---|---|---|---|\n")
            for c in sorted(self.living(), key=lambda c: -c.total):
                f.write(f"| {c.id} | {c.name} | {c.guild} | {c.born:,.0f} | "
                        f"{c.total:.2f} | {c.spores:.2f} | {c.fidelity:.2f} | "
                        + ",".join(f"{v:.3f}" for v in c.genome.g) + " |\n")
        return path

    # -- complexity ---------------------------------------------------------
    # a gene counts as a capability once it is actually expressed, not merely
    # non-zero. C8 is a temperature optimum, not a function, so it is excluded.
    CAPS = (C0, C1, C2, C3, C4, C5, C6, C7, C9, C10, C11)
    CAP_NAME = {C0: "chemo", C1: "photo", C2: "oxygenic", C3: "O2 resp",
                C4: "ferment", C5: "predation", C6: "armour", C7: "spores",
                C9: "motility", C10: "rigidity", C11: "plasticity"}
    CAP_EXPRESSED = 0.25

    def capabilities(self, c):
        caps = self.CAPS
        if not self.axes_enabled:
            caps = tuple(j for j in caps if j <= C9)
        return [j for j in caps if c.genome.g[j] > self.CAP_EXPRESSED]

    def complexity(self, c):
        """How many distinct things a lineage can do.

        One means a bare chemolithotroph. Each capability is a separate
        adaptation that had to be found and maintained - which is why this can
        be lost in a catastrophe and has to be re-derived afterwards, and why
        plain genetic drift cannot inflate it.
        """
        return float(len(self.capabilities(c)))

    def max_complexity(self):
        return float(len(self.CAPS) if self.axes_enabled else len(self.CAPS) - 2)

    def biocomplexity(self):
        """Biomass-weighted mean complexity: what the world has actually built."""
        tot = 0.0
        acc = 0.0
        for c in self.living():
            m = c.total
            if m <= 0.0:
                continue
            tot += m
            acc += m * self.complexity(c)
        return acc / tot if tot > 0.0 else 0.0

    def mean_fidelity(self):
        L = self.living()
        return sum(c.fidelity for c in L) / len(L) if L else 0.0

    def _damage_spores(self, rng, frac, fidelity_hit, weight=None):
        """Damage the seed bank itself.

        Spores are the reason a lineage survives a catastrophe, so they are
        the thing a catastrophe has to be able to take away. Carbon in a
        destroyed spore goes to the sediment - it does not vanish.
        """
        for c in self.clades:
            if c.spores <= 0.0:
                continue
            if weight is None:
                w = 1.0
            else:
                tot = sum(c.bio.values())
                if tot > 1e-9:
                    w = sum(m * weight.get(n, 0.0) for n, m in c.bio.items()) / tot
                else:
                    w = weight.get(c.top_patch() or "DEEP", 0.25)
            if w <= 0.0:
                continue
            lost = c.spores * min(1.0, frac * w)
            c.spores -= lost
            tp = c.top_patch() or "DEEP"
            self.patches[tp].det += lost
            c.fidelity = clamp(c.fidelity - fidelity_hit * w)

    # -- life ---------------------------------------------------------------
    def spawn(self, rng, patch, genome=None, parent=None, name=None):
        g = genome or Genome.primordial(rng)
        c = Clade(id=self.next_id, name=name or make_name(rng), genome=g,
                  parent=parent, born=self.myr)
        self.next_id += 1
        c.bio[patch.name] = 1.2
        patch.dic = max(0.0, patch.dic - 1.2)
        self.clades.append(c)
        self.genealogy[c.id] = (parent, c.name, c.guild, c.born, None)
        return c

    def living(self):
        return [c for c in self.clades if c.alive]

    # -- physiology ---------------------------------------------------------
    def expressed(self, c: Clade, p: Patch, a):
        """The genome as actually expressed in this patch.

        A plastic lineage runs two states: its standing genome, and a
        stress/crisis form tuned to where it happens to be. Nothing is stored -
        the form is a function of the patch, so it switches as conditions swing,
        and the standing genome pays maintenance for the ability to switch.
        """
        g = c.genome.g
        if not self.axes_enabled or g[C11] <= 0.02:
            return g
        k = 0.5 * g[C11]
        e = list(g)
        # thermal expression: the optimum drifts toward the local temperature
        want = clamp((p.temp + 2.0) / 108.0, 0.0, 1.0)
        e[C8] = g[C8] + (want - g[C8]) * k
        # a plastic cell also rebalances its redox machinery, which is what
        # lets it sit in a mat in the light and in the sediment in the dark
        if a["o2"] > 0.35:
            e[C2] = g[C2] + (0.85 - g[C2]) * k * 0.6
            e[C3] = g[C3] + (0.85 - g[C3]) * k * 0.6
        else:
            e[C4] = g[C4] + (clamp(g[C1] + g[C0], 0.0, 1.0) - g[C4]) * k * 0.5
        return e

    def metabolism(self, c: Clade, p: Patch, a, g=None):
        """Return (energy, carbon_source, per-pathway contributions)."""
        g = g if g is not None else c.genome.g
        tf = c.genome.temp_fit(p.temp)
        if self.axes_enabled:
            # temperature tolerance is a joint property of the expressed optimum
            d = (p.temp - (-2.0 + 108.0 * g[C8])) / c.genome.temp_sigma
            tf = 0.12 + 0.88 * math.exp(-d * d)
        axes = self.axes_enabled
        # a settled cell does better on dissolved substrate in the benthos;
        # a swimmer cannot hold station in a vent field as cheaply
        if axes:
            benthic = p.name in ("VENT", "DEEP", "SHELF")
            sess = 1.0 + (0.55 * (1.0 - g[C9]) if benthic else 0.15 * (1.0 - g[C9]))
        else:
            sess = 1.0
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
            if axes:
                # active grazing needs a swimmer and a usable oxidant: a
                # sessile cell can only filter what lands on it, and a big
                # rigid armour makes hunting impossible
                pred *= (0.45 + 1.0 * g[C9])
                pred *= 0.30 + 0.70 * clamp(a["o2"] / 0.45, 0.0, 1.0)
                pred *= (1.0 - 0.45 * g[C10])

        # an organism must have some way of getting carbon; energy without a
        # carbon source is worthless, so scale autotrophy by DIC availability
        if axes:
            chemo *= sess
            photo *= sess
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

    def toughness(self, c: Clade):
        """How much of an abiotic shock a rigid wall absorbs.

        Armour (C6) is about being eaten. Rigidity (C10) is about the
        environment: heat, UV, desiccation, burial. Keeping the two on separate
        jobs is deliberate - otherwise one of them wins and the other becomes
        vestigial filler in every genome.
        """
        if not self.axes_enabled:
            return 1.0
        return 1.0 - 0.5 * c.genome.g[C10]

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
                # grazing is on *living* biomass, not on a score of who else
                # has a predation gene: a patch full of phototrophs is a
                # resource whether or not anyone has evolved to eat it yet
                if self.axes_enabled:
                    a["prey"] = av(max(0.0, patch_mass.get(pname, 0.0) - mass), 26.0)
                else:
                    a["prey"] = av(patch_pred.get(pname, 0.0), 6.0)
                ge = self.expressed(c, p, a)
                energy, contrib = self.metabolism(c, p, a, ge)
                c.guild = self.guild_of(contrib, c)

                # the divisor is pinned, so the three new genes do not tax the
                # planet. Each pays for itself explicitly instead.
                maint = 3.4 + 2.0 * sum(g[i] for i in CORE_GENES) / BASE_GENE_N \
                    + 4.0 * g[C6] + 2.5 * g[C7]
                if self.axes_enabled:
                    # swimming costs energy, and more of it without an oxidant
                    maint += 1.8 * g[C9] * (0.35 + 0.65 * clamp(a["o2"] / 0.45, 0.0, 1.0))
                    maint += 0.9 * g[C10]          # a wall is expensive to build
                    maint += 1.6 * g[C11]          # so is two ways of being
                local = patch_mass.get(pname, 0.0)
                crowd = clamp(1.0 - local / (26.0 + 46.0 * p.volume), 0.0, 1.0)
                mu = (energy - maint) * RATE * crowd
                if self.axes_enabled:
                    # a rigid wall slows reproduction: fewer, better-protected cells
                    mu *= (1.0 - 0.30 * g[C10])

                if mu > 0.0:
                    src = self.carbon_source(c, contrib)
                    if src == "auto":
                        want = mass * mu * dt
                        take = min(want, p.dic * 0.08)
                        p.dic -= take
                        c.bio[pname] = mass + take
                        # electron donors drawn down in proportion
                        if contrib["chemolithotrophy"] >= contrib["phototrophy"]:
                            h2u = take * 2.2 * ge[C0]
                            p.h2 = max(0.0, p.h2 - h2u)
                            p.h2s = max(0.0, p.h2s - take * 0.7 * ge[C0])
                            p.fe = max(0.0, p.fe - take * 0.9 * ge[C0])
                            meth = min(take * 0.55 * ge[C0], max(0.0, p.dic))
                            self.atm_ch4 += meth          # carbon leaves DIC for CH4
                            p.dic -= meth
                        else:
                            p.h2s = max(0.0, p.h2s - take * 1.4 * (1.0 - ge[C2]))
                            p.fe = max(0.0, p.fe - take * 1.0 * (1.0 - ge[C2]))
                            if ge[C2] > 0.3:
                                p.o2 += take * 1.3 * ge[C2]

                    elif src == "het":
                        want = mass * mu * dt
                        take = min(want, p.det * 0.10)
                        p.det -= take
                        eff = clamp(0.34 * ge[C3] * a["o2"] + 0.10 * ge[C4], 0.02, 0.36)
                        grown = take * eff
                        c.bio[pname] = mass + grown
                        resp = take - grown
                        to_ch4 = resp * 0.30 * ge[C4]
                        p.dic += resp - to_ch4
                        self.atm_ch4 += to_ch4
                        p.o2 = max(0.0, p.o2 - resp * 1.05 * ge[C3] * a["o2"])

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
                            if self.axes_enabled:
                                # armour resists being eaten; rigidity resists
                                # the environment, and only slows the eater
                                bite *= (1.0 - 0.30 * victim.genome.g[C10])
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

            # ---- migration -----------------------------------------------
            # motility is not just a colonisation die-roll: a swimmer can leave a
            # crowded patch for a neighbour. Biomass is moved, never created or
            # destroyed, so the 120,000 Gt C invariant is untouched.
            if self.axes_enabled and g[C9] > 0.25:
                tot = c.total
                if tot > 0.5:
                    names = list(self.patches)
                    src = max(c.bio, key=lambda n: c.bio[n] / (26.0 + 46.0 * self.patches[n].volume))
                    i = names.index(src)
                    mass = c.bio.get(src, 0.0)
                    room = 1.0 - (patch_mass.get(src, 0.0) /
                                  (26.0 + 46.0 * self.patches[src].volume))
                    if room < 0.45 and mass > 0.05:
                        step_ = 0.0045 * g[C9] * dt * (0.45 - room) * 2.0
                        move = min(mass * step_, mass * 0.05)
                        if move > 1e-4:
                            nbrs = [names[j] for j in (i - 1, i + 1)
                                    if 0 <= j < len(names)]
                            dst = min(nbrs, key=lambda n: patch_mass.get(n, 0.0) /
                                      (26.0 + 46.0 * self.patches[n].volume))
                            c.bio[src] = mass - move
                            c.bio[dst] = c.bio.get(dst, 0.0) + move
                            patch_mass[src] = patch_mass.get(src, 0.0) - move
                            patch_mass[dst] = patch_mass.get(dst, 0.0) + move

            # damage degrades the standing genome as well as the seed bank.
            # A population under sustained stress cannot hold on to everything
            # it had built; only a healthy, growing lineage repairs in full.
            if c.fidelity < 0.995:
                rate = EROSION_RATE * (1.0 - c.fidelity) * dt
                g = list(c.genome.g)
                for j in range(len(g)):
                    g[j] = clamp(g[j] + (self.genesis[j] - g[j]) * rate)
                c.genome = Genome(g)

            # a living, growing population repairs its own genome. Damage is
            # only permanent if the lineage has to sit it out in the bank.
            if c.total > 0.5:
                c.fidelity = clamp(c.fidelity + (1.0 - c.fidelity) * dt / REPAIR_TAU)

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
                # DNA in a dormant bank does not sit still. With nothing
                # alive repairing it, the lineage comes back less intact.
                if c.total <= 0.05:
                    c.fidelity = clamp(c.fidelity * math.exp(-dt / 900.0))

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
                self.n_extinct += 1
                deaths.append(c)
                continue

            # extinction needs the seed bank gone too
            if c.total <= 1e-5 and c.spores <= 1e-4:
                tp = c.top_patch() or "DEEP"
                self.patches[tp].det += c.total + c.spores
                c.bio.clear()
                c.spores = 0.0
                c.died = self.myr
                self.n_extinct += 1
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
                    # coming back from the seed bank is not free. A damaged
                    # bank germinates a simpler cell - the lineage continues,
                    # but as less than it was, and must re-derive the rest.
                    if c.fidelity < 0.995:
                        c.genome = c.genome.eroded(self.rng, 1.0 - c.fidelity,
                                                   self.genesis)
                        c.guild = self.guild_of(
                            self.metabolism(c, target, target.avail())[1], c)
                        self.log(f"{c.name} germinates from a damaged spore bank")
                        c.fidelity = 1.0
                    seed_mass = min(c.spores * 0.5, 1.0)
                    c.spores -= seed_mass
                    # most of a germinating spore is spent, not built
                    target.det += seed_mass * 0.55
                    c.bio[target.name] = c.bio.get(target.name, 0.0) + seed_mass * 0.45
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
            dg = c.genome.mutate(rng, rate=0.09 * self.mutation_multiplier(),
                                 trait_rng=self.rng_trait)
            gg = list(dg.g)
            # lateral gene transfer: borrow the best version of a gene from a
            # neighbour in the same patch (this is how real niches get colonised)
            if rng.random() < 0.35:
                rivals = [o for o in living if o is not c and src in o.bio]
                if rivals:
                    donor = rng.choice(rivals)
                    # the core ten are drawn exactly as before; donation of a
                    # Phase B axis rolls on the trait stream so it cannot move
                    # the core sequence
                    j = rng.randrange(10)
                    if donor.genome.g[j] > gg[j]:
                        gg[j] = donor.genome.g[j]
                    if self.rng_trait.random() < 0.35:
                        k = C10 + self.rng_trait.randrange(2)
                        if donor.genome.g[k] > gg[k]:
                            gg[k] = donor.genome.g[k]
            # rare big innovation
            if rng.random() < 0.04:
                j = rng.randrange(10)
                gg[j] = clamp(gg[j] + rng.gauss(0.0, 0.35))
            dg = Genome(gg)
            if dg.distance(c.genome) < 0.015:
                continue
            # the daughter's share only leaves the parent once the bud is real,
            # otherwise a rejected bud would quietly destroy that carbon
            c.bio[home] = max(0.0, c.bio[home] - moved)
            d = Clade(id=self.next_id, name=make_name(rng),
                      genome=dg, parent=c.id, born=self.myr,
                      bio={src: moved}, generation=c.generation + 1, guild=c.guild,
                      fidelity=c.fidelity)
            self.next_id += 1
            self.clades.append(d)
            self.genealogy[d.id] = (c.id, d.name, d.guild, d.born, None)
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
            rec = self.genealogy.get(d.id)
            if rec is not None:
                self.genealogy[d.id] = rec[:4] + (d.died,)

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
            self.peak_complexity = max(self.peak_complexity, s["complexity"])
            self.history.append(dict(
                myr=self.myr, biomass=s["biomass"], guilds=s["guilds"],
                ice=self.ice, ch4=self.atm_ch4, weathering=self.weathering,
                lineages=s["lineages"], o2=self.atm_o2, co2=self.atm_co2,
                temp=self.temp, spores=s["spores"], detritus=s["detritus"],
                complexity=s["complexity"], fidelity=s["fidelity"],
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
        # CMEs roll on the shock stream, so switching them on or off cannot
        # change the timing of anything above.
        if self.cme_enabled and self.rng_shock.random() < 0.0008 * dt:
            self.radiation(0.4 + 0.5 * self.rng_shock.random())

    def mutation_multiplier(self):
        return self.mut_boost if self.myr < self.mut_boost_until else 1.0

    def note(self, action, detail=""):
        """Record a player action, for the save log and the exported journal."""
        self.session.append(dict(myr=round(self.myr, 2), action=action,
                                 detail=detail, temp=round(self.temp, 2),
                                 biomass=round(sum(c.total for c in self.clades), 2),
                                 lineages=len([c for c in self.clades if c.alive])))
        del self.session[:-2000]

    def impact(self, severity=0.5, label="impact"):
        self.events.append((self.myr, f"{label} {severity:.0%}"))
        self.log(f"{label} strikes: {severity:.0%} severity")
        before = {c.id: c.total for c in self.clades}
        for p in self.patches.values():
            surface = p.name in ("LAND", "OCEAN", "SHELF")
            frac = min(0.98, severity * (1.0 if surface else 0.70))
            wipe = severity * (0.60 if surface else 0.30)
            for c in self.clades:
                m = c.bio.get(p.name, 0.0)
                if m <= 0.0:
                    continue
                # An impact is patchy: in the worst-hit ground nothing survives
                # at all. This is what turns fractional mortality into real
                # extinction - a lineage can lose its last surface foothold and
                # be left with nothing but the seed bank.
                if self.rng.random() < wipe * self.toughness(c) ** 2:
                    p.det += m
                    c.bio[p.name] = 0.0
                    continue
                lost = m * frac * (1.0 - 0.55 * c.genome.g[C7]) * self.toughness(c)
                p.det += lost
                c.bio[p.name] = m - lost
        # the seed bank is exposed as well: burial, heat, the fireball itself.
        # The vents are the only real refuge.
        self._damage_spores(self.rng, min(0.96, severity ** 1.4), 0.30 * severity,
                            {"LAND": 1.0, "OCEAN": 0.90, "SHELF": 0.55,
                             "DEEP": 0.15, "VENT": 0.03})
        self._bottleneck(before)
        self.temp -= 6.0 * severity
        release = min(900.0 * severity, self.rock_c * 0.2)
        self.rock_c -= release
        self.atm_co2 += release
        self.ice = clamp(self.ice + severity * 0.5)

    def _bottleneck(self, before):
        """A population reduced by most of its numbers loses what it had built.

        Not because the survivors were worse adapted, but because a handful of
        cells cannot maintain a genome's worth of adaptations. This is the
        mechanism that makes a catastrophe cost complexity rather than only
        biomass, and it is why recovery has to re-derive it.
        """
        for c in self.clades:
            m0 = before.get(c.id, 0.0)
            if m0 <= 1e-9:
                continue
            killed = 1.0 - c.total / m0
            # only a genuinely severe bottleneck strips a genome. Losing a third
            # of a population to an ordinary eruption is survivable.
            if killed > BOTTLENECK_SOFT:
                damage = clamp((killed - BOTTLENECK_SOFT) / BOTTLENECK_SPAN)
                c.fidelity = clamp(c.fidelity * (1.0 - damage))

    def flood_basalt(self):
        self.events.append((self.myr, "flood basalt"))
        before = {c.id: c.total for c in self.clades}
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
                    if p.name == "LAND" and self.rng.random() < 0.25:
                        p.det += m            # the province is sterilised
                        c.bio[p.name] = 0.0
                        continue
                    lost = m * 0.15 * self.rng.random()
                    c.bio[p.name] = m - lost
                    p.det += lost
        # heat cooks the surface banks; the deep ones mostly persist
        self._damage_spores(self.rng, 0.40, 0.45,
                            {"LAND": 1.0, "OCEAN": 0.80, "SHELF": 0.65,
                             "DEEP": 0.18, "VENT": 0.05})
        self._bottleneck(before)

    def flare(self):
        self.events.append((self.myr, "flare"))
        before = {c.id: c.total for c in self.clades}
        self.log("radiation flare strips the ozone layer")
        for p in self.patches.values():
            for c in self.clades:
                m = c.bio.get(p.name, 0.0)
                if m > 0:
                    lost = (m * 0.25 * (1.0 - 0.6 * c.genome.g[C6])
                            * self.toughness(c) * self.rng.random())
                    c.bio[p.name] = m - lost
                    p.det += lost
        # UV is the one that damages DNA rather than tissue: the bank survives
        # in numbers but comes back with its genome knocked about
        self._damage_spores(self.rng, 0.35, 0.35,
                            {"LAND": 1.0, "OCEAN": 0.85, "SHELF": 0.70,
                             "DEEP": 0.05, "VENT": 0.0})
        self._bottleneck(before)

    def radiation(self, severity=0.6, label="CME"):
        """Coronal mass ejection: a hard UV/particle spike.

        Two effects, and the second is the interesting one. It burns exposed
        biomass, and it scrambles the genomes of what survives. The burn is
        scaled by the ozone column, and ozone is a direct product of oxygenic
        photosynthesis - so the same storm is lethal to a world without oxygen
        and a nuisance to one with it. That coupling is emergent: nothing here
        mentions photosynthesis.
        """
        self.events.append((self.myr, f"{label} {severity:.0%}"))
        before = {c.id: c.total for c in self.clades}
        self.ozone = clamp(av(self.atm_o2, 2600.0), 0.0, 1.0)
        shield = 0.15 + 0.85 * self.ozone
        self.log(f"{label} strips the ozone column ({self.ozone:.0%} shielding)")
        for p in self.patches.values():
            exposure = {"LAND": 1.0, "OCEAN": 0.95, "SHELF": 0.80,
                        "DEEP": 0.12, "VENT": 0.0}[p.name]
            frac = min(0.9, severity * exposure * (1.0 - 0.8 * shield))
            if frac <= 0.0:
                continue
            for c in self.clades:
                m = c.bio.get(p.name, 0.0)
                if m <= 0.0:
                    continue
                lost = m * frac * (1.0 - 0.5 * c.genome.g[C6]) * self.toughness(c)
                p.det += lost
                c.bio[p.name] = m - lost
        # the bank is damaged where the UV reaches it: this one wounds genomes
        # more than it kills, which disturbs the recovery without wiping it
        self._damage_spores(self.rng_shock, 0.20 * severity,
                            0.30 * severity * (1.0 - 0.6 * shield),
                            {"LAND": 1.0, "OCEAN": 0.90, "SHELF": 0.65,
                             "DEEP": 0.10, "VENT": 0.0})
        self._bottleneck(before)
        # magnitude, never probability: see mutation_multiplier()
        self.mut_boost = 1.0 + 1.8 * severity
        self.mut_boost_until = self.myr + 14.0 * severity
        self.atm_o2 = max(0.0, self.atm_o2 * (1.0 - 0.05 * severity))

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
        complexity=w.biocomplexity(), fidelity=w.mean_fidelity(),
        extinct=w.n_extinct,
        detritus=sum(p.det for p in w.patches.values()),
        guilds_map=guilds, temp=w.temp, o2=w.atm_o2, co2=w.atm_co2,
        patches=len(w.patches),
        motility=_wmean(living, C9), rigidity=_wmean(living, C10),
        plasticity=_wmean(living, C11),
    )


def _wmean(living, j):
    """Biomass-weighted mean of one gene: what the biosphere is actually like,
    not what a count of lineages is like."""
    tot = acc = 0.0
    for c in living:
        m = c.total
        if m <= 0.0:
            continue
        tot += m
        acc += m * c.genome.g[j]
    return acc / tot if tot > 0.0 else 0.0


def run_headless(seed, years, dt=0.25, csv_path=None, every=10.0,
                 cme=True, load=None, save=None, axes=True):
    if load:
        w = World.load(load)
    else:
        w = World(seed, cme=cme)
        w.axes_enabled = axes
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
                         round(s["complexity"], 3), round(s["fidelity"], 3),
                         round(w.carbon_error(), 6),
                         round(s["motility"], 4), round(s["rigidity"], 4),
                         round(s["plasticity"], 4),
                         sum(1 for c in w.living()
                             if len([n for n, m in c.bio.items() if m > 1e-6]) > 1)])


            nxt += every
    elapsed = time.time() - t0
    if save:
        w.save(save)
    if csv_path:
        with open(csv_path, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["myr", "biomass", "lineages", "guilds", "spores",
                         "detritus", "temp", "o2", "co2", "complexity",
                         "fidelity", "carbon_err",
                         "motility", "rigidity", "plasticity", "migrators"])
            wr.writerows(rows)
    return w, rows, elapsed


# ----------------------------------------------------------------------------
# TUI
# ----------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# rendering
#
# Everything below is presentation only: it reads the model and draws it. No
# simulation state lives here. Two fallbacks keep it portable - 256 colours ->
# 8 colours -> no colour, and box drawing -> ASCII.
# ---------------------------------------------------------------------------
GLYPHS_UNICODE = dict(
    h="\u2500", v="\u2502", tl="\u250c", tr="\u2510", bl="\u2514", br="\u2518",
    tree_mid="\u251c", tree_end="\u2514", tree_vert="\u2502", tree_h="\u2500",
    bar_full="\u2588", bar_parts=" \u258f\u258e\u258d\u258c\u258b\u258a\u2589\u2588",
    spark="\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588",
    dot="\u00b7", dash="\u2013", dagger="\u2020", track="\u2591",
)
GLYPHS_ASCII = dict(
    h="-", v="|", tl="+", tr="+", bl="+", br="+",
    tree_mid="|", tree_end="+", tree_vert="|", tree_h="-",
    bar_full="#", bar_parts=" .:-=+*#@", spark=".:-=+*#@",
    dot=".", dash="-", dagger="+", track=".",
)

GUILD_ORDER = ["chemolithotroph", "phototroph", "aerobe", "fermenter", "predator"]
GUILD_SHORT = {"chemolithotroph": "chemo", "phototroph": "photo", "aerobe": "aerobe",
               "fermenter": "ferment", "predator": "predator"}


def _supports_unicode():
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    if "utf" not in enc:
        return False
    try:
        "\u2588".encode(sys.stdout.encoding)
        return True
    except (UnicodeEncodeError, LookupError, TypeError):
        return False


class Theme:
    """Colour pairs and glyphs. `Theme()` is the plain, no-colour fallback."""

    def __init__(self, pairs=None, glyphs=None, ascii=False):
        self.pairs = pairs or {}
        self.g = glyphs or GLYPHS_UNICODE
        self.ascii = ascii

    def __getitem__(self, key):
        return self.pairs.get(key, 0)

    def guild(self, name):
        return self.pairs.get("g:" + name, 0)


# 256-colour palette: xterm indexes chosen to sit well on dark and light terms.
_PAL256 = {
    "title": 45, "life": 114, "warn": 214, "alert": 203, "water": 75,
    "dim": 244, "good": 114, "bad": 174, "gold": 222, "violet": 141,
    "g:chemolithotroph": 75, "g:phototroph": 114, "g:aerobe": 45,
    "g:fermenter": 222, "g:predator": 203,
}
_PAL8 = {
    "title": 6, "life": 2, "warn": 3, "alert": 1, "water": 4,
    "dim": 7, "good": 2, "bad": 1, "gold": 3, "violet": 5,
    "g:chemolithotroph": 6, "g:phototroph": 2, "g:aerobe": 4,
    "g:fermenter": 3, "g:predator": 1,
}


def make_theme(ascii_mode=False):
    glyphs = GLYPHS_ASCII if (ascii_mode or not _supports_unicode()) else GLYPHS_UNICODE
    plain = ascii_mode or not _supports_unicode()
    if not curses.has_colors():
        return Theme(glyphs=glyphs, ascii=plain)
    pairs = {}
    try:
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass
        pal = _PAL256 if getattr(curses, "COLORS", 8) >= 256 else _PAL8
        for i, (key, colour) in enumerate(sorted(pal.items()), start=1):
            try:
                curses.init_pair(i, colour, -1)
                pairs[key] = curses.color_pair(i)
            except curses.error:
                pass
    except curses.error:
        pairs = {}
    return Theme(pairs, glyphs, plain)


_ASCII_MAP = {"\u00b0": "", "\u2082": "2", "\u2083": "3", "\u2084": "4",
              "\u2026": "...", "\u2020": "+", "\u00b7": ".", "\u2013": "-"}


def _deascii(text):
    for k, v in _ASCII_MAP.items():
        text = text.replace(k, v)
    return text


def _clip(text, width):
    text = str(text)
    return text if len(text) <= width else text[:max(0, width - 1)] + "\u2026"[:width > 0]


class Screen:
    """Thin safe wrapper - curses raises if you draw in the bottom-right cell."""

    def __init__(self, scr, theme):
        self.scr, self.th = scr, theme
        try:
            self.h, self.w = scr.getmaxyx()
        except curses.error:
            self.h, self.w = 24, 80

    def put(self, y, x, text, attr=0):
        if y < 0 or y >= self.h or x < 0 or x >= self.w - 1:
            return
        text = str(text)
        if self.th.ascii:
            text = _deascii(text)
        room = self.w - x - 1
        if room <= 0:
            return
        try:
            self.scr.addstr(y, x, text[:room], attr)
        except curses.error:
            pass

    def put_right(self, y, text, attr=0):
        self.put(y, max(0, self.w - 1 - len(str(text))), text, attr)

    def fill(self, y, attr=0):
        self.put(y, 0, " " * (self.w - 1), attr)

    def rule(self, y, x0, x1, attr=None):
        if x1 <= x0:
            return
        self.put(y, x0, self.th.g["h"] * (x1 - x0), self.th["dim"] if attr is None else attr)

    def panel(self, y, x, ph, pw, title=""):
        g = self.th.g
        if ph < 2 or pw < 4:
            return
        dim = self.th["dim"]
        self.put(y, x, g["tl"] + g["h"] * (pw - 2) + g["tr"], dim)
        self.put(y + ph - 1, x, g["bl"] + g["h"] * (pw - 2) + g["br"], dim)
        for i in range(1, ph - 1):
            self.put(y + i, x, g["v"], dim)
            self.put(y + i, x + pw - 1, g["v"], dim)
        if title:
            self.put(y, x + 2, " " + title + " ", self.th["title"] | curses.A_BOLD)


def tracked_bar(frac, width, g, th, colour):
    """Bar on a dim track, so stacked rows stay legible as separate readings."""
    width = max(0, width)
    if width == 0:
        return []
    filled = max(0.0, min(1.0, 0.0 if frac != frac else frac)) * width
    whole = int(filled)
    parts = g["bar_parts"]
    idx = int((filled - whole) * (len(parts) - 1)) if whole < width else 0
    fill = g["bar_full"] * whole + (parts[idx] if idx > 0 else "")
    fill = fill[:width]
    return [(fill, colour), (g["track"] * (width - len(fill)), th["dim"] | curses.A_DIM)]


def bar(frac, width, g):
    """Sub-cell accurate horizontal bar."""
    frac = 0.0 if frac != frac else max(0.0, min(1.0, frac))
    width = max(0, width)
    if width == 0:
        return ""
    filled = frac * width
    whole = int(filled)
    s = g["bar_full"] * whole
    if whole < width:
        parts = g["bar_parts"]
        idx = int((filled - whole) * (len(parts) - 1))
        if idx > 0:
            s += parts[idx]
    return s + " " * max(0, width - len(s))


def spark(vals, width, glyphs=None):
    if not vals:
        return ""
    vals = vals[-width:]
    if isinstance(glyphs, dict):
        glyphs = glyphs.get("spark")
    chars = glyphs or GLYPHS_UNICODE["spark"]
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        # a flat series is still information - don't render it as blank
        return chars[len(chars) // 2 if hi > 0 else 0] * len(vals)
    return "".join(chars[min(len(chars) - 1, int((v - lo) / (hi - lo) * (len(chars) - 1)))]
                   for v in vals)


def fmt_mass(v):
    if v >= 1000:
        return f"{v/1000:.2f}T"
    return f"{v:6.1f}"


def _trend(vals):
    if len(vals) < 8:
        return 0
    a = sum(vals[-8:]) / 8.0
    b = sum(vals[:8]) / 8.0
    return (a > b * 1.04) - (a < b * 0.96)


def _header(S, w):
    th = S.th
    bar_attr = curses.A_REVERSE | curses.A_BOLD
    S.fill(0, bar_attr)
    S.put(0, 2, "GAIA", th["title"] | bar_attr)
    S.put(0, 7, "v5", 0 | bar_attr)
    state = "OXIC" if w.atm_o2 > 2000 else "ANOXIC"
    sc = th["life"] if state == "OXIC" else th["alert"]
    right = f"{w.myr:,.0f} MYR   {w.temp:+5.1f}\u00b0C   O2 {w.atm_o2/1000:5.2f}T   CO2 {w.atm_co2:,.0f}"
    S.put_right(0, right + "  ", bar_attr)
    x = max(0, S.w - 6 - len(right) - 6)
    if x > 20:
        S.put(0, 11, _clip("open-ended biosphere", x - 12), curses.A_DIM | curses.A_REVERSE)
    S.put(0, x, f" {state} ", sc | curses.A_REVERSE | curses.A_BOLD)


def _summary(S, w, s):
    th = S.th
    y = 2
    S.put(y, 2, "LIFE", th["dim"])
    S.put(y, 7, f"{fmt_mass(s['biomass']).strip()} Gt C", th["life"] | curses.A_BOLD)
    x = 7 + len(f"{fmt_mass(s['biomass']).strip()} Gt C") + 3
    items = [("spores", f"{s['spores']:.0f}", th["gold"]),
             ("complexity", f"{s['complexity']:.1f}/{w.peak_complexity:.1f}",
              th["good"] if s["complexity"] > 0.85 * w.peak_complexity else
              th["warn"] if s["complexity"] > 0.6 * w.peak_complexity else th["alert"]),
             ("fidelity", f"{s['fidelity']:.2f}",
              th["good"] if s["fidelity"] > 0.7 else
              th["warn"] if s["fidelity"] > 0.35 else th["alert"]),
             ("lineages", f"{s['lineages']}", th["title"]),
             ("guilds", f"{s['guilds']}/5", th["title"])]
    for label, val, attr in items:
        if x + len(label) + len(val) + 4 > S.w - 20:
            break
        S.put(y, x, label, th["dim"])
        S.put(y, x + len(label) + 1, val, attr | curses.A_BOLD)
        x += len(label) + len(val) + 4
    err = w.carbon_error()
    ec = th["good"] if abs(err) < 1e-9 else (th["warn"] if abs(err) < 1e-6 else th["alert"])
    S.put_right(y, f"C err {err:+.1e}  ", ec)


def _patch_table(S, y, x0, w):
    th, g = S.th, S.th.g
    heads = [(9, "PATCH"), (6, "TEMP"), (6, "LIGHT"), (9, "BIOMASS"), (7, ""),
             (8, "DIC"), (7, "H\u2082"), (6, "Fe"), (7, "DET")]
    cx = x0
    for width, name in heads:
        if name:
            S.put(y, cx, f"{name:>{width}s}" if name != "PATCH" else f"{name:<{width}s}",
                  th["dim"] | curses.A_BOLD)
        cx += width
    S.rule(y + 1, x0, x0 + cx - x0, th["dim"])

    living = w.living()
    masses = {p.name: 0.0 for p in w.patches.values()}
    for c in living:
        for pn, m in c.bio.items():
            if pn in masses:
                masses[pn] += m
    peak = max(masses.values()) if masses else 0.0
    rows = list(w.patches.values())
    for i, p in enumerate(rows):
        yy = y + 2 + i
        mass = masses.get(p.name, 0.0)
        cx = x0
        S.put(yy, cx, f"{p.name:<9s}"); cx += 9
        hot = th["alert"] if p.temp > 70 else (th["warn"] if p.temp > 45 else th["water"])
        S.put(yy, cx, f"{p.temp:5.0f}\u00b0C", hot); cx += 6
        S.put(yy, cx, f"{p.light:6.2f}", th["warn"] if p.light > 0.2 else th["dim"]); cx += 6
        S.put(yy, cx, f"{mass:9.1f}", th["life"]); cx += 9
        for chunk, attr in tracked_bar(mass / peak if peak else 0.0, 6, g, th, th["life"]):
            S.put(yy, cx, chunk, attr)
        cx += 7
        S.put(yy, cx, f"{p.dic:8.0f}", 0); cx += 8
        S.put(yy, cx, f"{p.h2:7.1f}", th["violet"] if p.h2 > 1 else th["dim"]); cx += 7
        S.put(yy, cx, f"{p.fe:6.1f}", th["bad"] if p.fe > 20 else th["dim"]); cx += 6
        S.put(yy, cx, f"{p.det:7.0f}", th["gold"])
    return len(rows)


def _guild_panel_body(S, y, x, pw, s, rows_left):
    th, g = S.th, S.th.g
    gm = s["guilds_map"]
    peak = max(gm.values()) if gm else 0.0
    shown = [k for k in GUILD_ORDER if k in gm]
    if not shown:
        S.put(y, x, "no living metabolisms", th["alert"])
        return
    bw = max(3, pw - 24)
    for i, k in enumerate(shown[:rows_left]):
        yy = y + i
        S.put(yy, x, f"{k:<16s}", th.guild(k))
        S.put(yy, x + 16, bar(gm[k] / peak if peak else 0.0, bw, g), th.guild(k) | curses.A_DIM)
        S.put(yy, x + 16 + bw + 1, f"{gm[k]:6.0f}", th.guild(k))


def _view_patches(S, y0, ph, w, s):
    th, g = S.th, S.th.g
    wide = S.w >= 108
    left_w = 70 if wide else S.w - 2

    n = len(w.patches)
    table_h = min(ph, n + 4)
    S.panel(y0, 1, table_h, left_w, "PATCHES")
    _patch_table(S, y0 + 1, 3, w)

    # lower-left: the history strip, only if the table left room for it
    ly = y0 + table_h + 1
    lh = y0 + ph - ly
    if lh >= 6:
        S.panel(ly, 1, lh, left_w, "LIFE THROUGH TIME")
        series = [("biomass ", [r["biomass"] for r in w.history],
                   th["life"] if _trend([r["biomass"] for r in w.history]) >= 0 else th["alert"], "{:,.0f}"),
                  ("lineages", [r["lineages"] for r in w.history], th["title"], "{:,.0f}"),
                  ("complexity", [r.get("complexity", 0.0) for r in w.history], th["good"], "{:.1f}"),
                  ("fidelity", [r.get("fidelity", 0.0) for r in w.history], th["water"], "{:.2f}"),
                  ("spores  ", [r["spores"] for r in w.history], th["gold"], "{:,.0f}")]
        room = lh - 2                       # rows inside the panel
        per = max(2, room // len(series))
        for i, (label, data, attr, fmt) in enumerate(series):
            sy = ly + 1 + i * per
            if sy + 1 >= ly + lh - 1:
                break
            S.put(sy, 3, label, th["dim"])
            S.put(sy, 3 + len(label) + 1, spark(data, left_w - 22, g), attr)
            if data:
                last = fmt.format(data[-1]).strip()
                S.put(sy, max(4, left_w - len(last) - 3), last, attr | curses.A_BOLD)

    if not wide:
        return

    rx = left_w + 2
    rw = S.w - 2 - rx
    hist = [r["biomass"] for r in w.history]
    top_h = 8
    S.panel(y0, rx, top_h, rw, "WHOLE PLANET")
    S.put(y0 + 2, rx + 2, spark(hist, rw - 5, g),
          th["life"] if _trend(hist) >= 0 else th["alert"])
    if hist:
        peak, low, now = max(hist), min(hist), s["biomass"]
        S.put(y0 + 3, rx + 2, f"peak {peak:,.0f}", th["dim"])
        S.put(y0 + 3, rx + 14, f"min {low:,.0f}", th["dim"])
        S.put(y0 + 5, rx + 2, "now  ", th["dim"])
        S.put(y0 + 5, rx + 7, f"{now:,.1f} Gt C", th["life"] | curses.A_BOLD)
        S.put(y0 + 6, rx + 2, bar(now / peak if peak else 0.0, rw - 14, g), th["life"])
        pct = f"{100.0*now/peak if peak else 0:3.0f}% of peak"
        S.put(y0 + 6, max(rx + 2, rx + rw - 3 - len(pct)), pct, th["dim"])

    gm = s["guilds_map"]
    shown = [k for k in GUILD_ORDER if k in gm]
    gy = y0 + top_h + 1
    gh = min(y0 + ph - gy, len(shown) + 4)
    if gh >= 4:
        S.panel(gy, rx, gh, rw, "GUILDS")
        _guild_panel_body(S, gy + 2, rx + 2, rw - 4, s, max(1, gh - 3))

    sy = gy + gh + 1
    sh = y0 + ph - sy
    if sh >= 8:
        ph2 = min(sh, 9)
        S.panel(sy, rx, ph2, rw, "SPORES / FIDELITY")
        fid_attr = (th["good"] if s["fidelity"] > 0.7 else
                    th["warn"] if s["fidelity"] > 0.35 else th["alert"])
        rows2 = [("spores  ", f"{s['spores']:,.0f}", th["gold"],
                  [r["spores"] for r in w.history]),
                 ("fidelity", f"{s['fidelity']:.2f}", fid_attr,
                  [r.get("fidelity", 0.0) for r in w.history]),
                 ("detritus", f"{s['detritus']:,.0f}", th["dim"],
                  [r["detritus"] for r in w.history])]
        for i, (label, val, attr, data) in enumerate(rows2):
            yy = sy + 1 + i * 2
            if yy + 1 >= sy + ph2:
                break
            S.put(yy, rx + 2, label, th["dim"])
            S.put(yy, rx + 12, val, attr | curses.A_BOLD)
            S.put(yy + 1, rx + 2, spark(data, rw - 5, g), attr)


def _lineage_tree(w, living, budget, g):
    """Rows of (id_or_clade, prefix, alive, compressed_depth).

    Rebuilt from the persistent genealogy so a lineage whose parent has died
    still hangs off the branch it came from. Runs of dead ancestors with a
    single surviving descendant are collapsed - otherwise every row carries a
    dozen '†' rows of pure noise.
    """
    g_end, g_mid, g_h, g_vert = g["tree_end"], g["tree_mid"], g["tree_h"], g["tree_vert"]
    gen = w.genealogy
    live_by_id = {c.id: c for c in living}
    relevant = set(live_by_id)
    for cid in live_by_id:
        cur, guard = gen.get(cid, (None,))[0], 0
        while cur in gen and guard < 4000:
            relevant.add(cur)
            cur = gen[cur][0]
            guard += 1
    kids = {}
    for cid in relevant:
        par = gen[cid][0]
        if par in relevant:
            kids.setdefault(par, []).append(cid)
    for v in kids.values():
        v.sort(key=lambda c: -live_by_id[c].total if c in live_by_id else 0.0)

    rows = []

    def chain(cid):
        """Descend through dead nodes that have exactly one relevant child."""
        while cid not in live_by_id and len(kids.get(cid, ())) == 1:
            cid = kids[cid][0]
        return cid

    def walk(cid, prefix, last, depth):
        if len(rows) >= budget:
            return
        cid = chain(cid)
        conn = "" if depth == 0 else (g_end if last else g_mid) + g_h
        if len(prefix) > 20:                 # keep deep branches from crowding out the name
            prefix = g["dot"] * 2 + prefix[-(20 - 2):]
        rows.append((cid, prefix + conn, cid in live_by_id))
        children = kids.get(cid, [])
        nxt = prefix if depth == 0 else prefix + ("  " if last else g_vert + " ")
        for i, k in enumerate(children):
            walk(k, nxt, i == len(children) - 1, depth + 1)

    roots = [c for c in relevant if gen[c][0] not in relevant]
    roots.sort(key=lambda c: -live_by_id[c].total if c in live_by_id else 0.0)
    for i, r in enumerate(roots):
        walk(r, "", i == len(roots) - 1, 0)
    return rows


    name_w = max(14, min(S.w - 48, 42))
    x_id, x_name = 3, 8
    x_guild = x_name + name_w + 1
    x_mass = x_guild + 14
    x_patch = x_mass + 9
    x_gen = x_patch + 9
    S.put(y0 + 2, x_id, f"{'ID':>4s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_name, f"{'LINEAGE':<{name_w}s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_guild, f"{'GUILD':<13s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_mass, f"{'MASS':>8s}", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_patch, f"{'ZONE':<8s}", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_gen, "GEN", th["dim"] | curses.A_BOLD)
    S.rule(y0 + 3, 3, S.w - 3, th["dim"])

    for i, (c, tree) in enumerate(rows[:budget]):
        yy = y0 + 4 + i
        if yy >= y0 + ph - 1:
            break
        dorm = c.total < 0.5
        tag = g["dagger"] + " " if dorm else ""
        name = _clip(tree + tag + c.name, name_w)
        bg = curses.A_REVERSE if i == sel else 0
        if i == sel:
            S.put(yy, 2, " " * (S.w - 4), curses.A_REVERSE)
        S.put(yy, x_id, f"{c.id:>4d} ", (th["dim"] | bg))
        S.put(yy, x_name, f"{name:<{name_w}s} ", (th["dim"] if dorm else th.guild(c.guild)) | bg)
        S.put(yy, x_guild, f"{GUILD_SHORT.get(c.guild, c.guild):<13s} ", th.guild(c.guild) | bg)
        S.put(yy, x_mass, f"{c.total:8.2f}", (th["dim"] if dorm else th["life"]) | bg)
        S.put(yy, x_patch, f"{str(c.top_patch() or '-'):<8s}", th["dim"] | bg)
        S.put(yy, x_gen, f"{c.generation}", th["dim"] | bg)
    if len(living) > budget:
        S.put(y0 + ph - 2, 4, f"\u2026 {len(living) - budget} more lineages", th["dim"])


def _view_phylogeny(S, y0, ph, w, s, sel):
    th, g = S.th, S.th.g
    S.panel(y0, 1, ph, S.w - 2, "PHYLOGENY")
    living = sorted(w.living(), key=lambda c: -c.total)
    budget = max(1, ph - 6)
    rows = _lineage_tree(w, living, budget, g)
    live_by_id = {c.id: c for c in living}

    name_w = max(14, min(S.w - 52, 46))
    x_id, x_name = 3, 8
    x_guild = x_name + name_w + 1
    x_mass = x_guild + 14
    x_patch = x_mass + 9
    x_gen = x_patch + 9
    S.put(y0 + 2, x_id, f"{'ID':>4s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_name, f"{'LINEAGE':<{name_w}s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_guild, f"{'GUILD':<13s} ", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_mass, f"{'MASS':>8s}", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_patch, f"{'ZONE':<8s}", th["dim"] | curses.A_BOLD)
    S.put(y0 + 2, x_gen, "GEN", th["dim"] | curses.A_BOLD)
    S.rule(y0 + 3, 3, S.w - 3, th["dim"])

    shown = rows[:budget]
    for i, (cid, tree, alive) in enumerate(shown):
        yy = y0 + 4 + i
        if yy >= y0 + ph - 1:
            break
        if i == sel:
            S.put(yy, 2, " " * (S.w - 4), curses.A_REVERSE)
        bg = curses.A_REVERSE if i == sel else 0
        c = live_by_id.get(cid)
        meta = w.genealogy.get(cid, (None, "?", "?", 0, None))
        if c is None:                      # ancestor, extinct before today
            name = _clip(tree + g["dagger"] + meta[1], name_w)
            S.put(yy, x_id, f"{cid:>4d} ", th["dim"] | bg)
            S.put(yy, x_name, f"{name:<{name_w}s} ", th["dim"] | bg)
            S.put(yy, x_guild, f"{GUILD_SHORT.get(meta[2], meta[2]):<13s} ", th["dim"] | bg)
            S.put(yy, x_mass, f"{'':8s}", th["dim"] | bg)
            S.put(yy, x_patch, f"{'-':<8s}", th["dim"] | bg)
            S.put(yy, x_gen, "-", th["dim"] | bg)
            continue
        dorm = c.total < 0.5
        tag = g["dagger"] + " " if dorm else ""
        name = _clip(tree + tag + c.name, name_w)
        S.put(yy, x_id, f"{c.id:>4d} ", th["dim"] | bg)
        S.put(yy, x_name, f"{name:<{name_w}s} ", (th["dim"] if dorm else th.guild(c.guild)) | bg)
        S.put(yy, x_guild, f"{GUILD_SHORT.get(c.guild, c.guild):<13s} ", th.guild(c.guild) | bg)
        S.put(yy, x_mass, f"{c.total:8.2f}", (th["dim"] if dorm else th["life"]) | bg)
        zone = c.top_patch() or "-"
        S.put(yy, x_patch, f"{zone:<8s}", th["water"] | bg)
        S.put(yy, x_gen, f"{c.generation:<3d}", th["dim"] | bg)

    remaining = len(living) - sum(1 for r in shown if r[2])
    if len(shown) < len(rows) or remaining > 0:
        parts = []
        if len(rows) > len(shown):
            parts.append(f"{len(rows) - len(shown)} branches not shown")
        if remaining > 0:
            parts.append(f"{remaining} more lineages")
        note = ", ".join(parts)
        S.put(y0 + ph - 2, max(3, S.w - 4 - len(note)), note, th["dim"])


def _view_carbon(S, y0, ph, w, s):
    th, g = S.th, S.th.g
    wide = S.w >= 104
    left_w = 64 if wide else S.w - 2
    S.panel(y0, 1, ph, left_w, "CARBON RESERVOIRS")
    tots = w.total_carbon()
    rows = [
        ("atmosphere CO\u2082", w.atm_co2, th["dim"]),
        ("ocean DIC", sum(p.dic for p in w.patches.values()), th["water"]),
        ("living biomass", s["biomass"], th["life"]),
        ("dormant spores", s["spores"], th["gold"]),
        ("detritus", s["detritus"], th["gold"]),
        ("buried rock", w.rock_c, th["dim"]),
    ]
    bw = left_w - 44
    for i, (name, val, attr) in enumerate(rows):
        yy = y0 + 2 + i
        pct = 100.0 * val / tots if tots else 0.0
        S.put(yy, 3, f"{name:<18s}", attr)
        S.put(yy, 21, f"{val:10,.1f}", 0)
        S.put(yy, 32, f"{pct:5.1f}%", th["dim"])
        if bw > 4:
            S.put(yy, 39, bar(pct / 100.0, bw, g), attr)

    # composition strip: every reservoir as one row of 100%, in order
    sy = y0 + 2 + len(rows) + 2
    if sy < y0 + ph - 4:
        S.put(sy, 3, "composition", th["dim"])
        strip_w = left_w - 6
        x = 3
        for name, val, attr in rows:
            seg = int(round(strip_w * (val / tots if tots else 0.0)))
            if seg <= 0:
                continue
            S.put(sy + 1, x, g["bar_full"] * min(seg, 3 + strip_w - x), attr)
            x += seg
            if x >= 3 + strip_w:
                break

    bottom = y0 + 2 + len(rows) + 5
    if bottom < y0 + ph - 1:
        err = w.carbon_error()
        ec = th["good"] if abs(err) < 1e-9 else (th["warn"] if abs(err) < 1e-6 else th["alert"])
        S.put(bottom, 3, f"total {tots:,.1f} Gt C", th["dim"])
        S.put(bottom, 26, f"conservation {err:+.2e}", ec | curses.A_BOLD)
        if bottom + 1 < y0 + ph - 1:
            S.put(bottom + 1, 3, "nothing is created or destroyed - every flux is audited", th["dim"])
        for j, (label, key, attr) in enumerate(
                [("atmospheric CO\u2082", "co2", th["water"]),
                 ("living biomass", "biomass", th["life"])]):
            sy2 = bottom + 3 + j * 3
            if sy2 + 1 >= y0 + ph - 1:
                break
            data = [r.get(key, 0.0) for r in w.history]
            S.put(sy2, 3, label, th["dim"])
            S.put(sy2 + 1, 3, spark(data, left_w - 6, g), attr)

    if not wide:
        return
    rx = left_w + 2
    rw = S.w - 2 - rx
    S.panel(y0, rx, ph, rw, "ATMOSPHERE & CLIMATE")
    items = [("O\u2082", f"{w.atm_o2:,.0f}", th["life"]),
             ("CH\u2084", f"{w.atm_ch4:,.1f}", th["warn"]),
             ("CO\u2082", f"{w.atm_co2:,.0f}", th["water"]),
             ("ice cover", f"{w.ice:.2f}", th["water"]),
             ("weathering", f"{w.weathering:.2f}", th["dim"])]
    for i, (name, val, attr) in enumerate(items):
        S.put(y0 + 2 + i, rx + 2, f"{name:<11s}", th["dim"])
        S.put(y0 + 2 + i, rx + 13, f"{val:>10s}", attr | curses.A_BOLD)

    series = [("temperature", [r["temp"] for r in w.history],
               th["alert"] if _trend([r["temp"] for r in w.history]) > 0 else th["water"]),
              ("atmospheric O\u2082", [r["o2"] for r in w.history], th["life"]),
              ("methane CH\u2084", [r.get("ch4", 0.0) for r in w.history], th["warn"]),
              ("ice cover", [r.get("ice", 0.0) for r in w.history], th["water"]),
              ("silicate weathering", [r.get("weathering", 0.0) for r in w.history], th["dim"])]
    sy = y0 + 2 + len(items) + 1
    per = max(2, (y0 + ph - 1 - sy) // len(series))
    for i, (label, data, attr) in enumerate(series):
        yy = sy + i * per
        if yy + 1 >= y0 + ph - 1:
            break
        S.put(yy, rx + 2, label, th["dim"])
        S.put(yy + 1, rx + 2, spark(data, rw - 5, g), attr)


def _chronicle(S, y, h, w):
    th = S.th
    S.panel(y, 1, h, S.w - 2, "CHRONICLE")
    lines = max(1, h - 2)
    for i, (my, msg) in enumerate(w.chronicle[-lines:]):
        yy = y + 1 + i
        low = msg.lower()
        if "extinct" in low:
            attr = th["alert"]
        elif "impact" in low or "basalt" in low or "flare" in low:
            attr = th["warn"] | curses.A_BOLD
        elif "buds" in low:
            attr = th["dim"]
        else:
            attr = 0
        fade = curses.A_DIM if i < lines - 3 else 0
        S.put(yy, 3, f"{my:>7,.0f}", th["dim"] | fade)
        S.put(yy, 12, _clip(msg, S.w - 15), attr | fade)


def _footer(S, view, speed, paused, ascii_mode):
    th, g = S.th, S.th.g
    y = S.h - 1
    S.fill(y, curses.A_REVERSE)
    keys = [("space", "resume" if paused else "pause"), ("+/-", f"{speed:.1f} Myr/s"),
            ("tab", "view"), ("a", "impact"), ("v", "basalt"), ("f", "flare"),
            ("c", "CME"), ("s", "save"), ("r", "rerun"), ("q", "quit")]
    x = 1
    for key, label in keys:
        chunk = f" {key} "
        if x + len(chunk) + len(label) + 1 > S.w - 1:
            break
        S.put(y, x, chunk, curses.A_REVERSE | curses.A_BOLD)
        S.put(y, x + len(chunk), label + " ", curses.A_DIM | curses.A_REVERSE)
        x += len(chunk) + len(label) + 1


def draw(scr, w, view, sel, speed, paused, theme, flash=None):
    th = theme if isinstance(theme, Theme) else Theme(glyphs=GLYPHS_UNICODE)
    S = Screen(scr, th)
    try:
        scr.erase()
    except curses.error:
        pass
    if S.h < 22 or S.w < 76:
        S.put(0, 0, f"terminal too small ({S.w}x{S.h}) - need 76x22")
        scr.refresh()
        return

    s = stats(w)
    _header(S, w)
    if flash:
        S.put(1, 2, f" {flash} ", th["warn"] | curses.A_REVERSE | curses.A_BOLD)
    else:
        S.rule(1, 1, S.w - 2)
    _summary(S, w, s)
    S.rule(3, 1, S.w - 2)

    ch_h = 7 if S.h >= 40 else 5
    yc = S.h - 1 - ch_h
    ph = yc - 4
    if ph >= 8:
        if view == 0:
            _view_patches(S, 4, ph, w, s)
        elif view == 1:
            _view_phylogeny(S, 4, ph, w, s, sel)
        else:
            _view_carbon(S, 4, ph, w, s)
        _chronicle(S, yc, ch_h, w)
    _footer(S, view, speed, paused, False)
    scr.refresh()


def run_tui(scr, args):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    scr.nodelay(True)
    theme = make_theme(getattr(args, "ascii", False))

    if args.load:
        w = World.load(args.load)
    else:
        w = World(args.seed, cme=not args.no_cme)
        w.axes_enabled = not getattr(args, "no_new_axes", False)
        w._c0 = w.total_carbon()
    save_path = args.save or os.path.join(os.getcwd(), f"gaia-seed{args.seed}.json")
    speed = 6.0
    paused = False
    view = 0
    sel = 0
    flash = None
    flash_until = 0.0
    last = time.time()
    last_draw = 0.0
    acc = 0.0

    while True:
        now = time.time()
        dt_real = min(0.25, now - last)
        last = now
        if flash and now > flash_until:
            flash = None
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
        elif ch in (ord('1'), ord('2'), ord('3')):
            view = ch - ord('1')
        elif ch == curses.KEY_UP:
            sel = max(0, sel - 1)
        elif ch == curses.KEY_DOWN:
            sel += 1
        elif ch == ord('a'):
            w.impact(0.7)
            w.note("bolide impact", "70%")
            flash, flash_until = "IMPACT - biosphere thinning", now + 2.5
        elif ch == ord('v'):
            w.flood_basalt()
            w.note("flood basalt")
            flash, flash_until = "FLOOD BASALT - ocean acidifying", now + 2.5
        elif ch == ord('f'):
            w.flare()
            w.note("solar flare")
            flash, flash_until = "SOLAR FLARE - ozone stripped", now + 2.5
        elif ch == ord('c'):
            w.radiation(0.7)
            w.note("coronal mass ejection", "70%")
            flash, flash_until = "CME - genomes scrambled, surface burned", now + 2.5
        elif ch == ord('s'):
            try:
                path = w.save(save_path)
                w.journal(os.path.splitext(path)[0] + ".md")
                flash, flash_until = f"SAVED - {os.path.basename(path)}", now + 3.0
            except OSError as e:
                flash, flash_until = f"SAVE FAILED - {e}", now + 4.0
        elif ch == ord('r'):
            w = World(args.seed, cme=not args.no_cme)
            w._c0 = w.total_carbon()
            w.note("new world", f"seed {args.seed}")
            flash, flash_until = "RESEEDED", now + 2.0
        if not paused:
            acc += dt_real * speed
            steps = 0
            while acc >= 1.0 and steps < 400:
                w.step(1.0)
                acc -= 1.0
                steps += 1
            if acc > 20:
                acc = 0.0

        if now - last_draw > 0.08:
            draw(scr, w, view, sel, speed, paused, theme, flash)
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
    ap.add_argument("--ascii", action="store_true", help="ASCII glyphs (no box drawing / blocks)")
    ap.add_argument("--no-cme", action="store_true",
                    help="disable coronal mass ejections (v5.2-equivalent runs)")
    ap.add_argument("--load", default=None, help="resume from a save file")
    ap.add_argument("--save", default=None, help="write a save at the end of a headless run")
    ap.add_argument("--journal", default=None, help="write a readable log of the run")
    ap.add_argument("--morph", action="store_true", help="dump morphology of living clades")
    ap.add_argument("--no-new-axes", action="store_true",
                    help="mutate the Phase B genes but give them no effect "
                         "(reproduces a v6 world)")
    args = ap.parse_args()

    if args.headless or args.csv:
        w, rows, el = run_headless(args.seed, args.years, args.dt, args.csv, args.every,
                                   cme=not args.no_cme, load=args.load, save=args.save,
                                   axes=not args.no_new_axes)
        if args.journal:
            w.journal(args.journal)
        if args.morph:
            print(f"{'id':>4} {'name':<14} {'guild':<16} {'size':>5} "
                  f"{'sym':>3} {'seg':>3} {'app':>3} {'plat':>5} {'hue':>5}")
            for c in sorted(w.living(), key=lambda c: -c.total)[:40]:
                m = c.genome.morphology()
                print(f"{c.id:>4} {c.name:<14} {c.guild:<16} {m['size']:5.2f} "
                      f"{m['symmetry']:>3} {m['segments']:>3} {m['appendages']:>3} "
                      f"{m['plating']:5.2f} {m['hue']:5.2f}")
        s = stats(w)
        print(f"seed {args.seed}: {w.myr:.0f} MYR  biomass {s['biomass']:.1f} Gt C  "
              f"lineages {s['lineages']}  guilds {s['guilds']}  spores {s['spores']:.1f}  "
              f"T {w.temp:+.1f}C  O2 {w.atm_o2:.0f}  carbon_err {w.carbon_error():+.2e}  "
              f"({el:.1f}s)")
        return

    curses.wrapper(run_tui, args)


if __name__ == "__main__":
    main()
