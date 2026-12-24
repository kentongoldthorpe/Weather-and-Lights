# Where each formula comes from

Every formula the app uses, where it is in its source, and how we checked it. Numbers in
brackets match the works cited on the page and the last slide (`adapters/method.py`).

| Formula | Source | Where | How we checked it |
|---|---|---|---|
| Height of the sun | [12] NOAA | Page 1, solar zenith angle | Read. NOAA gives the angle from overhead, so its cosine is our sine |
| Sunlight, clear sky | [1] Haurwitz | Constants 1098 and 0.059 | Read in the [pvlib documentation](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.clearsky.haurwitz.html), not the original |
| Sunlight under cloud | [2] Kasten and Czeplak | Constants 0.75 and 3.4 | Read in [Perez et al., equation 2](http://newmaeweb.ucsd.edu/groups/kleissl/255/PerezetalForecastSolarRadWeather.pdf), not the original |
| Vapor pressure | [3] FAO 56 | Equation 11, and humidity as in equation 19 | Read |
| Clear sky emissivity | [4] Brutsaert | Constants 1.24 and 1/7, vapor pressure in hPa | Read in [a 2023 evaluation, equation 1](https://esd.copernicus.org/articles/14/1363/2023/), not the original |
| Heat from the sky, with cloud | [5] Unsworth and Monteith | Abstract | From the abstract, as quoted by a search. We have not read the paper |
| Heat exchange with air | [6] McAdams | 5.7 + 3.8 v | Read in the EnergyPlus reference, not the original |
| Heat gained by a surface | [6] EnergyPlus, [13] Deardorff | Outside heat balance; Deardorff equation 4 | Read. Both add sunlight, sky and air heat as we do |
| Drying of damp soil | [14] Mihailović et al., [3] FAO 56 | Equations 1 and 2, "β" form; FAO equation 8 | Read. See below |
| Steel temperature | [15] Lienhard and Lienhard | Section 1.3, lumped-capacity solution | Read in the 4th edition |
| Soil temperature | [16] Kroes and van Dam, [13] Deardorff | Equation 9.3; Deardorff table 1 and equation 4 | Read |
| Crossover | [17] FM 34-81-1 | Appendix F: a target without an internal heat source reaches the temperature of its background | Read |
| Sunrise, sunset, twilight | [12] NOAA, [18] Naval Observatory | Page 2; definitions of 0.833, 6 and 12 degrees | Read |
| Part of the moon lit | [19] University of Coimbra | Phase angle and elongation | Read. See below |
| Wind chill | [20] National Weather Service | Under the chart. For 50 °F or less and more than 3 mph | Read, and four values checked against the chart |
| Heat index | [21] Weather Prediction Center | Rothfusz regression, its two adjustments, and the simple formula under 80 °F | Read, and four values checked against the chart |

Wind chill and heat index are worked out only for typed, edited or half-day values. The
forecast service supplies its own for each hour. The dew point in the half-day file is
the vapor pressure formula [3] solved for temperature.

## Steps of our own

- **Drying.** The source gives (ρ cₚ / γ) β (eₛ − e) / rₐ. The heat exchange h is
  ρ cₚ / rₐ, so this becomes β h (eₛ − e) / γ, with our w as β. We use γ = 0.066
  kPa/°C, for near sea level. FAO equation 8 gives 0.054 at 1,800 m, so we make damp soil
  dry a little slowly in high places.
- **Steel.** The source has heat exchange with air only. We add sunlight and heat from
  the sky, and assume that heat enters from one side.
- **Moon.** The source uses (1 + cos i) / 2, where i is the angle at the moon. We take i
  as 180° − ψ, because the sun is so much farther away than the moon.
- **Sun and moon positions** come from the Astral package. Its moon formulas are from
  Van Flandern and Pulkkinen (1979), [Low-precision formulae for planetary
  positions](https://doi.org/10.1086/190623).

## Values, which are our assumptions

| Value | Ours | What we found |
|---|---|---|
| Steel heat capacity | 3.7 MJ/m³K | [A36 steel](https://www.makeitfrom.com/material-properties/ASTM-A36-SS400-S275-Structural-Carbon-Steel): 470 J/kgK × 7,900 kg/m³ = 3.7 |
| Dry soil | k 0.4, C 1.4 | [Simpson, table 13.1](https://bookdown.org/huckley/Physical_Processes_In_Ecosystems/soilheatflow.html): sandy 0.30 and 1.28, clay 0.25 and 1.42 |
| Damp soil | k 1.4, C 2.4 | Same table, 20 percent water: sandy 1.80 and 2.12, clay 1.18 and 2.25 |
| Paint, sunlight absorbed | 0.85 | No source for Army paint. One dark green commercial coating is 0.75, and black paints are 0.91 or more |
| Paint, heat emitted | 0.92 | About 0.9 for most paints |
| Soil wetness | 0.2 | No source |

**Paint matters.** We tried 0.70 in place of 0.85 for three made-up clear days: Boise in
winter and summer, and Miami in winter. The main change was the end of the morning window
for thick steel, 1.2 to 2.2 hours later. A measured value for Army paint would help most.
