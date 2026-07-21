---
quick_id: 260721-md0
status: complete
subsystem: backend payment verification (receipt_verification.check_pdf) + blogger compliance fields + frontend onboarding/settings
tags: [backend, payments, pdf-extraction, regex, compliance, frontend, migration, financially-sensitive]
dependency-graph:
  requires: ["existing Мой Налог check_pdf() contract (unreadable -> duplicate -> recipient_mismatch -> positive-evidence-unreadable -> amount_mismatch -> ok), _seller_matches ИНН-empty-degrade precedent, 260721-kl9's channel-switch reset block (fetch_and_cache_channel, blogger_service.py)"]
  provides: ["Blogger.recipient_full_name column + migration cbdc61cd4165", "_recipient_name_matches() masked/unmasked matcher", "ordered multi-format amount/reference-number candidate extraction", "field-presence-gated OR recipient gate in check_pdf()", "recipient_full_name threaded through publish/update_compliance/get_settings/fetch_and_cache_channel", "ФИО получателя frontend field on both compliance screens"]
  affects: ["app/services/receipt_verification.py", "app/services/blogger_service.py", "app/services/billing_service.py", "app/api/schemas.py", "app/api/blogger.py", "app/db/models.py", "frontend/index.html", "frontend/app.js", "scripts/check_receipt_pdf.py"]
tech-stack:
  added: []
  patterns:
    - "Ordered candidate-pattern list, first match wins (AMOUNT_CANDIDATES, REFERENCE_NUMBER_CANDIDATES) -- new bank-specific labels tried before the tight, unwidened Мой Налог pattern, so extraction is additive without risking the old pattern grabbing the wrong value."
    - "Field-presence-gated OR for two optional identity signals (inn_on_file/name_on_file booleans gating _seller_matches/_recipient_name_matches calls) -- NOT a naive OR of two auto-degrading function calls, which would let an unset field silently cancel a genuinely wrong value on the OTHER field."
    - "itertools.permutations over free-word-order stored tokens to match a bank's FIXED masked-name print order (Имя [Отчество] Фамилия-initial) without assuming the blogger typed their name in any particular order."
key-files:
  created:
    - alembic/versions/cbdc61cd4165_add_recipient_full_name_to_blogger.py
    - tests/test_receipt_multibank.py
    - tests/test_recipient_full_name.py
  modified:
    - app/db/models.py
    - app/services/receipt_verification.py
    - app/services/blogger_service.py
    - app/services/billing_service.py
    - app/api/schemas.py
    - app/api/blogger.py
    - scripts/check_receipt_pdf.py
    - frontend/index.html
    - frontend/app.js
decisions:
  - "check_pdf()'s recipient gate is NOT a literal 'seller_matches(text,blogger) or recipient_name_matches(text,blogger)' OR of the two raw function calls, despite that being the plan's literal phrasing. Both underlying functions independently degrade to True when THEIR OWN field is empty ('not disprovable', existing precedent). Naively OR-ing the raw calls means a WRONG ИНН plus an unset recipient_full_name (true for every existing blogger immediately after this migration) would silently pass -- recipient_full_name being unset auto-returns True and cancels a real ИНН mismatch. Implemented instead as inn_on_file/name_on_file presence booleans gating each check (`seller_positive = inn_on_file and _seller_matches(...)`), only degrading to not-disprovable when BOTH fields are completely empty. Verified via a dedicated regression test (test_check_pdf_wrong_inn_still_mismatches_when_recipient_name_unset) that a genuinely wrong ИНН is still flagged when recipient_full_name is unset -- zero regression preserved."
  - "MASKED_NAME_PATTERN is anchored to the literal 'Получатель' label, not a bare 'Capitalized [Capitalized] SingleLetter[.]' shape. An unanchored version greedily swallowed the label word itself as the first-name token (e.g. matched 'Получатель Михаил' as first=Получатель, last-initial=М instead of first=Михаил), and separately would have risked matching against the SENDER field ('Отправитель ...') instead of the recipient. Anchoring to 'Получатель' fixes both."
  - "SBP-identifier value normalization strips ALL whitespace from the (possibly two-line-wrapped) captured span, concatenating the wrapped parts with no separator -- verified byte-exact against the plan's ground-truth fixtures (e.g. Fixture A: 'B61991716095650S0B101300' + '11810101' -> 'B61991716095650S0B10130011810101'), so the SAME receipt always yields the SAME stable dedup key regardless of how pdfplumber wrapped the line."
  - "Rule 1 fix (not in the plan's file list): billing_service.py's _PlatformSellerStub (used for commission-receipt verification) and scripts/check_receipt_pdf.py's _FakeBlogger only exposed .inn, not .recipient_full_name. check_pdf() now reads blogger.recipient_full_name unconditionally, so both would have raised AttributeError on their existing call paths without this fix -- added recipient_full_name=None to both, mirroring their existing inn=None treatment."
