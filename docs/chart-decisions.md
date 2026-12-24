# Chart decisions

How the light and weather charts differ from the examples in ATP 2-01.3 (C3),
01 March 2019, and why. The examples are Figure 4-15 (weather forecast chart),
Figure 4-16 (light and illumination table) and Table B-12 (weather thresholds).

The manual says Table B-12 "should only be used when more accurate information is
not available". **Check every threshold below against your own source before using
these charts for planning.**

## Needs your review

These change what a commander would see, and they are our judgment, not doctrine.

| # | Decision | Alternative |
|---|---|---|
| 1 | Values between the green and red limits are amber | Get the missing limits from the proponent |
| 2 | Night vision ceiling is green at 3,000 ft, not 300 ft | Use 300 ft |
| 3 | Visual systems are red at 5/8 SM or less, not more | Leave the row out |
| 4 | Wind is the stronger of sustained wind and gusts | Rate sustained wind only |
| 5 | Red weather that is only a slight chance is amber | Rate it red |
| 6 | Weather the table does not mention is amber | Rate it green |

## Problems in the manual

### Figure 4-15, weather forecast chart

| Problem | What we did |
|---|---|
| Effects are drawn in blocks of a few hours out to day 5. The National Weather Service forecast has ceiling and visibility for only about 2 days, and less in some places. | One rating for each half day. Hours are shown only within 48 hours of the forecast being issued. |
| Everything has a rating, with no way to show that data is missing. | Added a fourth state, "ND", for no data. |
| MEDEVAC, Fires, and Traffic are rated, but Table B-12 has no thresholds with those names. | Left out until there are thresholds for them. |
| Road and ground conditions are rated, but are not in the forecast. | Left out. |
| Sunrise on 02 June is "0461", which is not a time. | Times are calculated, not typed. |
| All five days have the same high and low, and 54°F is given as 13°C (it is 12°C). | Both units come from one forecast value. |
| Moonrise is listed under solar data, and sunset under lunar data. | Separate rows for sun and moon. |
| The time zone is not named. | The time zone and UTC offset are at the top of both charts. |

### Figure 4-16, light and illumination table

The location given is in Warsaw. The dates have no year, but the times and moon match
2014. Our times agree with the figure only if it is in UTC+1, while clocks in Warsaw
were at UTC+2 on those dates. Read as local time, **every event is an hour early**.

| Evening of 27 Sep 2014 | Manual | Ours, UTC+2 |
|---|---|---|
| Sunset | 1723 | 1823 |
| EENT | 1837 | 1936 |
| BMNT (28 Sep) | 0418 | 0518 |
| Sunrise (28 Sep) | 0532 | 0632 |

The moon is drawn for around midnight, as seen from that hemisphere, but upright. Its
tilt in the sky is not shown.

We kept the noon to noon layout, which shows each night in one piece, and added moonrise
and moonset times.

### Table B-12, thresholds

| Row | Problem | What we did |
|---|---|---|
| Helicopter visibility | "2 SM (400 m)". 2 SM is about 3,200 m. | Used 2 SM |
| Helicopter density altitude | Red limit is in "knots" | Not assessed |
| Night vision ceiling | Green at 300 ft or more, but amber below 3,000 ft | Used 3,000 ft for both |
| Visual systems visibility | Red *above* 5/8 SM, which would include perfect visibility | Red at 5/8 SM or less |
| Helicopter, UAS and other rows | Nothing given between the green and red limits, such as helicopter wind of 35 to 45 knots | Amber |
| Personnel temperature | Green ends at 84°F and amber starts above 85°F | Amber from 85°F |
| Most rows | "and/or" does not say whether one bad value is enough | Each value is rated, and the worst one counts |
| Close air support, air interdiction | The same visibility (and for air interdiction, ceiling) is both green and red | Rows left out |

Table B-13 also has an error: heavy ice pellets are given as "35SM (4800m)", where
4,800 m is about 3 SM. We don't use this table. Precipitation intensity comes from the
forecast.

## How the weather chart works

- **Two periods a day**, 0000 to 1200 and 1200 to 2400 local. High and low temperature
  are for the whole day.
- **A period is rated by its worst hour**, so one bad hour is not hidden. The hours are
  shown so that it does not look like twelve bad ones.
- **Every block has a letter** as well as a color, because green, amber and red look
  alike on a black and white copy and to some color-blind readers.
- **The colors also differ in lightness**: green is lightest, amber is in the middle and
  red is darkest, so worse is darker on a gray printer. This also keeps them apart for
  color-blind readers. The usual mid-green and red look nearly the same to people with
  the most common kind of color blindness. The light chart's colors differ in the same
  way.
- **ND is striped gray**, not another color, which could be taken for another level.
- **Known bad beats unknown.** If wind is red and ceiling is missing, the block is red.
- **Unknown beats good.** If wind is green and ceiling is missing, the block is ND. If it
  is amber, it stays amber and says what was missing, such as "no C/V data",
  because it could be worse.
- **Hours that have passed are left out.** The forecast drops them, so today's first
  block may be rated for only part of the period. It then says so, such as "10–12 only".
- **The picture** is of the worst weather with at least a 25 percent chance, or else of
  the sky. The words under it include slighter chances. The manual puts two pictures in
  one box with a diagonal line; ours has one box for each half day.
- **Some things are never in the forecast**: turbulence and icing. These, and density
  altitude, are listed under the chart as not assessed. Otherwise every aviation block
  would be ND.

## Half days, files and edits

- **A half day keeps its worst hour, never an average.** Cloud and humidity used to be
  averages. This changes the words for the sky: one overcast hour now reads "cloudy".
