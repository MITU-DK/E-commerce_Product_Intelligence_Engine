# Benchmarks

Every number comes from a recorded run in [benchmarks/](../benchmarks/). Absolute figures depend on hardware.

## Decision correctness on 2,715 historical offers

The [evaluation](../ai-service/tools/evaluate_decisions.py) sweeps 54 generated laptop and phone scenarios with locked RAM and flexible price plus weight or battery capacity. An independent pairwise check using the same normalized values agreed on all 891 frontier memberships. All 138 proposed edits reproduced their stated counts. All 21 searches with zero exact results had an alternative satisfying the lock. Twelve distinct offers took first place.

| Local operation | Median | p95 |
| --- | ---: | ---: |
| Eligibility and exact count only | 0.34 ms | 0.51 ms |
| Decision including frontier, edits and priority changes | 1.98 ms | 3.09 ms |

The [recorded run](../benchmarks/decisions.json) measures sequential in-process calls after normalization. It excludes HTTP, indexing and rendering. The decision function handled about 513 scenarios per second. The evaluator process peaked at 54.4 MiB RSS on Linux. This excludes the application stack. On recovered cases mean weighted loss was 3.43 for the optimizer, 3.51 for cheapest eligible and 5.82 for fewest changes then price. The optimizer directly minimizes that metric. Shopper preference and conversion remain untested.

## Ranking on independently judged products

