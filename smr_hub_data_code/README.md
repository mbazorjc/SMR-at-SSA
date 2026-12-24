# Data and code: site screening and break-even cost of small modular reactors for compute hubs

Accompanies: *Where Could a Small Modular Reactor Supply a Compute Hub? Site Screening and Break-Even Cost in Nigeria,
Kenya and South Africa* (J. C. Mbazor, C. Lu, A. Ekedegwa).

The package holds the inputs, the code that turns them into results, and the resulting tables. The scripts that draw the
figures are not included; they are available from the corresponding author.

## Check it yourself

Tested with Python 3.13 and the package versions in `requirements.txt`. No internet access or key is needed.

```
pip install -r requirements.txt
python3 run_all.py          # about 5 minutes; uses the saved hourly supply solutions
python3 run_all.py --full   # about 15 minutes; also solves the 216 hourly programmes again
```

`run_all.py` checks every file against `SHA256SUMS.txt`, rebuilds the results, compares 12 result tables with the released
ones, and checks 36 groups of numbers quoted in the paper. It overwrites `model_v4/results`, so a second run reports the
rebuilt files whose bytes differ (rounding, workbook date) in its first line. Unzip again for a clean start.

To check one break-even value by hand, open `model_v4/results/break_even_check.xlsx`. It works out the Lenya to Nairobi
case with live formulas.

## Contents

| Path | What it holds |
|---|---|
| `model_inputs.csv` | Every cost, tariff, fuel price, exchange rate and assumption, with source, location and status |
| `model_inputs/` | Extract of the NREL Annual Technology Baseline 2024, exchange rates, city coordinates, South African tariff hours, 2023 solar and wind profiles |
| `inputs_from_paper1/` | Network inputs from the companion study, with a data dictionary |
| `gis/` | Site table with evidence, site notes, distances, Natural Earth land and lakes |
| `hub_milp.py`, `hub_milp_reliability.py` | Hourly least-cost supply programme and the single-contingency rule |
| `model_v4/` | Analysis scripts |
| `model_v4/results/` | Result tables |
| `reported_values.csv` | Passages of the paper that quote the checked numbers |

| Script in `model_v4/` | What it produces |
|---|---|
| `node_costs_v4.py` | Local supply cost: 216 programmes of 8,760 hours |
| `reactor_analysis_v4.py`, `extra_v4.py` | Break-even costs; sensitivities to cost of capital, gas price and single inputs |
| `siting_v4.py` | Facility location, first implementation |
| `revision_r1.py` | Whole reactor units; second implementation of facility location, checked against the first and against enumeration; hourly dispatch after each single outage |
| `lenya_stress_r1.py` | Population screen at Lenya under other densities, years and positions |
| `verify_v4.py` | Break-even recalculated without the other scripts |
| `make_tables_r1.py`, `make_workbook_r1.py`, `check_paper_numbers.py` | Supplementary tables, workbook, number check |
| `paper2_model_v3.py`, `paper2_node_costs_v3.py` | Shared functions |

In result tables, `r1_` and `r4_` are only version labels.

## Read this before reusing the data

- **The screen is preliminary.** It does not establish that any location is suitable or licensable.
- **Lenya's coordinate is not official.** The authors supplied it. The coordinates of Itu and Geregu are approximate.
- **Populations are mostly estimates**: district census density times land area, assuming people are spread evenly.
- **Protected areas were not checked against a global database.** No water-stress value was obtained for Itu.
- **Some inputs come from secondary sources or are declared assumptions**, such as the 2026 gas prices, the Kenyan tariff
  and the cost of a tie line. The `status` column of `model_inputs.csv` says which.
- **Reactor costs are projections** for cost year 2030, not prices of a built plant.
