#!/usr/bin/env python3
"""
Telegram Channel Footer Bot
===========================

Automatically appends a footer (signature) you define to every new post
in your channel(s) — text posts and media captions alike.

The footer is managed with commands you send to the bot in a private chat
(only the OWNER_ID may change it) and is stored on disk, so it survives
restarts.

Requires: python-telegram-bot >= 21
"""

from __future__ import annotations

import html
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict

from telegram import LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "state.json"

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
OWNER_ID_RAW = os.environ.get("OWNER_ID", "").strip()
try:
    OWNER_ID = int(OWNER_ID_RAW or "0")
except ValueError:
    OWNER_ID = -1

# Telegram hard limits
MAX_TEXT_LEN = 4096
MAX_CAPTION_LEN = 1024

DEFAULT_STATE: Dict[str, Any] = {
    "footer": "",          # HTML-formatted footer text ("" = disabled)
    "separator": "\n\n",   # inserted between the post and the footer
    "enabled": True,
    # What to do with FORWARDED posts, which Telegram refuses to let bots edit:
    #   "skip"  – leave them alone (default, keeps the "Forwarded from" header)
    #   "copy"  – repost as a copy with the footer, then delete the original
    #             (footer works, but the "Forwarded from" attribution is lost)
    "forward_mode": "skip",
}

logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("footer-bot")


# --------------------------------------------------------------------------- #
# Tiny JSON state store
# --------------------------------------------------------------------------- #

def load_state() -> Dict[str, Any]:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("state file must contain a JSON object")
            return {**DEFAULT_STATE, **data}
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            log.warning("Could not read state file (%s); using defaults.", exc)
    return dict(DEFAULT_STATE)


def save_state(state: Dict[str, Any]) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


STATE: Dict[str, Any] = load_state()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def is_owner(update: Update) -> bool:
    """Fail closed: owner-only commands are disabled until OWNER_ID is configured."""
    user = update.effective_user
    return OWNER_ID != 0 and user is not None and user.id == OWNER_ID


def already_has_footer(body_html: str, footer_html: str) -> bool:
    """Avoid double-appending (e.g. if a post is edited or forwarded back)."""
    if not footer_html:
        return True
    return body_html.rstrip().endswith(footer_html.rstrip())


def build_new_text(body_html: str, footer_html: str, separator: str, limit: int) -> str | None:
    """Return the new HTML body, or None if nothing should change."""
    if already_has_footer(body_html, footer_html):
        return None
    candidate = f"{body_html}{separator}{footer_html}" if body_html else footer_html
    if len(candidate) > limit:
        log.warning("Skipping post: adding the footer would exceed the %d char limit.", limit)
        return None
    return candidate


# --------------------------------------------------------------------------- #
# Forwarded posts: re-send as a copy, because forwards cannot be edited
# --------------------------------------------------------------------------- #

async def repost_forward_with_footer(post, footer: str, separator: str, context) -> None:
    """
    Copy a forwarded post back into the channel with the footer appended, then
    delete the original.

    Trade-off: copy_message strips the "Forwarded from ..." header, so the
    original attribution is lost. That is unavoidable — Telegram simply does not
    let bots edit forwarded messages.
    """
    has_caption_slot = post.text is None and post.effective_attachment is not None
    limit = MAX_CAPTION_LEN if has_caption_slot else MAX_TEXT_LEN

    body = post.text_html if post.text is not None else (post.caption_html or "")
    new_body = build_new_text(body, footer, separator, limit)
    if new_body is None:
        return

    try:
        if has_caption_slot:
            # Media: copy it back with the new caption.
            await context.bot.copy_message(
                chat_id=post.chat_id,
                from_chat_id=post.chat_id,
                message_id=post.message_id,
                caption=new_body,
                parse_mode=ParseMode.HTML,
            )
        elif post.text is not None:
            # Plain text: just send the text plus the footer.
            await context.bot.send_message(
                chat_id=post.chat_id,
                text=new_body,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=False),
            )
        else:
            # Sticker, poll, voice note... nothing to attach a footer to.
            log.info("Forwarded post %s has no text/caption — left as is.", post.message_id)
            return
    except BadRequest as exc:
        log.error("Could not repost forwarded message %s: %s", post.message_id, exc)
        return

    try:
        await post.delete()
    except BadRequest as exc:
        log.warning(
            "Reposted %s with the footer but could not delete the original "
            "(needs 'Delete messages' rights): %s",
            post.message_id, exc,
        )
    log.info("Forwarded post %s reposted with the footer.", post.message_id)


