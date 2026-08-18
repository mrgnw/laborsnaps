# laborsnaps

See what's in the notebooks that aren't on you.

## Concept

The unit is the **page**, not the photo. A notebook is an ordered list of pages; each page has one *current snapshot* (newest photo wins). Taking a photo either updates an existing page (image-matched, manually overridable) or appends a new page. History of old snapshots kept as a free bonus (time-machine style), never the point.

Not a scanner, not an archive. Low-res is fine. Perspective crop is a bonus, not a priority.

## Core flows

1. **Library** — notebooks as cards: page count, last-synced, recent-page thumbnails.
2. **Notebook grid** — page thumbnails in order, per-page freshness badge (how stale the snapshot is).
3. **Rapid capture** — flip through the notebook shooting page after page; each shot auto-matches to an existing page or appends; single confirm at the end. This is the killer flow: re-sync a whole notebook in under a minute.
4. **Page view** — current snapshot full screen, swipe between pages, history strip below.

## Match UX

- High-confidence match → silently assigned, shown in review list.
- Low confidence → flagged in review, tap to reassign (any page, any notebook, or "new page").
- Notebook itself can also be guessed from the image; picking notebook first is the fallback.

## Open questions

- Capture unit: single page or spread? (Notebooks open as spreads; one shot could split into two pages.)
- Freshness: is per-page staleness worth surfacing, or is per-notebook last-synced enough?
- Notebook selection at capture: pick first, or trust recognition to route the shot?

## Target

iOS first. Svelte PWA and/or symbiote-native (svelte support just landed).

## Mockups

`mockups/screens.html` — static, open in a browser.
