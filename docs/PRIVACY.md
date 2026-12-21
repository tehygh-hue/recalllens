# Privacy & data notes — RecallLens

- **What a scan sends out**
  - To **Nebius Token Factory** (`api.tokenfactory.nebius.com`): the normalised JPEG of the uploaded photo (base64 data URL), the user note (if any), the region hint, the extracted product identity, and the numbered search result snippets during verification.
  - To **Tavily** (`api.tavily.com`): only the generated text queries (brand/product/model + "recall"). No image, no note, no personal identifiers.
- **What is stored locally** (under `RECALLLENS_DATA_DIR`, default `./data`)
  - `recalllens.sqlite3` — the full scan record (extraction JSON, search results, verdict, telemetry).
  - `uploads/{scan_id}.jpg` — the normalised photo, only when `RECALLLENS_STORE_IMAGES=1`. Set it to `0` to keep records text-only.
- **What is not kept**: raw uploaded bytes (only the re-encoded JPEG), IP addresses, cookies, accounts — the demo has no login and no analytics.
- **Retention**: delete `data/` to erase all history. On ephemeral hosts (e.g. Render free) the filesystem is reset on redeploy.
- **Secrets**: API keys live only in environment variables (`.env` is git-ignored). They are never logged or embedded in records or reports.
- **Not advice**: RecallLens is an informational assistant. It is not a safety certification, legal advice, or a substitute for the official notice. `NO_MATCH_FOUND` is not proof of safety.
- **Demo data**: every brand, recall notice and URL in `fixtures/` and `docs/sample_*` (`*.example.org`) is synthetic.
