"""The formulas and works cited, for both the web page and PowerPoint.

The formulas are the ones in core/thermal.py. Change both together.
"""

from dataclasses import dataclass

from weather_light.core.thermal import BACKGROUNDS, STEEL_HEAT_CAPACITY, THICK, THIN


@dataclass(frozen=True)
class Formula:
    name: str
    text: str
    source: int | None = None  # number in the works cited


@dataclass(frozen=True)
class Work:
    text: str
    link: str = ""


TITLE = "Method and sources"
INTRODUCTION = (
    "Thermal crossover is estimated by adding up the heat that steel and soil gain and "
    "lose every two minutes. Crossover is when their surface temperatures are equal. "
    "This is our own calculation, not doctrine."
)

FORMULAS = (
    Formula("Sunlight, clear sky", "S₀ = 1098 sin β · exp(−0.059 / sin β)", 1),
    Formula("Sunlight under cloud", "S = S₀ (1 − 0.75 c^3.4)", 2),
    Formula(
        "Vapor pressure",
        "e = RH · eₛ(Tₐ),  eₛ(t) = 0.6108 exp(17.27 t / (t + 237.3))",
        3,
    ),
    Formula("Clear sky emissivity", "ε₀ = 1.24 (10 e / Tₐ)^(1/7)", 4),
    Formula("Heat from the sky", "L = [(1 − 0.84 c) ε₀ + 0.84 c] σ Tₐ⁴", 5),
    Formula("Heat exchange with air", "h = 5.7 + 3.8 v", 6),
    Formula("Heat gained by a surface", "Q = a S + ε (L − σ T⁴) + h (Tₐ − T)"),
    Formula("Drying of damp soil", "E = w h (eₛ(T) − e) / 0.066", 3),
    Formula("Steel temperature", "dT/dt = Q / (C d)"),
    Formula(
        "Soil temperature", "C ∂T/∂t = k ∂²T/∂z²,  with Q − E entering at the surface"
    ),
    Formula("Crossover", "T of steel = T of soil"),
)

SYMBOLS = (
    "β height of the sun; c cloud cover, 0 to 1; RH humidity, 0 to 1; Tₐ air and T "
    "surface temperature, K (t is in °C); e vapor pressure, kPa; v wind, m/s; "
    "σ = 5.67 × 10⁻⁸ W/m²K⁴; a sunlight absorbed; ε heat emitted; w wetness; "
    "C heat capacity; d thickness; k conductivity; z depth."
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
        f"Values we chose as typical: thin steel {sizes[0]} mm, thick steel {sizes[1]} "
        f"mm, a {steel.absorbs:.2f}, ε {steel.emits:.2f}, "
        f"C {STEEL_HEAT_CAPACITY / 1e6:.1f} MJ/m³K; {soils}."
    )


VALUES = _values()

LIMITS = (
    "Checked against one day of field images, of thin metal sheets on a road [7]: "
    "about 15 minutes late in the morning and up to an hour early in the evening. "
    "Times for thick steel have not been checked against measurements. The constants "
    "from 1, 2, 4, 5 and 6 were checked in later works that quote them, not in the "
    "originals."
)

WORKS = (
    Work(
        "Haurwitz, B. (1945). Insolation in relation to cloudiness and cloud density. "
        "Journal of Meteorology, 2, 154–166. Constants as used in pvlib.",
        "https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.clearsky.haurwitz.html",
    ),
    Work(
        "Kasten, F., & Czeplak, G. (1980). Solar and terrestrial radiation dependent "
        "on the amount and type of cloud. Solar Energy, 24, 177–189."
    ),
    Work(
        "Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). Crop "
        "evapotranspiration. FAO Irrigation and Drainage Paper 56, chapter 3.",
        "https://www.fao.org/4/x0490e/x0490e07.htm",
    ),
    Work(
        "Brutsaert, W. (1975). On a derivable formula for long-wave radiation from "
        "clear skies. Water Resources Research, 11(5), 742–744.",
        "https://doi.org/10.1029/WR011i005p00742",
    ),
    Work(
        "Unsworth, M. H., & Monteith, J. L. (1975). Long-wave radiation at the ground "
        "I. Quarterly Journal of the Royal Meteorological Society, 101, 13–24.",
        "https://doi.org/10.1002/qj.49710142703",
    ),
    Work(
        "McAdams, W. H. (1954). Heat Transmission. McGraw-Hill. Metric form as given "
        "in the EnergyPlus Engineering Reference.",
        "https://bigladdersoftware.com/epx/docs/22-1/engineering-reference/outside-surface-heat-balance.html",
    ),
    Work(
        "Zhao, H., Ji, Z., Li, N., Gu, J., & Li, Y. (2017). Target detection over the "
        "diurnal cycle using a multispectral infrared sensor. Sensors, 17(1), 56.",
        "https://doi.org/10.3390/s17010056",
    ),
    Work(
        "Department of the Army (2019). ATP 2-01.3, Intelligence Preparation of the "
        "Battlefield, Table B-12. Weather thresholds, with our corrections."
    ),
    Work(
        "National Weather Service. API Web Service. Weather forecast.",
        "https://www.weather.gov/documentation/services-web-api",
    ),
    Work(
        "US Naval Observatory. Astronomical Applications API. Sun and moon times.",
        "https://aa.usno.navy.mil/data/api",
    ),
    Work(
        "Astral, a Python package. Used with our own code for sun and moon times the "
        "Observatory does not supply, and for the height of the sun.",
        "https://github.com/sffjunkie/astral",
    ),
)
