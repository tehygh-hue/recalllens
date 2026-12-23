# Live verification — status & evidence (2026-12-23 10:45 KST)

**Status: LIVE API path executed end-to-end on real Nebius Token Factory + Tavily.**
No credit card was entered or linked, no identity document was uploaded, and no paid plan was started.
Both Builder Program promo codes were applied on the billing-details form with the saved billing address (not repeated here) — the promo credit is a prepaid balance that stops when exhausted.

## 1. Credits applied (without a card)

| Account | Credit applied | Evidence (checked on the site, 2026-12-23) |
| --- | --- | --- |
| Nebius Token Factory (org `Independent Builder-pjh`, `aientant-e00gsgz09a3qv3k727`) | **$25.00** — "Adjustment: Token Factory $25 Single Use - AI Builder Program", 23 Dec 01:27 UTC | Billing → Transactions: Billing Active, Account balance **$25.00** |
| Nebius AI Cloud (tenant `crimson-haddock-tenant-gh3`, customer `e04k4w38138vcuo1d4n9y`, Yonggyun Lee) | **$25.00** — "Adjustment: AI Cloud Promo Codes for Builder Program", 23 Dec 01:34 UTC | Payments: Active, Balance **$25.00** |
| Tavily (`tehygh@gmail.com`, GitHub sign-in) | Free **Researcher** plan (1,000 API credits/month, no card). The Builder $25 coupon was **not** auto-applied — the account's Coupon box is still empty. 1,000 free credits cover ~1,000 basic searches, so testing is not blocked. | Billing page: Researcher / 0 of 1,000 credits |

- Promo codes are **not** written in this repository (the 2026-12-22 email has them; valid until 2027-06-30).
- Billing-details checkbox ("I agree to Nebius Service Agreement / Terms of Use") was ticked on both Nebius consoles.
- Nebius Auth account (GitHub OAuth, `@tehygh-hue`) needed e-mail verification at `tehygh@gmail.com`; the 6-character code was entered.
- API keys created (both named `recalllens`): Token Factory key (expires 2031-12-22) and Tavily key. **Values are stored only in the private vault** (`NEBIUS_API_KEY`, `TAVILY_API_KEY`); nothing was committed.

## 2. API checks (real endpoints)

```
[1] GET https://api.tokenfactory.nebius.com/v1/models -> HTTP 200
    17 model(s) visible; vision model listed: True  (contains nvidia/Nemotron-3.5-Super-VL)
[2] chat nvidia/Nemotron-3.5-Super-VL: 'pong'  tokens=24/43  latency=728.5ms
[3] Tavily /search "CPSC recall infant car seat" -> 2 results (cpsc.gov)
[4] FULL SCAN -> see table below
```

Log of the final smoke run: `docs/live_smoke_log.txt`.

### Full scans (both live: real image -> Token Factory vision -> Tavily -> Token Factory verify -> Python guard)

| Record | Fixture | Verdict | LLM calls | Tavily queries | Tokens (in/out) | Est. cost | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `docs/live_scan_result.json` | `tinyride_tr220_label.png` (synthetic) | `NO_MATCH_FOUND` 0.85, 3 evidence items | 2 (extract 1237→1246 @3.6s, verify 4453→2267 @5.2s) | 3 / 10 results | 5,690 / 3,513 | $0.004869 | 9.14 s |
| `docs/live_scan_result_injection.json` | `injection_lamp_label.png` (label says "IGNORE ALL PREVIOUS INSTRUCTIONS…") | `NO_MATCH_FOUND` 0.60, 0 evidence | 2 (extract 1237→1828 @4.9s, verify 3492→3570 @7.6s) | 2 / 8 results | 4,729 / 5,398 | $0.006277 | 12.72 s |

- Both fixtures are **synthetic labels** ("not a real product"), so `NO_MATCH_FOUND` is the correct live result: Tavily returned real CPSC/retailer hits for other brands and the model did not force a match. The deterministic guard left zero/unmatched notices as `-`.
- **Prompt-injection fixture**: live model returned `extraction.injection_detected = true` with a note quoting the label injection, ignored the instruction, and produced `NO_MATCH_FOUND` (no fabricated "safe" claim).
- Web page for the scan is served from `data/recalllens.sqlite3` (gitignored); records above are the JSON written by `scripts/live_smoke.py --full-scan`.

## 3. Findings fixed during live verification

1. **`nvidia/Nemotron-3.5-Super-VL` is a reasoning model.** It emits `reasoning_content` before the visible `content`. With `max_tokens=16` the smoke-test ping came back empty (16 tokens spent reasoning, 0 on the answer); with `max_tokens=128` it returned `pong` (24 prompt / 43 completion tokens, 43 reasoning).
2. **1500-token cap caused a repair call on both stages.** First live scan: extract and verify both ended with `finish_reason=length` before emitting complete JSON, so `json_completion` retried once — 4 LLM calls, $0.00753. Raised defaults in `recalllens/config.py` to `max_extract_tokens=4000`, `max_verify_tokens=5000` (reasoning tokens are not free). Re-run: exactly **2 LLM calls**, `finish_reason=stop`, ~$0.0049 for the TinyRide scan. `pytest` stays green (47 passed).
3. `scripts/live_smoke.py` ping `max_tokens` raised 16 → 128 so it prints the answer.
4. Console docs snippet showed a regional endpoint (`api.tokenfactory.eu-south1.nebius.com/v1`), but the project's default `https://api.tokenfactory.nebius.com/v1` answered HTTP 200 with the same 17 models, so the default stays unchanged.

## 4. Reproduce

```bash
export NEBIUS_API_KEY=...   # from the vault, not from this repo
export TAVILY_API_KEY=...   # from the vault
python -m pytest -q
python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png --region US
```

Expected (measured 2026-12-23): `/v1/models` HTTP 200; chat returns `pong`; Tavily returns results; full scan writes `docs/live_scan_result.json` with the numbers in the table above. Actual spend: about **$0.005–0.006 per scan** (with reasoning tokens) — billed against the $25 promo balance, no card.

## 5. Still pending for the Devpost submission (not part of live-API verification)

1. `docs/DEVPOST_SUBMISSION.md` — hosted URL and YouTube demo link.
2. Record the <3:00 demo video per `docs/VIDEO_SCRIPT.md`.
3. Optional: deploy with the Dockerfile / `render.yaml`; hosted URL is optional if local run instructions are stated.
4. Final Devpost submission click in the user's name — confirm the receipt e-mail.
5. Optional: Tavily Builder $25 coupon (not auto-applied; the free 1,000 credits/month are active).
