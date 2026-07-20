---
quick_id: 260720-pln
description: Fix normalize_payment_link accepting a bare scheme ("https://" with nothing after it) as a valid payment link
date: 2026-07-20
---

# Quick Task 260720-pln: Reject bare-scheme payment links

## Context

User tested the "Приём оплат" (Payment info) screen by typing literally `https://` into the payment-link field (with nothing after it) and saving — confirmed live that the app accepts this and subsequently treats the blogger as having a working payment link (`payments_ready` becomes true, "оплаты типо работают" — payments "sort of work", i.e. the subscriber flow proceeds as if there's a real link to open).

Root cause, confirmed by reading `app/services/blogger_service.py`:

`normalize_payment_link()` (line 69) only checks whether the trimmed input already starts with `http://`/`https://` (case-insensitive) — if so, it returns the trimmed string UNCHANGED, with zero check that anything follows the scheme. So input `"https://"` → `trimmed = "https://"` → already starts with `"https://"` → returned verbatim as `"https://"`, a completely non-functional URL (no host, nothing to navigate to).

This directly feeds `can_accept_payments()` (line 166), which gates `payments_ready` purely on `bool(blogger.payment_link)` — and `"https://"` is a non-empty, truthy string, so the gate passes even though there is no real link. This is a genuine functional bug, not cosmetic: a blogger can appear "ready to accept payments" with a link that goes nowhere, and (per the existing quick-260717-0jf fix's own reasoning — that fix closed an identical class of gap for the missing-inn/attestation case) that's exactly the kind of false-positive `payments_ready` state this gate exists to prevent.

**This must stay a validation fix ONLY, matching the existing function's documented philosophy** (see its own docstring: "NORMALIZES rather than rejects... D-02/D-09 preserved" — i.e. `normalize_payment_link` must never be used to BLOCK the broader publish/save flow for other reasons). The fix here narrows what counts as "a link was provided" — a bare scheme with nothing after it is not meaningfully different from an empty string, so it should be treated exactly like the existing `None`/empty/whitespace-only cases: return `None`. This does not add new blocking behavior; it corrects normalize_payment_link to recognize a case it was already supposed to treat as "no link" but currently doesn't.

<files_to_read>
- .planning/STATE.md (search for "normalize_payment_link" / "payments_ready" / quick-260717-0jf's row in Quick Tasks Completed for the sibling gap-closure precedent this fix follows the same pattern as)
- ./.claude/CLAUDE.md (project guidelines — this project's payment model: bot never holds/moves money, links go straight to the blogger's own payment page, so a broken link here is a direct user-facing failure, not just a data-quality nit)
- app/services/blogger_service.py (read `normalize_payment_link` in full, lines ~59-91, and `can_accept_payments`, lines ~166-178, to confirm the exact call chain before editing)
- tests/test_publish.py (read `test_normalize_payment_link_unit_cases`, lines ~209-221, and the test context around line 150 referencing normalize_payment_link — these existing tests must keep passing, and new cases must be added in the same style)
</files_to_read>

## Target implementation (already decided, do not re-derive)

**Code** (`app/services/blogger_service.py`, replace the `normalize_payment_link` function body):

```python
def normalize_payment_link(link: str | None) -> str | None:
    """Save-time scheme normalization for payment_link (02-06 gap closure,
    02-UAT.md Gaps §1). A blogger-typed link missing an http(s):// scheme
    resolves, in Telegram's in-app browser, as a path relative to the Mini
    App's own origin instead of an external URL -- hitting the app's own
    404 instead of the blogger's real payment page.

    Mirrors validate_inn's soft, never-blocking treatment: this NORMALIZES
    rather than rejects, so D-02/D-09 (publishing must never be blocked by
    this field) is preserved. Returns None for a None/empty/whitespace-only
    value, OR a value that is only a bare http(s):// scheme with nothing
    after it (confirmed live: a blogger could type exactly "https://" and
    it would be accepted verbatim as a "valid" payment_link, flipping
    payments_ready to true with a link that resolves nowhere -- treated
    identically to an empty value, not as a new blocking rule); otherwise
    strips surrounding whitespace and prepends "https://" only when no
    case-insensitive http(s):// scheme is already present -- an
    already-schemed link with real content after the scheme is returned
    trimmed but otherwise unchanged (T-02-06-01: never alter an existing
    scheme)."""
    if link is None:
        return None
    trimmed = link.strip()
    if not trimmed:
        return None
    lowered = trimmed.lower()
    if lowered.startswith("https://"):
        rest = trimmed[len("https://"):]
    elif lowered.startswith("http://"):
        rest = trimmed[len("http://"):]
    else:
        rest = trimmed
    if not rest.strip():
        return None
    if lowered.startswith(("http://", "https://")):
        return trimmed
    return f"https://{trimmed}"
```

**Tests** (`tests/test_publish.py`, extend `test_normalize_payment_link_unit_cases`):

Add these assertions to the existing test function:
```python
    assert normalize_payment_link("https://") is None
    assert normalize_payment_link("http://") is None
    assert normalize_payment_link("HTTPS://") is None
    assert normalize_payment_link("https://   ") is None
    assert normalize_payment_link("https:// ") is None
```

Also add ONE new test asserting `can_accept_payments` correctly stays `False` when `payment_link` was saved via a bare-scheme input that normalized to `None` — find the existing test(s) exercising `can_accept_payments` (search the test suite for it) and add a case mirroring their existing pattern (blogger with `inn` set, `self_employed_attested=True`, `payment_link=None` from a bare-scheme save → `can_accept_payments(blogger)` is `False`).

## Tasks

### Task 1: Fix `normalize_payment_link` to reject bare-scheme input

**Files:** `app/services/blogger_service.py`

**Action:** Replace the function exactly as specified in "Target implementation" above.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/python -c "
from app.services.blogger_service import normalize_payment_link
assert normalize_payment_link('https://') is None
assert normalize_payment_link('http://') is None
assert normalize_payment_link('https://pay.me/x') == 'https://pay.me/x'
assert normalize_payment_link('pay.me/blogger') == 'https://pay.me/blogger'
assert normalize_payment_link(None) is None
assert normalize_payment_link('') is None
print('OK')
"
```

**Done when:** the script prints `OK` with no assertion errors.

### Task 2: Add test coverage

**Files:** `tests/test_publish.py`

**Action:** Add the bare-scheme assertions to `test_normalize_payment_link_unit_cases`, plus the one new `can_accept_payments` test case, per "Target implementation" above.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/pytest -q
```

**Done when:** full suite passes (expect 136/136 — 134 existing + up to 2 new, depending on how the new assertions are structured; any net increase with 0 failures is acceptable).

## Notes

Backend-only change (no frontend/cache-busting bump needed — this is a Python module change, and per this project's own STATE.md operational note, the `web` service's `uvicorn` process does NOT run with `--reload`, so it requires a Railway redeploy (not just a static-file refresh) to take effect in production, same as any other backend fix this session.