The [title-only LambdaMART model](../ai-service/models/esci.txt) trained on **419,653 pairs across 20,888 queries** from the US small split of the [Amazon Shopping Queries Dataset](https://github.com/amazon-science/esci-data/tree/7916cdf6ab75a462e77f20ab40428a10923998d5). The [held-out run](../benchmarks/esci.json) compared both rankers on identical judged candidate pools across **8,956 queries** and 181,701 pairs. There were no overlapping query strings after case and whitespace normalization.

| Ranking method | nDCG@5 |
| --- | ---: |
| BM25 computed within each candidate pool | 0.72509 |
| LightGBM LambdaMART | 0.75037 |

This measures reranking on supplied candidates. It cannot establish storefront conversion, full-catalog recall or improvements on the local demo. Grades were 3, 2, 1 and 0 for exact, substitute, complement and irrelevant respectively, with exponential gains. This is a project-specific metric. The [training script](../ai-service/tools/train_esci.py) checks SHA-256 digests for both source files. Raw marketplace rows are excluded from Git.

To reproduce the model after creating the Python environment below, run from `ai-service`. This downloads roughly 1.16 GB and regenerates the bundled model.

```sh
pip install duckdb==2.0.1
mkdir -p .local/esci
for part in examples products; do
  file="shopping_queries_dataset_${part}.parquet"
  curl -fL --retry 3 "https://media.githubusercontent.com/media/amazon-science/esci-data/7916cdf6ab75a462e77f20ab40428a10923998d5/shopping_queries_dataset/$file" -o ".local/esci/$file"
done
python -m tools.train_esci
```

Use **Debugger → LambdaMART** for a trace or set `SEARCH_RERANK=learned` to enable it for ordinary searches. [train_ranker.py](../ai-service/tools/train_ranker.py) also accepts two disjoint completed review directories and an output filename.

## Retrieval at 100,000 synthetic products

The [initial run](../benchmarks/distinct-100k.json) encoded 100,000 distinct descriptions in **377.96 s**. Two edits and one deletion took **10.12 s**, wrote three points and recomputed one embedding. Three concurrent reads completed during publication.

| Same 99,999-product snapshot after the update | p50 | p95 | p99 | Searches/s |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 552.36 ms | 972.21 ms | 1,153.65 ms | 5.02 |
| [Optimized](../benchmarks/optimized-100k.json) | 294.74 ms | 473.26 ms | 500.99 ms | 10.07 |

The optimized path precomputes BM25 contributions, narrows candidates by category and brand, and sends the smaller inclusion or exclusion set to Qdrant. Each run used 100 requests, five repeating queries and three clients on a Core i7-12700H with two inference threads and two CPUs allocated to Qdrant. Separate runs are sensitive to machine load. These figures cover local retrieval only and exclude HTTP, PostgreSQL, Redis, reranking, Groq and rendering.

## Search API under load at 100,000 products

[This k6 run](../benchmarks/search-load-100k.json) drives `POST /search` with unique queries against the same 100,000-offer catalog, so the result cache cannot answer. Profiling showed that the hard filters and BM25 scored every product in Python on each request. Eligibility now compares precomputed numeric and brand columns, and BM25 adds NumPy posting arrays. A new snapshot parses specifications once at load. Dense retrieval reads an unfiltered prefix and keeps allowed points, instead of sending tens of thousands of IDs to Qdrant. It falls back to the ID gate for very selective filters.

| Default adaptive ranking, 40 s closed loop | Searches/s | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: |
| Before, one process, 8 clients | 7.16 | 1,133 ms | 1,546 ms | 1,782 ms |
| After, one process, 8 clients | 48.6 | 184 ms | 322 ms | 394 ms |
| After, four workers, 16 clients | 127.6 | 75 ms | 363 ms | 476 ms |
| After, four workers, through the Node gateway | 131.6 | 70 ms | 342 ms | 442 ms |

The web client always sends a `selection` so it can show facet counts. That path ran a Python loop over every product and took 6.3 s at p50 with 8 clients (1.3 searches/s). Counting facets with the same columns brings it to 293 ms (27.8 searches/s).

With reranking off, one process went from 7.3 to 56.1 searches/s and p95 from 1,578 ms to 271 ms. The top five IDs matched on 150 of 150 random queries, so retrieval is unchanged. With adaptive reranking 29 of those 150 lists differ. The old code usually exhausted its 350 ms budget and kept hybrid order, while the faster path reranks those queries. Randomized tests compare the vectorized filters, BM25 and facet counts with the previous implementations. Loading a 100,000-product snapshot dropped from about 12 s to about 7 s with larger scroll pages, and concurrent first requests share one load. The service now loads the models and the active snapshot at startup. Set `SEARCH_WORKERS` for more processes, and note that each pins its own snapshot, about 400 MB at 100,000 products.

The gateway rate limits search to 300 requests a minute per client by default, so load tests through it need `RATE_LIMIT_SEARCH=0`. The k6 client ran on the same 20-thread laptop, with 14 GiB of RAM shared with a desktop session. Absolute numbers will differ on other hardware. Only the search path was loaded. A decision request at 100,000 offers takes about 156 ms against 1.97 s for the earlier per-product implementation ([recorded run](../benchmarks/decisions-100k.json), outputs checked equal). On the 2,715-offer historical catalog its median fell from 14.4 ms to 2.0 ms. Autocomplete still fuzzy-matches every title on one thread and takes roughly 80–150 ms per keystroke at 100,000 distinct titles when there is no prefix match.

## One million products, lexical retrieval only

[This separate workload](../benchmarks/million-bm25.json) generated one million unique combinations of attributes and processed 100 shards of 10,000 titles with global term frequencies. All five hits contained all four requested terms for each of 20 synthetic queries. Reported search times sum the work per query across shards and exclude shard construction. This experiment excludes dense vectors and the HTTP stack. Run `python -m tools.million_check` from `ai-service` to repeat it.

## Quality versus latency

The [evaluation](../benchmarks/quality-comparison.json) used 60 development queries over 1,724 marketplace offers. Labels came from title phrases and filter matches. The same queries informed tuning, so these scores measure agreement with that proxy. The 323 candidates in a separate local review pool still need human grades.

| Method | Precision@5 | nDCG@5 | p95 |
| --- | ---: | ---: | ---: |
| BM25 | 0.8533 | 0.8723 | 1.60 ms |
| Dense | 0.9100 | 0.9332 | 20.45 ms |
| Hybrid | 0.9600 | 0.9799 | 21.69 ms |
| Adaptive | 0.9700 | 0.9904 | 294.67 ms |
| Always rerank | 0.9733 | 0.9929 | 657.54 ms |

Always reranking gained 0.0025 nDCG@5 over adaptive ranking and more than doubled p95. Compose defaults to `SEARCH_RERANK=auto`. Set it to `0` for hybrid only or `1` to request reranking on every search.

The [seller matching experiment](../benchmarks/entity-comparison.json) missed 40 of 160 true pairs, all with expanded titles. The [alternatives experiment](../benchmarks/alternatives.json) measures savings, similarity and rating across 50 seed products. Neither experiment measures real shopper satisfaction.

## Reproduce the scale workload

With Python 3.12 and a separate local Qdrant instance listening on port 6333, run the following from the repository root. The script uses a unique collection prefix and cleans it up on exit. Start with `--size 1000` for a quick check.

```sh
cd ai-service
python3 -m venv .venv
. .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu
pip install -r requirements-test.txt
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python -m tools.scale_check --port 6333 --size 100000 --clients 3 --runs 100 --distinct --batch 200
```

The current script exercises the optimized implementation. The historical baseline and quality table are recorded runs. The marketplace export is excluded from Git. For a compatible indexed catalog, [evaluate.py](../ai-service/tools/evaluate.py) accepts [query and title pairs](../ai-service/tests/extended_queries.json). [prepare_review.py](../ai-service/tools/prepare_review.py) and [judgments.py](../ai-service/tools/judgments.py) support a separate blinded evaluation.