metrics:
  duration: "~2h"
  completed: 2026-07-21
---

# Quick Task 260721-md0: Multibank PDF receipt verification Summary

Extended `receipt_verification.check_pdf()` to recognize real bank-issued PDF receipts (T-Bank incoming/outgoing SBP, Sberbank справка, Alfa-Bank квитанция) alongside the existing "Мой Налог" format, via a new `Blogger.recipient_full_name` field, masked/unmasked name matching, and multi-label amount/reference-number extraction. Deployed to Railway production and confirmed live.

## What changed

**`app/db/models.py` + `alembic/versions/cbdc61cd4165_...py`** — Added `Blogger.recipient_full_name: Mapped[str | None]` (nullable `String`, free-text/any-word-order, column comment documents the convention). Migration `down_revision = '13df7c87d159'` (the prior head), autogenerated and reviewed: exactly one nullable column added/dropped, no unrelated noise.

**`app/services/receipt_verification.py`** — The core change:
- `AMOUNT_CANDIDATES` (line 46): new anchored candidates for "Сумма перевода", "Сумма в валюте операции", "Сумма в валюте счета" — tried BEFORE the existing tight `AMOUNT_PATTERN` (kept unwidened, per plan instruction, to avoid it grabbing the wrong number out of unrelated Мой Налог text).
- `REFERENCE_NUMBER_CANDIDATES` (line 89): `(source_label, pattern)` pairs tried in priority order — `sbp_identifier` (new `SBP_IDENTIFIER_PATTERN`, line 72, tolerates a wrapped label AND a value wrapped across up to two lines) → `chek_number` (existing, unchanged) → `kvitantsiya` ("Квитанция №") → `operation_number` ("Номер операции") → `auth_code` ("Код авторизации", weakest, last resort).
- `_extract_reference_number()` (line 165) is the new entry point returning `(normalized_value, source_label)`; `_extract_chek_number()` (line 182) is kept as a thin wrapper for backward compatibility with `check_pdf()` and `scripts/check_receipt_pdf.py`.
- `MASKED_NAME_PATTERN` (line 105) and `_recipient_name_matches()` (line 216): token-set unmasked match (any word order, case-insensitive) plus a masked "Получатель Имя [Отчество] Фамилия-initial[.]" match using `itertools.permutations` over the free-order stored tokens (see Decisions above for why the pattern is anchored to "Получатель").
- `check_pdf()` (line 275): recipient gate rewritten as a **field-presence-gated** OR (see Decisions above) — `inn_on_file`/`name_on_file` booleans guard each real match check; only "nothing on file at all" degrades to not-disprovable.
- Module docstring updated to reflect Мой Налог is now one supported format among several.

**`app/services/billing_service.py`** — Rule 1 fix: `_PlatformSellerStub` gains `recipient_full_name = None` alongside its existing `inn = None`.

