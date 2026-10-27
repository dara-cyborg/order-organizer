import asyncio
from types import SimpleNamespace

from bot.domain.models import Topic
from bot.telegram_layer.adapters import is_general_message, is_topic_creation_reply
from bot.telegram_layer.publisher import TelegramPublisher


def test_general_topic_detection() -> None:
    assert is_general_message(SimpleNamespace(message_thread_id=None))
    assert is_general_message(SimpleNamespace(message_thread_id=1))
    assert not is_general_message(SimpleNamespace(message_thread_id=22))


def test_topic_creation_detection() -> None:
    assert is_topic_creation_reply(SimpleNamespace(forum_topic_created=True))
    assert not is_topic_creation_reply(SimpleNamespace(forum_topic_created=None))


def test_publisher_maps_topics_and_returns_message_id() -> None:
    calls = []

    class FakeBot:
        async def send_message(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(message_id=55)

        async def edit_message_text(self, **kwargs):
            calls.append(kwargs)

        async def delete_message(self, **kwargs):
            calls.append(kwargs)

    settings = SimpleNamespace(
        chat_id=-100,
        thread_unpaid=10,
        thread_paid=20,
        thread_kok=30,
    )
    publisher = TelegramPublisher(FakeBot(), settings)

    assert asyncio.run(publisher.post(Topic.UNPAID, "text")) == 55
    asyncio.run(publisher.edit(Topic.KOK, 55, "edited"))
    asyncio.run(publisher.delete(Topic.UNPAID, 55))
    assert calls == [
        {
            "chat_id": -100,
            "text": "text",
            "message_thread_id": 10,
        },
        {
            "chat_id": -100,
            "message_id": 55,
            "text": "edited",
        },
        {
            "chat_id": -100,
            "message_id": 55,
        },
    ]
