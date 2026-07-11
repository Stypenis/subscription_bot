# Phase 2: Subscriber Payment & Access - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-11
**Phase:** 2-Subscriber Payment & Access
**Areas discussed:** Manual review location, Screenshot dedup depth, PDF format uncertainty, Offer text source

---

## Manual review location (PAY-05)

| Option | Description | Selected |
|--------|-------------|----------|
| Bot inline buttons | Blogger reviews pending receipts via "Подтверждаю"/"Не вижу оплаты" buttons in the bot itself | ✓ |
| Mini App review queue screen | Dedicated screen in the blogger's Mini App interface | |

**User's choice:** Bot inline buttons
**Notes:** Matches Phase 1 research's recommendation.

---

## Screenshot duplicate detection (PAY-03)

| Option | Description | Selected |
|--------|-------------|----------|
| File-hash only (as-is) | sha256 of raw bytes — catches exact re-use, not re-saved/re-compressed copies | ✓ |
| Add perceptual hashing now | Catches near-duplicate images too, more engineering work and false-positive risk | |

**User's choice:** File-hash only, as originally decided
**Notes:** None.

---

## PDF receipt format uncertainty (PAY-02/03)

| Option | Description | Selected |
|--------|-------------|----------|
| Build on best-guess assumption now | Regex per public ФНС/receipt structure docs, adjust later with a real sample | ✓ |
| Wait for a real receipt first | Pause this part of the phase until user obtains a real "Мой налог" PDF | |

**User's choice:** Build on best-guess assumption now
**Notes:** None.

---

## Offer text source (OFFER-01)

| Option | Description | Selected |
|--------|-------------|----------|
| Placeholder/boilerplate now | One generic offer text shared across all bloggers at launch | ✓ |
| Per-blogger custom text | Blogger enters/edits their own offer text | |

**User's choice:** Placeholder now
**Notes:** None.

## Claude's Discretion

None — all four areas were explicitly decided by the user.

## Deferred Ideas

- Perceptual/similarity hashing for screenshot dedup — future phase, if exact-hash dedup proves insufficient.
- Real "Мой налог" PDF sample validation — get a real sample and refine extraction, follow-up not blocking Phase 2.
- Per-blogger custom offer text — later, not this phase.