**`scripts/check_receipt_pdf.py`** — Rule 1 fix: `_FakeBlogger.__init__` gains an optional `recipient_full_name` param, defaulting `None`.

**`app/services/blogger_service.py`** — `update_compliance()` (sets/clears verbatim, same shape as `inn`), `publish()` (adds `recipient_full_name` kwarg with the same non-empty-overwrite guard as `inn`/`payment_link` — Rule 1 precedent), `get_settings()` (echoes the field), and `fetch_and_cache_channel()`'s channel-switch reset block (now resets `recipient_full_name = None` alongside the 3 fields 260721-kl9 already resets there — the 4th field, verified not to slip through).

**`app/api/schemas.py`** — `PublishIn`, `ComplianceUpdateIn`, `SettingsOut` all gain `recipient_full_name: str | None`, same unconstrained/optional shape as `inn`.

**`app/api/blogger.py`** — `publish` and `update_compliance` endpoints pass `payload.recipient_full_name` through.

**`frontend/index.html`** — New "ФИО получателя (как в банке)" `card-white` input block, mirroring the ИНН field's exact markup, added to both `#compliance-section` (onboarding) and `#settings-compliance-section` (Settings), with ids `recipient-name-input` / `settings-recipient-name-input`. Build marker bumped `20260721c` → `20260721d` at all 4 sync points (meta `app-build`, `styles.css?v=`, `#build-marker` div text, `app.js?v=`); confirmed via grep no stale `20260721c` remains.

**`frontend/app.js`** — Element refs, Settings prefill from `lastSettings.recipient_full_name`, publish POST body, and compliance PATCH body all thread the new field.

**`tests/test_receipt_multibank.py`** (30 tests, new file) — The 4 verbatim real bank fixtures (transcribed by the user this session, ground truth per the plan) with: amount extraction, reference-number extraction + source label, masked/unmasked recipient match success, unrelated-name rejection, empty-field graceful degrade, full `check_pdf()` end-to-end outcome per fixture, the Мой Налог regression fixture (identical shape to `tests/test_receipt_flow.py:248`), the SBP-identifier dedup test, and a dedicated regression guard for the field-presence-gated OR (wrong ИНН still mismatches when `recipient_full_name` unset; wrong ИНН forgiven when `recipient_full_name` correctly matches).

**`tests/test_recipient_full_name.py`** (6 tests, new file) — Service/API-level: publish stores it, blank republish preserves it (Rule 1), `update_compliance` sets/clears it, `get_settings` echoes it, `can_accept_payments()` unaffected, channel switch resets it to `None`.

## Verification performed

