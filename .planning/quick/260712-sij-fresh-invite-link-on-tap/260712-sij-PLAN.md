---
quick_id: 260712-sij
slug: fresh-invite-link-on-tap
type: quick
files_modified:
  - app/services/subscriber_service.py
  - app/api/schemas.py
  - app/api/subscriber.py
  - frontend/app.js
  - tests/test_invite_link.py
  - .planning/phases/02-subscriber-payment-access/02-UI-SPEC.md
  - .planning/phases/02-subscriber-payment-access/02-UAT.md
---

<objective>
Fix the Gap logged 2026-07-12 at the bottom of 02-UAT.md's Gaps section: "A confirmed subscriber tapping 'Перейти в канал' on the Mini App status screen can actually get into the channel." A confirmed subscriber who taps the CTA a second time (e.g. after leaving the channel, or just revisiting the Mini App) gets Telegram's "Срок действия ссылки истёк" because `subscriber_service.get_subscriber_state` returns the ORIGINAL single-use `Subscription.invite_link` for `status=confirmed`, and that exact link is already revoked (`channel_access.revoke_invite_link`) the instant the subscriber's first join fires `app/bot/handlers.py::on_subscriber_joined`.

User-selected fix direction: mint a fresh invite link on demand when the button is tapped, instead of reusing the stored one. `app/services/channel_access.py::grant()` already has the right semantics: it checks `is_member()` first (returns `None`, no new link, if the subscriber is currently still an active channel member) and otherwise mints a fresh single-use invite link (`member_limit=1`, 48h TTL) via `bot.create_chat_invite_link`.

Purpose: A confirmed subscriber's "Перейти в канал" tap always leads somewhere real -- either a working fresh invite link, or an honest "you're already in" message -- never a dead link.
Output: New `POST /api/subscriber/invite-link` endpoint; frontend's Confirmed-state CTA calls it instead of opening the stale stored link; new automated tests; 02-UI-SPEC.md and 02-UAT.md updated to reflect the fix. The Provisional variant's CTA (whose stored link is still fresh, minted moments earlier) is untouched.
</objective>

<context>
@app/services/subscriber_service.py
@app/services/channel_access.py
@app/services/receipt_service.py
@app/api/subscriber.py
@app/api/schemas.py
@app/api/deps.py
@app/bot/bot.py
@frontend/app.js
@tests/conftest.py
@tests/test_join_detection.py
@.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md
@.planning/phases/02-subscriber-payment-access/02-UAT.md
</context>

<tasks>

