import re
from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from states import Registration, ProfileEdit
from keyboards import main_menu, cancel_menu
from patient_db import get_profile, register_patient, update_profile

router = Router()
router.message.filter(F.chat.type == 'private')


def keyboard(*rows):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in row] for row in rows], resize_keyboard=True)


profile_menu = keyboard(('✏️ Изменить ФИО',), ('📱 Изменить номер телефона',), ('👤 Изменить пол',), ('📋 Мои записи', '🏠 Главное меню'))
gender_menu = keyboard(('👨 Мужской', '👩 Женский'), ('❌ Отмена',))
genders = {'👨 Мужской': 'male', '👩 Женский': 'female'}


def valid_name(text):
    value = ' '.join((text or '').split())
    return value if len(value) <= 150 and re.fullmatch(r'[А-Яа-яЁёA-Za-z-]+(?:\s+[А-Яа-яЁёA-Za-z-]+){1,2}', value) else None


def valid_phone(text):
    value = re.sub(r'[\s()-]', '', text or '')
    if not re.fullmatch(r'(?:\+7|8)[0-9]{10}', value):
        return None
    return '+7' + value[1:] if value.startswith('8') else value


async def show_profile(message):
    profile = get_profile(message.from_user.id)
    if not profile:
        await message.answer('Сначала зарегистрируйтесь через личный кабинет.', reply_markup=main_menu)
        return
    pid, name, phone, gender = profile
    label = {'male': 'Мужской', 'female': 'Женский'}.get(gender, 'Не указан')
    await message.answer(f'👤 Ваш личный кабинет\n\nНомер пациента: {pid}\nФИО: {name}\nТелефон: {phone}\nПол: {label}\nСтатус: зарегистрирован', reply_markup=profile_menu)


@router.message(StateFilter(None), F.text == '👤 Личный кабинет')
async def personal_account(message: Message, state: FSMContext):
    profile = get_profile(message.from_user.id)
    if profile:
        if not profile[3]:
            await state.set_state(ProfileEdit.gender)
            await message.answer('Дополните личные данные: укажите пол.', reply_markup=gender_menu)
        else:
            await show_profile(message)
        return
    await state.set_state(Registration.full_name)
    await message.answer('👤 Регистрация пациента\n\nВведите ФИО полностью:', reply_markup=cancel_menu)


@router.message(StateFilter(Registration.full_name, Registration.phone, Registration.gender, ProfileEdit.full_name, ProfileEdit.phone, ProfileEdit.gender), F.text.in_({'❌ Отмена', '/start'}))
async def cancel_edit(message: Message, state: FSMContext):
    await state.clear()
    await message.answer('Действие отменено.', reply_markup=main_menu)


@router.message(Registration.full_name)
async def process_full_name(message: Message, state: FSMContext):
    name = valid_name(message.text)
    if not name:
        await message.answer('Введите корректные фамилию, имя и отчество (при наличии).')
        return
    await state.update_data(full_name=name)
    await state.set_state(Registration.phone)
    await message.answer('Введите номер телефона, например +79991234567.')


@router.message(Registration.phone)
async def process_phone(message: Message, state: FSMContext):
    phone = valid_phone(message.text)
    if not phone:
        await message.answer('Некорректный номер телефона. Попробуйте ещё раз.')
        return
    await state.update_data(phone=phone)
    await state.set_state(Registration.gender)
    await message.answer('Укажите ваш пол:', reply_markup=gender_menu)


@router.message(Registration.gender)
async def process_gender(message: Message, state: FSMContext):
    gender = genders.get(message.text)
    if not gender:
        await message.answer('Выберите один из вариантов на клавиатуре.')
        return
    data = await state.get_data()
    register_patient(message.from_user.id, data['full_name'], data['phone'], gender)
    await state.clear()
    await message.answer('✅ Регистрация успешно завершена!')
    await show_profile(message)


@router.message(StateFilter(None), F.text.in_({'✏️ Изменить ФИО', '📱 Изменить номер телефона', '👤 Изменить пол'}))
async def edit_start(message: Message, state: FSMContext):
    if not get_profile(message.from_user.id):
        await message.answer('Сначала зарегистрируйтесь.', reply_markup=main_menu)
        return
    field, prompt = {'✏️ Изменить ФИО': ('full_name', 'Введите новое ФИО:'), '📱 Изменить номер телефона': ('phone', 'Введите новый номер телефона:'), '👤 Изменить пол': ('gender', 'Укажите пол:')}[message.text]
    await state.set_state(getattr(ProfileEdit, field))
    await message.answer(prompt, reply_markup=gender_menu if field == 'gender' else cancel_menu)


@router.message(StateFilter(ProfileEdit.full_name, ProfileEdit.phone, ProfileEdit.gender))
async def edit_value(message: Message, state: FSMContext):
    field = (await state.get_state()).split(':')[-1]
    value = {'full_name': valid_name, 'phone': valid_phone, 'gender': genders.get}[field](message.text)
    if not value:
        await message.answer('Некорректное значение. Попробуйте ещё раз.')
        return
    update_profile(message.from_user.id, field, value)
    await state.clear()
    await message.answer('✅ Личные данные обновлены.')
    await show_profile(message)
