# Telegram Channel Footer Bot

Automatically appends a footer/signature you define to **every new post** in your
channel — both plain text posts and media captions (photos, videos, documents…).

The footer is set with commands in a private chat with the bot and stored in
`state.json`, so it survives restarts.

---

## Where does each step happen?

You'll switch between **two places**. Nothing in this project is typed "into Telegram
as code" — Telegram is only used for chatting with bots.

| Step | Where you do it | What it looks like |
|---|---|---|
| 1. Create the bot | **Telegram app** (phone or desktop) | Chatting with @BotFather |
| 2. Add bot to channel | **Telegram app** | Channel settings → Administrators |
| 3. Configure (`.env`) | **The machine that will run the bot** — a terminal / shell | Your laptop, or SSH'd into your VPS |
| 4. Run | **Same machine, same terminal** as step 3 | `python bot.py` |
| Using `/setfooter` etc. | **Telegram app** | Private chat with your bot |

"The machine that will run the bot" is wherever you want it hosted:

- **Your own computer** — open Terminal (macOS/Linux) or PowerShell/WSL (Windows) and
  work in the folder containing `bot.py`. Fine for testing, but the bot only works
  while your computer is on and the script is running.
- **A VPS** — first connect to it: `ssh youruser@your-server-ip`. Everything from
  step 3 onwards is typed in that SSH session, and the files (`bot.py`, `.env`) live
  on the server. This is what you want for 24/7 operation (see the systemd section).

Pick one and do steps 3 and 4 there. If you later move from your laptop to a VPS,
copy the whole folder over (e.g. `scp -r telegram-footer-bot youruser@server:~/`) and
redo step 4 on the server.

---

## Getting the files onto your server

**The error `Could not open requirements file: requirements.txt` means the project
files aren't in the folder you're standing in.** Creating a folder and a venv doesn't
create the code — check with `ls`; you should see `bot.py`, `check_setup.py` and
`requirements.txt`.

Pick whichever transfer method suits you:

### Option A — the one-file installer (easiest)

Download `install-footer-bot.sh` from the chat, upload it to the server, then:

```bash
bash install-footer-bot.sh
```

It contains the whole project embedded, unpacks it to `~/telegram-footer-bot`,
creates `.env`, and prints the next steps. No git or archive juggling needed.

### Option B — copy from your computer with scp

Run this **on your local machine** (not on the server):

```bash
scp -r telegram-footer-bot root@YOUR_SERVER_IP:~/
```

Then back on the server: `cd ~/telegram-footer-bot && ls`

### Option C — create the files by hand

If you'd rather paste file by file, at minimum you need `bot.py`,
`check_setup.py` and `requirements.txt`. The last one is tiny — you can recreate it
in one command:

```bash
cd ~/telegram-footer-bot
echo "python-telegram-bot>=21.6,<22" > requirements.txt
```

...but `bot.py` is 300+ lines, so Option A or B is strongly recommended.

### Always check where you are

```bash
pwd     # which directory am I in?
ls      # are bot.py and requirements.txt here?
```

`pip install -r requirements.txt` reads the file **relative to your current
directory**, so you must `cd` into the project folder first.

---

## 1. Create the bot

