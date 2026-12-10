import asyncio
import os
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from dotenv import load_dotenv
from keyboards import main_menu
from handlers import information, catalog, registration, appointment, admin
from database import init_db
from patient_db import migrate_patients
from booking_db import migrate_booking_prices, migrate_service_access
from schedule_generator import generate_schedule
from reminders import init_reminders, reminder_loop
from contextlib import suppress
from safety_layer import configure_logging, handle_error, unknown_callback, unknown_message
from aiogram import F

load_dotenv()
configure_logging()
TOKEN = os.getenv('BOT_TOKEN')
bot = Bot(token=TOKEN)
dp = Dispatcher()
dp.message.filter(F.chat.type == "private")
dp.callback_query.filter(F.message.chat.type == "private")
dp.errors.register(handle_error)
for router in (admin.router, registration.router, appointment.router, information.router, catalog.router):
    dp.include_router(router)

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer('<b>Добро пожаловать в UpHp!</b>\n\nВиртуальная регистратура медицинской клиники.\n\nЗдесь вы можете записаться на приём, ознакомиться со специалистами и услугами, а также управлять своими записями.\n\nВыберите необходимый раздел.', reply_markup=main_menu, parse_mode="HTML")

@dp.message(F.text.in_({"📋 Мои записи", "👤 Личный кабинет", "🏠 Главное меню", "📅 Записаться на приём", "📅 Записаться ещё"}))
async def patient_navigation(message: Message, state: FSMContext):
    #переход в другой раздел завершает предыдущий диалог
    await state.clear()
    if message.text == "📋 Мои записи":
        await appointment.my_appointments(message)
    elif message.text == "👤 Личный кабинет":
        await registration.personal_account(message, state)
    elif message.text == "🏠 Главное меню":
        await message.answer("Выберите раздел меню:", reply_markup=main_menu)
    else:
        await appointment.start_appointment(message, state)


async def main():
    fallback_router = Router(name="fallback")
    fallback_router.callback_query.register(unknown_callback)
    fallback_router.message.register(unknown_message)
    dp.include_router(fallback_router)
    init_db()
    migrate_patients()
    migrate_booking_prices()
    migrate_service_access()
    generate_schedule()
    print('Бот UpHp запущен!')
    init_reminders()
    task = asyncio.create_task(reminder_loop(bot))
    try:
        await dp.start_polling(bot, close_bot_session=False)
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await bot.session.close()

if __name__ == '__main__':
    asyncio.run(main())
