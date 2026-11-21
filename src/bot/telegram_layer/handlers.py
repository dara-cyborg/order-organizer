from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ContextTypes

from ..domain.dates import parse_total_arg
from ..domain.errors import DomainError
from ..domain.models import Actor, MessageRef
from ..formatting import messages
from ..services.order_service import OrderService
from .adapters import is_general_message, is_topic_creation_reply, to_incoming

logger = logging.getLogger(__name__)


def build_handlers(service: OrderService, settings) -> dict[str, object]:
    return {"service": service, "settings": settings}


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or message.from_user is None or message.from_user.is_bot:
        return
    if not is_general_message(message):
        return
    await context.bot_data["service"].register_message(to_incoming(message))


async def on_edited_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await on_text(update, context)


async def on_paid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _run_command(update, context, "paid")


async def on_kok(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _run_command(update, context, "kok")


async def on_pp(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or message.from_user is None:
        return
    settings = context.bot_data["settings"]
    if (
        settings.allowed_user_ids
        and message.from_user.id not in settings.allowed_user_ids
    ):
        await message.reply_text(messages.error_not_authorized())
        return
    if not settings.pp_enabled:
        await message.reply_text(messages.error_pp_disabled())
        return
    reply = message.reply_to_message
    if reply is None or is_topic_creation_reply(reply):
        await message.reply_text(messages.error_no_reply())
        return
    actor = Actor(message.from_user.id, message.from_user.full_name)
    ref = MessageRef(reply.chat_id, reply.message_id)
    try:
        results = await context.bot_data["service"].add_to_pp(ref, actor, message.date)
    except DomainError as exc:
        await message.reply_text(_error_text(exc))
        return
    if results and all(not added for _, added in results):
        await message.reply_text(messages.pp_already())


async def on_luy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or message.from_user is None:
        return
    settings = context.bot_data["settings"]
    if (
        settings.allowed_user_ids
        and message.from_user.id not in settings.allowed_user_ids
    ):
        await message.reply_text(messages.error_not_authorized())
        return
    if not is_general_message(message):
        await message.reply_text(messages.error_luy_general())
        return
    reply = message.reply_to_message
    if reply is None or is_topic_creation_reply(reply):
        await message.reply_text(messages.error_no_reply())
        return
    ref = MessageRef(reply.chat_id, reply.message_id)
    try:
        summary = context.bot_data["service"].sum_from_message(ref)
    except DomainError as exc:
        await message.reply_text(_error_text(exc))
        return
    await message.reply_text(
        messages.luy_report(summary),
        message_thread_id=message.message_thread_id,
    )


async def on_total(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or message.from_user is None:
        return
    settings = context.bot_data["settings"]
    allowed = settings.total_allowed_user_ids or settings.allowed_user_ids
    if allowed and message.from_user.id not in allowed:
        await message.reply_text(messages.error_not_authorized())
        return
    today_local = message.date.astimezone(ZoneInfo(settings.timezone)).date()
    try:
        day = parse_total_arg(context.args[0] if context.args else None, today_local)
    except DomainError:
        await message.reply_text(messages.error_bad_date())
        return
    summary = context.bot_data["report_service"].daily_total(day)
    await message.reply_text(
        messages.total_report(summary, day, settings.date_format),
        message_thread_id=message.message_thread_id,
    )


async def _run_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE, command: str
) -> None:
    message = update.effective_message
    if message is None or message.from_user is None:
        return
    settings = context.bot_data["settings"]
    if (
        settings.allowed_user_ids
        and message.from_user.id not in settings.allowed_user_ids
    ):
        await message.reply_text(messages.error_not_authorized())
        return
    reply = message.reply_to_message
    if reply is None or is_topic_creation_reply(reply):
        await message.reply_text(messages.error_no_reply())
        return
    actor = Actor(message.from_user.id, message.from_user.full_name)
    ref = MessageRef(reply.chat_id, reply.message_id)
    try:
        if command == "paid":
            await context.bot_data["service"].mark_paid(ref, actor, message.date)
        else:
            raw = " ".join(context.args).strip() if context.args else None
            await context.bot_data["service"].mark_kok(ref, raw, actor, message.date)
    except DomainError as exc:
        await message.reply_text(_error_text(exc))


def _error_text(error: DomainError) -> str:
    name = type(error).__name__
    return {
        "NoOrderFound": messages.error_not_found(),
        "AlreadyPaid": messages.error_already_paid(),
        "InvalidAmount": messages.error_bad_amount(),
        "PrepaidExceedsTotal": messages.error_prepaid_too_big(),
        "NotAuthorized": messages.error_not_authorized(),
    }.get(name, str(error))


async def topic_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    member = await context.bot.get_chat_member(message.chat_id, user.id)
    if member.status not in {"administrator", "creator"}:
        return
    await message.reply_text(
        f"chat_id={message.chat_id}\nmessage_thread_id={message.message_thread_id}"
    )


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled Telegram update", exc_info=context.error)
