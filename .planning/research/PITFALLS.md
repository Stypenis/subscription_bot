# Pitfalls Research

**Domain:** Telegram-native paid-subscription bot (Mini App interface), MVP payment via blogger's own existing payment link + manual receipt verification (no payment provider integration)
**Researched:** 2026-07-10
**Confidence:** MEDIUM (Telegram Bot API mechanics and RU 115-FZ risk cross-checked across multiple independent sources; project-specific fraud/UX reasoning is domain synthesis, not externally verified — treat as informed judgement, not fact)

## Critical Pitfalls

### Pitfall 1: Invite link becomes a reusable backdoor after the first grant

**What goes wrong:**
The bot creates a Telegram invite link to grant a subscriber access, but never revokes it. Anyone who has ever seen that link (screenshot, forwarded message, chat history) can join the channel later — including after the subscriber's access should have been revoked, or after it's been shared publicly.

**Why it happens:**
`createChatInviteLink` does not have true "single-use" semantics by default — `member_limit` controls concurrent members via that link, not usage count, and if left unset or misconfigured the link stays valid indefinitely. It's easy to generate a link, send it, and move on without an explicit `revokeChatInviteLink` call once it's been consumed.

**How to avoid:**
- Set `member_limit=1` (or use `creates_join_request=True` and manually `approveChatJoinRequest`) so the link cannot admit more than one person.
- Immediately call `revokeChatInviteLink` after the subscriber joins (detected via `chat_member` update), not on a timer.
- Also set a short `expire_date` (e.g. 24-48h) as a second line of defense in case the join-and-revoke handler fails.

**Warning signs:** Support tickets about "someone else is in the channel who never paid"; channel member count higher than confirmed-subscriber count in the dashboard.

**Phase to address:** Access-granting phase (invite-link issuance + revoke-on-join logic) — build revoke-on-join as part of the initial grant flow, not as a follow-up hardening task.

---

### Pitfall 2: `unbanChatMember` doesn't do what it sounds like — access-revoke and re-grant logic silently breaks

**What goes wrong:**
`banChatMember` is the only Bot API method that removes a user from a channel/supergroup. Ban is effectively permanent (until unbanned) — durations under 30 seconds or over 366 days are both treated as "forever." Naively calling `banChatMember` on non-renewal and later `unbanChatMember` on renewal looks correct but has two traps: (1) `unbanChatMember` by default also *removes* the user if they're still a member (rarely relevant here, but a footgun if grace-period logic bans and unbans on the same run), and (2) unban does **not** re-add the user to the channel — the subscriber must re-join via a fresh invite link, so "renew → unban → done" leaves the subscriber locked out with no obvious way back in unless the bot also issues a new invite link.

**Why it happens:** The method names (`ban`/`unban`) suggest a toggle, but the Bot API models channel membership as ban-list membership, not a simple access flag. Developers coming from a "grant/revoke" mental model assume symmetry that doesn't exist.

**How to avoid:**
- Treat revoke and re-grant as two different code paths, not inverses of each other: revoke = `banChatMember`; re-grant after non-payment or renewal = `unbanChatMember` (with `only_if_banned=True`) **plus** issuing and sending a brand-new single-use invite link.
- Never call ban/unban back-to-back for the same user in the same request — verify current membership state first via `getChatMember`.

**Warning signs:** Renewed subscribers reporting "I paid but I'm not back in the channel"; access-state in the DB says "active" but the user never re-joined.

**Phase to address:** Access-granting/revoking phase — write this as an explicit revoke→(grace)→re-grant state machine with tests for the renewal path, not just the first-grant path.

---

### Pitfall 3: Screenshot fraud is trivially easy and the automatic checks described in the spec don't catch the main attack

**What goes wrong:**
The MVP flow (per `payments_research.md`) auto-grants access when a screenshot passes three checks: recipient matches, amount matches, receipt not reused. But a screenshot is just an image — a subscriber can edit the amount/date/recipient with any photo editor or a banking-app mockup generator in minutes, and a *first-time* forged screenshot will pass all three automatic checks (recipient text and amount are read off the image itself, not cross-checked against a real bank record). The manual queue review is the only real backstop, but the spec explicitly auto-grants access **before** that review completes — so a fraudster gets free access for at least the review window, and if the blogger is slow to check (dashboard says "highest priority" but no SLA is defined), potentially much longer.

