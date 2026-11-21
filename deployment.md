I’m tailoring the checklist to this bot’s actual deployment model: SQLite + long polling + systemd, with no inbound web port required.

## Updating after a GitHub repository change

Use section 12 below whenever a tested update has been pushed to GitHub.
The procedure stops the bot, backs up SQLite, pulls only a fast-forward commit,
reinstalls dependencies, restarts the service, and runs a post-update smoke
test. It does not replace `/opt/telegram-order-bot/.env` or the
`data/orders.db` database file.

Quick link: [Deploy an application update](#12-deploy-an-application-update)

Find files matching `**/.env.example`

Read , lines 1 to 120
Completed with input: {
  "path": "d:\\telegram-order-bot\\TELEGRAM_ORDER_BOT_SPEC.md",
  "view_range": [
    1,
    120
  ]
}

Search for `TOTAL_ALLOWED_USER_IDS|DELETE_UNPAID_ON_MOVE|DELETE_KOK_ON_PAID|SETTLE_KOK_BY...`

Read 
Completed with input: {
  "path": "d:\\telegram-order-bot\\.env.example"
}

For this bot, prepare the Droplet as a **private worker running one systemd service**. Because it uses Telegram long polling, you do **not** need to open ports 80/443 or configure a public webhook.

The project already has a deployment outline in `README.md`.

## 1. Prepare the DigitalOcean Droplet

Recommended:

- Ubuntu 24.04 LTS
- At least 1 GB RAM
- SSH key authentication
- A reserved/static IP if you want predictable administration
- DigitalOcean Cloud Firewall:
  - Allow TCP `22` only from your own IP
  - Allow all outbound traffic
  - Do not expose application ports

Connect as root initially:

```bash
ssh root@YOUR_DROPLET_IP
```

Update the server:

```bash
apt update
apt full-upgrade -y
apt install -y python3 python3-venv python3-pip git sqlite3 tzdata ufw ca-certificates
timedatectl set-timezone Asia/Phnom_Penh
```

Check the system clock:

```bash
timedatectl status
```

## 2. Create a dedicated service user

Do not run the bot as `root`.

```bash
adduser --system --group --home /opt/telegram-order-bot telegram-order-bot
mkdir -p /opt/telegram-order-bot
chown -R telegram-order-bot:telegram-order-bot /opt/telegram-order-bot
```

## 3. Configure the firewall

Since the bot polls Telegram, inbound application traffic is unnecessary:

```bash
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw enable
ufw status verbose
```

Before enabling UFW, confirm that SSH access works in another terminal so you do not lock yourself out.

## 4. Give the Droplet read-only access to the private repository

For a GitHub private repository, create a **read-only deploy key** on the
Droplet under the service account. Do not use a personal SSH private key or
place a GitHub password/token in the application directory.

Run these commands on the Droplet as an administrative user:

```bash
install -d -m 700 -o telegram-order-bot -g telegram-order-bot /var/lib/telegram-order-bot/ssh
sudo -u telegram-order-bot -H ssh-keygen -t ed25519 \
  -f /var/lib/telegram-order-bot/ssh/id_ed25519 \
  -C "telegram-order-bot@$(hostname)" \
  -N ""
chown telegram-order-bot:telegram-order-bot /var/lib/telegram-order-bot/ssh/id_ed25519*
chmod 600 /var/lib/telegram-order-bot/ssh/id_ed25519
chmod 644 /var/lib/telegram-order-bot/ssh/id_ed25519.pub
```

Display the public key:

```bash
cat /var/lib/telegram-order-bot/ssh/id_ed25519.pub
```

In GitHub, open the repository and go to **Settings → Deploy keys → Add
deploy key**:

1. Give it a name such as `telegram-order-bot-droplet`.
2. Paste the complete public key.
3. Leave **Allow write access** disabled.

Before cloning, add GitHub's host key to the service account's
`known_hosts`. Verify the displayed fingerprint against GitHub's published
fingerprints before accepting it:

```bash
sudo -u telegram-order-bot -H sh -c \
  'ssh-keyscan -H github.com >> /var/lib/telegram-order-bot/ssh/known_hosts'
chown telegram-order-bot:telegram-order-bot /var/lib/telegram-order-bot/ssh/known_hosts
chmod 644 /var/lib/telegram-order-bot/ssh/known_hosts
```

Test access without cloning:

```bash
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git ls-remote git@github.com:OWNER/PRIVATE_REPOSITORY.git
```

If the test succeeds, clone using the SSH URL:

```bash
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git clone git@github.com:OWNER/PRIVATE_REPOSITORY.git /opt/telegram-order-bot
```

If the repository is already cloned, future updates can be performed as the
service user:

```bash
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git -C /opt/telegram-order-bot pull --ff-only
```

The deploy key grants access only to this repository. Remove it from GitHub
and delete `/var/lib/telegram-order-bot/ssh/id_ed25519` if the Droplet is
destroyed or compromised.

If the repository is not available remotely, copy it from your machine with `scp`, excluding:

- `.venv`
- `.env`
- local caches
- test databases
- unnecessary backups

The production database should be treated separately from source code.

## 5. Create the virtual environment

```bash
cd /opt/telegram-order-bot
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

The application requires Python 3.11 or newer, as documented in `README.md`.

## 6. Create the production environment file

Create `/opt/telegram-order-bot/.env`:

```bash
nano /opt/telegram-order-bot/.env
```

Use the variables shown in `.env.example`:

```ini
BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN
CHAT_ID=-1001234567890
THREAD_UNPAID=123
THREAD_PAID=456
THREAD_KOK=789

ALLOWED_USER_IDS=123456789
TOTAL_ALLOWED_USER_IDS=123456789

DB_PATH=/opt/telegram-order-bot/data/orders.db
TIMEZONE=Asia/Phnom_Penh
DATE_FORMAT=%d/%m/%Y

MARK_PENDING_AS_PAID=false
REPLY_ON_PARSE_ERROR=false
LOG_LEVEL=INFO

DELETE_UNPAID_ON_MOVE=true
DELETE_KOK_ON_PAID=true
SETTLE_KOK_BY_NAME=true
ON_DELETE_FAIL=edit
```

Create the database directory and protect the file:

```bash
mkdir -p /opt/telegram-order-bot/data
chown -R telegram-order-bot:telegram-order-bot /opt/telegram-order-bot
chmod 700 /opt/telegram-order-bot
chmod 600 /opt/telegram-order-bot/.env
```

Important:

- Use an absolute `DB_PATH` in production.
- Keep `ALLOWED_USER_IDS` restricted to trusted staff.
- Consider using a separate, more restrictive `TOTAL_ALLOWED_USER_IDS`.
- Never commit or share `.env`.
- Do not use the example bot token or topic IDs.
- The configuration has additional v1.1 behavior flags; ensure they are explicitly set rather than relying on defaults.

## 7. Decide whether to import the existing database

If this is a new deployment, let the bot create a new database.

If the local `data/orders.db` contains production orders, stop the local bot first and copy it carefully:

```bash
scp data/orders.db root@YOUR_DROPLET_IP:/opt/telegram-order-bot/data/orders.db
```

Then on the Droplet:

```bash
chown telegram-order-bot:telegram-order-bot /opt/telegram-order-bot/data/orders.db
chmod 600 /opt/telegram-order-bot/data/orders.db
sqlite3 /opt/telegram-order-bot/data/orders.db "PRAGMA integrity_check;"
```

Do not copy the database while another process is writing to it.

## 8. Add the systemd service

Create `/etc/systemd/system/telegram-order-bot.service`:

```ini
[Unit]
Description=Telegram Order Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=telegram-order-bot
Group=telegram-order-bot
WorkingDirectory=/opt/telegram-order-bot
Environment=PYTHONPATH=/opt/telegram-order-bot/src
ExecStart=/opt/telegram-order-bot/.venv/bin/python -m bot.main
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start it:

```bash
systemctl daemon-reload
systemctl enable telegram-order-bot
systemctl start telegram-order-bot
systemctl status telegram-order-bot
```

View live logs:

```bash
journalctl -u telegram-order-bot -f
```

## 9. Verify Telegram configuration

In the target Telegram group:

1. Topics must be enabled.
2. The bot must be an administrator.
3. Bot privacy must be disabled through BotFather.
4. The bot must be able to:
   - Read group messages
   - Send messages
   - Edit its own messages
   - Delete its own messages
5. Run `/topicid` in the Unpaid, Paid, and KOK topics.
6. Confirm the values in `.env` match the returned thread IDs.

The service should log:

```text
Configured topic threads: unpaid=... paid=... kok=...
```

## 10. Run a production smoke test

Use a test group first if possible:

- Register one valid order.
- Confirm one Unpaid message is created.
- Run `/paid` as a reply.
- Confirm the Paid message is created.
- Run `/kok 5$` on another order.
- Confirm the KOK message and prepaid amount.
- Test `/total`.
- Restart the service and confirm the SQLite data remains.
- Confirm no duplicate Unpaid messages are created.
- Test editing a pending order.
- Confirm old Paid/KOK orders are not overwritten.
- Test deletion fallback behavior for old Telegram messages.

The complete acceptance checklist is in `README.md`.

## 11. Configure backups before going live

SQLite is the critical production data. Create a backup script:

```bash
mkdir -p /opt/backups/telegram-order-bot
nano /usr/local/sbin/backup-telegram-order-bot
```

Contents:

```bash
#!/usr/bin/env bash
set -euo pipefail

backup_dir="/opt/backups/telegram-order-bot"
database="/opt/telegram-order-bot/data/orders.db"
timestamp="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$backup_dir"
sqlite3 "$database" ".backup '$backup_dir/orders-$timestamp.db'"
find "$backup_dir" -type f -name 'orders-*.db' -mtime +14 -delete
```

Make it executable:

```bash
chmod 700 /usr/local/sbin/backup-telegram-order-bot
```

Schedule it:

```bash
crontab -e
```

Add:

```cron
15 2 * * * /usr/local/sbin/backup-telegram-order-bot
```

At least one backup copy should be stored outside the Droplet. A Droplet-local backup does not protect against disk loss or account problems.

## 12. Deploy an application update

Use this procedure when a tested change has been pushed to the repository. Run
the commands on the Droplet as an administrative user. The production `.env`
and SQLite database stay on the Droplet; do not overwrite either with local
files.

### 12.1 Stop the service and back up SQLite

```bash
systemctl stop telegram-order-bot

mkdir -p /opt/backups/telegram-order-bot
sqlite3 /opt/telegram-order-bot/data/orders.db \
  ".backup '/opt/backups/telegram-order-bot/orders-before-update-$(date +%Y%m%d-%H%M%S).db'"

sqlite3 /opt/telegram-order-bot/data/orders.db "PRAGMA integrity_check;"
```

The integrity check must return `ok`. Do not continue if it reports an error.

### 12.2 Pull the tested revision

The repository should be owned by the service account. If Git reports
`detected dubious ownership`, repair ownership instead of adding a
`safe.directory` exception for the `root` account:

```bash
chown -R telegram-order-bot:telegram-order-bot /opt/telegram-order-bot
sudo -u telegram-order-bot -H \
  git -C /opt/telegram-order-bot remote set-url origin \
  git@github.com:dara-cyborg/order-organizer.git
```

When the read-only deploy key is configured, use it explicitly:

```bash
sudo -u telegram-order-bot -H \
  env GIT_SSH_COMMAND="ssh -i /var/lib/telegram-order-bot/ssh/id_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=/var/lib/telegram-order-bot/ssh/known_hosts" \
  git -C /opt/telegram-order-bot pull --ff-only
```

If the repository uses another configured Git credential, this is sufficient:

```bash
sudo -u telegram-order-bot -H \
  git -C /opt/telegram-order-bot pull --ff-only
```

`--ff-only` prevents an accidental merge on the server. If Git reports local
changes or a non-fast-forward update, stop and investigate; do not force the
pull or reset the repository.

### 12.3 Install dependency changes

```bash
sudo -u telegram-order-bot -H \
  /opt/telegram-order-bot/.venv/bin/python -m pip install \
  -r /opt/telegram-order-bot/requirements.txt
```

Numbered SQLite migrations are applied automatically when the application
starts. Do not edit an already-applied migration or run migrations manually.

### 12.4 Start and verify the service

```bash
systemctl start telegram-order-bot
systemctl status telegram-order-bot --no-pager
systemctl is-active telegram-order-bot
```

Inspect startup and migration output:

```bash
journalctl -u telegram-order-bot --since "5 minutes ago" --no-pager
```

Confirm that the logs contain the expected configured topic threads:

```text
Configured topic threads: unpaid=... paid=... kok=...
```

For a live view while testing:

```bash
journalctl -u telegram-order-bot -f
```

### 12.5 Run a post-update smoke test

In a test group when possible:

- Register one test order and confirm one Unpaid message is created.
- Reply with `/paid` or `/kok` and confirm the status update succeeds.
- Confirm existing orders and totals are still present.
- Confirm the service remains active after the test.

If the update fails to start or the smoke test fails, stop the service before
making further changes and preserve the backup created in step 12.1:

```bash
systemctl stop telegram-order-bot
```

Do not restore the database unless data corruption is confirmed. First inspect
the service logs and repository state, then roll back the application revision
using the normal Git workflow and restart the service.

## 13. Operational commands

Start:

```bash
systemctl start telegram-order-bot
```

Stop:

```bash
systemctl stop telegram-order-bot
```

Restart after deployment:

```bash
systemctl restart telegram-order-bot
```

Follow logs:

```bash
journalctl -u telegram-order-bot -f
```

Show recent errors:

```bash
journalctl -u telegram-order-bot --since "1 hour ago" -p warning
```

Check service failures:

```bash
systemctl is-active telegram-order-bot
systemctl is-enabled telegram-order-bot
```

## Final pre-deploy checklist

- [ ] Droplet updated and timezone configured
- [ ] Dedicated non-root service user created
- [ ] SSH firewall access verified
- [ ] No unnecessary inbound ports opened
- [ ] Application copied to `/opt/telegram-order-bot`
- [ ] Virtual environment created
- [ ] Dependencies installed
- [ ] Production `.env` created with mode `600`
- [ ] Correct Telegram token, chat ID, and topic IDs configured
- [ ] Database directory owned by the service user
- [ ] Existing database imported only if intended
- [ ] `PRAGMA integrity_check` passes for imported database
- [ ] systemd service enabled
- [ ] Only one process is using the bot token
- [ ] Smoke test completed
- [ ] Automated backups configured
- [ ] At least one off-server backup verified