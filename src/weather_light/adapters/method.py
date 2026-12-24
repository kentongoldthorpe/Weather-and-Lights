"""The formulas and works cited, for both the web page and PowerPoint.

The formulas are the ones in core/thermal.py, core/feels_like.py and
adapters/astral_light.py. Change them together. docs/formula-sources.md says where in
each work a formula is.
"""

from dataclasses import dataclass

from weather_light.core.thermal import BACKGROUNDS, STEEL_HEAT_CAPACITY, THICK, THIN


@dataclass(frozen=True)
class Formula:
    name: str
    text: str
    sources: tuple[int, ...]  # numbers in the works cited


@dataclass(frozen=True)
class Work:
    title: str  # part of the text, and what the link is on
    text: str
    link: str = ""

    @property
    def parts(self) -> tuple[str, str, str]:
        """What comes before the title, the title, and what comes after it."""
        return self.text.partition(self.title)


TITLE = "Method and sources"
INTRODUCTION = (
    "Thermal crossover is when steel and soil have the same surface temperature. We "
    "estimate it from the heat each gains and loses. It is not doctrine."
)

FORMULAS = (
    Formula("Height of the sun", "sin β = sin φ sin δ + cos φ cos δ cos H", (12,)),
    Formula("Sunlight, clear sky", "S₀ = 1098 sin β · exp(−0.059 / sin β)", (1,)),
    Formula("Sunlight under cloud", "S = S₀ (1 − 0.75 c^3.4)", (2,)),
    Formula(
        "Vapor pressure",
        "e = RH · eₛ(Tₐ),  eₛ(t) = 0.6108 exp(17.27 t / (t + 237.3))",
        (3,),
    ),
    Formula("Clear sky emissivity", "ε₀ = 1.24 (10 e / Tₐ)^(1/7)", (4,)),
    Formula("Heat from the sky", "L = [(1 − 0.84 c) ε₀ + 0.84 c] σ Tₐ⁴", (5,)),
    Formula("Heat exchange with air", "h = 5.7 + 3.8 v", (6,)),
    Formula("Heat gained by a surface", "Q = a S + ε (L − σ T⁴) + h (Tₐ − T)", (6, 13)),
    Formula("Drying of damp soil", "E = w h (eₛ(T) − e) / 0.066", (3, 14)),
    Formula("Steel temperature", "dT/dt = Q / (C d)", (15,)),
    Formula(
        "Soil temperature",
        "C ∂T/∂t = k ∂²T/∂z²,  with Q − E entering at the surface",
        (13, 16),
    ),
    Formula("Crossover", "T of steel = T of soil", (17,)),
    Formula(
        "Sunrise, sunset, twilight",
        "cos H = (−sin p − sin φ sin δ) / (cos φ cos δ)",
        (12, 18),
    ),
    Formula(
        "Part of the moon lit",
        "(1 − cos ψ) / 2,  cos ψ = sin δ sin δₘ + cos δ cos δₘ cos(α − αₘ)",
        (19,),
    ),
    Formula(
        "Wind chill, °F",
        "35.74 + 0.6215 t − 35.75 u^0.16 + 0.4275 t u^0.16",
        (20,),
    ),
    Formula("Heat index, °F", "Rothfusz regression on t and humidity", (21,)),
)

SYMBOLS = (
    "β height of the sun; φ latitude; δ declination, H hour angle and α right "
    "ascension of the sun; δₘ, αₘ the same for the moon; ψ angle between them; "
    "p degrees below the horizon: 0.833 sunrise, 6 civil, 12 nautical; "
    "c cloud cover, 0 to 1; RH humidity, 0 to 1; Tₐ air and T "
    "surface temperature, K (t is in °C); e vapor pressure, kPa; v wind, m/s; "
    "σ = 5.67 × 10⁻⁸ W/m²K⁴; a sunlight absorbed; ε heat emitted; w wetness; "
    "C heat capacity; d thickness; k conductivity; z depth. Wind chill and "
    "heat index, with t in °F and u in mph, are only for typed, edited or half-day "
    "values. Otherwise they come with the forecast."
)


def _values() -> str:
    steel = THIN[0]
    sizes = [
        " and ".join(f"{s.thickness * 1000:.0f}" for s in group)
        for group in (THIN, THICK)
    ]
    soils = "; ".join(
        f"{g.name} a {g.absorbs:.2f}, ε {g.emits:.2f}, k {g.conductivity} W/mK, "
        f"C {g.heat_capacity / 1e6:.1f} MJ/m³K, w {g.wetness:.1f}"
        for g in BACKGROUNDS
    )
    return (
        f"Our assumptions, not from a source: thin steel {sizes[0]} mm, "
        f"thick steel {sizes[1]} mm, a {steel.absorbs:.2f}, ε {steel.emits:.2f}, "
        f"C {STEEL_HEAT_CAPACITY / 1e6:.1f} MJ/m³K; {soils}."
    )


VALUES = _values()

LIMITS = (
    "Checked against one day of field images, of thin metal sheets on a road [7]: "
    "about 15 minutes late in the morning and up to an hour early in the evening. "
    "Times for thick steel have not been checked against measurements. Paint that "
    "absorbs 0.70 can move them by about 2 hours. For 1, 2, 4 and 6 we read the "
    "formula in later works that quote it, and for 5 in the abstract."
)

