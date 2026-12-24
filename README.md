# RecallLens — point your phone at a secondhand find. Know if it's recalled before you buy or sell.

> **Nebius AI Builder Hackathon** entry · $50,000 pool (Grand $20k / 2nd $15k / 3rd $10k · Best Use of NVIDIA $5k · Best Use of Tavily) · Solo: Yonggyun Lee ([@tehygh-hue](https://github.com/tehygh-hue))

Every day people buy and sell used baby gear, appliances, electronics and toys that were recalled years ago. The recall notice exists, but nobody reads a CPSC or consumer-agency database before paying cash at a flea market. **RecallLens** turns one photo of the product or its label into a **source-cited recall verdict** in about 20 seconds.

```
 photo of label ──▶ ① Identify    nvidia/Nemotron-3.5-Super-VL  (Nebius Token Factory, vision + JSON schema)
                         │            brand · product · model · batch · label text verbatim · confidence
                         ▼
                    ② Retrieve    Tavily /search (live web)  ── region-aware queries + official-domain filters
                         │            CPSC / recalls.gov / FDA (US) · 소비자24·식약처·KATS (KR) · EU Safety Gate
                         ▼
                    ③ Verify      nvidia/Nemotron-3.5-Super-VL  (Nebius Token Factory, text + JSON schema)
                         │            verdict draft + evidence quotes with result ids
                         ▼
                    ④ Guard       deterministic Python: quote must exist in the cited result,
                         │            notice URL must be a retrieved URL, uncited matches are downgraded
                         ▼
                  cited report  verdict · matched notice · verbatim quotes · next steps · tokens · cost · latency
```

## What it does

1. **Reads the label with a vision-language model.** The uploaded photo (validated, EXIF-rotated, downscaled to ≤1280 px JPEG) goes straight to Nebius Token Factory `POST /v1/chat/completions` with model `nvidia/Nemotron-3.5-Super-VL` and a strict `json_schema` response format. It returns brand, product, model number, serial/lot, manufacture date, category, a verbatim transcription of the label, and per-scan confidence.
2. **Searches live recall sources.** 1–3 Tavily `/search` queries are built from the extracted identity. When the market is known, the first query is restricted to that market's official regulator domains (US: `cpsc.gov`, `recalls.gov`, `fda.gov`, `nhtsa.gov`, `ftc.gov`; KR: `consumer.go.kr`, `mfds.go.kr`, `kats.go.kr`, `foodsafetykorea.go.kr`, `consumer24.go.kr`; EU: `ec.europa.eu`), followed by open-web queries. Results are de-duplicated and capped (default 10).
3. **Verifies evidence.** The extraction and the numbered search results go back to Token Factory (`nvidia/Nemotron-3.5-Super-VL`) with a strict verdict schema: `LIKELY_RECALL`, `POSSIBLE_RECALL`, `NO_MATCH_FOUND`, or `NEEDS_MORE_INFO`, plus `matched_notice`, `evidence[]` (result id + verbatim quote + what it supports), mismatches, missing info and next steps.
4. **Runs a deterministic guard in Python (not the model).** Every quote is checked as a substring of the cited result; a `matched_notice.url` must be a URL we actually retrieved and must be quoted by at least one verified evidence item. A `LIKELY_RECALL` without a verified identity quote is downgraded to `POSSIBLE_RECALL`; a `POSSIBLE_RECALL` without any verified quote becomes `NEEDS_MORE_INFO`; `NO_MATCH_FOUND` is impossible with zero results; when search is unavailable the only possible verdict is `NEEDS_MORE_INFO`. **A hallucinated recall cannot appear in the report as fact.**
5. **Stores a shareable report.** HTML report (printable) + Markdown + JSON, recent-scan history (SQLite), and per-scan telemetry: model ids, prompt/completion tokens, estimated USD cost at published Token Factory prices, latency, queries, guard actions.

### Evidence in this repo (all runnable offline, no API key needed)

| File | What it shows |
| --- | --- |
| `docs/sample_report.html` | Full report for the "TinyRide TR-220" synthetic match case (open in a browser) |
| `docs/sample_report.md` | Same report as Markdown |
| `docs/sample_scan.json` | Complete JSON record: extraction, search results, draft verdict, final verdict, telemetry |
| `docs/sample_scan_guard_blocked.json` | Case 4: draft says `LIKELY_RECALL`, quote is fabricated → guard drops it → final `NEEDS_MORE_INFO` |
| `docs/live_scan_result.json` | **Live** scan (2026-12-23) on the TinyRide fixture: real Token Factory vision + Tavily + verification, 2 LLM calls, 5,690/3,513 tokens, est. $0.0049, 9.1 s |
| `docs/live_scan_result_injection.json` | **Live** scan on the prompt-injection label: `injection_detected=true`, injection ignored, `NO_MATCH_FOUND` |
| `docs/live_smoke_log.txt` | Console output of `scripts/live_smoke.py` against the live Token Factory + Tavily APIs |
| `docs/demo_transcript.txt` | Four offline demo cases with verdicts, guard actions, tokens, cost, latency |
| `tests/` | 47 pytest tests against local fake Token Factory / Tavily HTTP servers |

## How it uses Nebius (eligibility)

- **Nebius Token Factory, called directly** (`NEBIUS_BASE_URL=https://api.tokenfactory.nebius.com/v1`, Bearer key, no router or third-party gateway). See `recalllens/nebius.py`.
- **Runtime calls, two per scan:** the vision identification call and the evidence-verification call. Both use `response_format: {"type":"json_schema","json_schema":{...,"strict":true}}` and carry the attached image as a base64 `image_url` data URL.
- **Model: `nvidia/Nemotron-3.5-Super-VL`** (NVIDIA Nemotron 3.5 Super VL, 120B total / 12B active, hosted by **Nebius Token Factory** public endpoint, $0.30 / 1M input · $0.90 / 1M output · $0.06 / 1M cached input as of 2026-12-21). It handles text+image, structured output and tool use. It is a reasoning model (emits `reasoning_content` before the JSON answer), so the pipeline allows 4,000 / 5,000 completion tokens for the extract / verify stages; a live scan measured **≈ $0.005–0.006** including reasoning tokens.

## How it uses partner technologies

- **NVIDIA — Best Use of Nemotron 3.5 Super VL.** The model reads the photo in the same product identity pipeline and then acts as the verifier that decides whether a retrieved recall notice matches the identified product. Its contribution is visible in `record["extraction"]` and `record["verdict_draft"]` in every record and in the report's "Product as read from the photo" section.
- **Tavily — Best Use of Tavily.** A runtime call to Tavily `/search` per query (up to 3 per scan), with `include_domains` filters for official regulator domains. See `recalllens/tavily.py` and `recalllens/prompts.py::build_search_queries`.

## Quick start

Requires Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install pytest            # test-only

# 1) Tests and offline demo need no keys
python -m pytest
python scripts/run_demo_offline.py        # regenerates docs/sample_* and docs/demo_transcript.txt

# 2) Live mode — set keys (see .env.example)
export NEBIUS_API_KEY=...                 # https://tokenfactory.nebius.com -> API keys
export TAVILY_API_KEY=...                 # https://app.tavily.com

python -m recalllens.cli scan fixtures/labels/tinyride_tr220_label.png --region US
python -m recalllens.cli serve            # http://127.0.0.1:8080  web app
python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png   # live smoke test
```

### Web app

- `GET /` — upload a photo (drag & drop or picker), optional note, market selector, verdict card, evidence quotes, "Open full report".
- `POST /api/scan` — multipart `image` + `note` + `region` → scan record JSON.
- `GET /api/scans`, `GET /api/scans/{id}`, `GET /api/scans/{id}/image`
- `GET /scan/{id}` (HTML report), `GET /scan/{id}/report.md`, `GET /scan/{id}/report.json`
- `GET /healthz`, `GET /api/docs` (OpenAPI)

### CLI

```bash
python -m recalllens.cli scan photo.jpg --note "bought used" --region US --html-out report.html
python -m recalllens.cli scan photo.jpg --json --json-out record.json
```

## Deploy (Docker / Render)

```bash
docker build -t recalllens .
docker run -p 8080:8080 -e NEBIUS_API_KEY=... -e TAVILY_API_KEY=... recalllens
```

`render.yaml` describes a free Docker web service with `/healthz`. Data (SQLite + uploads) lives on disk; on an ephemeral host set `RECALLLENS_DATA_DIR` to a temp path and treat history as disposable.

## Repository layout

```
recalllens/
  app.py            FastAPI app + routes
  pipeline.py       orchestration: image → extract → search → verify → guard → record
  nebius.py         direct Token Factory client (retries on 408/425/429/5xx, Retry-After)
  tavily.py         Tavily /search client
  prompts.py        prompt versions, untrusted-text hygiene, region query builder
  schemas.py        pydantic models + strict JSON schemas for response_format
  policy.py         deterministic citation & verdict guard
  image_utils.py    validation, EXIF transpose, downscale, base64 data URL
  pricing.py        published Token Factory prices → estimated cost
  store.py          SQLite history + optional image storage
  report.py         HTML / Markdown report rendering
  cli.py            `python -m recalllens.cli scan|serve`
  devtools.py       local fake Token Factory / Tavily servers (tests + offline demo)
  templates/, static/   web UI
tests/              47 pytest tests (providers, policy, pipeline, API, CLI, image utils)
scripts/            make_demo_fixtures.py · run_demo_offline.py · live_smoke.py
fixtures/labels/    synthetic label photos (no real brands)
docs/               ARCHITECTURE · DEVPOST_SUBMISSION · VIDEO_SCRIPT · PRIVACY · SUBMISSION_CHECKLIST · LIVE_VERIFICATION · samples
```

## Verification status (2026-12-25)

| What | Status |
| --- | --- |
| Devpost registration (Nebius AI Builder Hackathon) | Done (solo, South Korea) |
| Nebius Builder Program approval + $50 promo credit | Done — Token Factory **$25.00** and Nebius AI Cloud **$25.00** applied 2026-12-23 on the billing-details form (saved billing address; **no card linked, no ID uploaded**) |
| Nebius Token Factory account (GitHub OAuth) + email verified + API key | Done — billing Active, key named `recalllens` (key value kept out of the repo) |
| Tavily account + API key | Done — GitHub sign-in, free Researcher plan (1,000 credits/month, no card); key named `recalllens` |
| Code, tests, offline demo, report renderer | Done — `python -m pytest` green (47 passed) |
| **Live Token Factory + Tavily calls** | **Executed 2026-12-23** — `/v1/models` HTTP 200 (17 models, `nvidia/Nemotron-3.5-Super-VL` listed), live chat `pong`, live Tavily search, two full live scans (`docs/live_scan_result*.json`, ~$0.005–0.006 and ~9–13 s per scan). Details: `docs/LIVE_VERIFICATION.md` |
| Demo video | **Recorded** — `deliverables/recalllens_demo_1080p.mp4` (110.6 s, 1920×1080, 30 fps, English narration + captions; built from the real live records, script in `docs/VIDEO_SCRIPT.md`; kept outside git). Public YouTube upload pending |
| Hosted URL / Devpost submission | Not hosted — runs locally (`uvicorn recalllens.app:app --port 8080`); final submit click in the user's name pending (`docs/DEVPOST_SUBMISSION.md` fields are filled with the live numbers) |

> RecallLens is an informational assistant, not a safety certification or legal advice. Always confirm details on the official recall notice. All brands, notices and URLs in the offline demo fixtures (`*.example.org`) are synthetic.
