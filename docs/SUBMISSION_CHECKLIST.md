# Submission checklist — Nebius AI Builder Hackathon (deadline 2027-03-12 05:00 KST)

Source: https://nebiusaibuilderhackathon.devpost.com/rules and / (checked 2026-12-21).

## Eligibility & credits

| Item | Status |
| --- | --- |
| Eligible country (South Korea listed) | ✅ |
| Age of majority (born 1993) | ✅ |
| Devpost registration for the hackathon | ✅ joined 2026-12-21, "You're in!" email received |
| Nebius Builder Program application ($25 Token Factory + $25 AI Cloud + $25 Tavily) | ✅ submitted 2026-12-21, under review (≤2 business days) |
| Nebius Token Factory account (GitHub OAuth `@tehygh-hue`) + email verified | ✅ created; ⛔ blocked at **Billing details** (address + card $0-auth or promo code) → API key not issued yet |
| Credits applied to Nebius account | ⛔ pending (must be before 2027-03-11 per rules) |
| Tavily account + credits redeemed | ⏳ pending (needs Tavily API key) |

## Project requirements (rules §4)

| Requirement | Where satisfied | Status |
| --- | --- | --- |
| AI-powered app using **Nebius Token Factory directly** (not via a router) | `recalllens/nebius.py` → `POST https://api.tokenfactory.nebius.com/v1/chat/completions` | ✅ code; ⏳ live run pending API key |
| Runtime call to **Nebius Token Factory** as part of the solution | Stage 1 vision + Stage 3 verification calls to `nvidia/Nemotron-3.5-Super-VL` | ⏳ live run pending |
| Best Use of NVIDIA — meaningfully use **NVIDIA Nemotron 3.5 Super VL** | model id `nvidia/Nemotron-3.5-Super-VL` in both calls; describe version + hosting provider (Nebius Token Factory) in description | ✅ described; ⏳ live run |
| Best Use of Tavily — functional runtime **Tavily API** call | `recalllens/tavily.py` → `/search` (≤3 queries/scan, `include_domains`) | ✅ code; ⏳ live run pending Tavily key |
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

- [ ] `docs/live_scan_result.json` from `python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png`
- [ ] `docs/live_smoke_log.txt` (models list + ping output)
- [ ] 1–2 real screenshots of the web app (macOS/Windows browser) in `docs/screenshots/`
- [ ] Video URL + hosted URL filled in `DEVPOST_SUBMISSION.md`
- [ ] Final Devpost submit click (user's name) — remember to confirm submission receipt

## Unverified / blocked right now

1. **Token Factory billing gate** — requires street/city/postal address (not in vault) plus either a card ($0 authorization) or a promo code. Builder Program approval email may include the credit/promo path; user needs to provide the address (and decide on the card).
2. **No live model call yet** — token counts, latency and cost in `docs/sample_*` are from local fake servers (token counts simulated). The pricing math is from the published Token Factory price page.
3. **Tavily key** — free tier at app.tavily.com (or via Builder Program $25 credit) once the user signs in with Google/GitHub.
