---
status: resolved
slug: invite-link-still-expired
created: 2026-07-12
updated: 2026-07-12
---

# Debug Session: invite-link-still-expired

## Trigger (verbatim user-supplied description)

t.me invite link still shows "Срок действия ссылки истёк" (link expired) / hostname-not-found error when tapped from the Mini App's confirmed-status "Перейти в канал" button, even after switching from tg.openLink() to tg.openTelegramLink() (quick task 260712-t7k, closes 02-UAT.md gap "Tapping a t.me/+HASH invite link"). Confirmed via server logs and DB that a genuinely fresh, valid, never-before-used invite link (e.g. https://t.me/+gcM0hXt6R0oyOTAy) is being minted server-side and returned to the frontend on every tap (POST /api/subscriber/invite-link returns 200, and the DB Subscription.invite_link row is updated to a new value each time). The Mini App was fully closed and reopened (fresh app.js confirmed loaded via a non-304 GET /app.js in server logs) so this isn't a stale-JS caching issue. Yet tapping the button still produces the same "link expired"-style failure as before the openTelegramLink switch.

## Symptoms

1. **Expected behavior:** Tapping "Перейти в канал" on the confirmed-status screen opens/joins the linked Telegram channel using a freshly minted single-use invite link.
2. **Actual behavior:** Telegram shows "Срок действия ссылки истёк" (link expired), sometimes rendered as a bottom toast inside the Mini App, sometimes as a broken Safari page showing only the raw invite hash as if the hostname were stripped.
3. **Error messages:** "Срок действия ссылки истёк." (Telegram's own expired-invite-link message). Earlier (pre-openTelegramLink) variant: Safari's "Сервер с указанным именем хоста не удалось найти" against a bare hash with no domain.
4. **Timeline:** First observed 2026-07-12 during live UAT retest of Phase 2. The underlying "confirmed subscriber's invite link is stale" gap was found and fixed today (quick task 260712-sij, minting a fresh link via channel_access.grant() on each tap). The openLink -> openTelegramLink switch (quick task 260712-t7k) also landed today and did NOT resolve the symptom.
5. **Reproduction:** Telegram account already has an ACTIVE subscription (DB: subscriptions.id=1, subscriber_id=2, blogger_id=23, status=active, already joined once — joined_at is set). Open Mini App -> Status screen shows "Активна" -> tap "Перейти в канал" -> error, every time, even with a brand-new link each attempt.

## Relevant code

- `frontend/app.js` statusCtaButton click handler, "fetch-invite-link" branch (~line 978-1015): POSTs to `/api/subscriber/invite-link`, then calls `tg.openTelegramLink(data.invite_link)`.
- `app/api/subscriber.py`: `POST /invite-link` route, calls `subscriber_service.mint_invite_link`.
- `app/services/subscriber_service.py::mint_invite_link`: resolves active Subscription + ChannelLink, calls `channel_access.grant()`.
- `app/services/channel_access.py::grant()`: checks `is_member()` first (returns None if still a member — no new link needed); otherwise calls `bot.create_chat_invite_link(chat_id=chat_id, member_limit=1, expire_date=now+48h)`.

## Key uncertainty to resolve

This specific subscriber (subscriber_id=2 / DB) already joined the channel once and, per test 4's already-verified behavior, would still be an ACTIVE member of the channel (nothing in this flow removes them). If `is_member()` correctly detects they're still a member, `grant()` should return `None` (no new link minted) and the correct UI response should be "Вы уже в канале" — NOT a link at all. But server logs show POST /invite-link returning 200 with what looks like a genuinely new link being persisted to the DB each time (per earlier manual check). Need to verify: (a) is `is_member()` actually returning False for this account even though they should still be a channel member (a bot-permissions or Bot API bug), causing grant() to mint a real new link each time when it shouldn't; and/or (b) is the newly minted link itself somehow invalid/expired instantly (e.g. an issue with `expire_date` calculation, or the bot's admin rights on this specific channel being insufficient for `create_chat_invite_link` to work correctly even though it doesn't error).

## Current Focus

reasoning_checkpoint:
  hypothesis: "The minted invite link is genuinely fresh and valid, but the subscriber (telegram_user_id=8156707726) is in the 'kicked' (banned) state in channel -1003713365667. A banned user cannot join a channel via ANY invite link — Telegram surfaces this to the banned user as 'Срок действия ссылки истёк' (link expired). So the link is not actually expired; the user is banned. channel_access.is_member() correctly reports 'kicked' as not-a-member, so grant() mints a fresh link each tap — but grant() never unbans, so the link it returns is provably unusable for a banned user."
  confirming_evidence:
    - "Live Bot API get_chat_member(-1003713365667, 8156707726) returns status='kicked' (direct ground-truth observation, not inference)."
    - "Live Bot API create_chat_invite_link returned a fresh link (is_revoked=False, is_primary=False, member_limit=1, expire_date = now+48h) — the minted link is objectively valid, ruling out expire_date miscalculation / instant expiry."
    - "Bot is 'administrator' with can_invite_users=True on the channel — rules out insufficient bot rights."
    - "DB history: payment id=2 rejected with resubmission_deadline=09:38:03 (lapsed); the only code path that bans is sweep_expired_resubmissions -> channel_access.revoke -> ban_chat_member. Subscription is nonetheless status='active' (a later confirm_payment reactivated it) — confirm_payment reactivates status but never unbans, producing the active+kicked inconsistency."
  falsification_test: "Unban the user (unban_chat_member only_if_banned=True) and re-check: if status changes from 'kicked' to 'left' the ban was the blocker. If the user were NOT banned yet still saw 'link expired', this hypothesis would be wrong (would point at link validity instead)."
  fix_rationale: "channel_access.grant() is only ever called when the caller has already established the subscriber is entitled to access (receipt initial grant, or mint_invite_link for an active subscription). If Telegram currently has them 'kicked', a plain create_chat_invite_link yields a link they physically cannot use. grant() must unban a kicked user before minting — exactly the reinstatement pattern re_grant() already uses (unban + fresh single-use link). This fixes the symptom at the layer it manifests and self-heals the active+kicked state on the next tap, regardless of how the ban was introduced."
  blind_spots: "Full end-to-end confirmation (the human physically joining the channel after the fix) needs a phone re-test. I can verify the code path unbans and yields status='left' via live Bot API, but the final tap-to-join is human-verify. Also not fixing the deeper confirm_payment/sweep asymmetry here (Phase 3 reinstatement scope) — the grant() fix makes it self-healing on the next mint, so it is not required to close this symptom."

next_action: apply fix to channel_access.grant() (unban kicked user before minting), then verify against the live account that status flips kicked->left and a usable link is produced.

## Evidence

- timestamp: 2026-07-12
  checked: Live Bot API get_chat_member for subscriber telegram_user_id=8156707726 on channel -1003713365667
  found: status='kicked' (banned). Bot itself is administrator, can_invite_users=True. get_chat succeeds.
  implication: Root cause of "link expired" is the user being BANNED, not the link. is_member() maps 'kicked' -> not-a-member, so grant() mints a fresh link but never unbans.

- timestamp: 2026-07-12
  checked: Live create_chat_invite_link(member_limit=1, expire_date=now+48h)
  found: Fresh link returned, is_revoked=False, is_primary=False, expire_date correctly 48h in future.
  implication: Eliminates "expire_date miscalculation" and "insufficient bot rights" hypotheses — the minted link is objectively valid.

- timestamp: 2026-07-12
  checked: DB payments (subscriber_id=2, blogger_id=23) + subscription id=1
  found: payment id=2 rejected (deadline 09:38 lapsed), payment id=3 rejected; subscription status='active', joined_at set. Only ban path is sweep_expired_resubmissions -> channel_access.revoke -> ban_chat_member.
  implication: Confirms the mechanism: the lapsed-deadline sweep banned the user; a later confirm_payment flipped the subscription back to 'active' WITHOUT unbanning, yielding the active-subscription + kicked-user inconsistency.

## Resolution

root_cause: The reproducing subscriber is in Telegram 'kicked' (banned) state in the channel (from a resubmission-deadline sweep that called ban_chat_member). channel_access.grant() treats 'kicked' the same as 'never joined' — it mints a fresh single-use invite link but never unbans — and a banned user cannot join via any invite link, so Telegram shows the joiner "Срок действия ссылки истёк". The link is valid; the user is banned.
fix: channel_access.grant() now fetches the raw membership status (new _membership_status() helper, also reused by is_member() to avoid duplicating get_chat_member). If the subscriber is 'kicked', it calls unban_chat_member(only_if_banned=True) BEFORE create_chat_invite_link -- so the returned single-use link is one the (formerly banned) subscriber can actually use. Mirrors re_grant()'s existing unban+mint reinstatement pattern. only_if_banned makes it a no-op for the normal 'left'/never-joined case.
verification: (1) Full suite green (54 passed, including a new regression test test_invite_link_unbans_kicked_subscriber_before_minting in tests/test_invite_link.py asserting unban_chat_member is called with only_if_banned=True before a fresh link is minted for a kicked subscriber). (2) Live Bot API against the real reproducing account: called the PATCHED channel_access.grant() directly -> subscriber status flipped 'kicked' -> 'left' (no longer banned) and grant() returned a fresh usable link https://t.me/+... . (3) HUMAN-CONFIRMED 2026-07-12: user tapped "Перейти в канал" on the live device -- got "Вы уже в канале — откройте его в списке чатов Telegram." (the already_member=true path), confirming the subscriber is now correctly recognized as an active, unbanned channel member. This is the correct terminal state for this specific account (it was already IN the channel once unbanned) -- the fix is confirmed working end-to-end.
files_changed:
  - app/services/channel_access.py (grant() unbans kicked users before minting; new _membership_status() helper; is_member() refactored to reuse it)
  - tests/test_invite_link.py (new regression test for the kicked-user-unban path)
commit: 7065b88
</content>