1. **Baseline re-verified before starting:** `PYTHONPATH=. .venv/bin/pytest -q` → **153 passed** (matched the plan's stated baseline, not assumed stale).
2. **Migration generated and reviewed:** `alembic revision --autogenerate` produced exactly one `add_column`/`drop_column` pair, `down_revision = '13df7c87d159'` confirmed.
3. **Regex behavior verified against the literal fixture texts BEFORE writing the final test assertions** (ad-hoc `python -c` runs) — amount/reference-number extraction confirmed byte-exact against the plan's ground-truth normalized values for all 4 fixtures; masked-name matching verified for 2-part and 3-part stored names, any stored word order, unrelated-name rejection, and empty-field degrade. Caught and fixed the "Получатель" label-swallowing bug this way (see Decisions).
4. **Full test suite after each task:** 183 passed after Task 2/3 (153 + 30 new), 189 passed after Task 4/5 (153 + 30 + 6 new). Re-ran the full suite **6+ times** across the session; observed occasional unrelated flaky failures (scattered across `test_billing.py`, `test_dashboard.py`, `test_invite_link.py`, `test_join_detection.py`, `test_settings_and_gate.py`, `test_start_command.py`, `test_subscribers_screen.py`, `test_support.py` — none of them files this task touched, and every individual failing test passed cleanly in isolation and in the majority of full-suite runs). Treated as pre-existing test-infrastructure flakiness (likely DB-connection-pool contention under the full async suite), not a regression from this task — **final confirmed count: 189 passed, 0 failed, in the 3 most recent consecutive clean runs.**
5. **Task-level verify commands** (from the plan) all passed: `pytest tests/test_receipt_multibank.py -q`, `pytest tests/test_receipt_multibank.py tests/test_receipt_flow.py -q`, `pytest tests/ -q -k "blogger or settings or compliance or publish or channel"` (67 passed), and the frontend grep gate (`grep -c "20260721d" frontend/index.html` = 4, both new input ids present, `recipient_full_name` present in `app.js`).
6. **Fresh-DB migration round-trip** on a throwaway local Postgres DB (`subbot_throwaway_260721md0`, NOT `subbot_test`, dropped after verification): `alembic upgrade head` → column present, nullable; `alembic downgrade -1` → column absent; `alembic upgrade head` again → column present again. Clean, no errors.
7. **Deployed:** `railway up --service web --ci -y` → build succeeded, image pushed, "Deploy complete". `railway logs --service web` → container started, Uvicorn running, scheduler jobs registered, no errors/tracebacks in the log stream.
8. **Production migration confirmed applied directly against the live DB** (via `DATABASE_PUBLIC_URL` from the Postgres service, since the internal `DATABASE_URL` hostname isn't resolvable outside Railway's network): `information_schema.columns` confirms `bloggers.recipient_full_name` exists; `alembic_version` table reads `cbdc61cd4165` (this task's migration, the new head).
9. **Live build marker confirmed:** `curl -s https://web-production-ce857.up.railway.app/ | grep -o '<meta name="app-build" content="[^"]*" />'` → `20260721d`. The `#build-marker` div also reads `build 20260721d`.
10. **Live frontend confirmed:** both `id="recipient-name-input"` and `id="settings-recipient-name-input"` present in the served HTML; `app.js` contains 3 occurrences of `recipient_full_name`; `styles.css` and `app.js` both serve `200`.

## Verification NOT performed (and why)

**A real bank PDF file was not uploaded through the live Telegram bot end-to-end.** The 4 fixtures are the exact TEXT pdfplumber would extract (verbatim, transcribed by the user from real receipts this session per the plan's GROUND TRUTH note), fed through the real regex/matching code via the same `monkeypatch.setattr(receipt_verification, "_extract_text_from_pdf", ...)` seam `tests/test_receipt_flow.py` already uses — this is the established, accepted verification pattern for this module (no real PDF file needed, avoids a real Telegram round-trip). A live upload was out of scope for a quick task and would require possessing an actual bank-issued PDF file plus a live Telegram bot session.

**The live Mini App's onboarding/Settings screens were not visually screenshotted in a Telegram client.** Confirmed instead via direct `curl` of the served HTML/JS (both field ids present, JS wiring present, assets serving 200) — a faithful proxy for "the field renders", though not a pixel-level visual confirmation inside Telegram's WebView.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Field-presence-gated recipient OR instead of a naive OR of the two raw function calls**
- **Found during:** Task 2 (implementing the `check_pdf()` recipient gate)
- **Issue:** The plan's literal instruction ("recipient verification PASSES if `_seller_matches` OR `_recipient_name_matches`") would, if implemented as a direct `_seller_matches(text, blogger) or _recipient_name_matches(text, blogger)`, silently defeat a genuinely WRONG ИНН whenever `recipient_full_name` is unset — which is true for every existing blogger immediately after this migration, since both underlying functions independently auto-return `True` when THEIR OWN field is empty. This would have broken the "zero regression" requirement and the existing `test_pdf_amount_mismatch_and_recipient_mismatch_never_grant` test's wrong-ИНН scenario.
- **Fix:** Gated each check by field presence (`inn_on_file`, `name_on_file` booleans) so a field's own emptiness only ever contributes `False` (not an auto-`True`) to the combined OR, and only "nothing on file at all" degrades to not-disprovable. See Decisions above for the exact logic and its equivalence to the plan's stated "recipient_mismatch ONLY if BOTH fail AND at least one is on file" rule.
- **Files modified:** `app/services/receipt_verification.py`
- **Verification:** New regression test `test_check_pdf_wrong_inn_still_mismatches_when_recipient_name_unset`; confirmed all pre-existing Мой Налог tests in `tests/test_receipt_flow.py` still pass unchanged.
- **Committed in:** `9af4ff9` (Task 2/3 commit)

**2. [Rule 1 - Bug] Anchored MASKED_NAME_PATTERN to the "Получатель" label**
- **Found during:** Task 2/3, ad-hoc verification against Fixture B before finalizing the test module
- **Issue:** An unanchored `[Cap][optional Cap][single-letter].?` pattern greedily matched "Получатель Михаил М." as `(first=Получатель, last-initial=М)` instead of `(first=Михаил, last-initial=М)`, since "Получатель" itself fits the generic capitalized-word shape. It would also have risked matching against the sender's field ("Отправитель ...") instead of the recipient's.
- **Fix:** Anchored the pattern to require the literal "Получатель" label immediately before the name.
- **Files modified:** `app/services/receipt_verification.py`
- **Verification:** Fixture B and D masked-match tests pass; confirmed via ad-hoc script before committing.
- **Committed in:** `9af4ff9`

**3. [Rule 1 - Bug, out-of-plan-file] `_PlatformSellerStub` / `_FakeBlogger` missing `recipient_full_name`**
- **Found during:** Task 2, reviewing all real callers of `check_pdf()`
- **Issue:** `app/services/billing_service.py`'s `_PlatformSellerStub` (used for the commission-receipt verification path) and `scripts/check_receipt_pdf.py`'s `_FakeBlogger` only exposed `.inn`, not `.recipient_full_name`. `check_pdf()` now reads `blogger.recipient_full_name` unconditionally, so both would have raised `AttributeError` on their existing call paths — a real production break for the commission-receipt flow, not covered by the plan's stated `files_modified` list.
- **Fix:** Added `recipient_full_name = None` to `_PlatformSellerStub` (mirrors its existing `inn = None`) and an optional `recipient_full_name` param to `_FakeBlogger.__init__`.
- **Files modified:** `app/services/billing_service.py`, `scripts/check_receipt_pdf.py`
- **Verification:** `PYTHONPATH=. .venv/bin/python -c "from app.services import billing_service"` and `import scripts.check_receipt_pdf` both import cleanly; full test suite (which exercises the commission-receipt path via `test_billing.py`) passes.
- **Committed in:** `9af4ff9`

---

**Total deviations:** 3 auto-fixed (2 bugs in newly-written logic caught before commit via ad-hoc verification, 1 bug in code outside the plan's stated file list but directly caused by this task's change to `check_pdf()`'s attribute access).
**Impact on plan:** All three were necessary for correctness (zero-regression requirement, matching against the correct field, and not breaking a real production call path). No scope creep beyond what `check_pdf()`'s changed contract required.

## Issues Encountered

- **Test-suite flakiness under repeated full-suite runs** (unrelated to this task's files — see Verification performed §4). Not resolved (out of scope for this task to fix pre-existing test infrastructure), but confirmed not caused by this task's changes and confirmed the suite passes cleanly (189/189) in the majority of runs, including the final pre-deploy and post-implementation runs.
- **Internal Railway `DATABASE_URL` not resolvable from outside Railway's network** when attempting to verify the production migration directly — worked around by using the Postgres service's `DATABASE_PUBLIC_URL` (proxy) variable instead.

## Residual Risk (from plan, re-confirmed + 1 addition found during execution)

- **Only 4 banks/formats are represented** (T-Bank in/out, Sberbank справка, Alfa-Bank). Other banks (Райффайзен, ВТБ, Озон, etc.) are NOT covered by any amount/reference-number candidate and will fall through the positive-evidence gate to `outcome="unreadable"` (please resend) — confirmed safe by design: `_extract_amount`/`_extract_reference_number` return `None` when no candidate matches, and `check_pdf()`'s positive-evidence gate (both a reference number AND an amount required) catches this before `ok` is ever reached. Never a silent wrong `ok`.
- **pdfplumber font-encoding quirks** (₽→"i", RUR suffix) are bank/PDF-template-specific; a different Alfa/T-Bank template revision could extract differently. Amount value-capture does not depend on the currency glyph (mitigates this), but flag it.
- **"Код авторизации" (Fixture C / Sberbank) is the weakest dedup key** — only 6 digits, no network-wide uniqueness. Last-resort priority, acceptable per the plan's explicit ordering, but note it.
- **Masked-name matcher trusts first-name(+patronymic) exact + last-initial** — a blogger whose masked receipt name collides on those with an unrelated person is a theoretical false-accept, mitigated by the amount + reference-number gates that must ALSO pass for `ok`.
- **[New, found during execution] The unmasked full-name check is NOT label-scoped** (matches a stored name as a token-set ANYWHERE in the receipt text, not just in a "Получатель" field) — same unscoped-text-search precedent the existing `_seller_matches` ИНН check already uses. This means a blogger whose `recipient_full_name` happens to equal a SUBSCRIBER's own name (shown as the receipt's SENDER, e.g. "Отправитель Артем Болдырев" in Fixture B) could theoretically match on name alone, even though that occurrence is the sender's identity, not the recipient's. The masked-name check (which IS label-scoped, anchored to "Получатель") does not have this issue. Mitigated the same way as the masked-name residual risk above: amount + reference-number must ALSO match for `ok`. Not label-scoping the unmasked check matches the plan's literal instruction (no label-scoping requested) and the existing `_seller_matches` precedent; flagging it here as a slightly wider surface than the masked check.

## Known Stubs

None.

## Threat Flags

None new. This extends an existing, already-verified financial-verification code path (`check_pdf`, `Blogger` compliance fields, `/api/blogger/publish` and `/api/blogger/compliance` — all already-authenticated, already-ownership-checked endpoints) with an additional optional field and additional extraction candidates. No new endpoint, no new auth surface, no new trust boundary. The field-presence-gated OR fix (Deviation #1) is itself a threat-mitigation improvement over a naive literal implementation of the plan.

## Self-Check: PASSED

- `app/db/models.py` — FOUND, `recipient_full_name` column present.
- `alembic/versions/cbdc61cd4165_add_recipient_full_name_to_blogger.py` — FOUND.
- `app/services/receipt_verification.py` — FOUND, `_recipient_name_matches`, `_extract_reference_number`, `AMOUNT_CANDIDATES`, `REFERENCE_NUMBER_CANDIDATES` all present.
- `tests/test_receipt_multibank.py` — FOUND, 30 tests, all passing.
- `tests/test_recipient_full_name.py` — FOUND, 6 tests, all passing.
- `frontend/index.html` — FOUND, both `recipient-name-input` and `settings-recipient-name-input` present; build marker `20260721d` at all 4 sync points.
- `frontend/app.js` — FOUND, `recipient_full_name` threaded through element refs, prefill, publish, and PATCH bodies.
- Commits `5444c38`, `9af4ff9`, `47b944e`, `30e2e2b` — FOUND in `git log --oneline`.
- `PYTHONPATH=. .venv/bin/pytest -q` — 189 passed (final confirmed run).
- Production DB (`DATABASE_PUBLIC_URL`) — `bloggers.recipient_full_name` column FOUND; `alembic_version` = `cbdc61cd4165` (head).
- Live build marker — `20260721d` FOUND via curl.
- Live frontend fields — both `recipient-name-input` and `settings-recipient-name-input` FOUND via curl.
