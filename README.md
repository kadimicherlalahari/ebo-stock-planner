# TechnoSport EBO Stock Planner

Upload the EBO master Excel (one row per SKU per store, one column per month). The app runs a fixed
14-step method on every store and shows one dashboard page per store: which options (style + colour)
to carry, how many units of each SKU (style + colour + size) to stock, and why.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Upload the file in the sidebar (or type its path). Reading the 47 MB file takes about 15 seconds the first
time; after that it is cached. A store page recalculates in under a second; the Network page plans all
stores in about 20 seconds.

Tests (need the data file; found via `$EBO_FILE`, `data/ebo_master.xlsx`, or `~/Downloads/EBO SKU x Store x Month*.xlsx`):

```bash
pytest -q
```

## Files

| File | What it holds |
|---|---|
| `pipeline.py` | All planning logic (steps 1–14). No Streamlit; can be used and tested on its own. |
| `app.py` | Streamlit dashboard: Store page and Network page. |
| `store_settings.csv` | Per-store measured carpet area and restock / delivery days, saved from the sidebar. Created on first save. |
| `tests/test_pipeline.py` | HSR-EBO checks with default settings, the company rule, and the whole network. |
| `ref/pipeline_reference.py` | The original reference implementation, kept for comparison. |

## The 14 steps

1. **Select the store** – keep its rows; drop "Never sold" rows (and rows with no style or colour).
2. **Group** – Men / Women / Kids × Upper / Bottom / Innerwear, or Caps, Briefs, Accessories, from SKU prefix and category.
3. **Style type** – neck type for upper wear, product type for bottoms and innerwear; Sleeve and Fit for upper wear.
4. **Options** – group + style + colour; monthly units = sum of their sizes.
5. **Active window** – from the option's first sale month to the latest month.
6. **Sales pattern** – ADI and CV² of sale months → Smooth / Erratic / Intermittent / Lumpy, or Too new / too few sales.
7. **Direction and season** – last 3 vs prior 6 months (±25%); seasonal factor = last year's next 3 ÷ same 3 months, capped 0.5–2.0.
8. **Forecast daily rate** – last-3-month rate, corrected for broken L/XL sizes, × seasonal factor; daily SD kept for safety stock.
9. **Movement and hero** – Fast / Medium / Slow by cumulative share of forecast (60 / 90%); hero = top 30% of styles.
10. **Range** – option cap = carpet area × 1.75 ÷ 8 (implied area if not measured); slots per group by forecast share; carry eligible options in forecast order.
11. **Depth** – Days (hero 60, Smooth/Intermittent 30, others 45; min 8) or Restock (cycle + safety stock).
12. **Size split** – store × group × style-type size curve (last 6 months); at least 1 per size and 2 for L and XL.
13. **Store check** – days on hand, total ÷ display, demand covered.
14. **Valid options %** – carried options that can hold L, XL and M or 2XL with 3+ sizes ÷ carried letter-size options.

Stores with no sales in the last 3 months get a short "no plan" message instead of a page.

## Results on the supplied file (default settings)

HSR-EBO: 2,321 options with history, 1,139 selling, 795 eligible; implied area 2,992 sq ft, option cap 654,
640 carried; forecast 187.0 units/day; 9,801 SKU units, 52.4 days on hand; total ÷ display 1.91×; demand
covered 86%; valid options 90%. With hero at 90 days: 13,447 units, 71.9 days. Restock rule: 5,908 units.

Network: 86 stores planned, 2 skipped (TSPL DHAVANGIRI EBO, TSPL-EMALL-EBO), median 396 options per store.

The vectorised pipeline gives the same option decisions, movement labels and forecasts as the reference
for all 88 stores, in about 0.2 s per store instead of about 9 s.

## Notes on choices

- **One label differs from the reference on purpose.** The reference marks an option "Growing" when it sold
  nothing in the last 9 months (prior 6 = 0). Here any option with zero sales in the last 3 months is
  "Stopped selling", as the method describes. Direction is a label only; no plan number changes.
- **Planned units and days on hand are at SKU level**, after the size minimums (1 a size, 2 for L/XL). That is
  what the store holds, and matches the method document (9,801 units, 52 days). The option-level depth before
  size minimums is kept in the export as `Option units`.
- **Seasonal factor** needs 15 month columns (last year's same and next 3 months). With fewer it is 1.0.
- **Days in the last 3 / prior 6 months** are counted from the month names (92 and 181 for this file).
- **Group target shares**: typed groups get their target share; the other groups share the rest in proportion to their sales.
- **Per-store facts** (measured area, restock and delivery days) override the sidebar defaults for that store,
  on both pages.
- The Network download holds every carried SKU for every store as CSV (Excel would be slow at this size).

## Look

`ui.py` holds the visual world (a bright, tidy shop shelf): warm paper canvas, rounded white cards, one candy
colour family per group (Men blue, Women berry, Kids mint, Briefs grape, Caps lemon, Accessories slate), drawn
garment icons, Bricolage Grotesque for headings and Nunito Sans for text. The store header shows a
"Shelf-ready" badge only when the plan meets the days-on-hand, total ÷ display and valid-option targets.

## Deploy (Streamlit Community Cloud)

The sales file is not in the repo (`.gitignore` excludes Excel files); users upload it in the app.

1. Go to https://share.streamlit.io and sign in with GitHub.
2. **Create app** → pick this repo, branch `main`, main file `app.py`, Python 3.11 → **Deploy**.
3. Uploads up to 300 MB are allowed (`.streamlit/config.toml`).

Note: `store_settings.csv` lives on the app server, which Streamlit Cloud resets on restart, so saved store
facts do not survive a redeploy there.
