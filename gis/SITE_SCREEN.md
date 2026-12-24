# Site screen: rules and evidence

`smr_sites.csv` holds one row per location, with the evidence, its source and the result of each layer. This note gives the
rules. The screen is preliminary and does not establish regulatory suitability.

| Layer | Rule | Basis |
|---|---|---|
| Seismic | Fail if peak ground acceleration (475-year) exceeds 0.30 g | Threshold chosen by the authors, after the value Eskom cites as typical for nuclear design (Nuclear-1 EIA, Appendix E4) |
| Cooling water | Flag if water stress is high and the site is not coastal | Authors' rule |
| Population | Average density over the full circle at most 193 persons per km2 (500 per square mile): 6,210 people within 3.2 km, 155,261 within 16 km | NRC Regulatory Guide 4.7, as quoted in SECY-20-0045. Applying it at 3.2 and 16 km is the authors' choice |
| Protected areas | Fail only if a third party's statutory protected area overlaps the 0.4 km footprint; flag if one lies elsewhere in the zone; a reserve the licensee keeps as its own buffer passes (`pass*`) | Authors' rule. The `strictPA` columns instead fail any protected area inside the radius |

A location fails at a radius if any layer fails. It is conditional if any layer has a flag or a data gap. Otherwise it passes.
Columns: `eligible_site_boundary` is 0.4 km, `eligible_2mi` is 3.2 km and `eligible_10mi` is 16 km.

## Limits

- Population is a published count for Duynefontein and Bantamsklip. Elsewhere it is district census density times land area
  in the circle, which assumes people are spread evenly.
- Lenya passes because the density is averaged over the full circle, much of which is lake (44% at 3.2 km, 60% at 16 km). On
  land alone it is 330 persons per km2, above the limit. `model_v4/lenya_stress_r1.py` tests this.
- ThinkHazard classes are district or national bands. They bound ground acceleration and do not measure it.
- The Eskom acceleration values come from a method that Eskom describes as suitable for ranking. Their exceedance level is
  not stated. A 2024 update gives 0.36 g for Duynefontein, which would fail the rule.
- The World Database on Protected Areas was not checked. Flags come from site studies and named reserves.
- The coastline is mapped at 1:10m. Thyspunt falls just offshore in it, so its 0.4 km land area is zero there.

`scripts/screen.py` recomputes land areas and distances. It overwrites `site_city_distance.csv` with the same values.
