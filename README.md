# Telegram Order Bot

Telegram bot for registering orders from the **General** topic of a forum group
and routing order status updates to the Unpaid, Paid, and KOK topics.

## Functionality

### Order registration

Post one or more order records in the group's **General** topic. Each record
must use this format:

```text
Name=$total_usd=qty=total_riel optional_remark
```

Examples:

```text
Rin channvontey:26$=6=106000 no deli
jenzxy Roth=9.5$=2=38000
Borann Ouch =18.5$=5=75500
```

The bot:

1. Ignores non-order lines.
2. Saves every valid record as `PENDING`.
3. Posts one summary per record to the configured Unpaid topic.
4. Updates the existing record and Unpaid post when a still-pending order
   message is edited.

The bot ignores messages from bots and messages posted in other topics.

### Marking orders paid

Reply to the original order message, or to its Unpaid-topic bot post, with:

```text
/paid
```

All eligible records in the replied message are marked `PAID`, and one summary
per record is posted to the Paid topic. A second `/paid` is rejected as
already paid.

### Marking orders KOK

Reply to the original order message, or to its Unpaid-topic bot post, with:

```text
/kok
/kok 5$
/kok 5
/kok $5.5
```

The optional prepaid amount must not exceed the order's total. The bot posts
one KOK summary per eligible record. The prepaid line is omitted when no
amount is supplied.

### Totalling a range

Reply to an order message in the General topic with:

```text
/luy
```

The bot totals both USD and KHR from the replied-to message through the newest
stored order in that chat. It uses original order totals and does not change
payments or posts.

### Admin topic lookup

An administrator can run the following command inside each forum topic:

```text
/topicid
```

The bot replies with the chat ID and topic thread ID. Use these values to
configure `CHAT_ID`, `THREAD_UNPAID`, `THREAD_PAID`, and `THREAD_KOK`.

## Requirements

- Python 3.11 or newer
- A Telegram bot token
- A Telegram supergroup with Topics enabled
- The bot added as an administrator
- Bot privacy disabled in BotFather

## Local setup

From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the example values:

```ini
BOT_TOKEN=123456:ABC...
CHAT_ID=-1001234567890
THREAD_UNPAID=123
THREAD_PAID=456
THREAD_KOK=789
THREAD_PP=012
PP_ENABLED=true
ALLOWED_USER_IDS=
DB_PATH=./data/orders.db
TIMEZONE=Asia/Phnom_Penh
DATE_FORMAT=%d/%m/%Y
MARK_PENDING_AS_PAID=false
REPLY_ON_PARSE_ERROR=false
LOG_LEVEL=INFO
```

`ALLOWED_USER_IDS` is optional. Leave it empty to allow anyone in the group to
use `/paid` and `/kok`; otherwise provide comma-separated Telegram user IDs.

Start polling:

```powershell
$env:PYTHONPATH = "src"
python -m bot.main
```

Keep `.env` and the `data` directory out of version control. The bot creates
the parent directory for a file-backed `DB_PATH` automatically on startup.

## Telegram and BotFather setup

1. Create a bot with BotFather and copy the token into `.env`.
2. Run BotFather's `/setprivacy` and choose **Disable**.
3. Enable Topics for the target supergroup.
4. Add the bot to the group as an administrator with permission to:
   - Read group messages.
   - Send messages.
   - Edit messages sent by the bot.
5. Run `/topicid` in the Unpaid, Paid, and KOK topics.
6. Put the returned thread IDs into `.env`.
7. Set `CHAT_ID` to the group chat ID.
8. Stop any previous bot process and start one bot process so it reloads the
   changed `.env` values.

On startup, the bot logs the active Unpaid, Paid, and KOK thread IDs. When it
publishes an order, it logs the selected topic and `message_thread_id`. Use
these logs to confirm that the values being used match the intended topics.

Only one polling process may use a bot token at a time. A second process causes
Telegram `Conflict` errors.

## Manual acceptance test

Use a test group, not a production group. Start the bot and verify each item:

### Registration

- [ ] Post the four example records in General.
- [ ] Confirm four separate messages appear in Unpaid.
- [ ] Confirm each message contains the name, quantity, USD, riel, and source
      message date.
- [ ] Post `❤️❤️` followed by one valid record.
- [ ] Confirm only one Unpaid message is created.
- [ ] Post a message containing no valid record.
- [ ] Confirm no Unpaid message is created.
- [ ] Post an order in another topic.
- [ ] Confirm it is ignored.
- [ ] Confirm messages sent by the bot are not re-registered.

### Paid flow

- [ ] Reply `/paid` to an original order message.
- [ ] Confirm one Paid message per record.
- [ ] Confirm the database status is `PAID`.
- [ ] Reply `/paid` again.
- [ ] Confirm the bot reports that the order is already paid.
- [ ] Confirm no duplicate Paid message is created.
- [ ] Reply `/paid` without replying to an order.
- [ ] Confirm the bot asks you to reply to an order message.

### KOK flow