<task type="auto" tdd="false">
  <name>Task 1: Backend -- POST /api/subscriber/invite-link (fresh-mint endpoint)</name>
  <files>app/services/subscriber_service.py, app/api/schemas.py, app/api/subscriber.py</files>
  <action>
    In `app/services/subscriber_service.py`:
    - Change the model import line `from app.db.models import Blogger, Payment, Subscriber, Subscription` to also import `ChannelLink` (alphabetical: `Blogger, ChannelLink, Payment, Subscriber, Subscription`).
    - Add `from aiogram import Bot` near the top imports.
    - Add `from app.services import channel_access` near the top imports (safe: `channel_access.py` has zero `app.*` imports, `receipt_service.py` already imports both `channel_access` and `subscriber_service` together with no cycle).
    - At the end of the file (after `get_subscriber_state`), add two exception classes mirroring `receipt_service.py`'s typed-exception style: `NoActiveSubscriptionError` (raised when the caller has no `Subscription` row with `status == "active"` for this blogger -- the invite-link endpoint is confirmed-status-only) and `NoLinkedChannelError(blogger_id: int)` (mirrors `receipt_service.NoLinkedChannelError` verbatim -- defensive, should not normally happen for a blogger with an active subscription).
    - Add a frozen dataclass `FreshInviteLink` with fields `invite_link: str | None` and `already_member: bool`.
    - Add `async def mint_invite_link(session: AsyncSession, bot: Bot, subscriber: Subscriber, blogger: Blogger) -> FreshInviteLink`: (1) select the `Subscription` row where `blogger_id == blogger.id`, `subscriber_id == subscriber.id`, `status == "active"`; if none found, raise `NoActiveSubscriptionError()`. (2) select the `ChannelLink` row where `blogger_id == blogger.id`; if none found, raise `NoLinkedChannelError(blogger.id)`. (3) call `await channel_access.grant(bot, channel_link.chat_id, subscriber.telegram_user_id, blogger.telegram_user_id)`. (4) if the result is not `None`: set `subscription.invite_link` to the new link, `session.add(subscription)`, `await session.commit()`, and return `FreshInviteLink(invite_link=link, already_member=False)` -- this keeps the DB in sync so any other reader of `Subscription.invite_link` never sees a link known to be dead. (5) if the result is `None`: call `already_member = await channel_access.is_member(bot, channel_link.chat_id, subscriber.telegram_user_id)` to disambiguate why `grant()` returned nothing (already a member vs. a Bot API failure, which `grant()` already DMs the blogger about per ACCESS-03 -- do not duplicate that notification here), and return `FreshInviteLink(invite_link=None, already_member=already_member)`.
    - Write a docstring on `mint_invite_link` naming the exact gap this closes (02-UAT.md, "confirmed subscriber tapping Перейти в канал") and stating it reuses `channel_access.grant()` verbatim rather than a parallel invite-link-creation path (ARCHITECTURE.md Anti-Pattern 4: never duplicate the channel-access Bot API wrapper).

    In `app/api/schemas.py`: add a new `InviteLinkOut` Pydantic model directly after `PaymentInfoOut`, with fields `invite_link: str | None` and `already_member: bool`. Docstring: response of `POST /api/subscriber/invite-link`; `invite_link` is always a freshly minted single-use link, never the value previously stored on `Subscription.invite_link`; `already_member` is `True` only when `channel_access.grant()` skipped minting because the subscriber is currently still a channel member (ACCESS-02).

    In `app/api/subscriber.py`:
    - Add `from app.bot.bot import bot` (same import `app/main.py` already uses for the module-level aiogram `Bot` instance -- proven safe, no circular import).
    - Add `InviteLinkOut` to the existing `from app.api.schemas import OfferStatusOut, PaymentInfoOut, SubscriberStateOut` line.
    - Add a new route after `payment_info`: `@subscriber_router.post("/invite-link", response_model=InviteLinkOut)` named `get_invite_link`, taking `blogger_slug: str` (plain query param, same style as `get_state`/`payment_info`), `auth: AuthenticatedBlogger = Depends(get_current_blogger)`, `session: AsyncSession = Depends(get_session)`. Body: resolve `blogger = await _resolve_blogger_by_slug(session, blogger_slug)` (404s on unknown slug, reused as-is); resolve `subscriber = await subscriber_service.get_or_create_subscriber(session, auth.telegram_user_id)` -- this is the ONLY identity input, taken from the authenticated `initData`, never from a request body/query param, so the route structurally cannot return another user's link (no `subscriber_id`/`subscription_id` parameter exists anywhere in its signature). Call `subscriber_service.mint_invite_link(session, bot, subscriber, blogger)` inside a try/except catching `subscriber_service.NoActiveSubscriptionError` and `subscriber_service.NoLinkedChannelError`, both mapped to `HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=...)`. On success return `InviteLinkOut(invite_link=result.invite_link, already_member=result.already_member)`. Give the route a docstring stating it resolves the CALLER'S OWN active subscription only (IDOR-safe by construction) and closes the 02-UAT.md gap.
  </action>
  <verify>
    <automated>python3 -c "import app.main; from app.services.subscriber_service import mint_invite_link, NoActiveSubscriptionError, NoLinkedChannelError, FreshInviteLink; from app.api.schemas import InviteLinkOut; print('OK')" && grep -q '"/invite-link"' app/api/subscriber.py && python3 -m pytest tests/test_offer_and_payment_info.py -q && echo PASS</automated>
  </verify>
  <done>`app/services/subscriber_service.py` exposes `mint_invite_link`, `NoActiveSubscriptionError`, `NoLinkedChannelError`, `FreshInviteLink`. `app/api/schemas.py` has `InviteLinkOut`. `app/api/subscriber.py` has `POST /api/subscriber/invite-link` resolving only the authenticated caller's own subscriber/subscription. `python3 -m pytest tests/test_offer_and_payment_info.py -q` still passes (no regression to existing subscriber routes/imports).</done>
</task>

