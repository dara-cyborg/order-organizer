Task: add a new feature, /pp, to this existing bot. Do NOT change how /paid, /kok, /total or the UNPAID/KOK
message removal behave. Keep the current layering (telegram_layer -> services -> domain; SQL only in storage/;
regex only in domain/parser.py; all user-visible text only in formatting/messages.py; config only in config.py;
topics only as enums, with ids mapped only in telegram_layer/publisher.py). Make the smallest change per layer.

FEATURE
New topic "ភ្ញៀវភ្នំពេញ" = Topic.PP. It is a VIEW of selected orders: one post per order, with a status note.
1. /pp, sent as a reply to an order message, adds that order to PP whatever its status (unpaid, kok or paid),
   before or after /paid and /kok.
2. /pp never removes or changes anything in UNPAID, PAID or KOK topics, never touches order status, the ledger,
   order_events, or /total.
3. PP post starts with a status note:
      PENDING -> "🕐 មិនទាន់ pay"
      PAID    -> "✅ pay ហើយ"
      KOK     -> "📦 ទុកអីវ៉ាន់"     (note only; do NOT show the prepaid amount)
4. Whenever the order's status changes, EDIT the existing PP post so the note matches. PP posts are never deleted.
5. If an order line has the word "pp" in its remark, the order is auto-added to PP at registration
   (in addition to its normal UNPAID post).
6. /pp on an order already in PP creates no second post; reply "already in PP".
7. /pp on a multi-record message applies to every record (same as /paid and /kok).
8. Replying /pp to ANY bot post of that order (UNPAID, PAID, KOK or PP) also works via find_by_message.

PP DETECTION (domain/parser.py)
- "pp" counts only as its own whitespace-separated word in the REMARK, case-insensitive:
  split remark on whitespace; token is "pp" if token.strip(".,;:!?").lower() == "pp".
- Not detected in the name, and not inside words ("happy", "apple", "ppp").
- Remove pp tokens from the stored remark; empty remark -> None.
- Add `pp: bool = False` to ParsedLine. Transient: no new orders column. Membership in PP = an order_posts row
  with topic 'PP'.
Tests (existing parser tests must still pass):
  "Rin:26$=6=106000 pp"          -> pp True,  remark None
  "Rin:26$=6=106000 no deli pp"  -> pp True,  remark "no deli"
  "Rin:26$=6=106000 PP no deli"  -> pp True,  remark "no deli"
  "Rin:26$=6=106000 pp."         -> pp True,  remark None
  "Rin:26$=6=106000 pp pp"       -> pp True,  remark None
  "Rin:26$=6=106000 happy"       -> pp False, remark "happy"
  "Rin:26$=6=106000 ppp"         -> pp False
  "pp Dara=5$=1=1000"            -> pp False, name "pp Dara"

STEP 0: CHECK FIRST (report to me if any is false before continuing)
  - order_posts.topic has no CHECK constraint limiting values. If it does, add a NEW migration.
  - repo.find_by_message() and repo.apply() return Orders with `posts` fully hydrated (including a PP row).
  - remove_post(order, topic) only touches the topic it is given and can never delete the PP post.

STEP 1: models + parser
  Topic.PP; ParsedLine.pp; detection above.

STEP 2: config + publisher
  - THREAD_PP (int, required only when PP_ENABLED), PP_ENABLED (bool, default true, parse "true"/"false" strings
    properly). Add pp_enabled to OrderPolicy and wire in main.py.
  - Publisher maps Topic.PP -> THREAD_PP.
  - Publisher.edit(): Telegram "message is not modified" must be treated as success (no-op), not PublishError.
  - PP_ENABLED=false: nothing is posted to PP, /pp replies messages.error_pp_disabled(); the parser still strips
    the pp word.

STEP 3: formatting/messages.py
  - status_note(status) with the three Khmer notes above.
  - pp_post(order):
        {status_note}
        👤 Name: ...
        🔢 Qty: ...
        💵 Total: $26.00
        💴 Total: 106,000៛
        📝 Remark: ...        (only if present)
        📅 Date: dd/mm/yyyy   (order message date, DATE_FORMAT, TIMEZONE)
  - pp_already(), error_pp_disabled().
  Snapshot tests: 3 statuses, with and without remark.

STEP 4: services/order_service.py
  a) add_to_pp(ref, actor, occurred_at) -> list[tuple[Order, bool]]   # bool = newly added
     per order from find_by_message: if it already has a PP post -> (order, False); else
     post_id = publisher.post(Topic.PP, messages.pp_post(order)); repo.set_post(order.id, Topic.PP, post_id).
     NoOrderFound if none. One failing record must not block others. No repo.apply(), no order_events.
  b) _sync_pp_post(order): if Topic.PP in order.posts -> publisher.edit(Topic.PP, post_id, messages.pp_post(order)).
     Never raises; log failures.
  c) Call _sync_pp_post with the order carrying the NEW status, after DB commit and after the existing cleanup, in:
       mark_paid (the paid order AND every KOK order closed by same-name settlement),
       mark_kok,
       register_message when an edited message updates a still-PENDING order.
     A PP edit failure must never undo or block the status change or other topic operations.
  d) register_message: after the normal UNPAID post, if PP is enabled and line.pp is True and the order has no
     PP post -> create it as in add_to_pp. UNPAID post and PP post are independent: one failing must not block
     the other. If an edit removes "pp", keep the existing PP post.

STEP 5: telegram_layer/handlers.py + main.py
  Thin on_pp like on_paid: ALLOWED_USER_IDS check; must be a reply (reuse the existing no-reply check);
  call add_to_pp(ref, actor, message.date); NoOrderFound -> error_not_found; all results False -> pp_already();
  success -> no extra message. Register CommandHandler("pp", on_pp). Await consistently if async.

STEP 6: Tests (fake repo/publisher in tests/test_order_service.py)
  - /pp on PENDING: PP post (unpaid note), order_posts PP row, UNPAID untouched, no new order_events, status same.
  - /pp twice: no second post, "already".
  - /pp then /paid: PP edited to "pay ហើយ"; UNPAID deleted; PAID post created; PP still exists.
  - /pp then /kok: PP edited to kok note; no prepaid amount in the text.
  - /paid then /pp: PP created with paid note. /kok then /pp: kok note, later /paid edits it to paid.
  - Same-name settlement: closed KOK order's PP post edited to paid.
  - Line with "pp" in remark: UNPAID and PP posts created; remark stored without "pp".
  - Edited message that adds "pp": PP created once; another edit does not duplicate.
  - Reply /pp to the bot's UNPAID post, and to its PAID/KOK post: works.
  - publisher.edit raising PublishError on PP: status change and other operations still succeed.
  - "message is not modified": treated as success.
  - PP_ENABLED=false: no PP post, /pp returns disabled error, /paid and /kok unaffected.
  - /total identical before and after /pp.

Finish: run pytest, ruff, black. Report (1) files changed, (2) any Step 0 problem and how you handled it.