- [ ] Reply `/kok` to a pending order.
- [ ] Confirm a KOK message is created without a prepaid line.
- [ ] Reply `/kok 5$` to another pending order.
- [ ] Confirm the KOK message contains `Prepaid: $5.00`.
- [ ] Test `/kok 5` and `/kok $5.5`.
- [ ] Reply `/kok abc`.
- [ ] Confirm the bot reports an invalid amount.
- [ ] Reply `/kok 999$` to an order totaling `$10`.
- [ ] Confirm the bot rejects the prepaid amount and creates no KOK post.
- [ ] Reply `/paid` to a KOK order.
- [ ] Confirm it transitions to Paid.

### Multiple records and edits

- [ ] Reply `/paid` to a message containing multiple valid records.
- [ ] Confirm one Paid message is created for each eligible record.
- [ ] Edit a pending order message.
- [ ] Confirm the existing Unpaid post is updated rather than duplicated.
- [ ] Edit a Paid or KOK order message.
- [ ] Confirm its status and stored financial values are not overwritten.
- [ ] Restart the bot.
- [ ] Confirm existing data remains in SQLite.
- [ ] Confirm restarting does not create duplicate Unpaid posts.

## SQLite operations

The database is created at `DB_PATH`. It contains:

- `orders`: current order state.
- `order_events`: append-only audit events.
- `schema_version`: applied migration version.

Back up the database while the bot is stopped:

```powershell
Copy-Item .\data\orders.db .\data\orders.db.backup
```

Do not edit an applied migration. Add a new numbered migration when the schema
needs to change.

## Deployment

### Update an existing deployment from GitHub

When a tested update has been pushed to GitHub, run these steps on the
Droplet. Replace `/opt/telegram-order-bot` with the installation directory
if a different path was used.

Before the first update, confirm that the repository is owned by the service
user and that its SSH deploy key is installed. Do not add a root
`safe.directory` exception or run the pull as `root`:

```bash
sudo chown -R telegram-order-bot:telegram-order-bot /opt/telegram-order-bot
sudo -u telegram-order-bot -H \
  git -C /opt/telegram-order-bot remote set-url origin \
  git@github.com:dara-cyborg/order-organizer.git
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git ls-remote origin
```

If `git ls-remote` reports `Permission denied (publickey)`, generate the deploy
key as described in section 4, copy its `.pub` key to **GitHub → Repository →
Settings → Deploy keys**, and leave write access disabled.

```bash
# 1. Stop the bot while the update is applied
sudo systemctl stop telegram-order-bot

# 2. Back up the SQLite database
sudo mkdir -p /opt/backups/telegram-order-bot
sudo sqlite3 /opt/telegram-order-bot/data/orders.db \
  ".backup '/opt/backups/telegram-order-bot/orders-before-update-$(date +%Y%m%d-%H%M%S).db'"

# 3. Download the latest tested commit with the deploy key
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git -C /opt/telegram-order-bot pull --ff-only

# 4. Reinstall dependencies
sudo -u telegram-order-bot -H \
  /opt/telegram-order-bot/.venv/bin/python -m pip install \
  -r /opt/telegram-order-bot/requirements.txt

# 5. Start and verify the bot
sudo systemctl start telegram-order-bot
sudo systemctl status telegram-order-bot --no-pager
sudo journalctl -u telegram-order-bot --since "5 minutes ago" --no-pager
```

Use `git pull --ff-only` rather than `git reset --hard` or `git pull` that
creates a merge commit on the server. If the pull reports local changes or a
non-fast-forward update, stop and inspect the server repository before
continuing.

After the service starts, test one order in a test Telegram group and confirm
that existing records remain intact. The full procedure, including deploy-key
authentication, database integrity checks, smoke tests, and rollback guidance,
is in [`deployment.md`, section 12](deployment.md#12-deploy-an-application-update).

### systemd

On a Linux host, copy the application to a dedicated directory, create a
virtual environment, install `requirements.txt`, and create `/opt/telegram-order-bot/.env`.
Use a service similar to:

```ini
[Unit]
Description=Telegram Order Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=telegram-order-bot
WorkingDirectory=/opt/telegram-order-bot
Environment=PYTHONPATH=/opt/telegram-order-bot/src
ExecStart=/opt/telegram-order-bot/.venv/bin/python -m bot.main
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Save it as `/etc/systemd/system/telegram-order-bot.service`, then run:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now telegram-order-bot
sudo systemctl status telegram-order-bot
journalctl -u telegram-order-bot -f
```

### Docker

Run one container with:

- The `.env` file supplied as environment variables.
- The SQLite data directory mounted at `/app/data`.
- The bot token kept out of the image and source repository.

The container command is:

```text
python -m bot.main
```

Polling does not require a public IP address or inbound HTTP port.

### Backups and operations

- Back up `data/orders.db` daily.
- Keep the bot token secret and rotate it with BotFather if exposed.
- Monitor logs for Telegram polling conflicts and publish failures.
- Run only one instance per bot token.
- Test upgrades in a separate Telegram group before production deployment.
- For the production update procedure, including the SQLite backup, use
  [`deployment.md`](deployment.md#12-deploy-an-application-update).
