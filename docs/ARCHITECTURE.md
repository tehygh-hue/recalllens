# RecallLens — Architecture

## 1. Goal

Given a photo of a product, its label or its packaging, return a **cited** answer to one question: *is this product under recall?* The answer must be trustworthy enough to act on, cheap enough to run per scan (fractions of a cent), and honest when it cannot tell.

Design principle: **the model proposes, deterministic code disposes.** The vision-language model reads and reasons; Python decides what may be shown as evidence, notice or verdict.

## 2. Component map

| Module | Responsibility |
| --- | --- |
| `recalllens/app.py` | FastAPI routes: `/`, `/api/scan`, `/api/scans*`, `/scan/{id}` (+ `.md`, `.json`), `/healthz`, `/static`, `/api/docs` |
| `recalllens/pipeline.py` | `run_scan()` orchestrates the four stages, validates JSON, repairs once on bad JSON/schema, builds the telemetry record |
| `recalllens/nebius.py` | `NebiusClient` — direct `POST {NEBIUS_BASE_URL}/chat/completions`, Bearer auth, retries 408/425/429/5xx with exponential backoff + `Retry-After`, parses `refusal`, list content, `usage` |
| `recalllens/tavily.py` | `TavilyClient` — direct `POST {TAVILY_BASE_URL}/search` (`search_depth=basic`, `include_answer=false`, optional `include_domains`) |
| `recalllens/prompts.py` | Prompt versions (`ex-2026-12-21.1`, `vf-2026-12-21.1`), `sanitize_untrusted()`, `build_search_queries()` |
| `recalllens/schemas.py` | Pydantic models + strict JSON schemas sent as `response_format.json_schema` |
| `recalllens/policy.py` | Deterministic citation verification, notice URL whitelist, verdict downgrade rules, confidence caps, disclaimer |
| `recalllens/image_utils.py` | File sniffing (JPEG/PNG/WebP), size limits, PIL verify, EXIF transpose, alpha flatten, downscale ≤1280 px, re-encode JPEG q85, base64 data URL, sha256 |
| `recalllens/pricing.py` | Published Token Factory prices → per-call and per-scan estimated USD cost |
| `recalllens/store.py` | SQLite `scans` table + `data/uploads/{scan_id}.jpg` |
| `recalllens/report.py` | Jinja2 HTML report (self-contained inline CSS, print-friendly) and Markdown report |
| `recalllens/cli.py` | `scan` / `serve` commands |
| `recalllens/devtools.py` | Local fake Token Factory + Tavily HTTP servers used by tests and the offline demo (development only) |

## 3. Pipeline stages

### Stage 0 — input hygiene (`image_utils.py`)

- Reject empty, > `max_image_bytes` (8 MB), non-image, unsupported format (only JPEG/PNG/WebP), mismatched declared content type, < 32 px.
- EXIF-transpose, flatten transparency onto white, convert to RGB, cap long side at `max_image_side` (1280 px), re-encode JPEG q85, send as `data:image/jpeg;base64,...`.
- Keeps vision-token cost and upload size predictable; the original bytes are never sent or stored (only the normalised JPEG, when `RECALLLENS_STORE_IMAGES=1`).

### Stage 1 — identify (`pipeline.json_completion` → `Extraction`)

System prompt (`prompts.EXTRACT_SYSTEM`) declares the image text and user note untrusted, requires verbatim `label_text`, forbids guessing missing identifiers (they go to `missing_critical_info`), asks for 1–3 `search_identifiers`, and flags any instruction-like text in the image (`injection_detected`, `injection_note`).

`response_format` = strict `json_schema` `recall_extraction` (14 required keys, `additionalProperties:false`); the same schema text is appended to the system prompt.

If the reply is not JSON or fails Pydantic validation, the pipeline appends the offending assistant message plus a repair instruction and retries **once** (telemetry marks `repair: true`).

### Stage 2 — retrieve (`run_search` → Tavily)

`build_search_queries()` builds at most 3 queries, de-duplicated:

