from aiogram import Router, F
from aiogram.types import Message

router = Router()
#Создаёт отдельный маршрутизатор обработчиков

@router.message(F.text == "🏥 О клинике")
async def about_clinic(message: Message):
    await message.answer(
        "🏥 О медицинской клинике UpHp\n\n"
        "Мы - современная многопрофильная "
        "медицинская клиника.\n\n"
        "Наши преимущества:\n"
        "• Квалифицированные специалисты\n"
        "• Современное оборудование\n"
        "• Индивидуальный подход\n"
        "• Удобная онлайн-запись\n\n"
        "Мы заботимся о вашем здоровье <3"
    )


# Контактная информация
@router.message(F.text == "☎️ Контакты")
async def contacts(message: Message):
    await message.answer(
        "☎️ Контактная информация\n\n"
        "📍 Адрес: г. Воронеж, ул. Ленина, 10\n"
        "📞 Телефон: +7 (473) 123-45-67\n"
        "📧 Email: up_hp_clinic@yandex.ru\n\n"
        "🕐 Режим работы:\n"
        "Пн–Пт: 08:00–20:00\n"
        "Сб–Вс: 09:00–18:00"
    )
