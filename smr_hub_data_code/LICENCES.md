# Terms of use

**Authors' own work.** The authors choose the licence on the Zenodo form. It covers the code, the result tables and the
compiled input tables. It does not extend to the third-party material below.

| Material | Source | Terms |
|---|---|---|
| `model_inputs/wind_*.json` | renewables.ninja (https://www.renewables.ninja) | CC BY-NC 4.0: non-commercial use, with credit. Cite Staffell and Pfenninger (2016), doi:10.1016/j.energy.2016.08.068 |
| `model_inputs/pv_*.json` | PVGIS 5.3, SARAH3 (European Commission, Joint Research Centre) | Free, no restriction on use |
| `model_inputs/atb_extract.csv` | NREL Annual Technology Baseline 2024, doi:10.25984/2377191 | CC BY 4.0. Rows were selected; values are unchanged |
| `model_inputs/fx_2023_2024.json` | World Bank, World Development Indicators, PA.NUS.FCRF | CC BY 4.0 |
| `gis/ne/` | Natural Earth, 1:10m land and lakes | Public domain |
| Cable and landing names in `inputs_from_paper1/` | TeleGeography Submarine Cable Map, through the GeoLibre open-data gallery | CC BY-SA 4.0: credit TeleGeography and share adaptations under the same licence |
| Latency values in `inputs_from_paper1/` | Derived from RIPE Atlas (RIPE NCC) measurements | RIPE Atlas Service Terms and Conditions; credit the RIPE NCC |
| `model_inputs.csv`, `gis/smr_sites.csv` | Tariffs, prices, census counts and site studies, linked row by row | Facts compiled from the linked sources. Cite the original when reusing a value |

## How the 2023 profiles were obtained

- Wind: renewables.ninja, MERRA-2, Vestas V90 2000, hub height 100 m, 1 kW, at the coordinates in `model_inputs/sites.csv`.
- Solar: PVGIS 5.3, PVGIS-SARAH3, 1 kWp, 14% loss, free-standing, optimised angles. For Cape Town, Nairobi and Chuka the
  optimiser returned an implausible tilt, so the azimuth was fixed towards the equator and only the tilt was optimised.
- Only the five cities that the 216 programmes use are included.
