# Benchmarks

Every number comes from a recorded run in [benchmarks/](../benchmarks/). Absolute figures depend on hardware.

## Decision correctness on 2,715 historical offers

The [evaluation](../ai-service/tools/evaluate_decisions.py) sweeps 54 generated laptop and phone scenarios with locked RAM and flexible price plus weight or battery capacity. An independent pairwise check using the same normalized values agreed on all 891 frontier memberships. All 138 proposed edits reproduced their stated counts. All 21 searches with zero exact results had an alternative satisfying the lock. Twelve distinct offers took first place.

| Local operation | Median | p95 |
| --- | ---: | ---: |
| Eligibility and exact count only | 0.34 ms | 0.51 ms |
| Decision including frontier, edits and priority changes | 1.98 ms | 3.09 ms |

The [recorded run](../benchmarks/decisions.json) measures sequential in-process calls after normalization. It excludes HTTP, indexing and rendering. The decision function handled about 513 scenarios per second. The evaluator process peaked at 54.4 MiB RSS on Linux. This excludes the application stack. On recovered cases mean weighted loss was 3.43 for the optimizer, 3.51 for cheapest eligible and 5.82 for fewest changes then price. The optimizer directly minimizes that metric. Shopper preference and conversion remain untested.

## Search quality on 247,190 real products