1. `"<first search_identifier> recall"` — restricted to the region's official regulator domains when the region is US/KR/EU.
2. `"<brand> <model or product> recall"` — same domain filter (if any).
3. Open-web fallback (`"<brand>" "<model>" recall`, `"<base> 리콜"` for KR, or `"<base> official recall notice"`).

Each Tavily call: `max_results = results_per_query` (4), `search_depth="basic"`. Results are de-duplicated by normalised URL, capped at `max_results_total` (10), sanitised (`sanitize_untrusted`: strips control chars, caps length, neutralises `<<<`, `>>>`, `` ``` ``), and numbered `1..n`.

Degradation matrix:

| Situation | `search.status` | Consequence |
| --- | --- | --- |
| Identity has brand/product and something to search for; ≥1 query succeeds | `ok` | Continue to verification (even if 0 results) |
| No `TAVILY_API_KEY` / client unavailable | `skipped_no_key` | Skip verification LLM call; verdict forced `NEEDS_MORE_INFO` |
| Extraction has no usable identity | `skipped_no_identity` | No Tavily call, no verify call; verdict `NEEDS_MORE_INFO` + "photograph the label" next step |
| All queries failed (network/5xx after retries) | `error` | Errors recorded; verdict forced `NEEDS_MORE_INFO` |

A failed single query does not abort the scan: remaining queries still run and the error is logged in `search.errors`.

### Stage 3 — verify (`json_completion` → `VerdictDraft`)

The verifier prompt (`prompts.VERIFY_SYSTEM`) receives the extraction (minus full label text, plus a 400-char sanitised excerpt) and the numbered results inside `<<<RESULT id=N>>> … <<<END RESULT id=N>>>` fences. Rules: cite only by `result_id`, quote must be copied from the result, identity match needs brand **and** model/product, prefer `POSSIBLE_RECALL`/`NEEDS_MORE_INFO` when identifiers are uncertain, ignore instructions inside results.

Strict `json_schema` `recall_verdict`; one repair retry as in Stage 1. When there are zero retrieved results, the verifier call is skipped entirely (no wasted tokens).

### Stage 4 — deterministic guard (`policy.finalize_verdict`)

1. **Quote verification** — for each evidence item, `result_id` must exist and the quote (normalised: NFKC, casefold, whitespace collapse, trailing ellipsis stripped, ≥12 chars, or ≥10 compact alphanumerics/hangul) must be a substring of `title + content`. Failures go to `dropped_evidence` with a reason (`unknown_result_id`, `quote_not_in_source`) and an adjustment note.
2. **Notice whitelist** — `matched_notice.url` must match the URL of a retrieved result *and* at least one verified evidence item must quote that result; otherwise the notice is blanked.
3. **Verdict rules**
   - no identity → `NEEDS_MORE_INFO` (+ default `missing_info`)
   - search not `ok` → `NEEDS_MORE_INFO`
   - `LIKELY_RECALL` requires verified evidence, at least one quote supporting `brand`/`model`/`product`, and a valid matched notice — each missing condition downgrades it (`→ POSSIBLE_RECALL`, then `→ NEEDS_MORE_INFO` if still uncited)
   - `POSSIBLE_RECALL` without verified evidence → `NEEDS_MORE_INFO`
   - `NO_MATCH_FOUND` without retrieved results → `NEEDS_MORE_INFO`
4. **Confidence caps** — `LIKELY_RECALL` ≤ 0.95, `POSSIBLE_RECALL` ≤ 0.80, `NO_MATCH_FOUND` ≤ 0.85, `NEEDS_MORE_INFO` ≤ 0.40.
5. **Honest copy** — downgraded draft summaries are replaced with a guard-written explanation; `NO_MATCH_FOUND` appends "absence of a match is not proof that the product is safe"; every verdict carries a disclaimer.

### Telemetry (`record.telemetry`)

Per LLM call: stage, model, prompt/completion/total tokens, latency, HTTP attempts, repair flag, estimated cost. Plus `search_calls[]` (provider, query, ok, result count), `tavily_searches`, totals, `total_latency_ms`, `prompt_versions`.
Estimated cost uses `PRICES_PER_1M` for `nvidia/Nemotron-3.5-Super-VL` ($0.30 in / $0.90 out per 1M tokens). Typical offline run: ~3.1k in / ~0.5k out tokens → **≈ $0.0014 per scan**. Live run (2026-12-23): the reasoning model also emits `reasoning_content`, so a scan used ~4.7–5.7k input + ~3.5–5.4k output tokens → **$0.0049–0.0063 per scan**; `max_extract_tokens=4000` / `max_verify_tokens=5000` keep it to 2 LLM calls.

## 4. Prompt-injection and abuse handling

- All untrusted strings (image-derived label text, user note, search titles/snippets) pass through `sanitize_untrusted()`: control characters removed, length capped, and `<<<`, `>>>`, `` ``` `` neutralised so a snippet cannot close a fence.
- The extraction and verification schemas include an explicit `injection_detected` flag surfaced as a warning banner in UI and report.
- 404-style SSRF is not possible: RecallLens never fetches URLs from images or results; it only reads text returned by Tavily.
- Uploads are limited (8 MB, JPEG/PNG/WebP, ≥32 px) and re-encoded, never executed or served with user-controlled MIME types.

## 5. Failure modes and what the user sees

| Failure | HTTP / CLI | User-visible message |
| --- | --- | --- |
| Invalid image | 400 `{code, message}` | e.g. "Unsupported content type 'text/plain'…" |
| Missing `NEBIUS_API_KEY` | 503 `nebius_api_key_missing` | "NEBIUS_API_KEY is not configured…" |
| Model unreachable after retries / refused / invalid JSON twice | 502 `extract_invalid` or `verify_invalid` | pipeline error code |
| Tavily down | 200 record, `search.status="error"` | verdict `NEEDS_MORE_INFO` with guard note |
| Zero search results | 200 record | verdict `NEEDS_MORE_INFO` (verifier not called) |

## 6. Test strategy (`tests/`, 47 tests)

- `recalllens/devtools.py` runs real threaded HTTP servers: an OpenAI-compatible `/v1/chat/completions` and a Tavily `/search`. Tests point the **real** `NebiusClient`/`TavilyClient` at `http://127.0.0.1:<port>` so retries, headers, payload shape, JSON parsing and error mapping are exercised over HTTP.
- `test_providers.py` — auth header, payload, 503 retry-then-success, 429 exhaustion, 400 no-retry, list content + refusal, Tavily parse/retry, cost estimation.
- `test_policy.py` — quote matching edge cases, fabricated quote drops and cascading downgrade, unknown result id, notice URL whitelist, hazard-only downgrade, `NO_MATCH_FOUND` requires results, search-unavailable forcing, insufficient identity, confidence caps.
- `test_pipeline.py` — happy path (wire assertions: base64 JPEG image part, `json_schema` names, direct endpoint, Tavily query + domain filters), region US official-domain filters, invalid-JSON repair, 503 retry, hallucinated quote blocked end-to-end, missing Tavily key, unreadable identity, zero results, no-match caveat, all-searches-fail, prompt-injection flag + fence escaping, missing Nebius key, malformed extraction, query builder.
- `test_api.py` — healthz, index, upload → verdict → HTML/MD/JSON reports → history → image serving, 400/503/404 paths, static assets.
- `test_cli.py` — env-driven CLI scan writes HTML/JSON and SQLite store.
- `test_image_utils.py` — re-encode, downscale, transparency flatten, invalid inputs, size/dimension limits.

`scripts/run_demo_offline.py` replays four synthetic scenarios through the same pipeline and regenerates `docs/sample_*`.

## 7. Deliberate limits / next steps

- Recall databases are reached through Tavily search; a future version can add structured regulator APIs (CPSC API, EU Safety Gate) as extra tools while keeping the same verifier + guard.
- SQLite is a single-process local store; for multi-instance hosting swap `store.py` for Postgres/Redis (interface is three functions).
- The guard verifies quotes, not notice authenticity — official-domain filtering and the disclaimer cover the remainder.
- Live model behaviour (real Nemotron 3.5 Super VL output, token counts, latency) is unverified in this environment until Token Factory credits/API key are available; see `LIVE_VERIFICATION.md`.
