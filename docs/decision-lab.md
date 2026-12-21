# Decision lab

Try [Decide](http://localhost:8080/decide) with the bundled demo. Keep 16 GB RAM locked and ask for OLED, at most ₹50,000 and at most 1,300 g. No demo laptop satisfies all four. Save scenario A, raise the price ceiling to ₹56,990, then check the Lenovo offer. Restore A and try another compromise. You can also start from a search such as `OLED laptop under 50000`. Search requirements start locked. Unlock only what you are willing to change.

![Facet Decision lab showing the effect of removing the panel requirement, comparing scenarios and changing priorities on a historical catalog](../media/decisions.gif)

The recording uses a larger historical catalog. On those 1,328 laptop offers, dropping the panel requirement admits four offers. Keeping OLED and the weight limit requires ₹95,700. Allowing 1,700 g instead brings the OLED threshold down to ₹53,990. Missing panel values do not count as verified OLED.

## How a decision is made

1. `POST /api/decisions` reads one catalog snapshot. It checks every offer in the chosen category against fixed filters and locked goals. A stale version returns HTTP 409. Counts include separate sellers. Rejection counts overlap.
2. The [decision engine](../ai-service/services/search/decisions.py) excludes offers missing a requested numeric value. For each flexible numeric miss it charges `priority × |actual − target| / max(target, 1)`, with a small positive floor for strict inequalities. A missing or different panel costs its full priority. The weights describe the shopper’s preferences.
3. The engine sorts objective vectors and keeps the Pareto frontier. Lower price is always an objective. The other directions follow the requested bounds, with distance used for equality. A candidate survives when no alternative is at least as good everywhere and strictly better somewhere. This scan can be quadratic for a large frontier.
4. Results prioritize lower loss, fewer changes, objective order and stable ID. The simulator checks single-priority changes against the whole frontier. It also proposes up to eight edits grouped by affected fields, preferring fewer fields and then lower weighted loss. It recounts the catalog for every proposed change. These are discrete catalog thresholds, with no guarantee about products outside the catalog.

## Historical catalog

The optional local build combined 1,724 priced Flipkart listings with 991 offers from a [pinned Smartprix laptop export](https://github.com/krrishrana962-DATA/Smartprix-Laptop-Dataset---Data-Cleaning/tree/bfa9afa57316a4cd1ca191252312c4c48c74cd7d). The importer checks the Smartprix file hash, keeps source IDs distinct and collapses duplicate records within each source. These are historical prices. Only 43 laptop offers have recognized panels. Spec score is supplied by the source. Battery capacity and listed runtime are distinct fields. Images may fall back to illustrations.

Raw exports are excluded from Git. With the Python dependencies installed, put your own `flipkart_laptops.csv`, `flipkart_mobile_data.csv` and `flipkart_earphones.csv` in one input directory and download the pinned `Cleaned.csv`. Use new output paths.

```sh
cd ai-service
mkdir -p .local
python -m tools.build_catalog /path/to/exports .local/mixed.json
python -m tools.marketplace .local/mixed.json /path/to/Cleaned.csv .local/market.json
python -m tools.evaluate_decisions .local/market.json
```

The evaluator runs offline. To replace the demo, publish the resulting JSON through **Upload** as an administrator. Verify redistribution rights before sharing any third-party data or images.