1. Talk to [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token.
2. In BotFather: `/setprivacy` → select your bot → **Disable** (recommended, so the
   bot reliably receives channel posts).

## 2. Add it to your channel

Channel → **Administrators** → **Add Admin** → your bot, and grant:

- ✅ **Post messages**
- ✅ **Edit messages of others**  ← required, the bot edits the post to add the footer

## 3. Configure

> **Where:** in a **terminal on the machine that will run the bot** — your laptop's
> Terminal/PowerShell, or an SSH session on your VPS (`ssh user@server-ip`). *Not* in
> Telegram. The only Telegram part of this step is reading your user ID off a chat.

The bot reads two settings from **environment variables**. Rather than typing them
every time, you keep them in a file called `.env` that sits next to `bot.py`.

### 3.1 Create your own `.env`

`.env.example` is only a template — the bot never reads it. Make a real copy:

```bash
cd telegram-footer-bot
cp .env.example .env
nano .env          # or vim / VS Code / any text editor
```

### Naming: does the file have to be called `.env`?

No. The name is only a convention — any name works, e.g. `FirmaNNGLPbot.env`, handy
when you run several bots on one server. The scripts find it automatically:

1. an explicit `ENV_FILE=...` if you set one
2. otherwise `.env`
3. otherwise **the single `*.env` file** in the folder (ignoring `.env.example`)

So with only `FirmaNNGLPbot.env` present, `./run.sh` just works and prints
`Using config file: FirmaNNGLPbot.env`.

If you keep **more than one** `*.env` file, the scripts refuse to guess and ask you
to name it:

```bash
ENV_FILE=FirmaNNGLPbot.env ./run.sh
sudo ENV_FILE=FirmaNNGLPbot.env ./install-service.sh
```

Loading it manually in a terminal follows the same rule — use your real filename:

```bash
set -a && source FirmaNNGLPbot.env && set +a
```

And in a systemd unit written by hand, point `EnvironmentFile=` at the real path:

```ini
EnvironmentFile=/root/telegram-footer-bot/FirmaNNGLPbot.env
```

(`install-service.sh` fills this in for you and prints `Config : ...` so you can
confirm.) One caveat: a leading dot makes a file hidden, so `FirmaNNGLPbot.env` shows
up under plain `ls`, while `.env` needs `ls -a`.

### 3.2 Fill in the two values

```ini
BOT_TOKEN=8123456789:AAH8xQ...the-rest-of-your-token
OWNER_ID=123456789
```

**`BOT_TOKEN`** — the long string BotFather gave you in step 1. It looks like
`digits:letters-and-digits`. If you lost it, message BotFather `/mybots` → pick your
bot → *API Token*.

**`OWNER_ID`** — *your own numeric Telegram user ID* (not your `@username`, not the
channel's ID). Only this user is allowed to change the footer; everyone else is
ignored. Two ways to get it:

- **Using this bot:** temporarily leave `OWNER_ID=0`, start the bot (step 4), open a
  private chat with it and send `/id`. Owner-only commands stay disabled while the
  ID is `0`, but `/id` remains available. It replies with `Your user ID: 123456789`.
  Stop the bot (Ctrl+C), put that number in `.env`, start it again.
- **Or:** message [@userinfobot](https://t.me/userinfobot) — it replies with your ID.

Formatting rules for `.env` (it's parsed by the shell, so it's picky):

- No spaces around `=` → `OWNER_ID=123456789`, **not** `OWNER_ID = 123456789`
- No quotes needed around the token
- No trailing spaces or comments on the same line
- One setting per line; lines starting with `#` are comments

### 3.3 What each value does

| Variable | Required | Effect |
|---|---|---|
| `BOT_TOKEN` | yes | Authenticates the bot. Without it the bot exits immediately with a clear error. |
| `OWNER_ID` | strongly recommended | Locks commands to you. If left at `0`, owner-only commands are disabled; `/id` remains available so you can find your ID. |

### 3.4 Keep it secret

Anyone with the token controls your bot. Don't commit `.env` to git and don't paste
it in chats. This repository's `.gitignore` already excludes `.env`, custom `*.env`
files, `state.json`, and the virtual environment. Restrict the config file locally,
and if the token ever leaks use BotFather's `/revoke`:

```bash
chmod 600 .env
```

### 3.5 Verify before running

The point of this step: `.env` is just a text file — nothing has checked it yet. A
typo means the bot either exits instantly or, worse, starts but silently ignores your
commands. Two minutes here saves a lot of "why is nothing happening?".

#### a) Load `.env` into your terminal

```bash
set -a && source .env && set +a
```

What it does, piece by piece:

- `source .env` reads the file and defines `BOT_TOKEN` / `OWNER_ID` **in your current
  shell**.
- `set -a` before it means "everything defined from now on is *exported*", i.e. also
  visible to programs you launch (like `python bot.py`). Without it, Python would not
  see the variables at all.
- `set +a` turns that behaviour off again, so the rest of your session behaves
  normally.

This lasts only for **this terminal window**. Close it, open a new tab, or reconnect
over SSH → the variables are gone and you must run the line again. (The systemd
service later does this for you with `EnvironmentFile=`.)

#### b) Quick eyeball check

```bash
echo "token length: ${#BOT_TOKEN}"
echo "owner: $OWNER_ID"
```

Expected output:

```
token length: 46        # roughly 45–50; anything else is suspicious
owner: 123456789        # your numeric ID
```

How to read the result:

| You see | Meaning | Fix |
|---|---|---|
| `token length: 0` | The file didn't load, or the line is misspelled | Are you in the right folder? Is the file named exactly `.env`? Is the key spelled `BOT_TOKEN`? |
| `token length: 48` but with quotes visible elsewhere | You wrapped the value in `"` | Remove quotes — `BOT_TOKEN=123:ABC` |
| `owner: 0` or empty | `OWNER_ID` unset | Owner-only commands are disabled until you set your numeric user ID |
| `owner: @yourname` | You used the username | Must be the **numeric** ID |
| `-bash: .env: No such file` | You only have `.env.example` | `cp .env.example .env` |

`${#BOT_TOKEN}` prints the *length* rather than the token itself, so you can confirm
it loaded without splashing the secret across your screen or shell history.

#### c) Real check — ask Telegram

Length alone doesn't prove the token is valid. Run the included checker, which makes
an actual API call:

```bash
python check_setup.py
```

A healthy run:

```
Checking your configuration...

  OK  BOT_TOKEN looks well-formed (46 chars, bot id 8123456789).
  OK  OWNER_ID = 123456789
  OK  Telegram accepted the token — bot is @my_footer_bot (Footer Bot).
  OK  Privacy mode is disabled (recommended).
  OK  Bot is an administrator in 'My Channel'.
  OK    Permission 'Post messages': granted.
  OK    Permission 'Edit messages of others': granted.

✓ All good. Start the bot with:  python bot.py
```

It catches the things that actually break this bot:

- token empty / not exported / quoted / malformed
- token rejected by Telegram (401 — wrong or revoked)
- no network access to `api.telegram.org`
- `OWNER_ID` being a username, or a channel ID (`-100…`) instead of your user ID
- privacy mode still enabled
- **the bot missing "Edit messages of others" in the channel** — the single most
  common reason posts never get a footer

To include that last channel check, add one optional line to `.env`:

```ini
CHANNEL_ID=-1001234567890      # or @mypublicchannel
```

Get the numeric ID by forwarding any channel post to [@userinfobot](https://t.me/userinfobot),
or add the bot and read the chat id from the bot's log. `CHANNEL_ID` is used **only**
by `check_setup.py` — `bot.py` works on every channel it's admin of and ignores it.

The script exits with code `0` when everything passes and `1` otherwise, so you can
chain it:

```bash
python check_setup.py && python bot.py
```

Only once you see `✓ All good` should you move on to step 4.

> Note: `state.json` (your footer text) is created automatically on first
> `/setfooter` — you don't need to make it yourself.

## 4. Run

Run these **one line at a time**, checking each succeeds before the next:

```bash
python3 -m venv .venv           # creates the .venv folder
source .venv/bin/activate       # prompt now starts with (.venv)
python -m pip install -r requirements.txt
set -a && source .env && set +a
python check_setup.py && python bot.py
```

You should see `Bot started.` — now post something in the channel.

### "Command python not found"

On most Linux systems (including Debian/Ubuntu VPS images) the command is `python3`;
plain `python` does not exist. Inside an activated virtualenv both names work — so
this error means **the venv wasn't created or wasn't activated**.

Check: does your prompt start with `(.venv)`? If not:

```bash
source .venv/bin/activate       # note: no ./ , and 'source' not 'sh'
```

If that says *No such file or directory*, the venv was never created. The usual
reason on Debian/Ubuntu is a missing package — `python3 -m venv .venv` prints
*"ensurepip is not available"* and creates nothing:

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
```

This is exactly why the commands above are run one at a time: chained with `&&`, the
venv failure scrolls past and the next command fails with a confusing message.

**Simplest workaround** — skip the venv entirely and just use `python3` everywhere:

```bash
pip3 install --user -r requirements.txt
set -a && source .env && set +a
python3 check_setup.py && python3 bot.py
```

Other variants:

| Situation | Command to use |
|---|---|
| Windows PowerShell | `py -3 -m venv .venv` then `.venv\Scripts\Activate.ps1` |
| Windows (Git Bash/WSL) | `source .venv/Scripts/activate` |
| Only `python` exists (some distros) | Use `python` in place of `python3` |
| Want `python` to mean `python3` | `sudo apt install python-is-python3` |

Verify you're on a supported version (3.10+):

```bash
python3 -V
```

### "FAIL python-telegram-bot is not installed in this environment"

This means the `pip` that installed the package and the `python` that ran the check
are **two different interpreters**. Very common causes:

- `pip install` ran on the system Python, but you then ran `.venv/bin/python`
  (or vice-versa)
- you created the venv but forgot `source .venv/bin/activate`
- you activated the venv in one terminal and ran the bot in another
- on Debian/Ubuntu, `pip` is Python 2 or missing while `pip3` is the real one

**The bulletproof fix** — never type bare `pip`; call pip *through the very same
interpreter* you'll use to run the bot:

```bash
python3 -m pip install -r requirements.txt      # no venv
# or, with a venv:
.venv/bin/python -m pip install -r requirements.txt
```

`python -m pip` guarantees the package lands in the interpreter that's running, which
removes the whole class of mismatch. The check script now prints its own path
(`Running as: ...`) and the exact install command to copy — use that line verbatim.

Diagnose it yourself:

```bash
which python3 pip3                              # are they in the same folder?
python3 -c "import sys; print(sys.executable)"  # who am I really?
python3 -m pip show python-telegram-bot         # installed for THIS python?
```

If `pip install` printed *"Defaulting to user installation"* or you used `sudo pip`,
the package likely went somewhere your interpreter doesn't look — redo it with
`python3 -m pip`.

Still stuck? Delete and rebuild the environment cleanly:

```bash
rm -rf .venv
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python check_setup.py
```

### Even simpler: use the launcher

`run.sh` does all of the above for you — creates the venv if needed, installs
dependencies, loads `.env`, runs the checks, then starts the bot:

```bash
chmod +x run.sh     # once
./run.sh
```

---

## Commands (send them to the bot in private)

| Command | What it does |
|---|---|
| `/setfooter <text>` | Set the footer. Formatting you type (bold, links…) is preserved. |
| `/getfooter` | Show the current footer, rendered and raw. |
| `/clearfooter` | Remove the footer. |
| `/separator \n\n` | Text inserted between the post and the footer. `\n` = newline. |
| `/forwardmode skip\|copy` | How to treat forwarded posts (see below). |
| `/on` / `/off` | Enable / pause appending. |
| `/status` | Show current settings. |
| `/id` | Show your user ID and the chat ID. |
| `/help` | Show help. |

Example:

```
/setfooter — Subscribe to @mychannel | 🌐 example.com
```

HTML tags also work: `<b>bold</b>`, `<i>italic</i>`, `<a href="https://…">link</a>`,
`<code>mono</code>`.

---

## Forwarded / reposted content

**Telegram does not allow bots to edit a forwarded message.** The API replies
`Bad Request: message can't be edited`. This is a platform rule, not a limitation of
this bot — nothing can append text to a forward in place.

So when you repost something from another channel or user into yours, it keeps the
grey *"Forwarded from ..."* header and gets **no footer** by default.

There is exactly one workaround: re-send the content as a **copy** (which is a brand
new message the bot owns) with the footer attached, and delete the original.

```
/forwardmode copy      # repost forwards as copies, with the footer
/forwardmode skip      # leave forwards untouched (default)
```

Trade-offs of `copy`:

| | `skip` (default) | `copy` |
|---|---|---|
| Footer on forwards | ❌ no | ✅ yes |
| "Forwarded from" attribution | ✅ kept | ❌ lost |
| Extra permission needed | — | **Delete messages** |
| Original post | untouched | deleted and replaced |

The bot also needs *Delete messages* rights in the channel for `copy` mode; without
it you'll get the footer copy *and* the original forward side by side, and a warning
in the log. Forwarded albums are left untouched even in `copy` mode because this
bot cannot repost an album atomically; individual items would otherwise be split apart.

**Tip:** if you want both the attribution and the footer, use Telegram's own
*"Copy link"* → paste, or forward with *"Hide sender name"*, which turns the post
into a normal post the bot can edit.

## How it works / good to know

- The bot listens only to **new channel posts** and edits them in place. Edits made
  afterwards are ignored, so it never loops or double-appends.
- Automatic link previews remain enabled when the bot appends a footer to text posts
  and when it reposts forwarded text as a copy.
- If a post already ends with the exact footer, it's skipped.
- Telegram limits: 4096 chars for text, **1024 for captions**. If adding the footer
  would exceed the limit the post is left untouched and a warning is logged.
- Media **groups (albums)**: Telegram only shows one caption per album, so only the
  item that carries the caption gets the footer.
- **Polls, stickers, voice-note-only posts** have no caption to edit and are skipped.
- Works for multiple channels at once — the same footer is used everywhere.

## Run it 24/7 (systemd)

### Why you need this

When you run `./run.sh`, the bot is tied to your terminal. Close the SSH window, lose
your connection, or reboot the server and **the bot dies** — posts stop getting their
footer until you log back in and start it again.

`systemd` is the service manager built into every modern Linux distro. Handing it the
bot means:

- it **starts automatically at boot**, no login required
- it **restarts within 5 seconds** if the bot crashes or the network drops
- it runs **in the background**, detached from your SSH session
- its output goes to a **central log** you can read any time

### The easy way

I've included a script that writes the service file with *your* real paths and user,
so there's nothing to edit:

```bash
cd ~/telegram-footer-bot
sudo ./install-service.sh
```

It checks the venv and `.env` exist, generates the unit, enables it at boot, starts
it, and prints the log if anything went wrong. To remove it later:
`sudo ./install-service.sh --uninstall`.

### The manual way (and what each line means)

Create `/etc/systemd/system/tg-footer-bot.service` with `sudo nano`:

```ini
[Unit]
Description=Telegram Channel Footer Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/home/youruser/telegram-footer-bot
EnvironmentFile=/home/youruser/telegram-footer-bot/.env
ExecStart=/home/youruser/telegram-footer-bot/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

| Directive | What it does |
|---|---|
| `Description` | The label you see in `systemctl status`. |
| `After` / `Wants=network-online.target` | Waits for working networking — otherwise the bot may start before the VPS has an IP and fail instantly at boot. |
| `Type=simple` | "The command I give you *is* the service." Correct for a foreground process like this one. |
| `User=` | Runs as your normal account, not root. Least privilege. |
| `WorkingDirectory=` | The bot writes `state.json` (your footer) here, and this is what relative paths resolve against. |
| `EnvironmentFile=` | Loads `BOT_TOKEN` / `OWNER_ID`. **This replaces the `source .env` step** — systemd does it for you. |
| `ExecStart=` | Must be **absolute paths**, and must point at the venv's Python so the dependencies are found. `python bot.py` alone will fail. |
| `Restart=always` | Restart on *any* exit — crash, error, or clean shutdown. |
| `RestartSec=5` | Wait 5 s between attempts, so a persistent failure doesn't spin the CPU. |
| `WantedBy=multi-user.target` | What "enable at boot" hooks into: start once the system reaches normal multi-user mode. |

Replace **every** `youruser` with your actual username (`whoami` tells you; on many
VPS setups it's `root`, in which case the path is `/root/telegram-footer-bot`).

### Activate it

```bash
sudo systemctl daemon-reload          # re-read unit files after any edit
sudo systemctl enable tg-footer-bot   # start automatically at boot
sudo systemctl start tg-footer-bot    # start it right now
```

`enable --now` does the last two in one go. Then confirm:

```bash
sudo systemctl status tg-footer-bot
```

Look for **`Active: active (running)`** in green. `enabled` in the `Loaded:` line
confirms it will survive a reboot.

### Day-to-day commands

> A fuller command reference lives in **[SYSTEMD-CHEATSHEET.md](SYSTEMD-CHEATSHEET.md)**.

| Task | Command |
|---|---|
| Live logs | `sudo journalctl -u tg-footer-bot -f` |
| Last 50 log lines | `sudo journalctl -u tg-footer-bot -n 50 --no-pager` |
| Logs since today | `sudo journalctl -u tg-footer-bot --since today` |
| Apply changes to `bot.py` or `.env` | `sudo systemctl restart tg-footer-bot` |
| Stop temporarily | `sudo systemctl stop tg-footer-bot` |
| Stop for good | `sudo systemctl disable --now tg-footer-bot` |
| After editing the .service file | `sudo systemctl daemon-reload && sudo systemctl restart tg-footer-bot` |

`journalctl -f` is the equivalent of watching the terminal output you saw with
`./run.sh` — it's where "Footer added to post ..." messages appear.

### Important gotcha: `.env` is parsed by systemd, not bash

`EnvironmentFile` is **not** a shell. In that file you may only write plain
`KEY=value` lines:

```ini
BOT_TOKEN=8123456789:AAH...      ✅
export BOT_TOKEN=8123...          ❌ 'export' becomes part of the name
BOT_TOKEN="8123..."               ⚠️  quotes are usually stripped, but avoid them
```

If the bot works with `./run.sh` but fails under systemd, this is the first thing to
check.

### If it won't start

```bash
sudo systemctl status tg-footer-bot -l      # the error summary
sudo journalctl -u tg-footer-bot -n 50      # the full traceback
```

| Message | Cause |
|---|---|
| `status=203/EXEC` | Bad `ExecStart` path — the venv Python doesn't exist there. Verify with `ls -l /home/youruser/telegram-footer-bot/.venv/bin/python`. |
| `status=200/CHDIR` | `WorkingDirectory` doesn't exist — typo in the path. |
| `Failed to load environment files` | `.env` missing, unreadable, or contains `export` lines. |
| `ModuleNotFoundError: telegram` | `ExecStart` points at the system Python instead of `.venv/bin/python`. |
| `Unit not found` | You forgot `sudo systemctl daemon-reload` after creating the file. |
| Restarts in a loop | Read the log — usually an invalid token or missing admin rights. |

### Verify it really survives a reboot

```bash
sudo reboot
# reconnect after ~30 s
sudo systemctl status tg-footer-bot
```

Then post in your channel: the footer should appear without you having touched a
terminal.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing happens on new posts | Bot must be a channel **admin**; disable privacy mode in BotFather; check the log. |
| `not enough rights` in the log | Enable **Edit messages of others** for the bot in the channel admin settings. |
| Commands ignored | You're not `OWNER_ID`. Send `/id`, put that number in `.env`, restart. |
| `Command python not found` | Use `python3`, or activate the venv (`source .venv/bin/activate`). |
| `python-telegram-bot is not installed` | Install via the same interpreter: `python3 -m pip install -r requirements.txt`. |
| `externally-managed-environment` error from pip | Use a venv (`./run.sh`), or `pip3 install --user --break-system-packages -r requirements.txt`. |
| `Could not open requirements file` | The project files aren't in this folder. Run `ls` — see "Getting the files onto your server" above. |
| Config file has a custom name | Fine — the scripts auto-detect a single `*.env`. Force it with `ENV_FILE=FirmaNNGLPbot.env ./run.sh`. |