**Why it happens:** Deciding to skip a payment provider (for good reasons — no license, blogger already has a legal receipt-generating flow) removes the one component that could verify money actually moved. The automatic checks were designed to catch honest mistakes and lazy fraud, not a subscriber who deliberately edits an image.

**How to avoid:**
- Treat the auto-grant as explicitly provisional and design the UX and copy around that ("access granted pending verification, may be revoked within 24h") so revocation-after-grant is an expected, non-jarring outcome, not a bug.
- Push the blogger review queue hard in the dashboard — this is already flagged as highest RICE priority; make sure the roadmap doesn't let it slip, since it's the actual fraud control, not the automatic checks.
- For PDF receipts specifically (real "Мой налог" chek), verify the receipt number against the FNS public check-verification API/QR if feasible — this is the one channel where genuine cross-checking is possible without a payment provider. For plain screenshots, there is no equivalent — call this out explicitly as an accepted residual risk in the product, not a solved problem.
- Rate-limit/cap how many times a single Telegram user can submit a "new" receipt in a short window (a repeat-fraud vector: submit slightly-edited screenshots repeatedly, hoping one slips past a busy blogger).
- Log every auto-granted-then-later-rejected case; if the rejection rate for a given blogger or subscriber spikes, surface it — this is the earliest fraud signal available without a provider.

**Warning signs:** Blogger's manual-review rejection rate climbing over time for a specific pattern (same subscriber, same-looking screenshots); disputes where the blogger says "this never hit my account."

**Phase to address:** Payment-verification phase — make the "provisional access" framing and blogger-review SLA/reminder nudges part of the initial design, not a post-launch patch. Fraud-rate monitoring can be a lighter follow-up phase.

---

### Pitfall 4: Duplicate-receipt detection by file hash is defeated by re-saving/re-compressing the image

**What goes wrong:**
The spec's plan for screenshots is "hash the file" to catch reuse. A file hash is fragile: forwarding through Telegram, re-saving via a different app, or even opening-and-resaving from a gallery changes the byte content (and therefore the hash) while the image looks identical to a human reviewer. A fraudster reusing a legitimate screenshot only needs to re-save it once to defeat pure file-hash dedup.

**Why it happens:** File hashing is the cheapest thing to implement and works perfectly for the PDF-receipt case (where the spec correctly favors the printed receipt number over hash) but the same reasoning wasn't fully carried over to the screenshot case.

**How to avoid:**
- Use a **perceptual hash** (e.g. pHash/dHash) for screenshots in addition to/instead of exact file hash, so visually-identical-but-recompressed images still collide.
- Combine with the extracted amount + approximate message timestamp already planned — two screenshots claiming the same amount within the same short window from different subscribers, or the same subscriber submitting near-identical images across periods, should both raise a flag even if the raw hash differs.
- This is explicitly a defense-in-depth layer on top of Pitfall 3's manual review, not a replacement for it.

**Warning signs:** Same subscriber's "new" receipt screenshot for period N looks pixel-identical to period N-1 on manual review but the automatic dedup didn't catch it.

**Phase to address:** Payment-verification phase, as an enhancement once exact-hash dedup ships — flag as a known gap in the MVP dedup rather than silently shipping it as "duplicate detection" without the caveat.

---

### Pitfall 5: 115-FZ risk isn't eliminated by "money goes directly to the blogger" — it's shifted, not removed, and the platform itself is exposed too

**What goes wrong:**
`payments_research.md` reasons that MVP payment risk is low because money flows through the blogger's *existing*, already-legal self-employed payment channel rather than a new mechanism the product invents. That's true for the blogger's own risk profile, but two things are easy to under-weight: (1) RU banks (per Order ОД-2506 effective Jan 2026 and 115-FZ tracking since June 2025) flag *pattern* of transfers, not just "is this channel new" — a blogger who suddenly receives many small, same-amount, same-day transfers from strangers labeled ambiguously is a textbook suspicious pattern even though each individual transfer is "legal." (2) The platform's own commission-collection flow (Part 1, section 9 of the research doc) is structurally identical to the subscriber-payment flow — the platform is itself a self-employed/ИП entity receiving batched monthly transfers from many bloggers, which is exactly the pattern regulators are targeting.

