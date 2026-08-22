# laborsnaps

See what's in the notebooks that aren't on you.

## Concept

The unit is the **page**, not the photo. A notebook is an ordered list of pages; each page has one *current snapshot* (newest photo wins). Taking a photo either updates an existing page (image-matched, manually overridable) or appends a new page. History of old snapshots kept as a free bonus (time-machine style), never the point.

Not a scanner, not an archive. Low-res is fine. Perspective crop is a bonus, not a priority.

## Core flows

1. **Library** — notebooks as cards: page count, last-synced, recent-page thumbnails.
2. **Notebook grid** — page thumbnails in order. Each page shows when it was last snapped — plain metadata, not a warning; a snapshot is current until you choose to re-snap.
3. **Rapid capture** — shoot page after page; each shot auto-matches to an existing page or appends; single confirm at the end. The review shows *every* capture from the session, even when they land in different notebooks — grouped by notebook, one confirm for all.
4. **Page view** — current snapshot full screen, swipe between pages, history strip below.

## Capture rules

- **Unit: page or spread — both supported.** A spread shot splits into two pages (auto-detected by aspect ratio / gutter, overridable). A single-page shot maps to one page.
- **Existing pages match across all notebooks.** Recognition is global; a shot of Field Notes p.7 updates that page even if the session started in another notebook.
- **New pages default to a notebook.** Unmatched shots append to the session's default notebook; changeable per shot in review.
- High-confidence match → silently pre-assigned in the review list. Low confidence → flagged, tap to reassign (any page, any notebook, or "new page").

## Existing apps (researched 2026-08)

Nothing does page identity via image matching on arbitrary paper. The landscape:

- **Rocketbook** — page identity via printed QR codes; requires their notebooks or printed pages.
- **Scribzee (Oxford/Hamelin)** — corner markers on their paper; scan/organize, no content-based re-match.
- **Netpage** — content-based image recognition, but only for pre-printed published pages; effectively dead.
- **WriteScan, Notebook Scanner, Inksightful, NoteScan** — OCR/search archives of any paper; append-only piles, no "this photo IS page 14, replace it" semantics.
- **Smart pens (Moleskine, Ophaya, Huion)** — capture strokes live; hardware, mostly special paper.

Differentiator confirmed: **content-based page identity + update-in-place on any notebook**. That's the whole product.

## Open questions

- Spread auto-split: detect by aspect ratio/gutter, or ask per shot?
- Default notebook for new pages: sticky last-used, or explicit pick per session?

## Target

iOS first. Svelte PWA and/or symbiote-native (svelte support just landed).

## Mockups

`mockups/screens.html` — static, open in a browser.

## PoC — server-side recognition (decided 2026-08-21)

Until there's a native app, recognition runs on the server (mini2); the phone just uploads and can close immediately. Native app later does capture; processing still must not require the app to stay open — same inbox seam, so client-wasm / server / on-device Vision are interchangeable behind it.

- `server/main.py` — FastAPI + SQLite + files (uv script). Upload → inbox row → worker thread matches (SIFT — better than the browser's AKAZE) → auto-apply or unsure tray. Pitchfork daemon `laborsnaps/poc` (`pitchfork start poc`) on **:8642** (tailnet: http://mini2.skate-in.ts.net:8642), `LSN_PORT`/`LSN_DATA` env for test instances. Data in `server/data/` (gitignored).
- `poc/index.html` — same single-file UI, now a thin API client (no opencv.js, no IndexedDB; polls `/api/state` when visible). Layout (2026-08-22, picked from `mockups/` after Mobbin research): **one dense grid of stacks** — browsing latest snaps is the point. A collapsed notebook is a single grid cell: its recent pages fanned with the name overlaid. Clicking it spreads the pages into the same grid (stack stays as the collapse handle, expansion persisted); freshest page per notebook dotted; drop onto a stack targets that notebook for new pages; new-notebook is a ghost tile. The 10 explored directions live in `mockups/index.html`.
- e2e: `uv run analysis/e2e_server.py` — boots a temp server, runs real-photo suite (append/spread/re-shot-update/restore) + browser click-through.

The earlier client-side matcher (AKAZE in opencv.js wasm) lives in git history (`322ed03`) if we want offline-in-browser back.

Matching (calibrated on `samples/` — 29 real iPhone photos, two notebooks; see `analysis/`):

- **AKAZE @1600px, ink-masked** (adaptive threshold + dilate → keypoints only on ink). ORB failed on real handwriting (max 13 inliers on true pairs); SIFT was best but opencv.js doesn't ship it; AKAZE is nearly as good and ships.
- Ratio test 0.7 → RANSAC homography → **sanity checks** (determinant 0.04–25, perspective terms ≤0.002, inlier hull ≥120×120px). Without these, degenerate homographies gave 40–77 fake inliers by matching page outlines/table instead of ink.
- Decision: confident = ≥60 inliers AND ≥3× runner-up; unsure = ≥22 AND ≥2×. Real-data separation: true matches 65–2900, false floor ≤30 (mostly bleed-through from adjacent pages — thin paper is the structural false-match source).
- Validation (`analysis/validate.py`, python): warped re-shots 29/29 top-1; spread halves vs full library 58/58 (SIFT) / 57/58 (AKAZE — miss is a blank half, correctly scores 0).
- Browser e2e on real photos (`analysis/e2e_samples.py`): distinct pages → all new; warped re-shots → confident correct updates; split spread re-shot → both halves update correct pages.

**Capture is fire-and-forget** (decided 2026-08-21: recognition can be eventually consistent; quick snapshot is the priority). Photos land in an IndexedDB inbox instantly; matching runs in the background; confident results auto-apply (updates AND new-page appends — page history + per-snap "restore" make mistakes recoverable); only unsure matches wait in a "needs sorting" tray. Inbox survives reload and resumes processing.

**No capture mode anywhere — layout decided per photo, after upload** (2026-08-22: sessions freely mix singles and spreads; a page captured single can later arrive inside a spread and vice versa; nothing is declared before shooting). The worker matches the whole photo *and* both halves against the library, then decides:

- whole photo matches a page → project that page's corners back into the photo (via the homography): extent ≥0.65 of the long axis = single, less = spread (the page fills only one half).
- both halves match different pages = spread; same page = single.
- one half matches and the stored page projects ≥1.3× beyond the half = single (half-crop of one page); contained = spread.
- nothing matches (brand-new content) → append as a single page, keeping capture fire-and-forget; the page view's **"split into two pages"** redefines it afterwards (splits the current snap, inserts the second page after it).

Spreads split along the long axis (pages photographed stacked, spine horizontal), each half matched independently. Tray "split spread" / "merge halves" send `force-spread` / `force-single` so an explicit choice bypasses inference. Guard: a photo whose matched page projects ≥1.5× beyond the frame on either axis (i.e. it shows one member of a spread stored combined) goes to the sorting tray instead of silently overwriting the combined page.

Content-based layout guessing for brand-new photos was tried and failed: ink-profile gutter detection (`analysis/layout_guess.py`) gets 56/87 on real samples — the spine reads as ink (shadow), and valley/peak/balance distributions fully overlap between spreads and single halves.

Notes:
- HEIC decodes only in Safari; use JPEG elsewhere.
- Automation gotcha: opencv.js is an emscripten self-resolving thenable — `await cv` hangs forever; and its 10MB script kills Playwright/CDP observation, so e2e reports via fetch pings to the server log.
- Skipped for now: identifier OCR (per-page identifier is editable text), camera capture, perspective crop, merge-two-pages-into-one after apply (tray "merge halves" covers pre-apply; rare otherwise).