<task type="auto" tdd="false">
  <name>Task 2: Frontend -- Confirmed-state CTA calls the fresh-mint endpoint</name>
  <files>frontend/app.js</files>
  <action>
    In `STATUS_VARIANTS.confirmed` (the object literal currently around line 925-933), change only the `ctaAction` field's value from the string `"open-invite"` to the string `"fetch-invite-link"`. Do not change `ctaText`, `ctaClass`, `badge`, `badgeClass`, `body`, or `showHero` on this object. Do NOT touch `STATUS_VARIANTS.provisional`'s `ctaAction` (must remain the literal string `"open-invite"`) or `STATUS_VARIANTS.rejected` at all -- the provisional variant's stored link is still fresh (minted moments earlier at grant time) and must keep opening `statusCtaButton.dataset.inviteLink` directly, unchanged.

    In the `statusCtaButton` click listener (currently around line 966-988), add a new branch checked immediately after the existing `"close"` branch and before the existing fallback logic that reads `statusCtaButton.dataset.inviteLink`: if `statusCtaButton.dataset.action === "fetch-invite-link"`, then: disable the button (`statusCtaButton.disabled = true`); call `apiFetch("/api/subscriber/invite-link?blogger_slug=" + encodeURIComponent(subscriberSlug), { method: "POST" })`; on a non-ok response throw (matching the existing `throw new Error("Request failed: " + response.status)` pattern used by `loadPaymentInfo`/`loadSubscriberState`); parse the JSON body as `{ invite_link, already_member }`; re-enable the button (`statusCtaButton.disabled = false`); then: if `invite_link` is truthy, open it exactly the same way the existing open-invite fallback does (`tg.openLink(link)` when `tg && tg.openLink`, else `window.open(link, "_blank")`); else if `already_member` is `true`, show `tg.showAlert("Вы уже в канале — откройте его в списке чатов Telegram.")` guarded by `if (tg && tg.showAlert)` (matching the existing guard-only pattern used by `openPaymentLink`/`offerAcceptButton` -- no `window.alert` fallback, this codebase never adds one for these alerts); else show `tg.showAlert("Не удалось создать ссылку. Попробуйте ещё раз.")` under the same guard. In the `.catch(...)`, re-enable the button and show the same `"Не удалось создать ссылку. Попробуйте ещё раз."` alert under the same `tg && tg.showAlert` guard. `return` at the end of this new branch so execution never falls through to the existing `var link = statusCtaButton.dataset.inviteLink` code below it. Leave the existing `"close"` branch and the existing open-invite fallback logic (the `dataset.inviteLink` read + `tg.openLink`/`window.open`) completely unchanged -- that fallback still serves the provisional variant exactly as before.
  </action>
  <verify>
    <automated>node --check frontend/app.js && test "$(grep -c 'ctaAction: "open-invite"' frontend/app.js)" = "1" && grep -q 'ctaAction: "fetch-invite-link"' frontend/app.js && grep -q '/api/subscriber/invite-link' frontend/app.js && grep -q 'already_member' frontend/app.js && echo PASS</automated>
  </verify>
  <done>`STATUS_VARIANTS.confirmed.ctaAction` is `"fetch-invite-link"`; `STATUS_VARIANTS.provisional.ctaAction` is still the only remaining `"open-invite"` literal, unchanged. The click handler's new branch POSTs to `/api/subscriber/invite-link`, opens a returned `invite_link`, and shows a distinct alert for `already_member` vs. a generic failure. `node --check frontend/app.js` reports no syntax errors.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Tests -- fresh mint, already-member, and ownership scoping</name>
  <files>tests/test_invite_link.py</files>
  <behavior>
    - Test 1 (fresh mint for a non-member confirmed subscriber): a subscriber whose Subscription is `status == "active"` (confirmed) and who is currently NOT a channel member gets a brand-new invite link, different from the one stored at original grant time, and the DB row is updated to the new link.
    - Test 2 (already-a-member, no new link minted): a confirmed subscriber who IS currently a channel member gets `{invite_link: null, already_member: true}` and `bot.create_chat_invite_link` is never called.
    - Test 3 (ownership/IDOR scoping): a second, distinct authenticated Telegram user with no Subscription row for this blogger gets 404 from the endpoint -- proving the route cannot leak another subscriber's link (there is no subscriber/subscription id parameter to forge in the first place) -- and the original confirmed subscriber's own request still succeeds.
  </behavior>
  <action>
    Create `tests/test_invite_link.py` mirroring `tests/test_join_detection.py`'s structure and mocking conventions exactly (same file, already read into context): a module docstring describing the three tests and which requirement/gap each closes; a local `_bot()` helper returning `app.bot.bot.bot`; local `_mock_not_a_member`, `_mock_already_a_member`, `_mock_create_invite_link` helpers (copy `test_join_detection.py`'s implementations verbatim -- this codebase's established convention is per-file duplication of these small AsyncMock helpers, e.g. `test_receipt_flow.py` and `test_join_detection.py` each already do this rather than sharing a util module); a local `_seed_blogger_with_channel` helper (copy `test_join_detection.py`'s verbatim, adjusting only the telegram ids/slugs/chat_ids used per test to avoid collisions with other test files' seeded rows -- use a distinct id range e.g. `701000xxx`/`slug` prefixed `invite-link-`); a local `_seed_subscriber` helper (copy verbatim).

    Add a local async helper `_grant_confirmed_subscription(monkeypatch, *, blogger_slug, subscriber_telegram_id) -> int` (returns the original `payment_id`) that: mocks not-a-member + create-invite-link, calls `receipt_service.submit_receipt(...)` exactly like `test_join_detection.py::_submit_first_receipt` to get an `outcome` with `outcome.outcome == "ok"` and a first invite link, then calls `subscription_service.confirm_payment(session, payment)` (fetch the `Payment` row via `subscription_service.get_payment(session, outcome.payment_id)` first) inside a fresh `async_session_maker()` block, so the linked `Subscription.status` becomes `"active"`. Return both `outcome.payment_id` and `outcome.invite_link` (the original, now-stale link) for the caller to compare against the fresh one.

    Test 1 -- `test_invite_link_mints_fresh_link_for_non_member_confirmed_subscriber`: seed blogger+channel+subscriber, run `_grant_confirmed_subscription` to reach status=active, capture the original invite link. Mock `_mock_not_a_member(monkeypatch)` and `_mock_create_invite_link(monkeypatch, invite_link="https://t.me/+freshlink")`. POST to `/api/subscriber/invite-link` with `params={"blogger_slug": ...}` and `headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_telegram_id)}` using the `client`/`valid_init_data` fixtures from `conftest.py`. Assert `response.status_code == 200`, `response.json() == {"invite_link": "https://t.me/+freshlink", "already_member": False}`, and that this differs from the original link captured earlier. Then query the DB directly (`async_session_maker()` + `select(Subscription)`) and assert `Subscription.invite_link == "https://t.me/+freshlink"` (persisted, not just returned).

    Test 2 -- `test_invite_link_reports_already_member_without_minting`: same setup through `_grant_confirmed_subscription`. Mock `_mock_already_a_member(monkeypatch)` and a fresh `_mock_create_invite_link(monkeypatch)` (to assert it is NOT called). POST to the endpoint with the confirmed subscriber's own `valid_init_data`. Assert `response.status_code == 200` and `response.json() == {"invite_link": None, "already_member": True}`. Assert the create-invite-link mock's `assert_not_awaited()`.

    Test 3 -- `test_invite_link_scoped_to_callers_own_subscription`: same setup through `_grant_confirmed_subscription` for subscriber A. A second, distinct `valid_init_data(user_id=<a different telegram id that never submitted a receipt for this blogger>)` (call it subscriber B) POSTs to the SAME endpoint with the SAME `blogger_slug`. Assert `response.status_code == 404`. Then, still within the same test, mock `_mock_already_a_member(monkeypatch)` and repeat the request as subscriber A (their own `valid_init_data`) -- assert it still succeeds (`200`, `already_member: True`), proving the 404 for B was genuinely an ownership/no-subscription rejection and not a broken endpoint.

    Every test is `@pytest.mark.asyncio` and imports only from `app.db.models` (`Subscription`), `app.db.session` (`async_session_maker`), `sqlalchemy` (`select`), and `app.services` (`blogger_service`, `subscriber_service`, `subscription_service`, `receipt_service`) -- matching `test_join_detection.py`'s import set.
  </action>
  <verify>
    <automated>python3 -m pytest tests/test_invite_link.py -v && python3 -m pytest tests/ -q && echo PASS</automated>
  </verify>
  <done>`tests/test_invite_link.py` exists with three passing async tests covering fresh-mint, already-member, and ownership-scoping. `python3 -m pytest tests/ -q` (full suite) exits 0 with no regressions to any pre-existing test.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 4: Docs -- 02-UI-SPEC.md and 02-UAT.md updated to reflect the fix</name>
  <files>.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md, .planning/phases/02-subscriber-payment-access/02-UAT.md</files>
  <action>
    In `.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md`: immediately after the existing "ACCESS-02 (idempotent grant)" paragraph (the one ending "...Screen 3 never shows two different invite links for one subscriber."), add a new paragraph titled with a leading bold label, e.g. `**Confirmed-state CTA (2026-07-12 gap fix):**`, stating: tapping "Перейти в канал" in the Confirmed state mints a fresh single-use invite link on demand via `POST /api/subscriber/invite-link` (which calls `channel_access.grant()`) rather than reusing the link stored at grant time -- that stored link is already revoked the instant the subscriber's first join fires `revoke_invite_link` (see 02-UAT.md Gaps, "confirmed subscriber tapping..."). If the subscriber is still a channel member, no new link is minted and the Mini App shows an inline alert instead of a dead link. Explicitly note the Provisional state's CTA is unchanged -- its stored link is still fresh at that point in the flow.

    In the same file's Copywriting Contract table, add two new rows directly after the existing `| Primary CTA — Access status (confirmed) | "Перейти в канал" |` row: one row `| Access status (confirmed) — already a member | "Вы уже в канале — откройте его в списке чатов Telegram." |` and one row `| Access status (confirmed) — link mint failed | "Не удалось создать ссылку. Попробуйте ещё раз." |`. These copy strings must be byte-for-byte identical to what Task 2 wrote into `frontend/app.js`'s `tg.showAlert(...)` calls.

    In `.planning/phases/02-subscriber-payment-access/02-UAT.md`: find the LAST entry in the `## Gaps` section (truth: "A confirmed subscriber tapping 'Перейти в канал' on the Mini App status screen can actually get into the channel", currently `status: failed`). Change `status: failed` to `status: passed` on that entry only. Append a new sentence to the end of that same entry's existing `diagnosis` field (do not remove any existing diagnosis text) stating: fixed via quick task 260712-sij (2026-07-12) by adding `POST /api/subscriber/invite-link` (`app/api/subscriber.py`, `app/services/subscriber_service.py::mint_invite_link`) which calls `channel_access.grant()` fresh on every tap instead of reusing `Subscription.invite_link`, and updating `STATUS_VARIANTS.confirmed`'s CTA handler in `frontend/app.js` to call it (the Provisional variant's CTA is unchanged); covered by `tests/test_invite_link.py` (fresh-mint, already-member, and ownership-scoping cases); not yet re-verified on a live device/bot -- automated coverage only. Do NOT change the `reason`, `severity`, `test`, `artifacts`, or `missing` fields on this entry. Do NOT touch any other Gaps entry, the numbered Tests section (1-5), the `Current Test` block, or the `Summary` counts (`total: 5`, `passed: 1`, `issues: 3`, `pending: 1`, `skipped: 0`, `blocked: 0`, `partial: 0`) anywhere in this file -- this gap was never tied to one of the five numbered tests (`test: null` on this entry), it only lives in the Gaps list.
  </action>
  <verify>
    <automated>grep -q "mints a fresh single-use invite link on demand" .planning/phases/02-subscriber-payment-access/02-UI-SPEC.md && grep -q "Вы уже в канале" .planning/phases/02-subscriber-payment-access/02-UI-SPEC.md && grep -q "260712-sij" .planning/phases/02-subscriber-payment-access/02-UAT.md && grep -q "^total: 5" .planning/phases/02-subscriber-payment-access/02-UAT.md && grep -q "^passed: 1" .planning/phases/02-subscriber-payment-access/02-UAT.md && grep -q "^issues: 3" .planning/phases/02-subscriber-payment-access/02-UAT.md && echo PASS</automated>
  </verify>
  <done>02-UI-SPEC.md documents the on-tap fresh-mint behavior and the two new alert copy strings, matching frontend/app.js verbatim. The final Gaps entry in 02-UAT.md reads `status: passed` with an appended fix note citing quick task 260712-sij; the top-level Tests section (1-5) and Summary counts are byte-for-byte unchanged.</done>
</task>

</tasks>

<verification>
- `python3 -m pytest tests/ -q` -- full backend suite passes, including the three new `tests/test_invite_link.py` cases.
- `node --check frontend/app.js` -- no syntax errors.
- `grep -q '"/invite-link"' app/api/subscriber.py` -- new endpoint exists.
- Confirmed variant's `ctaAction` is `"fetch-invite-link"`; provisional variant's `ctaAction` is still `"open-invite"` (untouched).
- 02-UAT.md's final Gaps entry is `status: passed`; Summary counts (`total: 5`, `passed: 1`, `issues: 3`, `pending: 1`) and the five numbered Tests entries are unchanged.
- 02-UI-SPEC.md documents the confirmed-state on-tap fresh-mint behavior and the new alert copy.
- Manual/human-verify (not blocking, note for next UAT pass): a confirmed subscriber who already joined once taps "Перейти в канал" again on a real device and gets a working invite link (or the "already in the channel" message if they never left).
</verification>

<output>
Create `.planning/quick/260712-sij-fresh-invite-link-on-tap/260712-sij-SUMMARY.md` when done.
</output>
</content>
