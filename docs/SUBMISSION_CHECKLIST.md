# Submission checklist — Nebius AI Builder Hackathon (deadline 2027-03-12 05:00 KST)

Source: https://nebiusaibuilderhackathon.devpost.com/rules and / (checked 2026-12-21).

## Eligibility & credits

| Item | Status |
| --- | --- |
| Eligible country (South Korea listed) | ✅ |
| Age of majority (born 1993) | ✅ |
| Devpost registration for the hackathon | ✅ joined 2026-12-21, "You're in!" email received |
| Nebius Builder Program application ($25 Token Factory + $25 AI Cloud + $25 Tavily) | ✅ approved 2026-12-22; Token Factory **$25** and AI Cloud **$25** promo codes applied 2026-12-23 with saved billing address — no card, no ID |
| Nebius Token Factory account (GitHub OAuth `@tehygh-hue`) + email verified | ✅ billing Active ($25.00); API key `recalllens` issued, stored in vault only |
| Credits applied to Nebius account | ✅ Token Factory $25.00 and AI Cloud $25.00 (Transactions/Payments, 2026-12-23) |
| Tavily account + credits redeemed | ✅ GitHub sign-in, API key `recalllens` issued; free Researcher plan 1,000 credits/mo (Builder $25 coupon not auto-applied) |

## Project requirements (rules §4)

| Requirement | Where satisfied | Status |
| --- | --- | --- |
| AI-powered app using **Nebius Token Factory directly** (not via a router) | `recalllens/nebius.py` → `POST https://api.tokenfactory.nebius.com/v1/chat/completions` | ✅ code + live run 2026-12-23 |
| Runtime call to **Nebius Token Factory** as part of the solution | Stage 1 vision + Stage 3 verification calls to `nvidia/Nemotron-3.5-Super-VL` | ✅ 2 live scans (`docs/live_scan_result*.json`) |
| Best Use of NVIDIA — meaningfully use **NVIDIA Nemotron 3.5 Super VL** | model id `nvidia/Nemotron-3.5-Super-VL` in both calls; describe version + hosting provider (Nebius Token Factory) in description | ✅ described + live run |
| Best Use of Tavily — functional runtime **Tavily API** call | `recalllens/tavily.py` → `/search` (≤3 queries/scan, `include_domains`) | ✅ code + live run (3 and 2 queries) |
| Newly created / significantly updated during submission period | New project written 2026-12-21 (after 2026-12-18 start) | ✅ |
| Public repo with **OSI license at root** visible in About | `LICENSE` MIT; `gh repo create recalllens --public`; verify GitHub shows "MIT license" badge | ⏳ push |
| README with setup/run instructions | `README.md` | ✅ |
| Working demo / hosted URL (or local run instructions) | FastAPI app + Dockerfile + `render.yaml`; local instructions in README | ⏳ hosted URL optional |
| Text description incl. which Nebius products and how | `docs/DEVPOST_SUBMISSION.md` | ✅ draft |
| Demo video < 3:00 on public YouTube with audio explaining Nebius usage | `docs/VIDEO_SCRIPT.md` | ⏳ record after live run |
| Feedback questions | draft in `docs/DEVPOST_SUBMISSION.md` | ⏳ final after live run |
| Partner tools selected on form (NVIDIA, Tavily) | form step | ⏳ at submission |
| English materials | all docs | ✅ |

## Evidence to keep in repo after live verification

- [x] `docs/live_scan_result.json` from `python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png`
- [x] `docs/live_scan_result_injection.json` from the prompt-injection label fixture
- [x] `docs/live_smoke_log.txt` (models list + ping output)
- [ ] 1–2 real screenshots of the web app (macOS/Windows browser) in `docs/screenshots/`
- [ ] Video URL + hosted URL filled in `DEVPOST_SUBMISSION.md`
- [ ] Final Devpost submit click (user's name) — remember to confirm submission receipt

## Unverified / blocked right now

1. **Demo video / hosted URL / final Devpost submit** — still pending (see `docs/DEVPOST_SUBMISSION.md`).
2. **Tavily Builder $25 coupon** — not auto-applied; the free Researcher plan (1,000 credits/month) is active and was used for the live scans.
3. **Live fixture verdicts** — both repo fixtures are synthetic labels, so the live scans correctly returned `NO_MATCH_FOUND`; a live `LIKELY_RECALL` case would need a photo of a genuinely recalled product.
