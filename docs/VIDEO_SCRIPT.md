# RecallLens — demo video script (target 2:50, hard limit 3:00)

Requirements from the Official Rules: public YouTube video, **under 3 minutes**, footage that shows the project working, **audio explaining how the project uses Nebius AI Cloud and/or Nebius Token Factory**. Record in English. Use a screen recorder at 1080p with a clean browser window and a synthetic fixture photo (or a real product label you own — avoid third-party trademarks on screen).

## Shot list & narration

### 0:00 – 0:18 · Hook
**On screen:** Split: a photo of a used infant car seat label at a flea market / thrift shelf, then the RecallLens verdict card sliding in: `LIKELY RECALL MATCH — stop using`.
**Narration:**
"Secondhand marketplaces are full of recalled products. Nobody checks a regulator database before paying cash at a flea market. RecallLens turns one photo of a label into a source-cited recall verdict — in about twenty seconds."

### 0:18 – 0:40 · What it is
**On screen:** The architecture diagram from the README (4 boxes: Identify → Retrieve → Verify → Guard).
**Narration:**
"Here's the pipeline. One: NVIDIA Nemotron 3.5 Super VL, running on Nebius Token Factory, reads the label. Two: Tavily searches live recall sources, biased to official regulator domains. Three: Nemotron verifies whether a retrieved notice actually matches this product. Four: a deterministic guard in Python decides what evidence is allowed to be shown."

### 0:40 – 1:35 · Live scan (the core demo)
**On screen:** Browser at the Running RecallLens app (`http://localhost:8080` or hosted URL). Drag the label photo into the drop zone, leave market = United States, click **Check for recalls**. Show the progress text ("Reading the label with Nemotron 3.5 Super VL" → "Searching live recall sources (Tavily)" → "Verifying every quote before reporting"). Result card appears.
**Narration:**
"I upload a photo of the label. RecallLens sends it directly to Nebius Token Factory's chat completions endpoint — the OpenAI-compatible API at api.tokenfactory.nebius.com — using the model nvidia / Nemotron-3.5-Super-VL, with a strict JSON schema response format. The model returns brand, product, model number, batch and the verbatim label text. Look at what it read from the photo: TinyRide, model TR-220, batch B-0417.
Tavily then runs three searches — the first restricted to cpsc.gov, recalls.gov, fda.gov and nhtsa.gov — and returns live recall notices and pages.
Nebius Token Factory is called a second time to verify: does any retrieved notice match this exact product? The verdict comes back: LIKELY RECALL MATCH, with two evidence quotes and the notice details."

### 1:35 – 2:05 · Trust: guard + prompt injection
**On screen:** Scroll the report: evidence quotes, "Guard actions", telemetry line (tokens, est. $0.0013, latency). Then switch to `docs/sample_scan_guard_blocked.json` or run the guard demo: draft says LIKELY_RECALL, final says NEEDS_MORE_INFO with "quote not found in source".
**Narration:**
"But an LLM verdict alone isn't trustworthy. Every quote is checked in Python against the retrieved text — if the model invents a quote, it is dropped and the verdict is downgraded automatically. Here the model claimed a match, the quote wasn't in the source, and RecallLens refuses to report it. And if a label itself tries prompt injection — 'ignore previous instructions' — it's flagged and treated as data only."
**On screen:** the amber injection banner + result.
"The whole scan used about six thousand input and four thousand output tokens including the model's reasoning tokens — roughly half a cent per scan on Token Factory's published pricing, measured live."

### 2:05 – 2:35 · Why it matters / who uses it
**On screen:** rapid montage: thrift store shelf, online resale listing, a resale platform "check for recalls" button mock; then the report on a phone-width window.
**Narration:**
"Resale platforms, consignment shops, flea-market sellers and parents can put this in front of a purchase: one photo, one cited answer, and the exact next step — stop using, return, contact the maker. RecallLens is open source under MIT, with a FastAPI app, a CLI, offline tests, and cost telemetry in every report."

### 2:35 – 2:50 · Close
**On screen:** Repo URL + tagline card: "RecallLens — built on Nebius Token Factory with NVIDIA Nemotron 3.5 Super VL and Tavily."
**Narration:**
"RecallLens — point your phone at a secondhand find, and know if it's recalled before you buy or sell. Built on Nebius Token Factory with NVIDIA Nemotron 3.5 Super VL and Tavily."

## Recording checklist
- [ ] Live scan must be a **real** run once `NEBIUS_API_KEY` + `TAVILY_API_KEY` are set (keep `docs/live_scan_result.json` as evidence).
- [ ] Blur/avoid personal info on screen (API keys never visible; use `.env`, not the screen).
- [ ] No copyrighted music; voice-over only.
- [ ] Upload as **Public** YouTube, ≤ 3:00, English audio (add English captions).
- [ ] Paste the video URL into the Devpost form and `DEVPOST_SUBMISSION.md`.