# --------------------------------------------------------------------------- #
# Core: append footer to channel posts
# --------------------------------------------------------------------------- #

async def on_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    post = update.channel_post
    if post is None:
        return

    footer = STATE.get("footer", "")
    if not STATE.get("enabled", True) or not footer:
        return

    separator = STATE.get("separator", "\n\n")

    # ---- Forwarded posts ------------------------------------------------- #
    # Telegram does NOT allow bots to edit a forwarded message: the API answers
    # "Bad Request: message can't be edited". The only way to add a footer is to
    # re-send the content as a *copy* and delete the original.
    is_forward = getattr(post, "forward_origin", None) is not None or (
        getattr(post, "forward_date", None) is not None
    )
    if is_forward:
        mode = STATE.get("forward_mode", "skip")
        if mode != "copy":
            log.info(
                "Post %s is forwarded — skipped (Telegram forbids editing forwards). "
                "Use /forwardmode copy to repost it with the footer instead.",
                post.message_id,
            )
            return
        if post.media_group_id:
            log.warning(
                "Forwarded album item %s was left untouched; albums cannot be "
                "reposted atomically with this bot.",
                post.message_id,
            )
            return
        await repost_forward_with_footer(post, footer, separator, context)
        return

    try:
        # ---- Text post -------------------------------------------------- #
        if post.text is not None:
            new_text = build_new_text(post.text_html, footer, separator, MAX_TEXT_LEN)
            if new_text is None:
                return
            await post.edit_text(
                new_text,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=False),
            )
            log.info("Footer added to text post %s in chat %s", post.message_id, post.chat_id)

        # ---- Media post (photo, video, document, audio, animation, ...) --- #
        elif post.effective_attachment is not None:
            current = post.caption_html or ""
            # Telegram delivers each album item as a separate channel post. Only
            # the member that already has a caption should receive the footer;
            # otherwise every item would become a separately captioned message.
            if post.media_group_id and not current:
                return
            new_caption = build_new_text(current, footer, separator, MAX_CAPTION_LEN)
            if new_caption is None:
                return
            await post.edit_caption(new_caption, parse_mode=ParseMode.HTML)
            log.info("Footer added to caption of post %s in chat %s", post.message_id, post.chat_id)

    except BadRequest as exc:
        msg = str(exc).lower()
        if "message is not modified" in msg:
            return
        if "not enough rights" in msg or "message can't be edited" in msg:
            log.error(
                "Cannot edit post in chat %s: %s — make the bot an admin with "
                "'Edit messages of others' / 'Post messages' rights.",
                post.chat_id, exc,
            )
        else:
            log.error("Failed to edit post %s: %s", post.message_id, exc)
    except Exception:  # noqa: BLE001
        log.exception("Unexpected error while appending the footer")


# --------------------------------------------------------------------------- #
# Commands (private chat with the owner)
# --------------------------------------------------------------------------- #

HELP_TEXT = (
    "<b>Channel Footer Bot</b>\n\n"
    "I append your footer to every new post in your channel.\n\n"
    "<b>Commands</b>\n"
    "/setfooter &lt;text&gt; — set the footer (HTML allowed: "
    "<code>&lt;b&gt;</code>, <code>&lt;i&gt;</code>, <code>&lt;u&gt;</code>, "
    "<code>&lt;a href=\"...\"&gt;</code>, <code>&lt;code&gt;</code>)\n"
    "/getfooter — show the current footer\n"
    "/clearfooter — remove the footer\n"
    "/separator &lt;text&gt; — text between post and footer "
    "(use <code>\\n</code> for a newline, default: two newlines)\n"
    "/forwardmode skip|copy — how to treat forwarded posts\n"
    "/on — enable appending\n"
    "/off — pause appending\n"
    "/status — show current settings\n"
    "/id — show this chat's ID\n\n"
    "<b>Setup</b>: add me to your channel as an administrator with "
    "<i>Post messages</i> and <i>Edit messages</i> permissions."
)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        await update.effective_message.reply_text("Sorry, this bot is private.")
        return
    await update.effective_message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


