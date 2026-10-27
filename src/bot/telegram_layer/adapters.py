from __future__ import annotations

from datetime import datetime, timezone

from telegram import Message

from ..domain.models import Actor, IncomingMessage, MessageRef


def to_incoming(message: Message) -> IncomingMessage:
    if message.from_user is None:
        raise ValueError("Telegram message has no author")
    sent_at = message.date
    if sent_at.tzinfo is None:
        sent_at = sent_at.replace(tzinfo=timezone.utc)
    return IncomingMessage(
        ref=MessageRef(message.chat_id, message.message_id),
        text=message.text or "",
        sent_at=sent_at,
        author=Actor(message.from_user.id, message.from_user.full_name),
    )


def is_general_message(message: Message) -> bool:
    return message.message_thread_id in (None, 1)


def is_topic_creation_reply(message: Message) -> bool:
    return bool(message.forum_topic_created)
