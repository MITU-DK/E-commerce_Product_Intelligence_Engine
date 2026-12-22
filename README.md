# Facet

**What would I have to change to find a laptop that fits?** Facet combines keyword and semantic search, a shopping assistant that cannot bend your limits and an interactive decision lab. Lock the requirements that matter, see what ruled products out and test how a different budget or weight limit changes the shortlist. Developers can replay retrieval and ranking in the search debugger.

![Facet demo showing a budget search, two selected laptops, side-by-side comparison and a ranking trace](media/demo.gif)


[Run locally](#run-locally) · [Architecture](#architecture) · [Decision lab](docs/decision-lab.md) · [Benchmarks](docs/benchmarks.md) · [Operations](docs/operations.md)

## At a glance

| | |
| --- | --- |
| Search quality | nDCG@10 0.459 on 8,956 held-out Amazon ESCI queries over 247,190 real products, 25% above BM25 (0.366). |
| Own embedding model | [gte-small fine-tuned on shopping queries](https://huggingface.co/Mitu-kumar/facet-gte-small-esci), published on Hugging Face. |
| Search speed | 87 searches/s with four processes at 247,190 products, or 97/s with the fast ranking mode (nDCG@10 0.436). Autocomplete went from 377 ms to 4 ms. |
| Assistant | On 24 scripted conversations: none of the 20 with limits showed a product breaking one, and none missed every valid product. Median reply 1.5 s. The cases were also used to fix it, so this is a regression check, not a held-out score. |
| Synthetic scale | At 100,000 generated products, profiling took one process from 7 to 49 searches/s and p95 from 1,546 to 322 ms. |
| Decision lab at 100,000 offers | 156 ms, against 1.97 s. Results are checked identical to the earlier implementation on random scenarios. |
| Tests | 167 Python (11 need Postgres and Qdrant), 11 gateway, 13 client, a browser check of five user flows and a crash-recovery drill. |

All figures come from one laptop. [Benchmarks](docs/benchmarks.md) lists how each was produced.

## Run locally

From the repository root, with Docker and Compose v2 installed, run

```sh
docker compose up --build -d --wait
```

Open **[localhost:8080](http://localhost:8080)**. The first build needs internet access to fetch packages and two pinned model snapshots (one of them the fine-tuned encoder). Inference runs on CPU. No API key, GPU or manual import is required. The assistant's language model is the one optional external service.

- **Assistant** takes a plain request such as `laptop for college under 60k, not HP`, searches, explains trade-offs when nothing fits and answers follow-ups. It needs `GROQ_API_KEY`; without it you get a plain search.
- **Search** for `laptop excluding HP, preferably Lenovo, under 60k`. Inspect the hard filters and the softer brand preference. Open a product for specs and alternatives.
- **Refine** a search with filters or a follow-up such as `cheaper than the second one`. Undo restores the previous query and selections. This is rule-based session context, with a limited Hindi and Hinglish vocabulary. Try `५०००० से कम लैपटॉप` or `laptop 50 hazar se kam`.
- **Saved** holds a registered shopper’s wishlist. Open the Lenovo Yoga Slim 7 in the demo to compare two sellers.
- **Compare** up to three products. Toggle *Differences only* or request a summary of the price gap.
- **Debugger** runs an uncached trace. Select LambdaMART or cross-encoder reranking and select a candidate to follow its position across the ranking stages. Traces use the local parser and stay out of shopper analytics.
- **Analytics** shows search volume, cache hits, latency, failures and empty results over the last 24 hours.
- **Upload** (administrator) validates a CSV or JSON file up to 50 MB. Publishing replaces the searchable catalog. Use stable IDs so unchanged items can reuse embeddings. The [18-offer example](ai-service/demo.csv) uses illustrative prices and specifications.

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
Browser ── React served by Nginx ── /api ── Express gateway ── FastAPI search service
                                                                   │
                         ┌──────────────────┬──────────────────────┼───────────────┐
                      PostgreSQL         Qdrant                 Redis           SQLite
                     revisions &        vectors &              result cache    numeric
                     publish jobs       active alias           + LLM answers   metrics
                         │                  │
                         └── retry worker ──┘
```

| Part | Role |
| --- | --- |
| `client/` | React 19 and Vite. Search, compare, decision lab, upload, analytics and a ranking debugger. |
| `server/` | Express gateway. Accounts, sessions, administrator roles, rate limits and request IDs. It validates and forwards. All search rules live in Python. |
| `ai-service/routers/` | Thin FastAPI routes: `agent`, `search`, `catalog`, `decisions`, `recommendations`, `ingest`, `jobs`, `compare`. |
| `ai-service/services/agent/` | The shopping assistant: tool loop, stated limits, figure checking and model fallback. |
| `ai-service/services/search/` | Query parsing, hybrid retrieval (BM25 + embeddings, reciprocal rank fusion), reranking policy, eligibility columns and the decision engine. |
| `ai-service/services/catalog/` | PostgreSQL revisions and jobs, Qdrant publication as immutable layers, and cleanup of retired layers. |
| `ai-service/services/infra/` | Metrics, tracing, request-ID logging, result cache and the optional Groq assistant. |
| `ai-service/tools/` | Evaluation, training and benchmark scripts. Run them with `python -m tools.<name>` from `ai-service`. |

**Retrieval.** The [query parser](ai-service/services/search/query_plan.py) corrects typos against the catalog’s own vocabulary, normalizes units, tells an accessory from the device it fits, and separates exclusions, requirements and preferences. [Hybrid retrieval](ai-service/services/search/snapshot.py) fuses in-memory BM25 with vector search from a [fine-tuned gte-small encoder](https://huggingface.co/Mitu-kumar/facet-gte-small-esci). Hard constraints are evaluated for the whole snapshot at once by [precomputed columns](ai-service/services/search/eligibility.py). Ranking has [two stages](ai-service/services/search/ranking_policy.py). A LambdaMART model orders every candidate from title overlap and both retrieval scores in a few milliseconds. A cross-encoder then refines the top 20. The policy tracks what the cross-encoder costs per product, so under load it refines fewer products and then none, and search stays responsive. [Autocomplete](ai-service/services/search/discovery.py) reads a word index and corrects typos.

**Publication.** [PostgreSQL](ai-service/services/catalog/postgres_catalog.py) holds catalog revisions and durable jobs. A worker claims a job under an advisory lock and [indexes](ai-service/services/catalog/catalog_index.py) outside any transaction. Small changes become a new Qdrant layer with deletion markers, and a full snapshot bounds the chain at five layers. Readers pin one snapshot and the active alias switches atomically. After each publication, layers that neither the new nor the previous version builds on are deleted. The same worker resumes pending jobs after interruptions.

**Assistant.** A language model [calls three read-only tools](ai-service/services/agent/assistant.py): search, explore trade-offs (the decision engine) and read product details. The model is not trusted with the shopper's limits:

- Numbers and exclusions are read from the shopper's words by the local parser and [applied to every search](ai-service/services/agent/limits.py). The model can tighten them, never loosen them.
- A reply that quotes a price or spec no tool returned is [sent back once](ai-service/services/agent/grounding.py), then replaced with catalog facts. This checks figures only, not descriptive claims.
- A rate-limited or retired model hands over to the next one. With none available, the shopper gets a plain search.

Run the conversations with `python -m tools.evaluate_agent` from `ai-service` ([results](benchmarks/assistant.json)). This sends the queries and demo catalog facts to Groq.

**Failure handling.** A Redis outage bypasses the cache. If dense retrieval fails, search falls back to BM25. An unavailable cross-encoder leaves the first-stage order, and an unavailable ranking model leaves the hybrid order. `GET /ready` fails until a catalog is published, while `/health` only says the process is up. Every response carries an `X-Request-Id` that also appears in the search service logs.

**Local boundary.** Only the web port binds to the host, on loopback, with a strict Content-Security-Policy. The gateway restricts uploads, publication and job history to administrators, uses scrypt password hashes and seven-day HTTP-only cookies, and rate limits sign-in, search and the expensive endpoints (`RATE_LIMIT_SEARCH`, `RATE_LIMIT_HEAVY` per minute, 0 disables). Keep the stack private. Passing `GROQ_API_KEY` sends assistant conversations and product details to Groq; plain search never calls it. Leave it unset to keep everything local.

## More

- [Decision lab](docs/decision-lab.md): how a decision is made, and the historical catalog.
- [Benchmarks](docs/benchmarks.md): decision correctness, ranking quality, 100,000-product load tests and how to reproduce them.
- [Operations and verification](docs/operations.md): hosting, monitoring, experiments, CI and the recovery drill.
