
from aiogram import Router, F
from aiogram.types import Message

from database import get_doctors, get_services

router = Router()


# Каталог врачей
@router.message(F.text == "👨‍⚕️ Наши врачи")
async def show_doctors(message: Message):
    doctors = get_doctors()

    if not doctors:
        await message.answer("Список врачей пока пуст.")
        return

    text = "👨‍⚕️ Специалисты клиники UpHp\n\n"

    for full_name, specialization, experience in doctors:
        text += (
            f"👤 {full_name}\n"
            f"Специализация: {specialization}\n"
            f"Стаж работы: {experience} лет\n\n"
        )

    await message.answer(text)


# Каталог медицинских услуг
@router.message(F.text == "💳 Услуги и цены")
async def show_services(message: Message):
    services = get_services()

    if not services:
        await message.answer("Список услуг пока пуст.")
        return

    text = "💳 Медицинские услуги UpHp\n\n"

    for name, description, price, duration in services:
        text += (
            f"🩺 {name}\n"
            f"Описание: {description}\n"
            f"Стоимость: {price} ₽\n"
            f"Длительность: {duration} мин.\n\n"
        )

    await message.answer(text)
