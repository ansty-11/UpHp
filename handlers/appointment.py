from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo
from states import Appointment
from keyboards import main_menu, booking_success_menu
from database import get_patient, get_available_dates, get_available_times, cancel_patient_appointment
from booking_db import services_for_booking, doctors_for_service, book, patient_records
from schedule_generator import generate_schedule
from patient_db import get_profile

router = Router()


def menu(items, width=1, back=True):
    b=InlineKeyboardBuilder()
    for label, value in items:
        b.button(text=label, callback_data=value)
    b.adjust(width)
    if back: b.row(InlineKeyboardButton(text='🔙 Назад',callback_data='bk:back'))
    b.row(InlineKeyboardButton(text='❌ Отмена',callback_data='bk:cancel'))
    return b.as_markup()


async def screen(state, step, message, edit=False):
    d=await state.get_data()
    if step=='service':
        text='<b>Запись на приём · 1/5</b>\n\nВыберите медицинскую услугу:'
        kb=menu([(f'{n} — {p} ₽',f'bk:s:{i}') for i,n,p in services_for_booking(d['telegram_id'])],back=False)
    elif step=='doctor':
        text=f"<b>Запись на приём · 2/5</b>\n\n{escape(d['service_name'])}\n\nВыберите врача:"
        kb=menu([(f'{n} · стаж {e} лет',f'bk:d:{i}') for i,n,s,e,_,_ in doctors_for_service(d['service_id'])])
    elif step=='date':
        text=f"<b>Запись на приём · 3/5</b>\n\n{escape(d['doctor_name'])}\nВыберите дату:"
        kb=menu([(datetime.strptime(v,'%Y-%m-%d').strftime('%d.%m.%Y'),f'bk:a:{v}') for (v,) in get_available_dates(d['doctor_id'])],3)
    elif step=='time':
        text=f"<b>Запись на приём · 4/5</b>\n\n{escape(d['doctor_name'])}\n{format_date(d['selected_date'])}\nВыберите время (МСК):"
        kb=menu([(t,f'bk:t:{i}') for i,t in get_available_times(d['doctor_id'],d['selected_date'])],4)
    else:
        text='<b>Запись на приём · 5/5</b>\n\nПроверьте данные записи\n\n'+details(d)
        kb=menu([('✅ Подтвердить запись','bk:confirm')])
    await state.set_state(getattr(Appointment,step))
    if edit: await message.edit_text(text,reply_markup=kb,parse_mode="HTML")
    else:
        sent=await message.answer(text,reply_markup=kb,parse_mode="HTML")
        await state.update_data(booking_message=sent.message_id)


def format_date(value):
    return datetime.fromisoformat(value).strftime('%d.%m.%Y')


def details(d):
    price = f"{d['price']:,}".replace(',', ' ')
    return (f"Специалист: <b>{escape(d['doctor_name'])}</b>\n"
            f"Услуга: {escape(d['service_name'])}\n\n"
            f"Дата: <b>{format_date(d['selected_date'])}</b>\n"
            f"Время: <b>{escape(d['selected_time'])} МСК</b>\n\n"
            f"Стоимость: <b>{price} ₽</b>")


@router.message(StateFilter(None), F.text.in_({'📅 Записаться на приём','📅 Записаться ещё'}))
async def start_appointment(message: Message,state: FSMContext):
    if message.chat.type!='private': return
    if not get_patient(message.from_user.id):
        await message.answer('Сначала зарегистрируйтесь в разделе «👤 Личный кабинет».')
        return
    if get_profile(message.from_user.id)[3] not in ('male','female'):
        await message.answer('Укажите пол в разделе «👤 Личный кабинет».')
        return
    generate_schedule()
    if not services_for_booking(message.from_user.id):
        await message.answer('В данный момент запись недоступна.')
        return
    await state.clear()
    await state.update_data(telegram_id=message.from_user.id)
    await screen(state,'service',message)