The [evaluation](../ai-service/tools/evaluate_esci.py) runs the production parser, filters, retrieval and ranking over a catalog built from the public [Amazon Shopping Queries Dataset](https://github.com/amazon-science/esci-data/tree/7916cdf6ab75a462e77f20ab40428a10923998d5) (US, small version). The [catalog](../ai-service/tools/esci_catalog.py) holds every product judged for the 8,956 held-out test queries plus the products of 5,000 training queries, 247,190 in all. People graded 181,701 of the test pairs. Nothing was trained or tuned on the test queries. The ranker was fitted on 4,000 training queries, and 1,000 others chose between designs. No training query text appears among the test queries.

| Ranking, 8,956 held-out queries | nDCG@10 | Exact-match recall@10 | Queries with an exact match in top 10 | Median latency |
| --- | ---: | ---: | ---: | ---: |
| BM25 keyword | 0.366 | 35.0% | 71.4% | 0.4 ms |
| Vectors, fine-tuned encoder | 0.416 | 40.5% | 76.7% | 11.5 ms |
| Hybrid (reciprocal rank fusion) | 0.428 | 41.7% | 79.4% | 13.5 ms |
| LambdaMART on retrieval scores | 0.436 | 42.6% | 78.9% | 16.5 ms |
| **LambdaMART, then cross-encoder on the top 20 (default)** | **0.459** | **44.2%** | **80.5%** | 91 ms |
| Default with the off-the-shelf MiniLM encoder | 0.431 | 41.0% | 78.5% | |
| Default before both changes | 0.381 | 36.1% | 74.3% | |

The default is 25% above BM25 (95% bootstrap interval for the gain 0.089 to 0.097). Two changes produced it.

**Ranking.** The bundled LambdaMART model used to lower full-catalog quality, from 0.377 to 0.355, because it had been trained and evaluated only on short preselected lists. It now also reads the BM25 score and cosine similarity of each candidate. The previous policy sent only queries with words such as "for" or "gaming" to the cross-encoder and assumed 40 ms per product. The cross-encoder actually takes about 4 ms per product with int8 weights and 64-token inputs, so the policy now measures the cost and refines whenever the budget allows. This took the default from 0.381 to 0.431.

**Encoder.** [gte-small was fine-tuned](https://huggingface.co/Mitu-kumar/facet-gte-small-esci) on 137,988 (query, exact product) pairs, with products that raters judged irrelevant as hard negatives, on a Kaggle T4 ([training job](../ai-service/tools/kaggle/embedders.py)). Test queries, tuning queries and the ranker's own training queries were all left out. On the 1,000 tuning queries the full pipeline went from 0.408 to 0.443, and the test run then confirmed 0.459. Fine-tuned MiniLM and BGE-small scored lower than gte-small.

**What did not help.** Cross-encoders [fine-tuned the same way](../ai-service/tools/kaggle/rerankers.py), including ones distilled from a DeBERTa-v3 teacher, ordered each query's judged products much better (nDCG@10 0.786 to 0.830) but did not improve full-catalog search (0.443 original, 0.431 and 0.433 trained, on the tuning queries). Their results held more products nobody had judged, which may explain part of it. The original cross-encoder stayed.

These are lower bounds, because products nobody graded count as irrelevant. Grades are 3, 2, 1 and 0 for exact, substitute, complement and irrelevant, with gains of 2^grade − 1. The [recorded run](../benchmarks/esci-search.json) includes all methods. Latency is in process, one query at a time, without HTTP. The same data showed parser mistakes that synthetic laptops never would. Horsepower was read as the HP brand, "Air Max 90" as a price limit, "phone case" as a filter for phones, and "sneakers" was corrected to "speakers". These are fixed and tested.

To reproduce, download the two parquet files below into `ai-service/.local/esci`, start a local Qdrant on a spare port and run from `ai-service`. Embedding the catalog takes about 35 minutes on a laptop CPU and is cached in `.local/esci-eval`.

```sh
pip install duckdb==2.0.1
mkdir -p .local/esci
for part in examples products; do
  file="shopping_queries_dataset_${part}.parquet"
  curl -fL --retry 3 "https://media.githubusercontent.com/media/amazon-science/esci-data/7916cdf6ab75a462e77f20ab40428a10923998d5/shopping_queries_dataset/$file" -o ".local/esci/$file"
done
python -m tools.train_esci                           # refit models/esci.txt
python -m tools.evaluate_esci --port 6333 --split test
```

## Search under load on the real catalog

[These k6 runs](../benchmarks/search-load-esci.json) replay the held-out queries in order against `POST /search` over HTTP, with the Redis cache flushed first, so no answer comes from the cache. Each process uses two inference threads.

| 247,190 products, closed loop | Searches/s | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: |
| Default, one process, one client | 8.9 | 115 ms | 127 ms | 133 ms |
| Default, one process, 8 clients | 44.3 | 153 ms | 342 ms | 480 ms |
| Default, four processes, 16 clients | 87.3 | 160 ms | 341 ms | 510 ms |
| LambdaMART only, four processes, 16 clients | 96.7 | 175 ms | 232 ms | 282 ms |

The cross-encoder costs throughput. When the 150 ms budget runs short, the policy refines fewer products, then none, so latency stays bounded, and quality under load is lower than the sequential table above. Four processes held 6.5 GB of resident memory, because each loads its own copy of the index.

The fine-tuned encoder is twice as deep as MiniLM. With MiniLM the fast mode reached 134 searches/s at 167 ms p95, at a quality of 0.397 against 0.436 now. Set `SEARCH_RERANK=learned` for that mode.

Autocomplete fuzzy-matched every title on each keystroke. It took 377 ms at the median and 1.2 s at p95 at this size. It now reads a word index and answers in 4 ms at the median and 7.6 ms at p95 over HTTP, and it also corrects typos.

In a 300-second run with 8 clients, using the earlier MiniLM encoder, three catalog updates were published while traffic continued. All 10,352 searches succeeded. Resident memory rose while a second version was pinned, then stayed flat at about 3.4 GB, so there is no sign of a leak. The slowest search took 15.7 s, because every request waited for the new 247,190-product version to load. Searches now wait at most one second for a new version and otherwise use the previous one. A repeat run had a maximum of 2.5 s and again no failures.

## Retrieval at 100,000 synthetic products

The sections below measure throughput on generated laptops, before the ranking changes above.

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

The gateway rate limits search to 300 requests a minute per client by default, so load tests through it need `RATE_LIMIT_SEARCH=0`. The k6 client ran on the same 20-thread laptop, with 14 GiB of RAM shared with a desktop session. Absolute numbers will differ on other hardware. Only the search path was loaded. A decision request at 100,000 offers takes about 156 ms against 1.97 s for the earlier per-product implementation ([recorded run](../benchmarks/decisions-100k.json), outputs checked equal). On the 2,715-offer historical catalog its median fell from 14.4 ms to 2.0 ms.

## One million products, lexical retrieval only

[This separate workload](../benchmarks/million-bm25.json) generated one million unique combinations of attributes and processed 100 shards of 10,000 titles with global term frequencies. All five hits contained all four requested terms for each of 20 synthetic queries. Reported search times sum the work per query across shards and exclude shard construction. This experiment excludes dense vectors and the HTTP stack. Run `python -m tools.million_check` from `ai-service` to repeat it.

## Other experiments

The [seller matching experiment](../benchmarks/entity-comparison.json) missed 40 of 160 true pairs, all with expanded titles. The [alternatives experiment](../benchmarks/alternatives.json) measures savings, similarity and rating across 50 seed products. Neither experiment measures real shopper satisfaction. An earlier [60-query comparison](../benchmarks/quality-comparison.json) on 1,724 marketplace offers used labels from title phrases and tuned on the same queries. The ESCI evaluation above replaces it.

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

The current script exercises the optimized implementation. The historical baseline is a recorded run. The marketplace export is excluded from Git. For a compatible indexed catalog, [evaluate.py](../ai-service/tools/evaluate.py) accepts [query and title pairs](../ai-service/tests/extended_queries.json). [prepare_review.py](../ai-service/tools/prepare_review.py) and [judgments.py](../ai-service/tools/judgments.py) support a separate blinded evaluation.
