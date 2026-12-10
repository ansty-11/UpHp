from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime

# Главное меню
main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="📅 Записаться на приём")
        ],
        [
            KeyboardButton(text="👨‍⚕️ Наши врачи"),
            KeyboardButton(text="💳 Услуги и цены")
        ],
        [
            KeyboardButton(text="📋 Мои записи"),
            KeyboardButton(text="👤 Личный кабинет")
        ],
        [
            KeyboardButton(text="🏥 О клинике"),
            KeyboardButton(text="☎️ Контакты")
        ]
    ],
    resize_keyboard=True,
    input_field_placeholder="Выберите раздел меню"
)


# Клавиатура отмены действия
cancel_menu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="❌ Отмена")
        ]
    ],
    resize_keyboard=True
)

# Клавиатура выбора врача
def doctors_keyboard(doctors):
    builder = InlineKeyboardBuilder()

    for doctor in doctors:
        doctor_id, full_name, specialization, \
            service_id, service_name, price = doctor

        builder.button(
            text=f"{specialization} — {price} ₽",
            callback_data=f"doctor:{doctor_id}:{service_id}"
        )

    builder.button(
        text="❌ Отмена",
        callback_data="appointment:cancel"
    )

    builder.adjust(1)

    return builder.as_markup()


# Клавиатура выбора даты
def dates_keyboard(dates):
    builder = InlineKeyboardBuilder()

    weekdays = [
        "Пн", "Вт", "Ср", "Чт",
        "Пт", "Сб", "Вс"
    ]

    for (date,) in dates:
        date_object = datetime.strptime(
            date, "%Y-%m-%d"
        )

        weekday = weekdays[date_object.weekday()]

        formatted_date = date_object.strftime("%d.%m")

        builder.button(
            text=f"{formatted_date} ({weekday})",
            callback_data=f"date:{date}"
        )

    builder.adjust(3)

    builder.row(
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="appointment:cancel"
        )
    )

    return builder.as_markup()


# Клавиатура выбора времени
def times_keyboard(times):
    builder = InlineKeyboardBuilder()

    for schedule_id, time in times:
        builder.button(
            text=time,
            callback_data=f"time:{schedule_id}"
        )

    builder.adjust(4)

    builder.row(
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="appointment:cancel"
        )
    )

    return builder.as_markup()

def confirmation_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='✅ Подтвердить запись', callback_data='appointment:confirm')],
        [InlineKeyboardButton(text='❌ Отмена', callback_data='appointment:cancel')]
    ])

booking_success_menu = ReplyKeyboardMarkup(keyboard=[
    [KeyboardButton(text='📅 Записаться ещё')],
    [KeyboardButton(text='📋 Мои записи'), KeyboardButton(text='🏠 Главное меню')]
], resize_keyboard=True)
