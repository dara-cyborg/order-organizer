from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
)

from .config import load_settings
from .formatting.messages import ConfiguredMessageFormatter
from .services.order_service import OrderPolicy, OrderService
from .services.report_service import ReportService
from .storage.sqlite_repo import SQLiteOrderRepository
from .telegram_layer.handlers import (
    on_edited_text,
    on_error,
    on_kok,
    on_luy,
    on_paid,
    on_pp,
    on_text,
    on_total,
    topic_id,
)
from .telegram_layer.publisher import TelegramPublisher


def build_application() -> Application:
    settings = load_settings()
    logging.basicConfig(level=settings.log_level)
    logging.getLogger(__name__).info(
        "Configured topic threads: unpaid=%s paid=%s kok=%s",
        settings.thread_unpaid,
        settings.thread_paid,
        settings.thread_kok,
    )
    application = Application.builder().token(settings.bot_token).build()
    repo = SQLiteOrderRepository(settings.db_path)
    publisher = TelegramPublisher(application.bot, settings)
    formatter = ConfiguredMessageFormatter(settings)
    policy = OrderPolicy(
        settings.delete_unpaid_on_move,
        settings.delete_kok_on_paid,
        settings.settle_kok_by_name,
        settings.on_delete_fail,
        settings.pp_enabled,
    )
    service = OrderService(repo, publisher, formatter, policy)
    report_service = ReportService(repo, ZoneInfo(settings.timezone))
    application.bot_data["service"] = service
    application.bot_data["settings"] = settings
    application.bot_data["report_service"] = report_service
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(
        MessageHandler(filters.UpdateType.EDITED_MESSAGE & filters.TEXT, on_edited_text)
    )
    application.add_handler(CommandHandler("paid", on_paid))
    application.add_handler(CommandHandler("kok", on_kok))
    application.add_handler(CommandHandler("pp", on_pp))
    application.add_handler(CommandHandler("luy", on_luy))
    application.add_handler(CommandHandler("total", on_total))
    application.add_handler(CommandHandler("topicid", topic_id))
    application.add_error_handler(on_error)
    return application


def main() -> None:
    build_application().run_polling()


if __name__ == "__main__":
    main()
