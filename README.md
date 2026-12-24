# Weather and light

Light, illumination and weather charts for IPOE, in a browser or as PowerPoint slides.

## Run it

```
uv run uvicorn weather_light.adapters.api:app
```

Then open http://127.0.0.1:8000. Enter a location, its time zone and the first day, and
choose **Show charts** or **Download PowerPoint**.

Light data is worldwide, from the US Naval Observatory, with calculated values for what
it does not supply or when it is down. Weather is from the National Weather Service and
covers the United States only.

## Use your own weather

- **Type in weather** starts an empty chart for any place in the world.
- **Open file** reads a half-day or hourly CSV file, from this app or COA Builder.
- **Edit values**, under the weather chart, changes a forecast. The page asks first,
  because your edits then replace the original. Each one is marked with what it was, and
  the original is kept.
- **Half-day CSV** and **Light CSV** save files that COA Builder opens offline.

[docs/exchange-format.md](docs/exchange-format.md) describes the files. The server does not
keep files or edits: the open page holds them, so save a file before closing it.

## Before planning with it

The effects ratings are based on example thresholds with corrections of our own.
[docs/chart-decisions.md](docs/chart-decisions.md) lists them, and says how to use your
unit's numbers instead.

## Put it on a server

Pages are compressed, and browsers keep the styles and script until they change. To
have data ready for the places used most, name them before starting:

```
export WEATHER_LIGHT_PLACES="43.6135,-116.2035,America/Boise; 25.79,-80.29,America/New_York"
```

Each is a latitude, longitude and time zone. Their forecasts are renewed every 20 minutes
for as long as the server runs, and by each worker if there are several. There is no
sign-in or limit on requests, so add those in front of it before making it public.

## Data as JSON

`/light` and `/weather` take `lat`, `lon`, `time_zone`, `start` and `days`. Details are at
`/docs`.

## Check changes

```
uv run pytest
uv run ruff check
uv run ty check
```
