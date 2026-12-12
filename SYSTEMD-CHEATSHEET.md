# systemd cheat sheet — Channel Footer Bot

Service name: **`tg-footer-bot`**
Unit file: `/etc/systemd/system/tg-footer-bot.service`

Every command below assumes `sudo`. If you are logged in as `root`, drop the `sudo`.

> Tip: `tg-footer-bot` and `tg-footer-bot.service` mean the same thing to systemd —
> the `.service` suffix is optional.

---

## The 5 you'll actually use

```bash
sudo systemctl status  tg-footer-bot     # is it alive?
sudo systemctl restart tg-footer-bot     # apply changes to bot.py or your .env
sudo journalctl -u tg-footer-bot -f      # watch live logs (Ctrl+C to quit)
sudo systemctl stop    tg-footer-bot     # pause the bot
sudo systemctl start   tg-footer-bot     # start it again
```

---

## Install / remove

| Goal | Command |
|---|---|
| Install as a service (does everything) | `sudo ./install-service.sh` |
| Install with a custom config name | `sudo ENV_FILE=FirmaNNGLPbot.env ./install-service.sh` |
| Remove the service completely | `sudo ./install-service.sh --uninstall` |
| Re-read unit files after editing one by hand | `sudo systemctl daemon-reload` |

---

## Start, stop, restart

| Goal | Command | Notes |
|---|---|---|
| Start now | `sudo systemctl start tg-footer-bot` | Doesn't affect boot behaviour. |
| Stop now | `sudo systemctl stop tg-footer-bot` | Will still come back after a reboot if enabled. |
| Restart | `sudo systemctl restart tg-footer-bot` | **Use after editing `bot.py` or your `.env`.** |
| Reload config only | `sudo systemctl reload-or-restart tg-footer-bot` | This bot has no reload handler, so it just restarts. |

Changing the footer with `/setfooter` in Telegram needs **no restart** — it takes
effect immediately.

---

## Boot behaviour (enable vs start)

These are independent, and mixing them up is the most common confusion:

- **`start`/`stop`** = right now, this session
- **`enable`/`disable`** = whether it comes up automatically at boot

| Goal | Command |
|---|---|
| Start at boot from now on | `sudo systemctl enable tg-footer-bot` |
| Start at boot **and** right now | `sudo systemctl enable --now tg-footer-bot` |
| Don't start at boot (leave running) | `sudo systemctl disable tg-footer-bot` |
| Don't start at boot **and** stop now | `sudo systemctl disable --now tg-footer-bot` |
| Is it enabled? | `systemctl is-enabled tg-footer-bot` |
| Is it running? | `systemctl is-active tg-footer-bot` |

---

## Checking state

```bash
sudo systemctl status tg-footer-bot
```

Reading the output:

```
● tg-footer-bot.service - Telegram Channel Footer Bot
     Loaded: loaded (/etc/systemd/system/tg-footer-bot.service; enabled; ...)
     Active: active (running) since Sat 2026-07-26 18:30:11 CEST; 2h 5min ago
   Main PID: 1234 (python)
```

| Field | What to look for |
|---|---|
| `Loaded: ... enabled` | It will start at boot. `disabled` means it won't. |
| `Active: active (running)` | Healthy. |
| `Active: inactive (dead)` | Stopped — start it. |
| `Active: failed` | It crashed; read the log. |
| `Active: activating (auto-restart)` | Crash-looping; read the log. |
| `since ... ago` | If this keeps resetting to seconds, it's restarting in a loop. |

Machine-readable one-liners (useful in scripts):

```bash
systemctl is-active  tg-footer-bot     # active / inactive / failed
systemctl is-enabled tg-footer-bot     # enabled / disabled
systemctl is-failed  tg-footer-bot     # failed / active
```

---

## Logs (journalctl)