- **Half days without hours are rated by their worst values together**, even if those
  would not come at the same time. That can be worse than the rating from hours, but not
  better. A slight chance of snow is just "snow" in the file, for example.
- **Heat is the exception to the worst humidity.** The dampest hour is the coolest one,
  so the heat index uses the highest dew point if the file has it.
- **Edits win over the original**, after a question that lists each change. An edit is
  for the whole half day, so its rating has no hours beside it. New highs and lows
  stretch the hourly temperatures, so the hottest hour stays the hottest.
- **Crossover ignores edits**, because it needs a value for each hour, and a note says so.

## Thermal crossover estimate

Crossover is when a target and its background are the same temperature, so an infrared
sensor sees little difference between them. No forecast we found includes it. The
**Crossover (est.)** row is our own calculation, not doctrine, and not a replacement for
the tactical decision aids your weather team has.

**How it is calculated.** Every two minutes we add up the heat each surface gains and
loses, and so work out its temperature:

- **Sunlight**, from the sun's height (Haurwitz), reduced for cloud (Kasten and Czeplak).
- **Heat from the sky**, from air temperature and humidity (Brutsaert), raised for cloud.
- **Heat the surface gives off**, from its own temperature.
- **Heat to or from the air**, from air temperature and wind (McAdams).
- **For soil only**, heat moving to and from the ground below, and drying of damp soil.

We do this for two kinds of target, each against dry and damp soil:

- **Thin:** 2 to 6 mm steel, such as vehicle bodies and light plate.
- **Thick:** 12 to 25 mm steel, such as heavier plate. Armor thicker than that would
  cross later still, and is not covered.

Each window runs from the earliest to the latest crossover in its group, rounded
outwards to the half hour. **It is not how long a crossover lasts**; each target has its
own moment in it. The morning window is first, then the evening one. "Or none" means at
least one pair does not cross then. ND means the forecast does not cover that time, and
an asterisk means it covers only part of it.

The surfaces need a history to start from, so the first day is run three times first, with
its end eased into its start.

**Why thin and thick.** Of the things we varied, thickness changes the time most. Thin
steel follows the sun closely, while thick steel takes hours to warm and to cool. For
Boise on 23 December 2026, from the forecast a day before:

| Steel | Morning, dry soil | Morning, damp soil | Evening, dry soil | Evening, damp soil |
|---|---|---|---|---|
| 2 mm | 0902 | 0912 | 1628 | 1628 |
| 6 mm | 0930 | 0934 | 1704 | 1656 |
| 12 mm | 1020 | 1006 | 1822 | 1750 |
| 25 mm | 1216 | 1120 | 2210 | 2020 |

**Why a window can be wide.** It covers different things, not one uncertain time. Cloud
widens it, because with weak sun by day and little heat lost at night the target and
soil stay close in temperature, so a small difference moves the crossover a long way.

**Only the main crossover is shown**, when the target becomes warmer for the day and when
that ends. On a cloudy night the two can be nearly the same temperature for hours. An
infrared sensor would have little contrast then too, and the row does not show it.

The formulas, values and works cited are at the bottom of the page and on the last slide.
`docs/formula-sources.md` says where in each work a formula is.

**What it leaves out.** Heat from engines, tracks, people or crews; vegetation, snow
cover, pavement and water; rain and wet surfaces (days with likely rain or snow say "wet,
so unreliable"); shade, slope and which side of a target you see. The properties of the
steel and soil are typical values we chose, in `core/thermal.py`.

**How well it does.** We found one set of field images to compare with:
[Beijing, 15 March 2016](https://www.mdpi.com/1424-8220/17/1/56), a sunny day, with
steel and galvanized sheets against a concrete road. The study's sample images with
almost no contrast are from 0650 and 1805. Ours, for 1 to 2 mm steel on concrete with
weather we assumed, are about 0700 to 0710 and 1710 to 1720. So the morning was close and
the evening was up to an hour early. That is one day, and not soil or a vehicle. **Compare
it with what your own sensors see before relying on it.**

**Where the sun does not rise**, it is shown as ND.

## PowerPoint

- **The forecast and its effects have a slide each**, so that no text is under 8 pt. See
  `docs/design-guide.md`.
- **Slides are made of tables and shapes**, not pictures, so that a cell can be
  corrected or restyled for a brief.
- **The weather pictures and moons are images** with transparent backgrounds.
- **The last slide has the formulas and works cited** for the crossover estimate, as
  the page does. It is left out when there is no weather chart. Both come from
  `adapters/method.py`.
- **They have the same content as the page**, because both are made from the same data.
- **A slide does not update.** The time the forecast was issued is under its title.

## Known limits

- **Infrared sensors turn red often**, because the table has red above 85 percent
  humidity, which is common at night.
- **Night vision is rated day and night**, and does not consider moonlight, which the
  table does not mention. Read it with the light chart.
- **Precipitation without a stated intensity** is treated as moderate.
- **No ceiling:** the forecast uses -100 ft where there seems to be no ceiling. We could
  not find this in its documentation.
- **Moonlight** means the moon is up and it is fully dark. Cloud and terrain are not
  considered. The percentage is for around midnight.
- **North of the Arctic Circle** (and in the far south), the sun or moon can stay up or
  down for days. If neither rises nor sets within two days of the chart, that part is
  shown as no data.
- **Weather covers the United States only.** The light chart works worldwide.

## Changing the thresholds

Copy `src/weather_light/thresholds.toml`, change it, and set
`WEATHER_LIGHT_THRESHOLDS` to the path of the copy before starting the app. Lines that
differ from the manual are marked `CHANGED`. The name in `source` is printed on the
chart, so change it too.
