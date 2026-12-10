import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from aiogram.types import ErrorEvent, CallbackQuery, Message
from aiogram.exceptions import TelegramBadRequest

logger = logging.getLogger('uphp')


def configure_logging():
    # Не записываем текст сообщений, токен, телефон или ФИО.
    logger.setLevel(logging.WARNING)
    logger.propagate = False
    if not logger.handlers:
        handler = RotatingFileHandler(Path(__file__).parent / 'uphp.log', maxBytes=500_000, backupCount=2, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        logger.addHandler(handler)


async def handle_error(event: ErrorEvent):
    exc = event.exception
    logger.error('Ошибка обработки обновления: %s', type(exc).__name__)
    callback = event.update.callback_query
    message = event.update.message
    try:
        if callback:
            if isinstance(exc, TelegramBadRequest) and 'message is not modified' in str(exc).lower():
                await callback.answer()
            else:
                await callback.answer('Не удалось выполнить действие. Откройте раздел заново.', show_alert=True)
        elif message and message.chat.type == 'private':
            await message.answer('Не удалось выполнить действие. Попробуйте снова или отправьте /start.')
    except Exception as notification_error:
        logger.warning('Ошибка уведомления: %s', type(notification_error).__name__)
    return True


async def unknown_callback(callback: CallbackQuery):
    await callback.answer('Кнопка больше не актуальна. Откройте раздел заново.', show_alert=True)


async def unknown_message(message: Message):
    await message.answer('Не удалось распознать действие. Выберите раздел меню или отправьте /start.')
