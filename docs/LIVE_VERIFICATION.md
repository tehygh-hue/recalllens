# Live verification — status & exact next steps (2026-12-21 12:00 KST)

## What is already done (verified on the actual sites)

1. **Devpost** — joined the Nebius AI Builder Hackathon as `tehygh` (Working solo, found via Devpost, primary goal "Solving a problem", Builder Program = No, AI experience Medium, Nebius experience None; marketing opt-in **not** checked). Confirmation email "Nebius AI Builder Hackathon: You're in!" received 11:48 KST. Submission management page:
   `https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions`
2. **Nebius Builder Program** — application submitted at https://dev.nebius.com/builders:
   Yonggyun Lee · tehygh@gmail.com · Republic of Korea · Organization "Independent Builder" · Job title "Other: Independent developer" · GitHub https://github.com/tehygh-hue · building "AI apps and agents". Terms accepted, marketing unchecked. No captcha, no card, no identity check. Confirmation email "We're reviewing your AI Builder Program application" (11:49 KST, ≤2 business days).
3. **Nebius Token Factory account** — created by signing in with GitHub (`@tehygh-hue`, OAuth scopes `read:user user:email` approved). Profile: Organization "Independent Builder", source "Other — Nebius AI Builder Hackathon on Devpost"; email `tehygh@gmail.com` verified with the emailed 6-character code. Account exists and is signed in.

## What is blocked and why

After onboarding, Token Factory forces **Billing details** before allowing API-key creation (every URL, including `/project/api-keys`, redirects to the same form). Required fields:

- First name / Last name — known (Yonggyun Lee)
- Country of residence — known (Republic of Korea)
- **Street and house number, City, Postal code** — NOT known (vault has 0 addresses). Not guessed.
- **Payment** — either "Add card (We'll verify your card with a $0 authorization)" or "Add promo code". Vault has 0 cards; no promo code exists yet (Builder Program credits arrive only after approval). A card registration needs the user's consent (money-related, hard to undo).
- Checkbox agreeing to Nebius Services Agreement + Privacy Policy (not checked yet since the form could not be completed).

No card details were entered, no charges were made, no API calls were billed.

## Steps to unblock (in order)

1. Wait for the Builder Program approval email (up to 2 business days from 2026-12-21 11:49 KST) at tehygh@gmail.com. It should say how the $25 Token Factory credit / promo code is applied. If it gives a promo code → use **Add promo code** on the billing form.
2. Get the user's billing address (street + house number, city, postal code). Enter First/Last name, Republic of Korea, address; tick the Services Agreement checkbox.
3. **If no promo code**: ask the user whether to add a card (`$0` verification authorization) — only with explicit consent / a card saved in the vault.
4. Save billing details → open `https://tokenfactory.nebius.com/project/api-keys` → **Create API key** (name e.g. `recalllens`) → capture the key straight into the vault (`vault capture-secret NEBIUS_API_KEY`) and into the working `.env` (never into chat or git).
5. Tavily: sign in at https://app.tavily.com (Google/GitHub) and copy an API key (`tvly-…`) into the vault as `TAVILY_API_KEY` (free tier exists; the Builder Program also grants $25 Tavily credit).
6. Run the live smoke test:

   ```bash
   export NEBIUS_API_KEY=... TAVILY_API_KEY=...
   python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png
   ```

   Expected: `/v1/models` HTTP 200 and lists `nvidia/Nemotron-3.5-Super-VL`; a tiny completion returns a word; Tavily returns results; the full scan writes `docs/live_scan_result.json` with a real verdict, token counts and estimated cost (~$0.001–0.003 per scan).
7. Update `docs/DEVPOST_SUBMISSION.md` feedback answers with real observations, record the demo video per `docs/VIDEO_SCRIPT.md`, (optional) deploy with the Dockerfile / `render.yaml`, then complete the Devpost submission form (user's final click).

## Notes

- The browser session used for these steps was a read-only seat ("new logins/cookie changes are not saved"), so the Token Factory session may need to be re-established later via GitHub OAuth (one click, the GitHub session is already present in that browser profile).
- `vault set-method tokenfactory.nebius.com github` records how the account signs in.