WORKS = (
    Work(
        "Insolation in relation to cloudiness and cloud density",
        "Haurwitz, B. (1945). Insolation in relation to cloudiness and cloud density. "
        "Journal of Meteorology, 2, 154–166. Constants as used in pvlib.",
        "https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.clearsky.haurwitz.html",
    ),
    Work(
        "Solar and terrestrial radiation dependent on the amount and type of cloud",
        "Kasten, F., & Czeplak, G. (1980). Solar and terrestrial radiation dependent "
        "on the amount and type of cloud. Solar Energy, 24, 177–189.",
        "https://doi.org/10.1016/0038-092X(80)90391-6",
    ),
    Work(
        "Crop evapotranspiration",
        "Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). Crop "
        "evapotranspiration. FAO Irrigation and Drainage Paper 56, chapter 3.",
        "https://www.fao.org/4/x0490e/x0490e07.htm",
    ),
    Work(
        "On a derivable formula for long-wave radiation from clear skies",
        "Brutsaert, W. (1975). On a derivable formula for long-wave radiation from "
        "clear skies. Water Resources Research, 11(5), 742–744.",
        "https://doi.org/10.1029/WR011i005p00742",
    ),
    Work(
        "Long-wave radiation at the ground I",
        "Unsworth, M. H., & Monteith, J. L. (1975). Long-wave radiation at the ground "
        "I. Quarterly Journal of the Royal Meteorological Society, 101, 13–24.",
        "https://doi.org/10.1002/qj.49710142703",
    ),
    Work(
        "EnergyPlus Engineering Reference",
        "McAdams, W. H. (1954). Heat Transmission. McGraw-Hill. Metric form as given "
        "in the EnergyPlus Engineering Reference.",
        "https://bigladdersoftware.com/epx/docs/22-1/engineering-reference/outside-surface-heat-balance.html",
    ),
    Work(
        "Target detection over the diurnal cycle using a multispectral infrared sensor",
        "Zhao, H., Ji, Z., Li, N., Gu, J., & Li, Y. (2017). Target detection over the "
        "diurnal cycle using a multispectral infrared sensor. Sensors, 17(1), 56.",
        "https://doi.org/10.3390/s17010056",
    ),
    Work(
        "Intelligence Preparation of the Battlefield",
        "Department of the Army (2019). ATP 2-01.3, Intelligence Preparation of the "
        "Battlefield, Table B-12. Weather thresholds, with our corrections.",
    ),
    Work(
        "API Web Service",
        "National Weather Service. API Web Service. Weather forecast.",
        "https://www.weather.gov/documentation/services-web-api",
    ),
    Work(
        "Astronomical Applications API",
        "US Naval Observatory. Astronomical Applications API. Sun and moon times.",
        "https://aa.usno.navy.mil/data/api",
    ),
    Work(
        "Astral, a Python package",
        "Astral, a Python package. Used with our own code for sun and moon times the "
        "Observatory does not supply, and for the height of the sun.",
        "https://github.com/sffjunkie/astral",
    ),
    Work(
        "General Solar Position Calculations",
        "NOAA Global Monitoring Division. General Solar Position Calculations.",
        "https://gml.noaa.gov/grad/solcalc/solareqns.PDF",
    ),
    Work(
        "Efficient prediction of ground surface temperature and moisture",
        "Deardorff, J. W. (1978). Efficient prediction of ground surface temperature "
        "and moisture. Journal of Geophysical Research, 83(C4), 1889–1903.",
        "https://doi.org/10.1029/JC083iC04p01889",
    ),
    Work(
        "The validation of various schemes for parameterizing evaporation "
        "from bare soil",
        "Mihailović, D. T., et al. (1995). The validation of various schemes for "
        "parameterizing evaporation from bare soil. Boundary-Layer Meteorology, 76, "
        "259–289.",
        "https://doi.org/10.1007/BF00709354",
    ),
    Work(
        "A Heat Transfer Textbook",
        "Lienhard, J. H., IV, & Lienhard, J. H., V. A Heat Transfer Textbook, "
        "section 1.3, lumped-capacity solution.",
        "https://ahtt.mit.edu/",
    ),
    Work(
        "Reference Manual SWAP version 3.0.3",
        "Kroes, J. G., & van Dam, J. C. (Eds.) (2003). Reference Manual SWAP version "
        "3.0.3. Alterra-report 773, chapter 9.",
        "https://edepot.wur.nl/35471",
    ),
    Work(
        "Battlefield Weather Effects",
        "Department of the Army (1992). FM 34-81-1, Battlefield Weather Effects, "
        "appendix F.",
        "https://www.globalsecurity.org/intell/library/policy/army/fm/34-81-1/appf.htm",
    ),
    Work(
        "Rise, Set, and Twilight Definitions",
        "US Naval Observatory. Rise, Set, and Twilight Definitions.",
        "https://aa.usno.navy.mil/faq/RST_defs",
    ),
    Work(
        "Astronomical Ephemerides: Phases of the Moon",
        "University of Coimbra. Astronomical Ephemerides: Phases of the Moon.",
        "http://www.mat.uc.pt/~efemast/help/en/lua_fas.htm",
    ),
    Work(
        "Wind Chill Chart",
        "National Weather Service. Wind Chill Chart.",
        "https://www.weather.gov/safety/cold-wind-chill-chart",
    ),
    Work(
        "The Heat Index Equation",
        "NOAA Weather Prediction Center. The Heat Index Equation.",
        "https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml",
    ),
)
