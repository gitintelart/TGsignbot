#!/usr/bin/env python3
"""
Pre-flight check for the Channel Footer Bot.

Run this BEFORE `python bot.py` to confirm your configuration is correct:

    set -a && source .env && set +a
    python check_setup.py

It verifies, in order:
  1. BOT_TOKEN is present and well-formed
  2. OWNER_ID is a sensible numeric user ID
  3. Telegram accepts the token (live getMe call)
  4. Privacy mode / group behaviour hints
  5. The bot's admin rights in every channel it can see (optional CHANNEL_ID)

Exit code 0 = ready to run, 1 = something needs fixing.
"""

from __future__ import annotations

import asyncio
import os
import re
import sys

GREEN, RED, YELLOW, DIM, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    GREEN = RED = YELLOW = DIM = RESET = ""

problems: list[str] = []


def ok(msg: str) -> None:
    print(f"{GREEN}  OK {RESET} {msg}")


def fail(msg: str, fix: str) -> None:
    print(f"{RED} FAIL{RESET} {msg}\n{DIM}       → {fix}{RESET}")
    problems.append(msg)


def warn(msg: str, fix: str = "") -> None:
    print(f"{YELLOW} WARN{RESET} {msg}" + (f"\n{DIM}       → {fix}{RESET}" if fix else ""))


async def main() -> int:
    print("\nChecking your configuration...\n")

    # --- 1. BOT_TOKEN present and shaped correctly -------------------------- #
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        fail(
            "BOT_TOKEN is empty or not loaded into this shell.",
            "Run:  set -a && source .env && set +a   (in this same terminal)",
        )
        print()
        return 1

    if token.startswith(("'", '"')) or token.endswith(("'", '"')):
        fail("BOT_TOKEN has quotes around it.", "Remove the quotes in .env — write BOT_TOKEN=123:ABC")
    elif not re.fullmatch(r"\d{6,}:[A-Za-z0-9_-]{30,}", token):
        fail(
            f"BOT_TOKEN doesn't look like a Telegram token (got {len(token)} chars).",
            "Expected  digits:letters  e.g. 8123456789:AAH8xQ... — recopy it from @BotFather.",
        )
    else:
        ok(f"BOT_TOKEN looks well-formed ({len(token)} chars, bot id {token.split(':')[0]}).")

    # --- 2. OWNER_ID -------------------------------------------------------- #
    raw_owner = os.environ.get("OWNER_ID", "").strip()
    if raw_owner in ("", "0"):
        warn(
            "OWNER_ID is not set — owner-only commands are disabled until configured.",
            "Send /id to the bot, then put that number in .env and re-run this check.",
        )
    elif not raw_owner.isdigit():
        fail(
            f"OWNER_ID={raw_owner!r} is not a plain number.",
            "Use your numeric user ID (e.g. 123456789), not @username.",
        )
    elif raw_owner.startswith("-100"):
        fail(
            "OWNER_ID looks like a CHANNEL id, not your user id.",
            "OWNER_ID must be YOUR personal user ID — send /id to the bot in a private chat.",
        )
    else:
        ok(f"OWNER_ID = {raw_owner}")

    if problems:
        print(f"\n{RED}Fix the above before continuing.{RESET}\n")
        return 1

    # --- 3. Live call to Telegram ------------------------------------------- #
    try:
        from telegram import Bot
        from telegram.error import InvalidToken, NetworkError, TelegramError
    except ImportError:
        in_venv = sys.prefix != sys.base_prefix
        print(f"{RED} FAIL{RESET} python-telegram-bot is not installed for THIS interpreter.\n")
        print(f"{DIM}       Running as : {sys.executable}")
        print(f"       Virtualenv : {'yes — ' + sys.prefix if in_venv else 'NO (system Python)'}{RESET}\n")
        print("       Install it with the exact same interpreter:\n")
        print(f"{YELLOW}           {sys.executable} -m pip install -r requirements.txt{RESET}\n")
        if not in_venv:
            print(f"{DIM}       You are NOT in a virtualenv. If you created one, activate it first:")
            print("           source .venv/bin/activate")
            print("       ...or simply let the launcher handle everything:")
            print(f"           ./run.sh{RESET}\n")
        else:
            print(f"{DIM}       You ARE in a virtualenv but the package is missing there — the")
            print(f"       command above installs it into {sys.prefix}.{RESET}\n")
        problems.append("dependency missing")
        return 1

    bot = Bot(token)
    try:
        async with bot:
            me = await bot.get_me()
            ok(f"Telegram accepted the token — bot is @{me.username} ({me.first_name}).")

            if me.can_read_all_group_messages:
                ok("Privacy mode is disabled (recommended).")
            else:
                warn(
                    "Privacy mode is ENABLED.",
                    "BotFather → /setprivacy → your bot → Disable, then remove and re-add "
                    "the bot to the channel.",
                )

            # --- 4. Optional channel rights check ---------------------------- #
            channel = os.environ.get("CHANNEL_ID", "").strip()
            if channel:
                try:
                    target = int(channel) if channel.lstrip("-").isdigit() else channel
                    chat = await bot.get_chat(target)
                    member = await bot.get_chat_member(target, me.id)
                    title = chat.title or str(target)
                    if member.status != "administrator":
                        fail(
                            f"Bot is not an admin in '{title}' (status: {member.status}).",
                            "Channel → Administrators → Add Admin → your bot.",
                        )
                    else:
                        ok(f"Bot is an administrator in '{title}'.")
                        if getattr(member, "can_post_messages", False):
                            ok("  Permission 'Post messages': granted.")
                        else:
                            warn("  Permission 'Post messages': missing.")
                        if getattr(member, "can_edit_messages", False):
                            ok("  Permission 'Edit messages of others': granted.")
                        else:
                            fail(
                                "  Permission 'Edit messages of others': MISSING.",
                                "Required — the bot edits your post to append the footer.",
                            )
                except TelegramError as exc:
                    fail(
                        f"Could not inspect channel {channel}: {exc}",
                        "Check CHANNEL_ID (numeric -100... or @publicname) and that the bot was added.",
                    )
            else:
                print(
                    f"{DIM}  ..   CHANNEL_ID not set — skipping the channel permission check.\n"
                    f"       Optional: add CHANNEL_ID=-100123456789 to .env to test it.{RESET}"
                )

    except InvalidToken:
        fail("Telegram rejected the token (401 Unauthorized).",
             "The token is wrong or was revoked. Get a fresh one: @BotFather → /mybots → API Token.")
    except NetworkError as exc:
        fail(f"Could not reach Telegram: {exc}",
             "Check internet/DNS on this machine, or whether a firewall blocks api.telegram.org.")
    except TelegramError as exc:
        fail(f"Telegram error: {exc}", "See the message above.")

    print()
    if problems:
        print(f"{RED}✗ {len(problems)} problem(s) found — fix them, then re-run this check.{RESET}\n")
        return 1
    print(f"{GREEN}✓ All good. Start the bot with:  python bot.py{RESET}\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
