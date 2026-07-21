---
quick_id: 260721-kl9
status: complete
subsystem: backend blogger onboarding (fetch_and_cache_channel, compliance/payment fields)
tags: [backend, data-integrity, bugfix, compliance, payments, regression-guard]
dependency-graph:
  requires: ["fetch_and_cache_channel() same-channel cache-hit early-return (blogger_service.py:263-265, untouched)", "single-row Blogger schema (UniqueConstraint telegram_user_id, no per-channel table)", "can_accept_payments() (blogger_service.py:181-193)", "existing #compliance-banner + payments_ready wiring (index.html:158, app.js:894/928, Quick Task precedent)"]
  provides: ["genuine-channel-switch reset of inn/self_employed_attested/payment_link inside fetch_and_cache_channel()", "3 regression tests locking same-channel-preserve / different-channel-reset / first-time-no-reset behavior"]
  affects: ["app/services/blogger_service.py fetch_and_cache_channel()", "tests/test_onboarding_details.py"]
tech-stack:
  added: []
  patterns: ["Direct Blogger-row seed/read-back pattern (select(Blogger).where(telegram_user_id==...) inside async_session_maker()), mirrored from tests/test_settings_and_gate.py:196-209's _seed_channel_chat_id, extended here to also seed compliance fields before driving the real endpoint"]
key-files:
  created: []
  modified:
    - app/services/blogger_service.py
    - tests/test_onboarding_details.py
decisions:
  - "Placement is load-bearing: the reset sits AFTER the existing same-channel cache-hit early-return (line 263-265) and BEFORE the get_chat fetch (line 267), so it commits in the function's existing session.commit() with no second commit added. Re-selecting the SAME channel short-circuits at the early-return and never reaches the reset; a genuine different-channel switch falls through and resets; first-time-ever onboarding (channel_chat_id is None) fails the guard's not-None check and resets nothing."
  - "slug (published page URL) was deliberately NOT touched — separate, already-flagged, out-of-scope one-channel-per-blogger permanence question tracked as an open STATE.md blocker. Changing it here would have been scope creep beyond what the user asked for."
  - "refresh_channel_cache() (the Settings-load force-refresh sibling) was deliberately NOT touched — its only caller (_refresh_channel_cache, app/api/blogger.py:250) always passes the blogger's OWN current channel_chat_id, structurally a same-channel refresh, never a switch. Confirmed by grep that fetch_and_cache_channel's channel-preview endpoint is the only caller that can pass a genuinely different chat_id."
  - "No new reminder UI was built. The existing #compliance-banner (frontend/index.html:158), toggled by payments_ready in frontend/app.js (lines 894/928), already reads live from can_accept_payments() (blogger_service.py:181-193: bool(inn) and bool(self_employed_attested) and bool(payment_link)). Once the fix nulls these three fields on a genuine switch, the very next Settings load naturally shows the banner with zero additional code. Re-read all four files directly post-fix to confirm the chain still holds exactly as documented in the plan."
metrics:
  duration: "~25 min"
  completed: 2026-07-21
---

# Quick Task 260721-kl9: Reset compliance/payment fields on a genuine channel switch Summary

Fixed a real data-integrity bug found via live user testing: `Blogger` is a single row per Telegram user covering ALL onboarding (no per-channel table), so `inn`/`self_employed_attested`/`payment_link` (COMP-01/D-06) silently carried over from an old linked channel to a newly-selected, genuinely different channel — routing the new channel's subscribers against stale/wrong payment details. The fix is three field assignments inside `fetch_and_cache_channel()`, guarded so it fires only on a genuine channel switch, plus three new regression tests.

## What changed

**`app/services/blogger_service.py`** — In `fetch_and_cache_channel()`, immediately after the existing same-channel cache-hit early-return (lines 263-265) and before the `bot.get_chat(chat_id)` fetch, added:

```python
if blogger.channel_chat_id is not None and blogger.channel_chat_id != chat_id:
    blogger.inn = None
    blogger.self_employed_attested = False
    blogger.payment_link = None
```

- **Re-selecting the SAME already-linked channel** short-circuits at the pre-existing early-return and never reaches this code — old compliance data is preserved, exactly as the user asked ("при настройке заново оставлять старые данные").
- **First-time-ever onboarding** (`channel_chat_id is None`) fails the `is not None` guard — nothing is reset, behavior unchanged from before this fix.
- **A genuine switch to a different channel** falls through both guards and resets all three fields. The writes land in the function's existing `session.commit()` (line 283 pre-change) — no second commit was added.
- `blogger.slug`, `blogger.channel_title`, `blogger.channel_photo*`, `publish()`, `republish()`, and `refresh_channel_cache()` were not touched.