| Goal | Command |
|---|---|
| Follow live | `sudo journalctl -u tg-footer-bot -f` |
| Last 50 lines | `sudo journalctl -u tg-footer-bot -n 50 --no-pager` |
| Since today | `sudo journalctl -u tg-footer-bot --since today` |
| Last hour | `sudo journalctl -u tg-footer-bot --since "1 hour ago"` |
| A time window | `sudo journalctl -u tg-footer-bot --since "2026-07-26 09:00" --until "2026-07-26 12:00"` |
| Errors only | `sudo journalctl -u tg-footer-bot -p err` |
| Since last boot | `sudo journalctl -u tg-footer-bot -b` |
| Search the text | `sudo journalctl -u tg-footer-bot \| grep "Footer added"` |
| Export to a file | `sudo journalctl -u tg-footer-bot --no-pager > bot.log` |

What healthy logs look like — after posting in your channel you should see:

```
Footer added to text post 42 in chat -1001234567890
```

Journal size is capped by the system, but if you ever want to reclaim space:

```bash
sudo journalctl --vacuum-time=7d      # keep only the last 7 days
```

---

## Editing the service itself

```bash
sudo systemctl edit --full tg-footer-bot    # opens the unit in an editor
sudo systemctl daemon-reload                # ALWAYS after editing
sudo systemctl restart tg-footer-bot
```

Or view it without editing:

```bash
systemctl cat tg-footer-bot
```

**Forgetting `daemon-reload` is the #1 systemd mistake** — your edit is simply
ignored until you run it.

---

## Typical workflows

**Changed the bot's code:**
```bash
sudo systemctl restart tg-footer-bot
sudo journalctl -u tg-footer-bot -n 20 --no-pager
```

**Changed the token in your `.env`:**
```bash
sudo systemctl restart tg-footer-bot        # EnvironmentFile is re-read on restart
```

**Bot seems dead:**
```bash
sudo systemctl status tg-footer-bot -l
sudo journalctl -u tg-footer-bot -n 50 --no-pager
```

**Going on holiday / pausing the channel:**
```bash
sudo systemctl disable --now tg-footer-bot  # off, and stays off after reboot
# later:
sudo systemctl enable --now tg-footer-bot
```
(Or leave it running and just send `/off` to the bot in Telegram.)

**Confirm it survives a reboot:**
```bash
sudo reboot
# wait ~30 s, reconnect, then:
systemctl is-active tg-footer-bot     # should print: active
```

---

## Troubleshooting quick table

| Symptom | Command / fix |
|---|---|
| `Unit tg-footer-bot.service could not be found` | Not installed yet, or you skipped `daemon-reload`. Run `sudo ./install-service.sh`. |
| `Failed to start` / `status=203/EXEC` | Wrong `ExecStart` path. Check `ls -l .venv/bin/python`. |
| `status=200/CHDIR` | `WorkingDirectory` doesn't exist — fix the path in the unit. |
| `Failed to load environment files` | Config file missing/unreadable, or contains `export` lines (systemd forbids them). |
| `ModuleNotFoundError: telegram` | `ExecStart` uses system Python; point it at `.venv/bin/python`. |
| Restart loop every 5 s | `journalctl -u tg-footer-bot -n 50` — usually a bad token or missing channel admin rights. |
| `start request repeated too quickly` | It hit the restart limit. Fix the underlying error, then `sudo systemctl reset-failed tg-footer-bot && sudo systemctl start tg-footer-bot`. |
| Works with `./run.sh` but not as a service | Almost always the config file: `export` lines, quotes, or a wrong `EnvironmentFile=` path. |

---

## Handy extras

```bash
# See all failed services on the machine
systemctl --failed

# Resource usage of the bot
systemctl status tg-footer-bot | grep -E "Memory|CPU|Tasks"

# Full property dump (for debugging)
systemctl show tg-footer-bot | less

# Which config file did the service load?
systemctl show tg-footer-bot -p EnvironmentFiles
```
