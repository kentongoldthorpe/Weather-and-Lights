# Weather files shared with COA Builder

This app gets detailed forecasts online. COA Builder (the `sidc` project) works offline,
often from paper. They share two kinds of CSV file, so work can move between them.

| | Half-day file | Hourly file |
|---|---|---|
| Rows | 2 for each day | 24 for each day |
| Meant for | People, on paper or in a spreadsheet | This app only. Nobody fills it in by hand |
| This app | Opens and saves | Opens and saves |
| COA Builder | Opens and saves | Not yet |

There is also a light file, one row for each day. This app saves it and COA Builder opens
it. This app does not need to open one, as it works light out from the place and date.

## Rules

1. **More detail means more rows, not more columns.** The paper side never gets wider.
2. **Detail goes one way.** Hours become half days. Half days are never made into hours,
   so crossover has no data without hours.
3. **A half day keeps its worst hour**, never an average: the highest wind, gust, cloud,
   humidity, dew point and high; the lowest visibility, ceiling and low; the total water.
   A range such as `3 - 5 km` gives its worse end.
4. **Blank means no data**, and is rated "no data". For no ceiling, use `UNL`.
5. **Edits win.** A value set by hand replaces the original in charts, ratings, slides and
   the half-day file, and is marked. The app asks first. The original stays in the page
   and in the hourly file.
6. **Units are in the column names.**

## The first line

Lines that begin with `#` come before the header. COA Builder skips them. This app writes
one and reads it back:

```
# weather-light 1; kind=half-day; lat=43.6135; lon=-116.2035; time_zone=America/Boise; start=2026-12-22; days=5; source=nws; issued=2026-12-21T23:35:48+00:00; edited=2026-12-22/1200-2400/wind_kt+gust_kt
```

Without it, fill in the place on the page before opening the file. The line has the exact
place, so treat the file as you would treat the location.

## Half-day file

`date, period, temp_max_c, temp_min_c, wind_kt, gust_kt, wind_dir, vis_km, ceiling_ft,
cloud_pct, precip, precip_mm, humidity_pct, dew_c, pressure_inhg, notes`

Only `date` and `period` are required. `period` is `0000-1200` or `1200-2400`, local time.
`precip` is `none`, `drizzle`, `rain`, `snow`, `sleet`, `freezing rain`, `hail` or
`thunderstorm`, the worst in the half day even if it is only a slight chance. The notes
have the full wording. COA Builder's `docs/WEATHER-IMPORT.md` lists the other units and
spellings, which this app reads too. This app reads past the pressure and does not use it.

## Hourly file

`time, temp_c, feels_like_c, wind_kt, gust_kt, wind_dir, vis_km, ceiling_ft, cloud_pct,
humidity_pct, precip_chance_pct, precip_mm, snow_mm, weather, day_high_c`

- `time` is local with its UTC offset, such as `2026-12-24T13:00-07:00`.
- `feels_like_c` is the heat index when hot and the wind chill when cold.
- `weather` is in the forecast's words, separated by semicolons, or `none`.
- `day_high_c` is the published high, which can fall between hours.
- There is one day more than the chart shows, for a crossover after midnight.

## Known differences

- Each app marks its own edits and asks first, but COA Builder does not read or write the
  `edited` list in the first line, so marks do not move between them.
- The two apps rate with different limits. Ours are from ATP 2-01.3. COA Builder's are
  examples.

## Changing the format

Change `adapters/weather_files.py` here and `src/adapters/files/weather-csv.js` there
together. Both test against the same file: `tests/exchange/half-days.csv` here and
`tests/fixtures/exchange/half-days.csv` there.
