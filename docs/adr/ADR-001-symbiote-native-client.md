# ADR-001: symbiote-native for the phone client

**Date:** 2026-12-30

## Context

The phone only captures and uploads; the server does the recognition. Quick capture is the priority, and the phone should be able to close immediately ([PLAN.md](../../PLAN.md)). Issue #1.

Options:

| Option | For | Against |
|-|-|-|
| Svelte PWA | Least work, reuses `poc/index.html` | On iOS it has to stay open until the upload finishes |
| symbiote-native | Svelte 5 on stock React Native, native camera and file upload | Experimental Svelte renderer, mostly one maintainer, separate app |

## Decision

symbiote-native, on condition that one test passes on a real iPhone: take a photo, leave the app immediately, and the server receives it.

If the test fails because of symbiote-native, use the PWA for now.

## Consequences

- A native app to build and sign, in `app/`. The FastAPI server and its upload API stay.
- The PoC web UI does not carry over to the app.
- Swiping the app away in the app switcher cancels background uploads on iOS.
