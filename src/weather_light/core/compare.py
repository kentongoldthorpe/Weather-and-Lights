import datetime as dt

from weather_light.core.models import LIGHT_FIELDS, LightDay


def disagreements(
    row: LightDay,
    reference: LightDay,
    minutes: float = 2,
    illum_pct: int = 1,
) -> list[str]:
    """Where `row` differs from `reference` by more than the tolerances.

    Fields that either source does not supply are skipped.
    """
    if (row.date, row.lat, row.lon) != (reference.date, reference.lat, reference.lon):
        raise ValueError("Rows are for different dates or places")
    shared = row.sources.keys() & reference.sources.keys()
    found = []
    for field in LIGHT_FIELDS:
        if field == "moon_illum_pct" or field not in shared:
            continue
        ours, theirs = getattr(row, field), getattr(reference, field)
        if ours is None and theirs is None:
            continue
        if (
            ours is None
            or theirs is None
            or abs(ours - theirs) > dt.timedelta(minutes=minutes)
        ):
            found.append(f"{field}: {ours} != {theirs}")
    if (
        "moon_illum_pct" in shared
        and abs(row.moon_illum_pct - reference.moon_illum_pct) > illum_pct
    ):
        found.append(
            f"moon_illum_pct: {row.moon_illum_pct} != {reference.moon_illum_pct}"
        )
    return found
