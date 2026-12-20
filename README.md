# Facet · E-commerce Product Intelligence Engine

Facet searches a product catalog by meaning, exact terms and constraints. A shopper can ask for **“Laptops under ₹50,000”**, choose from four qualifying demo models and find cheaper alternatives. A developer can replay the query to inspect rejected products, ranking changes and time spent at each stage.

![Facet demo showing a budget search, two selected laptops, side-by-side comparison and a ranking trace](media/demo.gif)

[Run locally](#run-locally) · [Architecture](#architecture) · [Benchmarks](#benchmarks) · [Verification](#verification)

## Run locally

From the repository root, with Docker and Compose v2 installed, run

```sh
docker compose up --build -d --wait
```

Open **[localhost:8080](http://localhost:8080)**. The first build needs internet access to fetch packages and three pinned model snapshots. Inference runs on CPU. No API key, GPU or manual import is required.

- **Search** for `laptop excluding HP, preferably Lenovo, under 60k`. Inspect the hard filters and the softer brand preference. Open a product for specs and alternatives.
- **Refine** a search with filters or a follow-up such as `cheaper than the second one`. Undo restores the previous query and selections. This is rule-based session context, with a limited Hindi and Hinglish vocabulary. Try `५०००० से कम लैपटॉप` or `laptop 50 hazar se kam`.
- **Photo search** scores categories and product captions using CLIP. Categories above 500 offers use a hybrid shortlist of up to 250 candidates. Upload JPEG, PNG or WebP up to 5 MB and 12 megapixels. The service discards the image after inference.
- **Saved** holds a registered shopper’s wishlist. Open the Lenovo Yoga Slim 7 in the demo for two sellers and review evidence. Review insights count mentions using a small aspect and sentiment dictionary. They can miss context such as sarcasm.
- **Compare** up to three products. Toggle *Differences only* or request a summary of the price gap.
- **Debugger** runs an uncached trace. Select LambdaMART or cross-encoder reranking and select a candidate to follow its position across the ranking stages. Traces use the local parser and stay out of shopper analytics.
- **Analytics** shows search volume, cache hits, latency, failures and empty results over the last 24 hours.
- **Upload** (administrator) validates a CSV or JSON file up to 50 MB. Publishing replaces the searchable catalog. Use stable IDs so unchanged items can reuse embeddings. The [18-offer example](ai-service/demo.csv) uses illustrative prices, reviews and specifications.

Set `FACET_PORT=8081` before the command if port 8080 is occupied. Run `docker compose down` to stop the stack. Docker volumes preserve published data. To restore the demo after testing an upload, publish the sample CSV again.

| Catalog | Compare |
| --- | --- |
| [![Desktop product grid](media/catalog.png)](media/catalog.png) | [![Two laptops compared by price, RAM and other specs](media/compare.png)](media/compare.png) |

[Mobile catalog](media/mobile.png) · [Ranking debugger](media/debug.png)

### Catalog administration

Register in **Saved → New account**. To enable publishing for a specific registered username, the operator runs the following command locally, replacing `YOUR_USERNAME`, then refreshes the page.

```sh
docker compose exec gateway node promote.js YOUR_USERNAME
```

The upload page shows pending jobs, retry attempts, errors and completed revisions. Use **Restore** to republish a previous revision. Stable supplier IDs preserve wishlists across price changes. Use `seller` with `mpn` and brand or a valid GTIN for matching offers. Put review strings in the CSV `reviews` column separated by `|`.

## Architecture

```text
Browser ── React served by Nginx ── /api ── Express ── FastAPI
                                                         │
                   ┌──────────────────┬──────────────────┼────────────────┐
                PostgreSQL         Qdrant              Redis           SQLite
               revisions &        vectors &          short-lived       numeric
               publish jobs       active alias       result cache      metrics
                   │                  │
                   └── retry worker ──┘
```

**Retrieval.** The [query parser](ai-service/services/query_plan.py) corrects common typos, normalizes units and separates exclusions, requirements and preferences. [Hybrid retrieval](ai-service/services/vector_service.py) combines in-memory BM25 and MiniLM vector search with reciprocal rank fusion. Hard constraints restrict candidate eligibility. The [adaptive policy](ai-service/services/ranking_policy.py) can spend extra compute on intent-heavy queries, preserve model matches and diversify near ties. Its time budget is a soft estimate.

**Publication.** [PostgreSQL](ai-service/services/postgres_catalog.py) holds catalog revisions and durable jobs. The API checks the staged revision and enqueues publication. The worker claims the job under a PostgreSQL advisory lock and performs indexing outside a database transaction. Small changes create a new Qdrant layer with changed points and deletion markers. A full snapshot bounds the chain at five layers. Readers pin one snapshot and publication switches the active alias. The same worker resumes pending jobs after interruptions. The alias switch and PostgreSQL acknowledgement are separate operations. Replaying an already-published version avoids re-embedding it.

**Failure handling.** A Redis outage bypasses the five-minute cache. If dense retrieval fails after a snapshot is loaded, search can fall back to BM25. An unavailable reranker leaves the hybrid order in place. If the active version cannot be verified, the API returns an error. The [integration test](ai-service/tests/test_live_publication.py) exercises concurrent reads during publication.

**Local boundary.** Only the web port binds to the host, on loopback. The Compose gateway restricts uploads, publication and job history to administrators. It uses scrypt password hashes, seven-day HTTP-only session cookies and rate limits on sign-in and registration. Search traces and aggregate analytics are available to guests. Keep the stack private. Standalone development servers without ACCOUNTS_URL lack the Compose access controls. The default comparison uses catalog data. Passing `GROQ_API_KEY` to Compose enables optional external processing of queries and product details. Leave it unset to keep those operations local.

## Benchmarks

### Ranking on independently judged products

The [title-only LambdaMART model](ai-service/models/esci.txt) trained on **419,653 pairs across 20,888 queries** from the US small split of the [Amazon Shopping Queries Dataset](https://github.com/amazon-science/esci-data/tree/7916cdf6ab75a462e77f20ab40428a10923998d5). The [held-out run](benchmarks/esci.json) compared both rankers on identical judged candidate pools across **8,956 queries** and 181,701 pairs. There were no overlapping query strings after case and whitespace normalization.

| Ranking method | nDCG@5 |
| --- | ---: |
| BM25 computed within each candidate pool | 0.72509 |
| LightGBM LambdaMART | 0.75037 |

This measures reranking on supplied candidates. It cannot establish storefront conversion, full-catalog recall or improvements on the local demo. Grades were 3, 2, 1 and 0 for exact, substitute, complement and irrelevant respectively, with exponential gains. This is a project-specific metric. The [training script](ai-service/train_esci.py) checks SHA-256 digests for both source files. Raw marketplace rows are excluded from Git.

To reproduce the model after creating the Python environment below, run from `ai-service`. This downloads roughly 1.16 GB and regenerates the bundled model.

```sh
pip install duckdb==2.0.1
mkdir -p .local/esci
for part in examples products; do
  file="shopping_queries_dataset_${part}.parquet"
  curl -fL --retry 3 "https://media.githubusercontent.com/media/amazon-science/esci-data/7916cdf6ab75a462e77f20ab40428a10923998d5/shopping_queries_dataset/$file" -o ".local/esci/$file"
done
python train_esci.py
```

Use **Debugger → LambdaMART** for a trace or set `SEARCH_RERANK=learned` to enable it for ordinary searches. [train_ranker.py](ai-service/train_ranker.py) also accepts two disjoint completed review directories and an output filename.

### Retrieval at 100,000 synthetic products

The [initial run](benchmarks/distinct-100k.json) encoded 100,000 distinct descriptions in **377.96 s**. Two edits and one deletion took **10.12 s**, wrote three points and recomputed one embedding. Three concurrent reads completed during publication.

| Same 99,999-product snapshot after the update | p50 | p95 | p99 | Searches/s |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 552.36 ms | 972.21 ms | 1,153.65 ms | 5.02 |
| [Optimized](benchmarks/optimized-100k.json) | 294.74 ms | 473.26 ms | 500.99 ms | 10.07 |

The optimized path precomputes BM25 contributions, narrows candidates by category and brand, and sends the smaller inclusion or exclusion set to Qdrant. Each run used 100 requests, five repeating queries and three clients on a Core i7-12700H with two inference threads and two CPUs allocated to Qdrant. Separate runs are sensitive to machine load. These figures cover local retrieval only and exclude HTTP, PostgreSQL, Redis, reranking, Groq and rendering.

### One million products, lexical retrieval only

[This separate workload](benchmarks/million-bm25.json) generated one million unique combinations of attributes and processed 100 shards of 10,000 titles with global term frequencies. All five hits contained all four requested terms for each of 20 synthetic queries. Reported search times sum the work per query across shards and exclude shard construction. This experiment excludes dense vectors and the HTTP stack. Run `python million_check.py` from `ai-service` to repeat it.

### Quality versus latency

The [evaluation](benchmarks/quality-comparison.json) used 60 development queries over 1,724 marketplace offers. Labels came from title phrases and filter matches. The same queries informed tuning, so these scores measure agreement with that proxy. The 323 candidates in a separate local review pool still need human grades.

| Method | Precision@5 | nDCG@5 | p95 |
| --- | ---: | ---: | ---: |
| BM25 | 0.8533 | 0.8723 | 1.60 ms |
| Dense | 0.9100 | 0.9332 | 20.45 ms |
| Hybrid | 0.9600 | 0.9799 | 21.69 ms |
| Adaptive | 0.9700 | 0.9904 | 294.67 ms |
| Always rerank | 0.9733 | 0.9929 | 657.54 ms |

Always reranking gained 0.0025 nDCG@5 over adaptive ranking and more than doubled p95. Compose defaults to `SEARCH_RERANK=auto`. Set it to `0` for hybrid only or `1` to request reranking on every search.

The [seller matching experiment](benchmarks/entity-comparison.json) missed 40 of 160 true pairs, all with expanded titles. The [alternatives experiment](benchmarks/alternatives.json) measures savings, similarity and rating across 50 seed products. Neither experiment measures real shopper satisfaction.

### Reproduce the scale workload

With Python 3.12 and a separate local Qdrant instance listening on port 6333, run the following from the repository root. The script uses a unique collection prefix and cleans it up on exit. Start with `--size 1000` for a quick check.

```sh
cd ai-service
python3 -m venv .venv
. .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu
pip install -r requirements-test.txt
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scale_check.py --port 6333 --size 100000 --clients 3 --runs 100 --distinct --batch 200
```

The current script exercises the optimized implementation. The historical baseline and quality table are recorded runs. The marketplace export is excluded from Git. For a compatible indexed catalog, [evaluate.py](ai-service/evaluate.py) accepts [query and title pairs](ai-service/tests/extended_queries.json). [prepare_review.py](ai-service/prepare_review.py) and [judgments.py](ai-service/judgments.py) support a separate blinded evaluation.

## Operations

Set `SEARCH_EXPERIMENT=true` when starting Compose to enable a signed-in hybrid versus adaptive comparison. The gateway assigns each account to one group. It records the product IDs shown and the first result opened within an hour. The admin analytics view reports search-level click rates over 30 days. Guest searches are excluded. No real-user lift has been measured.

To add local monitoring, use the following command from the repository root.

```sh
docker compose -f docker-compose.yml -f compose.monitor.yaml up --build -d --wait
```

[Grafana](http://localhost:3001/d/facet) displays request rates, p95, failures and service availability from [Prometheus](http://localhost:9090). [Jaeger](http://localhost:16686) connects gateway requests with FastAPI spans. The monitoring ports are loopback-only. Use the same pair of Compose files with `down` to stop them.

## Verification

With a fresh demo running, execute `python3 scripts/smoke.py` from the repository root. It checks pagination, budget filtering, cache reuse, model inference, comparison, recommendations, analytics and direct navigation without replacing catalog data.

[GitHub Actions](.github/workflows/ci.yml) runs the following checks on pushes and pull requests.

| Area | Command from the indicated directory |
| --- | --- |
| React client · Node 24 | `cd client && npm ci && npm test && npm run lint && npm run build` |
| Express gateway · Node 24 | `cd server && npm ci && npm test` |
| Search service · Python environment above | `cd ai-service && python -m pytest -q` |
| Compose application | `docker compose up --build -d --wait && python3 scripts/smoke.py` |

The database integration tests require a disposable PostgreSQL database in `TEST_CATALOG_DATABASE_URL` and a local Qdrant port in `TEST_QDRANT_PORT`. Tests that need those resources skip when they are absent. CI supplies both.


Run `python3 scripts/recovery.py` to create a separate disposable stack, interrupt publication and verify recovery, rollback, role restrictions, wishlist persistence and click deduplication. It removes its own containers and volumes on exit. The [recorded drill](benchmarks/recovery.json) completed publication on attempt two, then checked 40 searches with eight concurrent clients against the demo. This is a correctness test.