@router.callback_query(F.data.startswith('bk:'))
async def booking_action(callback: CallbackQuery,state: FSMContext):
    current=await state.get_state()
    d=await state.get_data()
    steps=['service','doctor','date','time','confirmation']
    if not callback.message or callback.message.chat.type!='private' or current not in [getattr(Appointment,s).state for s in steps] or d.get('booking_message')!=callback.message.message_id:
        await callback.answer('Кнопка устарела.',show_alert=True); return
    step=current.split(':')[-1]
    parts=callback.data.split(':'); action=parts[1]
    if action=='cancel':
        await state.clear(); await callback.message.edit_text('❌ Запись отменена.'); await callback.message.answer('Выберите раздел меню:',reply_markup=main_menu)
    elif action=='back' and step!='service':
        await screen(state,steps[steps.index(step)-1],callback.message,True)
    elif action=='s' and step=='service':
        row=next((r for r in services_for_booking(callback.from_user.id) if str(r[0])==parts[2]),None)
        if not row: await callback.answer('Услуга недоступна.',show_alert=True); return
        await state.update_data(service_id=row[0],service_name=row[1],price=row[2]); await screen(state,'doctor',callback.message,True)
    elif action=='d' and step=='doctor':
        row=next((r for r in doctors_for_service(d['service_id']) if str(r[0])==parts[2]),None)
        if not row or not get_available_dates(row[0]): await callback.answer('У врача нет доступных дат.',show_alert=True); return
        await state.update_data(doctor_id=row[0],doctor_name=row[1],service_name=row[4],price=row[5]); await screen(state,'date',callback.message,True)
    elif action=='a' and step=='date':
        if not get_available_times(d['doctor_id'],parts[2]): await callback.answer('Нет свободного времени.',show_alert=True); return
        await state.update_data(selected_date=parts[2]); await screen(state,'time',callback.message,True)
    elif action=='t' and step=='time':
        row=next((r for r in get_available_times(d['doctor_id'],d['selected_date']) if str(r[0])==parts[2]),None)
        if not row: await callback.answer('Время недоступно.',show_alert=True); return
        await state.update_data(schedule_id=row[0],selected_time=row[1]); await screen(state,'confirmation',callback.message,True)
    elif action=='confirm' and step=='confirmation':
        result,aid=book(callback.from_user.id,d['schedule_id'],d['doctor_id'],d['service_id'],d['price'])
        await state.clear()
        if result=='ok':
            await callback.message.edit_text(f'<b>Вы успешно записаны на приём</b>\nНомер записи: №{aid}\n\n'+details(d)+'\n\nНапоминания предусмотрены за 24 часа и за 2 часа до приёма, если запись сделана заранее.', parse_mode='HTML'); await callback.message.answer('Что хотите сделать дальше?',reply_markup=booking_success_menu)
        else:
            await callback.message.edit_text({'gender':'Укажите пол в личном кабинете.','restricted':'Услуга больше недоступна для онлайн-записи. Обратитесь в клинику.','price':'Цена изменилась. Начните запись заново.','conflict':'У вас уже есть приём на это время.','patient':'Необходимо зарегистрироваться.','unavailable':'Это время больше недоступно.'}[result]); await callback.message.answer('Выберите раздел меню:',reply_markup=main_menu)
    else:
        await callback.answer('Кнопка устарела.',show_alert=True); return
    await callback.answer()


@router.message(StateFilter(None), F.text == "🏠 Главное меню")
async def return_to_menu(message: Message):
    await message.answer("Выберите раздел меню:", reply_markup=main_menu)


@router.message(StateFilter(None), F.text == "📋 Мои записи")
async def my_appointments(message: Message):
    records = [record for record in patient_records(message.from_user.id)
               if record[-1] != "cancelled"]
    if not records:
        await message.answer("У вас нет записей на приём.", reply_markup=main_menu)
        return
    now = datetime.now(ZoneInfo("Europe/Moscow")).strftime("%Y-%m-%d %H:%M")
    for aid, doctor, service, date, time, price, status in records:
        future = f"{date} {time}" > now
        label = {"completed": "Завершена", "no_show": "Неявка"}.get(status, "Активна" if future else "Ожидает подтверждения")
        markup = None
        if status == "active" and future:
            markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отменить приём", callback_data=f"cancel_booking:{aid}")]])
        await message.answer(f"📋 Запись №{aid}\nВрач: {doctor}\nУслуга: {service}\nДата: {format_date(date)}\nВремя: {time} МСК\nСтоимость: {price} ₽\nСтатус: {label}", reply_markup=markup)


@router.callback_query(StateFilter(None), F.data.startswith("cancel_booking:"))
async def cancel_saved_booking(callback: CallbackQuery):
    aid = int(callback.data.split(":")[1])
    if cancel_patient_appointment(callback.from_user.id, aid):
        await callback.message.edit_text(f"✅ Запись №{aid} успешно отменена.")
        await callback.answer("Приём отменён")
    else:
        await callback.answer("Запись уже отменена или недоступна.", show_alert=True)


# Обработка устаревших кнопок
@router.callback_query(F.data.regexp(r"^(doctor|date|time|appointment):"))
async def outdated_appointment(callback: CallbackQuery):
    await callback.answer("Кнопка устарела. Начните запись заново через /start.", show_alert=True)