**`tests/test_onboarding_details.py`** — Added a `_seed_blogger_with_channel_and_compliance()` helper (direct Blogger-row seed, mirroring `tests/test_settings_and_gate.py:196-209`'s `_seed_channel_chat_id` pattern, extended to also seed `inn`/`self_employed_attested`/`payment_link`) and three `@pytest.mark.asyncio` tests, all reusing the file's existing `_install_mock_get_chat` and `_seed_membership` helpers and driving the real `GET /api/blogger/channel-preview` endpoint:

1. `test_reselecting_same_channel_preserves_compliance_data` — same `chat_id` re-selected -> `inn`/`self_employed_attested`/`payment_link` unchanged (regression guard).
2. `test_selecting_different_channel_resets_compliance_data` — a genuinely different `chat_id` selected -> all three fields reset (`None`/`False`/`None`), `channel_chat_id` updated to the new channel (the core fix, locked in).
3. `test_first_time_channel_selection_resets_nothing` — `channel_chat_id` was `None` beforehand -> 200 OK, `channel_chat_id` set to the new channel, compliance fields remain their untouched `None`/`None`/`None` defaults (no nonsensical reset).

## Verification performed

- `grep -n "blogger.channel_chat_id is not None and blogger.channel_chat_id != chat_id" app/services/blogger_service.py` -> 1 hit, exact guard condition from the plan.
- `grep -n "self_employed_attested = False" app/services/blogger_service.py` -> 1 hit, the reset assignment.
- `grep -n "blogger.slug =" app/services/blogger_service.py` -> 1 hit, the pre-existing `publish()` assignment at line 406 (unchanged, no new `slug` assignment introduced by this task).
- `PYTHONPATH=. .venv/bin/python -c "import app.services.blogger_service"` -> `module imports OK`.
- `grep -c "async def test_" tests/test_onboarding_details.py` -> 8 (5 pre-existing + 3 new).
- `PYTHONPATH=. .venv/bin/pytest -q tests/test_onboarding_details.py` -> **8 passed**.
- `PYTHONPATH=. .venv/bin/pytest -q` (full suite) -> **142 passed** (139 baseline + 3 new, no regressions, no removed tests).
- Manually re-read `can_accept_payments()` (blogger_service.py:181-193), `get_settings()`'s `payments_ready` field (line 227), the `GET /api/blogger/settings` endpoint (app/api/blogger.py:237-256), and `frontend/index.html:155-161` / the toggle in `frontend/app.js` — confirmed the reset -> `can_accept_payments()` False -> `payments_ready` False -> `#compliance-banner` un-hides chain still holds exactly as the plan documented, with zero new code needed for the "remind if link not set" requirement.
- Deployed via `railway up --service web`; polled `railway logs --service web` afterward and confirmed the service is live and serving real traffic (`GET /`, `GET /api/blogger/settings`, subscriber-facing endpoints all returning normally, scheduled renewal/resubmission sweep jobs still firing on schedule).

## Verification NOT performed (and why)

**A real live channel-switch scenario was not simulated end-to-end.** Fully exercising this fix live would require two real Telegram channels the same test blogger administers, plus their corresponding `BotChannelMembership` rows and a real onboarding flow through the Mini App to trigger `fetch_and_cache_channel` with a genuinely different `chat_id` — impractical to set up for this quick task. **The three new unit tests are the primary verification for this fix**: they drive the real `GET /api/blogger/channel-preview` endpoint (not a mocked service call) with the real ownership check, the real `fetch_and_cache_channel()` code path, and a direct Postgres read-back of the resulting Blogger row, which is a faithful proxy for the live behavior short of two real Telegram channels.

This was backend logic + tests only — no frontend/markup/CSS/JS was touched, so no build-marker bump and no frontend curl-confirm were applicable for this task (an unrelated build-marker bump from a concurrent quick task, `260721-klp`, appears in git log around this commit but is not part of this change).

## Deviations from Plan

None — plan executed exactly as written. Guard condition, placement, field resets, and test cases all match the plan's specification verbatim.

## Known Stubs

None.

## Threat Flags

None. This is a same-trust-boundary data-integrity fix inside an already-authenticated, already-ownership-checked endpoint (`channel-preview`'s existing `BotChannelMembership` check, untouched) — no new endpoint, no new input path, no new auth surface. If anything, it *reduces* a latent cross-channel data-leak risk (stale payment details silently applying to a new channel) rather than introducing one.

## Self-Check: PASSED

- `app/services/blogger_service.py` — FOUND, contains the genuine-switch reset guard and three field assignments exactly as specified.
- `tests/test_onboarding_details.py` — FOUND, contains 8 `async def test_` functions (5 original + 3 new), all passing.
- Commit `91497bf` — FOUND in `git log --oneline`.
- `PYTHONPATH=. .venv/bin/pytest -q` — 142 passed.
- `railway up --service web` — deploy triggered successfully (exit 0); `railway logs --service web` post-deploy confirms the service is live and serving traffic normally.
