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
- **ND is striped gray**, not another color, which could be taken for another level.
- **Known bad beats unknown.** If wind is red and ceiling is missing, the block is red.
- **Unknown beats good.** If wind is green and ceiling is missing, the block is ND. If it
  is amber, it stays amber with a question mark, because it could be worse.
- **Hours that have passed are left out.** The forecast drops them, so today's first
  block may be rated for only part of the period. It then says so, such as "from 10".
- **Some things are never in the forecast**: turbulence and icing. These, and density
  altitude, are listed under the chart as not assessed. Otherwise every aviation block
  would be ND.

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