async def cmd_setfooter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    message = update.effective_message
    # Preserve any formatting the owner typed by taking the HTML of the message
    # and stripping the leading "/setfooter " command.
    raw_html = message.text_html or ""
    parts = raw_html.split(maxsplit=1)
    footer = parts[1].strip() if len(parts) > 1 else ""

    if not footer:
        await message.reply_text(
            "Usage: <code>/setfooter Your signature here</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    STATE["footer"] = footer
    save_state(STATE)
    await message.reply_text(
        f"✅ Footer saved:\n\n{footer}", parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_getfooter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    footer = STATE.get("footer", "")
    if not footer:
        await update.effective_message.reply_text("No footer set yet. Use /setfooter.")
        return
    await update.effective_message.reply_text(
        f"Current footer (rendered):\n\n{footer}\n\n"
        f"Raw:\n<code>{html.escape(footer)}</code>",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_clearfooter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    STATE["footer"] = ""
    save_state(STATE)
    await update.effective_message.reply_text("🗑 Footer cleared.")


async def cmd_separator(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    message = update.effective_message
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.reply_text(
            "Usage: <code>/separator \\n\\n</code> or <code>/separator \\n—\\n</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    STATE["separator"] = parts[1].replace("\\n", "\n")
    save_state(STATE)
    await message.reply_text("✅ Separator updated.")


async def cmd_forwardmode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    message = update.effective_message
    arg = (context.args[0].lower() if context.args else "")

    if arg not in ("skip", "copy"):
        current = STATE.get("forward_mode", "skip")
        await message.reply_text(
            "<b>Forwarded posts</b>\n\n"
            "Telegram does not allow bots to edit a forwarded message, so the "
            "footer cannot simply be appended to it.\n\n"
            "<code>/forwardmode skip</code> — leave forwards untouched "
            "(keeps the “Forwarded from” header)\n"
            "<code>/forwardmode copy</code> — repost as a copy with the footer, "
            "then delete the original (loses the “Forwarded from” header, and "
            "needs <i>Delete messages</i> rights)\n\n"
            f"Current: <b>{current}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    STATE["forward_mode"] = arg
    save_state(STATE)
    if arg == "copy":
        await message.reply_text(
            "✅ Forwards will be reposted as copies with the footer.\n"
            "⚠️ The “Forwarded from” attribution will be lost, and I need "
            "<i>Delete messages</i> permission in the channel.",
            parse_mode=ParseMode.HTML,
        )
    else:
        await message.reply_text("✅ Forwarded posts will be left untouched.")


async def cmd_on(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    STATE["enabled"] = True
    save_state(STATE)
    await update.effective_message.reply_text("▶️ Footer appending enabled.")


async def cmd_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    STATE["enabled"] = False
    save_state(STATE)
    await update.effective_message.reply_text("⏸ Footer appending paused.")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    footer = STATE.get("footer", "") or "(none)"
    sep = STATE.get("separator", "\n\n").replace("\n", "\\n")
    await update.effective_message.reply_text(
        f"<b>Status</b>\n"
        f"Enabled: {'yes' if STATE.get('enabled', True) else 'no'}\n"
        f"Separator: <code>{html.escape(sep)}</code>\n"
        f"Forward mode: {STATE.get('forward_mode', 'skip')}\n"
        f"Footer:\n{footer}",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    user = update.effective_user
    await update.effective_message.reply_text(
        f"Chat ID: <code>{chat.id}</code>\n"
        f"Your user ID: <code>{user.id if user else 'n/a'}</code>",
        parse_mode=ParseMode.HTML,
    )


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Handler error", exc_info=context.error)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit(
            "BOT_TOKEN is not set. Copy .env.example to .env, fill it in, "
            "and run with:  set -a && source .env && set +a && python bot.py"
        )
    if OWNER_ID < 0:
        raise SystemExit("OWNER_ID must be a positive numeric Telegram user ID.")
    if OWNER_ID == 0:
        log.warning("OWNER_ID is not set — owner-only commands are disabled until it is configured.")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler("setfooter", cmd_setfooter))
    app.add_handler(CommandHandler("getfooter", cmd_getfooter))
    app.add_handler(CommandHandler("clearfooter", cmd_clearfooter))
    app.add_handler(CommandHandler("separator", cmd_separator))
    app.add_handler(CommandHandler("forwardmode", cmd_forwardmode))
    app.add_handler(CommandHandler("on", cmd_on))
    app.add_handler(CommandHandler("off", cmd_off))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("id", cmd_id))

    # Only *new* channel posts (not edits — that would loop).
    app.add_handler(MessageHandler(filters.UpdateType.CHANNEL_POST, on_channel_post))

    app.add_error_handler(on_error)

    log.info("Bot started. Press Ctrl+C to stop.")
    # Process queued channel posts after a restart instead of silently discarding them.
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=False)


if __name__ == "__main__":
    main()
