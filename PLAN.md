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

## PoC (`poc/index.html`)

Single-file web app, no build. Serve the `poc/` dir (any static server, e.g. `uv run python -m http.server 8642`) — needs http for camera-free image drop + IndexedDB; opencv.js loads from CDN.

Proven end-to-end (`uv run analysis/e2e.py <server-access-log>` drives the real app in headless WebKit):

- 3 new page photos → appended as pages 1-3
- re-shot page 1 with an extra line, shifted framing → confident update of page 1 (188 RANSAC inliers vs 8 for runner-up)
- genuinely new page on identical stationery → correctly "new" (best false score 25, killed by margin rule)
- history: page 1 holds 2 snaps after update

Matching: ORB (800 features, ~900px) → ratio-test → RANSAC homography inlier count. Decision needs absolute score AND margin over 2nd candidate (shared ruled lines make wrong pages score ~10-25). Thresholds in `MATCH` at top of file — tune with real photos; review rows show top-3 scores.

Notes:
- HEIC decodes only in Safari; use JPEG elsewhere.
- Automation gotcha: opencv.js is an emscripten self-resolving thenable — `await cv` hangs forever; and its 10MB script kills Playwright/CDP observation, so e2e reports via fetch pings to the server log.
- Skipped for now: spread split, identifier OCR (per-page identifier is editable text), camera capture, perspective crop.
