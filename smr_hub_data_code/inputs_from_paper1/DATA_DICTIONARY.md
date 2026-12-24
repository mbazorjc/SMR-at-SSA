# Network inputs from the companion study

Three tables from *Destination Networks and Observed Path Diversity for Compute Hub Screening in Nigeria, Kenya and South
Africa* (J. C. Mbazor, C. Lu, A. Ekedegwa). The measurements behind them are deposited with that paper.

**`p1_pair_thresholds.csv`**: one row per day, city and gateway. The break-even paper uses the five original gateways.

| Column | Meaning |
|---|---|
| `day`, `cc`, `node`, `gateway`, `dest_network` | Date (UTC), country, city, destination, destination network |
| `source` | Label of the harvest the row comes from |
| `n_vantages`, `n_evidenced` | Measurement points in the city; those whose path shows a European exchange. Fewer than two means the pair is untested for a second path |
| `lambda_nu1_ms` | Lowest round-trip budget at which the pair qualifies with one path (ms) |
| `lambda_nu2_opt_ms`, `lambda_nu2_con_ms` | The same with two paths; `opt` credits one direct path and `con` does not. `inf` means never reached |

**`p1_landing_clusters.csv`**: cable landings in the study countries, joined when at most 25 km apart. `cables` lists the
systems that the TeleGeography map draws to the cluster, planned systems included. The map is stylised, so only the
connections and the landing points are used, never route lengths.

**`p1_landings_study.csv`**: the landings, with coordinates and the cluster each belongs to.

Counts of separate paths depend on what the traceroutes show. An exchange that is not visible can make two paths look
separate. Whether two paths share a cable is unknown.