**Why it happens:** The mental model "we don't touch the money, so we don't own the compliance risk" is correct for licensing (no payment-aggregator license needed) but incomplete for AML/115-FZ pattern-blocking risk, which attaches to the *bank account holder* (blogger and platform), not to whoever built the software.

**How to avoid:**
- Advise bloggers (in onboarding copy) to keep payment descriptions specific and consistent (e.g., reference subscription period/product name) rather than blank/generic — this is a known partial mitigation per RU fintech guidance, not a full fix.
- Make sure every blogger is verified as actually self-employed/ИП *before* accepting payments (already an MVP requirement — keep it, it's load-bearing for this exact reason, not just cosmetic).
- Treat the platform's own commission-collection flow with the same scrutiny as blogger payments — it will look, to a bank, exactly like the pattern regulators flag (many small structured transfers). Budget for the platform's own account getting flagded/frozen as a real operational risk, not a hypothetical one — have a fallback payment channel or a plan for "what happens if our own self-employed account gets blocked mid-month."
- This is not a one-time researched-and-solved item — RU banking compliance rules changed materially in the ~40 days between `payments_research.md`'s two source documents (Jun 2025 → Jan 2026 rule additions). Revisit this section before scaling past a handful of bloggers, not just at MVP launch.

**Warning signs:** A blogger reports their bank account frozen or a transfer bounced/flagged; the platform's own payment link stops working or gets a bank inquiry.

**Phase to address:** Payment/legal-compliance groundwork (blogger onboarding + platform's own commission flow) — flag explicitly as a phase needing deeper legal research before scaling, per the milestone context.

---

### Pitfall 6: Auto-renewal + grace period state machine has more states than the spec enumerates, and edge cases fall through

**What goes wrong:**
The requirement describes: notify 3 days before, attempt renewal/re-request receipt, 24-48h grace on failure. In practice this is a state machine with silent edge cases: what happens if the subscriber sends a receipt *during* the grace period but it fails automatic checks (recipient/amount mismatch) — does the countdown reset, or does access get pulled mid-review? What if the blogger changes the subscription price (an explicit MVP requirement) while a renewal is mid-cycle — does the reminder message show the old or new price, and does the receipt check compare against old or new amount? What if a subscriber cancels autorenewal *and* the grace period is already running from a prior failed payment?

**Why it happens:** Subscription billing state machines look simple in a bullet list but have combinatorial edge cases (price-change × grace-period × cancel × manual-review-pending) that only surface when two of these conditions overlap in time — easy to miss until a real user hits it.

**How to avoid:**
- Model this explicitly as a finite state machine (e.g., `active → reminder_sent → grace_pending → manual_review → active|revoked`) with the price-change event and cancel event as inputs from any state, before writing renewal logic — don't let it emerge implicitly from scattered `if` branches.
- Decide and document up front: subscription price is locked at the price shown at the moment the reminder/renewal receipt request goes out, not at the moment the period started or the moment payment is confirmed (the requirement already says price changes don't affect already-paid periods — extend that same logic explicitly to in-flight renewals).
- Grace-period countdown should pause (not reset) while a receipt is in manual review, and resume only on rejection — otherwise a slow blogger review can cause a false revoke of a subscriber who paid in time.

**Warning signs:** Subscribers losing access despite having sent a receipt during the grace window; support complaints about "wrong price charged" after a blogger changed price mid-cycle.

**Phase to address:** Auto-renewal/grace-period phase — write the state diagram before implementation; this is exactly the kind of phase that benefits from a Miro-graph-style scenario map (which the deliverable format already calls for) rather than a linear flow.

---

### Pitfall 7: Building and testing directly in production with no staging, for a payment-adjacent bot, removes the safety net exactly where it matters most

**What goes wrong:**
The project context explicitly permits skipping staging ("продукта в проде ещё нет — можно сразу разрабатывать и тестировать в production"). That's reasonable for a pre-launch pet/portfolio project with zero real users, but it becomes dangerous the moment the *first* real blogger and real subscriber money are involved — a bug in the access-revoke logic (Pitfall 2) or the auto-renewal state machine (Pitfall 6) tested live means real subscribers losing paid access, or worse, keeping access they didn't pay for, with no easy way to detect it until a human complains.

**Why it happens:** "No staging" was a reasonable simplification for early development speed, but the risk profile changes qualitatively once real payment flows and real Telegram channels are wired in — the instruction was given before that distinction was made explicit.

**How to avoid:**
- This doesn't require a full staging *environment* to fix — the practical minimum is a second, disposable Telegram bot token + a test channel the developer owns, used to exercise the full payment→access→revoke→renew cycle end-to-end before ever pointing the real bot at a real blogger's channel.
- Once the first real blogger is live, treat any change to access-granting, revoke, or payment-verification code as requiring a manual walkthrough against the test bot/channel first — not necessarily a formal staging deploy, but not "edit and push straight to the bot serving real subscribers" either.
- Keep this pragmatic and proportionate to the project's actual stage (solo dev, pet/portfolio project, per the mentor's explicit instruction) — don't over-build CI/CD infrastructure that isn't asked for; the fix here is a test bot + a checklist, not a parallel deployment pipeline.

**Warning signs:** Any deploy that touches payment or access code happening within minutes of writing it, with no dry run; a real blogger's subscribers experiencing a bug that a 5-minute manual test with a throwaway bot/channel would have caught.

**Phase to address:** Should be a standing practice from the first phase that touches real payment/access logic onward, not a single phase — call it out once in the roadmap as a working-agreement rather than a deliverable.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|-----------------|------------------|
| File-hash-only duplicate receipt detection (no perceptual hash) | Fast to build, correct for PDF receipts | Screenshot reuse via re-save defeats it (Pitfall 4) | MVP with a handful of bloggers and manual review as backstop; revisit before scaling fraud surface |
| Auto-grant access before manual review completes | Subscriber gets instant gratification, matches the explicit product requirement | Free-access window for forged screenshots (Pitfall 3) | Acceptable as an explicit, documented tradeoff — never silently |
| No staging environment | Faster iteration for a solo dev pre-launch | Real payment/access bugs surface directly on real users once live (Pitfall 7) | Only before the first real blogger goes live; use a throwaway test bot/channel after that |
| Single fixed commission parameter with no historical versioning | Simpler billing calc | Can't correctly answer "what commission applied to a subscriber who joined before a rate change" later | Never — commission rate should be timestamped/versioned from day one since it's already required to be a config value, not hardcoded |
| Treating `unban` as equivalent to "re-grant access" | Looks like a natural pair with `ban` | Subscriber stays locked out post-renewal until a fresh invite link is issued (Pitfall 2) | Never — always pair unban with a new invite link in the same code path |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|-----------------|-------------------|
| Telegram Bot API — invite links | Reusing/never revoking an invite link after granting access once | `member_limit=1` + `revokeChatInviteLink` immediately after the join event fires |
| Telegram Bot API — ban/unban | Assuming `unbanChatMember` restores channel membership | Unban only lifts the ban; always follow with a fresh single-use invite link |
| Telegram Bot API — bulk operations | Looping `banChatMember`/`sendMessage` across many subscribers without backoff | Respect `retry_after` on 429s; throttle to ~1 msg/sec per chat, ~30/sec globally for batch jobs (e.g. nightly grace-period sweep) |
| Telegram Mini App — initData | Trusting `initData` after first load, or validating only client-side | Re-validate HMAC-SHA256 signature server-side on every privileged request; enforce `auth_date` freshness window |
| "Мой налог" PDF receipts | Treating PDF text extraction as equivalent-confidence to a screenshot | PDF receipt number is a genuine cross-checkable identifier (higher trust); screenshot amount/recipient is self-reported by the image, not verifiable the same way — don't blur this distinction in fraud scoring |
| Blogger's bank payment link | Assuming the link format/behavior is stable across banks | Explicit MVP decision already avoids per-bank instructions (good) — but budget for the "update your payment link" flow to be used often, since banks change UI/URLs |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|-----------------|
| Nightly grace-period/renewal sweep looping through all subscribers synchronously, calling Telegram API per user with no throttling | Sweep job starts hitting 429s, renewal reminders/revocations delayed or dropped | Batch with rate-limit-aware queue (respect `retry_after`), spread sweep over time rather than a single burst | Once total subscriber count across all bloggers gets into the low thousands and multiple actions (ban+message+invite) are needed per user |
| One giant shared bot handling all bloggers' channels — a bug or flood-limit hit on one blogger's traffic can throttle bot-wide API calls | Unrelated blogger's subscribers experience delayed access grants during another blogger's traffic spike | Bot-API rate limits are global to the bot token, not per-channel — design queueing/backoff with this shared-fate reality in mind from the start (this is inherent to the "one shared bot" architecture requirement, not a bug to fix later) | As soon as more than a couple of active/popular bloggers are on the platform simultaneously |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Trusting Mini App `initData` without server-side HMAC validation | Attacker forges another user's Telegram identity, views/acts on someone else's subscription | Validate HMAC-SHA256 signature server-side on every request that touches subscriber/blogger data, not just at login |
| Auto-granting channel access purely from image content the subscriber controls | Forged screenshot buys free access (Pitfall 3) | Frame auto-grant as provisional; strengthen manual-review SLA; add perceptual-hash dedup |
| Storing raw receipt images/PDFs (which contain banking details) without access control | Leaked banking/personal data if storage is misconfigured | Restrict receipt storage access to blogger-scoped review flow only; don't expose via any public/static URL |
| No rate limit on receipt submission per subscriber | Fraud probing (submit many slightly-different fakes hoping one slips through) or spam-flooding the blogger's review queue | Cap receipt submissions per subscriber per time window, independent of the general support-message rate limit already planned |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-------------------|
| Silently revoking access after an auto-granted-then-rejected receipt, with no advance warning in the UI | Subscriber feels scammed ("I had access, now it's gone with no explanation") even when the platform is technically correct | Explicit "access granted, pending final confirmation, may be revoked within 24h" messaging shown at grant time, not just on rejection |
| Renewal reminder shows stale price after the blogger changed it mid-cycle | Subscriber pays wrong amount, receipt auto-check fails, avoidable support friction | Lock renewal price at reminder-send time and state it explicitly in the reminder message |
| Grace-period countdown keeps running while a receipt sits in the blogger's manual-review queue | Honest subscriber loses access despite paying in time, because the blogger was slow to review | Pause the countdown once a receipt is submitted and awaiting review; resume only on explicit rejection |

## "Looks Done But Isn't" Checklist

- [ ] **Invite-link access grant:** Often missing the revoke-after-join step — verify a subscriber's used link is actually revoked (`getChatInviteLink` or channel admin panel) immediately after they join, not just that they were let in.
- [ ] **Access revocation:** Often missing the "re-grant needs a new invite link" step — verify a renewed/reinstated subscriber actually receives a working invite link, not just that their DB status flips back to "active."
- [ ] **Duplicate receipt detection:** Often only checks exact file hash — verify it also catches a re-saved/re-compressed copy of a previously used screenshot (perceptual hash or equivalent).
- [ ] **Auto-renewal grace period:** Often missing the "receipt submitted but auto-check failed, now what" branch — verify the state machine has an explicit path for this, not just happy-path renew and full-failure revoke.
- [ ] **Commission billing:** Often missing versioning — verify a rate change doesn't retroactively alter already-billed periods, since the rate is required to be a live-editable parameter.
- [ ] **Mini App auth:** Often validates `initData` once at load and then trusts a derived session token forever — verify every privileged Mini App API call is actually re-checked, or that the session token itself expires and is re-derived within a Telegram-recommended freshness window.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|-----------------|------------------|
| Reusable invite link discovered leaking unauthorized members | LOW | Revoke the link immediately (`revokeChatInviteLink`), audit current channel members against confirmed-subscriber list, manually remove non-subscribers via `banChatMember` |
| Subscriber stuck locked out after renewal (unban-without-new-link bug) | LOW | Manually issue and send a fresh single-use invite link; add a support-triggered "resend my invite link" action as a stopgap while the root cause is fixed |
| Forged screenshot fraud discovered after the fact | MEDIUM | Revoke access, notify blogger, add the file/perceptual hash to a blocklist, review other auto-granted-but-unreviewed cases from the same subscriber/blogger pair |
| Blogger's bank account flagged/frozen under 115-FZ | HIGH | Blogger must resolve directly with their bank (platform has no account access, by design); platform should have a documented fallback (e.g., temporarily pause new subscriptions for that blogger, or point them to the "update your payment link" flow with a different bank) so subscribers aren't stuck mid-outage |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|-------------------|----------------|
| Reusable invite link (Pitfall 1) | Access-granting phase | Manual test: join via a used link a second time, confirm it's rejected |
| Ban/unban asymmetry (Pitfall 2) | Access-granting/revoking phase | Manual test: full revoke → renew → confirm subscriber receives a working new invite link and can actually rejoin |
| Screenshot fraud / provisional-grant framing (Pitfall 3) | Payment-verification phase | UAT: submit a deliberately-edited test screenshot, confirm auto-grant still happens (by design) but is clearly flagged provisional in UI and blogger review queue |
| Duplicate detection via re-saved screenshot (Pitfall 4) | Payment-verification phase (can be a fast-follow within the same phase) | Test: resubmit a re-saved/re-compressed copy of a previously accepted screenshot, confirm it's flagged |
| 115-FZ pattern risk on blogger + platform accounts (Pitfall 5) | Payment/legal-compliance groundwork phase | Explicit legal-risk review flagged for deeper research before scaling past a handful of bloggers; not fully closeable by engineering alone |
| Grace-period/renewal state machine gaps (Pitfall 6) | Auto-renewal/grace-period phase | State diagram reviewed against all listed edge cases (price change, mid-grace receipt, cancel-during-grace) before implementation; Miro-graph scenario map (already required deliverable) should visibly cover these branches |
| Production-only testing risk (Pitfall 7) | Standing practice from first payment/access-touching phase onward | Working agreement: test bot/channel walkthrough before any deploy touching payment or access code, once first real blogger is live |

## Sources

- [createChatInviteLink — aiogram docs](https://docs.aiogram.dev/en/v3.20.0/api/methods/create_chat_invite_link.html) — MEDIUM (official wrapper docs, web-search verified against Bot API semantics)
- [unbanChatMember — GramIO](https://gramio.dev/telegram/methods/unbanchatmember) / [banChatMember — GramIO](https://gramio.dev/telegram/methods/banchatmember) — MEDIUM
- [Telegram Bot API rate limits — botnamefinder.com](https://botnamefinder.com/blog/telegram-bot-rate-limits-explained), [grammY flood limits](https://grammy.dev/advanced/flood) — MEDIUM (community-documented, not officially published exact numbers — treat thresholds as approximate)
- [Telegram Mini Apps — Init Data validation](https://docs.telegram-mini-apps.com/platform/init-data), [Validating — tma-js-init-data-node](https://docs.telegram-mini-apps.com/packages/tma-js-init-data-node/validating) — MEDIUM
- [Приём платежей самозанятым и ИП в 2026 году: 115-ФЗ — Prodamus](https://prodamus.ru/blog/kak-bezopasno-prinimat-platezhi-samozanyatym-i-ip), [Критерии блокировки счетов 2026 — 26-2.ru](https://www.26-2.ru/art/357974-blokirovka-scheta-bankom-dlya-ooo-ip-i-fizlits), [Самозанятый и 115-ФЗ — pod-ft.ru](https://pod-ft.ru/baza-znaniy/samozanyatyy-i-115-fz-chto-nuzhno-znat-chtoby-ne-popast-pod-blokirovku-scheta/) — MEDIUM (multiple independent RU legal/fintech sources corroborate)
- Fake payment screenshot fraud patterns — [Klippa receipt fraud detection](https://www.klippa.com/en/blog/information/detect-fake-receipts/), [Cashfree fake payment screenshot scams](https://www.cashfree.com/blog/fake-payment-screenshot-scams/) — LOW-MEDIUM (general e-commerce/UPI context, not RU-Telegram-specific; applied via domain reasoning to this project)
- `/Users/tema/Desktop/payments_research.md` — project's own prior research (9 июля 2026), primary source for the MVP payment model this pitfalls analysis is built against
- `/Users/tema/Desktop/subscription_bot/.planning/PROJECT.md` — project requirements and constraints

---
*Pitfalls research for: Telegram-based paid-subscription bot (Mini App), no-payment-provider MVP*
*Researched: 2026-07-10*
