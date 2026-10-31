from __future__ import annotations

import logging

from telegram import Bot

from ..config import Settings
from ..domain.errors import PublishError
from ..domain.models import Topic

logger = logging.getLogger(__name__)


class TelegramPublisher:
    def __init__(self, bot: Bot, settings: Settings) -> None:
        self._bot = bot
        self._settings = settings

    async def post(self, topic: Topic, text: str) -> int:
        thread_id = self._thread_id(topic)
        logger.debug(
            "Publishing topic=%s chat_id=%s message_thread_id=%s",
            topic.value,
            self._settings.chat_id,
            thread_id,
        )
        message = await self._bot.send_message(
            chat_id=self._settings.chat_id,
            text=text,
            message_thread_id=thread_id,
        )
        return message.message_id

    async def edit(self, topic: Topic, message_id: int, text: str) -> None:
        try:
            await self._bot.edit_message_text(
                chat_id=self._settings.chat_id,
                message_id=message_id,
                text=text,
            )
        except Exception as exc:
            if "message is not modified" in str(exc).lower():
                logger.info(
                    "Telegram edit was already up to date message_id=%s", message_id
                )
                return
            logger.exception(
                "Telegram edit failed chat_id=%s message_id=%s",
                self._settings.chat_id,
                message_id,
            )
            raise PublishError(str(exc)) from exc

    async def delete(self, topic: Topic, message_id: int) -> None:
        logger.debug(
            "Deleting topic=%s chat_id=%s message_id=%s",
            topic.value,
            self._settings.chat_id,
            message_id,
        )
        try:
            await self._bot.delete_message(
                chat_id=self._settings.chat_id,
                message_id=message_id,
            )
        except Exception as exc:
            logger.exception(
                "Telegram delete failed chat_id=%s message_id=%s",
                self._settings.chat_id,
                message_id,
            )
            raise PublishError(str(exc)) from exc

    def _thread_id(self, topic: Topic) -> int | None:
        return {
            Topic.GENERAL: None,
            Topic.UNPAID: self._settings.thread_unpaid,
            Topic.PAID: self._settings.thread_paid,
            Topic.KOK: self._settings.thread_kok,
            Topic.PP: getattr(self._settings, "thread_pp", None),
        }[topic]
