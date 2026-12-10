import os
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, CallbackQuery
from aiogram.fsm.context import FSMContext
from keyboards import main_menu
from database import get_connection

router = Router()


def is_admin(user_id):
    return str(user_id) == os.getenv('ADMIN_ID')


def make_menu(rows):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=text) for text in row] for row in rows],
        resize_keyboard=True
    )


admin_menu = make_menu([
    ['📋 Все записи пациентов'],
    ['📅 Управление расписанием'],
    ['👥 Список пациентов'],
    ['👨‍⚕️ Управление врачами', '💳 Управление услугами'],
    ['📊 Статистика клиники'],
    ['🏠 Главное меню']
])

records_menu = make_menu([
    ['📅 Записи на сегодня'],
    ['🗓 Предстоящие записи'],
    ['⏳ Ожидают подтверждения'],
    ['✅ Завершённые записи', '⚠️ Неявки'],
    ['❌ Отменённые записи'],
    ['🔙 Назад']
])


# Проверка доступа выполняется при каждом административном действии.
async def check_access(message):
    if message.chat.type != 'private' or not message.from_user or not is_admin(message.from_user.id):
        await message.answer('⛔ У вас нет прав администратора.')
        return False
    return True


@router.message(Command('admin'))
@router.message(F.text == '🔙 Назад')
async def admin_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await message.answer('🔐 Панель администратора UpHp\n\nВыберите необходимое действие:', reply_markup=admin_menu)


@router.message(F.text == '🏠 Главное меню')
async def return_to_main(message: Message, state: FSMContext):
    # Возвращение в меню пациента доступно всем пользователям.
    await state.clear()
    await message.answer('Вы вернулись в главное меню.', reply_markup=main_menu)


@router.message(F.text == '📋 Все записи пациентов')
async def records_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await message.answer('📋 Управление записями пациентов\n\nВыберите категорию записей:', reply_markup=records_menu)


def get_admin_appointments(category):
    now = datetime.now(ZoneInfo('Europe/Moscow'))
    today = now.date().isoformat()
    current_time = now.strftime('%H:%M')
    conditions = {
        '📅 Записи на сегодня': ("a.status != 'cancelled' AND s.date = ?", (today,)),
        '🗓 Предстоящие записи': ("a.status = 'active' AND (s.date > ? OR (s.date = ? AND s.time > ?))", (today, today, current_time)),
        '⏳ Ожидают подтверждения': ("a.status='active' AND s.date||' '||s.time<=?", (now.strftime('%Y-%m-%d %H:%M'),)),
        '✅ Завершённые записи': ("a.status='completed'", ()),
        '⚠️ Неявки': ("a.status='no_show'", ()),
        '❌ Отменённые записи': ("a.status = 'cancelled'", ())
    }
    condition, params = conditions[category]
    with closing(get_connection()) as connection:
        return connection.execute(f'''
            SELECT a.id, p.full_name, p.phone, d.full_name,
                   v.name, s.date, s.time, COALESCE(a.booked_price, v.price), a.status
            FROM appointments AS a
            JOIN patients AS p ON p.id = a.patient_id
            JOIN schedule AS s ON s.id = a.schedule_id
            JOIN doctors AS d ON d.id = s.doctor_id
            JOIN services AS v ON v.id = a.service_id
            WHERE {condition}
            ORDER BY s.date, s.time, a.id
        ''', params).fetchall()


@router.message(F.text.in_({'📅 Записи на сегодня', '🗓 Предстоящие записи', '❌ Отменённые записи', '⏳ Ожидают подтверждения', '✅ Завершённые записи', '⚠️ Неявки'}))
async def show_records(message: Message):
    if not await check_access(message):
        return
    records = get_admin_appointments(message.text)
    if not records:
        await message.answer('В этой категории нет записей.', reply_markup=records_menu)
        return
    await message.answer(f'{message.text}\nНайдено записей: {len(records)}', reply_markup=records_menu)
    for number, patient, phone, doctor, service, date, time, price, status in records:
        text, markup = appointment_card((number, patient, phone, doctor, service, date, time, price, status))
        await message.answer(text, reply_markup=markup)


def appointment_card(row):
    number, patient, phone, doctor, service, date, time, price, status = row
    past = f'{date} {time}' <= datetime.now(ZoneInfo('Europe/Moscow')).strftime('%Y-%m-%d %H:%M')
    label = {'completed':'✅ Завершена','no_show':'⚠️ Неявка','cancelled':'❌ Отменена'}.get(status, '⏳ Ожидает подтверждения' if past else '🟢 Активна')
    builder = InlineKeyboardBuilder()
    if status == 'active':
        if past:
            builder.button(text='✅ Пациент посетил приём', callback_data=f'ar:completed:{number}')
            builder.button(text='⚠️ Пациент не явился', callback_data=f'ar:no_show:{number}')
        builder.button(text='❌ Отменить запись', callback_data=f'ar:cancelled:{number}')
    builder.adjust(1)
    text = (f'📋 Запись №{number}\n\n👤 Пациент: {patient}\n📞 Телефон: {phone}\n'
            f'👨‍⚕️ Врач: {doctor}\n🩺 Услуга: {service}\n📅 Дата: {datetime.fromisoformat(date):%d.%m.%Y}\n'
            f'🕐 Время: {time}\n💳 Стоимость: {price} ₽\nСтатус: {label}')
    return text, builder.as_markup() if status == 'active' else None


def change_appointment_status(aid, target):
    if target not in ('completed', 'no_show', 'cancelled'):
        return False
    moment = datetime.now(ZoneInfo('Europe/Moscow')).strftime('%Y-%m-%d %H:%M')
    with closing(get_connection()) as c, c:
        c.execute('BEGIN IMMEDIATE')
        return c.execute("""UPDATE appointments SET status=? WHERE id=? AND status='active'
            AND (?='cancelled' OR schedule_id IN (SELECT id FROM schedule WHERE date||' '||time<=?))""",
            (target, aid, target, moment)).rowcount == 1


def appointment_by_id(aid):
    with closing(get_connection()) as c:
        return c.execute("""SELECT a.id,p.full_name,p.phone,d.full_name,v.name,s.date,s.time,
            COALESCE(a.booked_price,v.price),a.status FROM appointments a JOIN patients p ON p.id=a.patient_id
            JOIN schedule s ON s.id=a.schedule_id JOIN doctors d ON d.id=s.doctor_id
            JOIN services v ON v.id=a.service_id WHERE a.id=?""", (aid,)).fetchone()


@router.callback_query(F.data.regexp(r'^ar:(completed|no_show|cancelled):[0-9]+$'))
async def appointment_status_action(callback: CallbackQuery):
    if not isinstance(callback.message, Message) or callback.message.chat.type != 'private' or not is_admin(callback.from_user.id):
        await callback.answer('Нет прав администратора.', show_alert=True)
        return
    _, target, aid = callback.data.split(':')
    changed = change_appointment_status(int(aid), target)
    await callback.answer('Статус обновлён.' if changed else 'Запись уже изменена или действие недоступно.', show_alert=not changed)
    row = appointment_by_id(int(aid))
    if row:
        text, markup = appointment_card(row)
        if callback.message.text != text or callback.message.reply_markup != markup:
            await callback.message.edit_text(text, reply_markup=markup)


# Управление расписанием
from datetime import timedelta
from aiogram.types import CallbackQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from schedule_generator import generate_schedule


def schedule_doctors():
    builder = InlineKeyboardBuilder()
    with closing(get_connection()) as connection:
        doctors = connection.execute('SELECT id, full_name, specialization FROM doctors ORDER BY id').fetchall()
    for doctor_id, name, specialization in doctors:
        builder.button(text=f'{specialization}: {name}', callback_data=f'as:d:{doctor_id}')
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text='🔙 Назад', callback_data='as:home'))
    return builder.as_markup()


def schedule_dates(doctor_id):
    builder = InlineKeyboardBuilder()
    today = datetime.now(ZoneInfo('Europe/Moscow')).date()
    for offset in range(14):
        date = today + timedelta(days=offset)
        builder.button(text=date.strftime('%d.%m'), callback_data=f'as:v:{doctor_id}:{date.isoformat()}')
    builder.adjust(4)
    builder.row(InlineKeyboardButton(text='🔙 К врачам', callback_data='as:doctors'))
    return builder.as_markup()


def schedule_view(doctor_id, date):
    now = datetime.now(ZoneInfo('Europe/Moscow')).strftime('%Y-%m-%d %H:%M')
    with closing(get_connection()) as connection:
        doctor = connection.execute('SELECT full_name FROM doctors WHERE id = ?', (doctor_id,)).fetchone()
        slots = connection.execute('''SELECT s.id, s.time, s.is_available,
            EXISTS(SELECT 1 FROM appointments a WHERE a.schedule_id = s.id AND a.status = 'active')
            FROM schedule s WHERE s.doctor_id = ? AND s.date = ? AND s.date || ' ' || s.time > ? ORDER BY s.time''', (doctor_id, date, now)).fetchall()
    builder = InlineKeyboardBuilder()
    for slot_id, time, available, booked in slots:
        symbol = '🔵' if booked else ('🟢' if available else '🔴')
        builder.button(text=f'{symbol} {time}', callback_data=f'as:t:{slot_id}')
    builder.adjust(3)
    builder.row(InlineKeyboardButton(text='🔙 К датам', callback_data=f'as:d:{doctor_id}'))
    name = doctor[0] if doctor else 'Врач не найден'
    text = f'📅 {name}\nДата: {datetime.fromisoformat(date):%d.%m.%Y}\n\n🟢 Свободно  🔴 Закрыто  🔵 Занято\nНажмите на время для изменения доступности.'
    if not slots:
        text += '\n\nНет оставшихся интервалов на этот день.'
    return text, builder.as_markup()


def toggle_slot(slot_id):
    now = datetime.now(ZoneInfo('Europe/Moscow'))
    with closing(get_connection()) as connection:
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            slot = connection.execute('''SELECT s.doctor_id, s.date, s.time, s.is_available,
                EXISTS(SELECT 1 FROM appointments a WHERE a.schedule_id = s.id AND a.status = 'active')
                FROM schedule s WHERE s.id = ?''', (slot_id,)).fetchone()
            if not slot:
                return 'Интервал не найден.', None
            doctor_id, date, time, available, booked = slot
            if f'{date} {time}' <= now.strftime('%Y-%m-%d %H:%M') or date > (now.date() + timedelta(days=13)).isoformat():
                return 'Интервал вне доступного периода.', None
            if booked:
                return 'На это время уже записан пациент.', None
            connection.execute('UPDATE schedule SET is_available = ? WHERE id = ?', (1 - available, slot_id))
            return ('Время закрыто.' if available else 'Время открыто.'), (doctor_id, date)


@router.message(F.text == '📅 Управление расписанием')
async def manage_schedule(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    generate_schedule()
    await message.answer('📅 Управление расписанием\nВыберите врача:', reply_markup=schedule_doctors())


@router.callback_query(F.data.startswith('as:'))
async def schedule_action(callback: CallbackQuery, state: FSMContext):
    if not isinstance(callback.message, Message) or callback.message.chat.type != 'private' or not is_admin(callback.from_user.id):
        await callback.answer('Нет прав администратора.', show_alert=True)
        return
    parts = callback.data.split(':')
    action = parts[1]
    if action == 'home':
        await state.clear()
        await callback.answer()
        await callback.message.edit_text('Управление расписанием завершено.')
        await callback.message.answer('🔐 Панель администратора UpHp', reply_markup=admin_menu)
    elif action == 'doctors':
        await callback.answer()
        await callback.message.edit_text('Выберите врача:', reply_markup=schedule_doctors())
    elif action == 'd':
        await callback.answer()
        await callback.message.edit_text('Выберите дату:', reply_markup=schedule_dates(int(parts[2])))
    elif action == 'v':
        text, markup = schedule_view(int(parts[2]), parts[3])
        await callback.answer()
        await callback.message.edit_text(text, reply_markup=markup)
    elif action == 't':
        result, location = toggle_slot(int(parts[2]))
        await callback.answer(result, show_alert=location is None)
        if location:
            text, markup = schedule_view(*location)
            if callback.message.text != text or callback.message.reply_markup != markup:
                await callback.message.edit_text(text, reply_markup=markup)
    else:
        await callback.answer('Неизвестное действие.', show_alert=True)

# Управление пациентами
from aiogram.fsm.state import State, StatesGroup


class PatientSearch(StatesGroup):
    query = State()


patients_menu = make_menu([
    ['📋 Все пациенты', '🔎 Поиск пациента'],
    ['🔙 Назад']
])


def find_patients(query=''):
    with closing(get_connection()) as connection:
        rows = connection.execute('SELECT id, full_name, phone FROM patients ORDER BY full_name, id').fetchall()
    query = query.strip().casefold()
    digits = ''.join(c for c in query if c.isdigit())
    if digits.startswith('8') and len(digits) == 11:
        digits = '7' + digits[1:]
    return [row for row in rows if not query or query in row[1].casefold()
            or (digits and digits in ''.join(c for c in row[2] if c.isdigit()))]


def patient_list(rows, page=0):
    builder = InlineKeyboardBuilder()
    pages = max(1, (len(rows) + 9) // 10)
    page = max(0, min(page, pages - 1))
    for pid, name, phone in rows[page * 10:page * 10 + 10]:
        builder.button(text=f'№{pid} {name}', callback_data=f'ap:card:{pid}')
    builder.adjust(1)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text='◀', callback_data=f'ap:page:{page-1}'))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton(text='▶', callback_data=f'ap:page:{page+1}'))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text='🔙 К пациентам', callback_data='ap:home'))
    return f'👥 Найдено пациентов: {len(rows)}\nСтраница {page+1} из {pages}', builder.as_markup()


def patient_details(pid):
    with closing(get_connection()) as connection:
        patient = connection.execute('SELECT full_name, phone, gender FROM patients WHERE id = ?', (pid,)).fetchone()
        records = connection.execute('''SELECT a.id, d.full_name, v.name, s.date, s.time, a.status
            FROM appointments a JOIN schedule s ON s.id = a.schedule_id
            JOIN doctors d ON d.id = s.doctor_id JOIN services v ON v.id = a.service_id
            WHERE a.patient_id = ? ORDER BY s.date DESC, s.time DESC, a.id DESC''', (pid,)).fetchall()
    return patient, records


def record_status(record):
    now = datetime.now(ZoneInfo('Europe/Moscow')).strftime('%Y-%m-%d %H:%M')
    if record[-1] in ('cancelled', 'completed', 'no_show'):
        return {'cancelled':'Отменена','completed':'Завершена','no_show':'Неявка'}[record[-1]]
    return 'Предстоящая' if f'{record[3]} {record[4]}' > now else 'Время приёма прошло'


@router.message(F.text == '👥 Список пациентов')
async def patients_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await message.answer(f'👥 Управление пациентами\n\nВсего зарегистрировано: {len(find_patients())}', reply_markup=patients_menu)


@router.message(F.text == '📋 Все пациенты')
async def all_patients(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await state.update_data(patient_query='')
    text, markup = patient_list(find_patients())
    await message.answer(text, reply_markup=markup)


@router.message(F.text == '🔎 Поиск пациента')
async def search_patient(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.set_state(PatientSearch.query)
    await message.answer('Введите ФИО, часть имени или номер телефона:', reply_markup=patients_menu)


# Управление врачами
class DoctorEdit(StatesGroup):
    value = State()


doctors_menu = make_menu([
    ['📋 Список врачей', '➕ Добавить врача'],
    ['🔙 Назад']
])


def doctor_list():
    with closing(get_connection()) as connection:
        rows = connection.execute('SELECT id, full_name, specialization FROM doctors ORDER BY id').fetchall()
    builder = InlineKeyboardBuilder()
    for did, name, spec in rows:
        builder.button(text=f'{spec}: {name}', callback_data=f'ad:card:{did}')
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text='🔙 Назад', callback_data='ad:home'))
    return f'👨‍⚕️ Список врачей: {len(rows)}', builder.as_markup()


def doctor_card(did):
    with closing(get_connection()) as connection:
        doctor = connection.execute('SELECT full_name, specialization, experience FROM doctors WHERE id = ?', (did,)).fetchone()
        services = connection.execute('SELECT v.name, v.price FROM services v JOIN doctor_services ds ON ds.service_id = v.id WHERE ds.doctor_id = ? ORDER BY v.id', (did,)).fetchall()
    if not doctor:
        return 'Врач не найден.', doctor_list()[1]
    text = f'👨‍⚕️ Карточка врача №{did}\n\nФИО: {doctor[0]}\nСпециализация: {doctor[1]}\nСтаж: {doctor[2]} лет\n\nУслуги:\n'
    text += '\n'.join(f'• {name} — {price} ₽' for name, price in services) or 'Услуги пока не назначены.'
    builder = InlineKeyboardBuilder()
    for field, label in [('full_name', 'ФИО'), ('specialization', 'специализацию'), ('experience', 'стаж')]:
        builder.button(text=f'✏️ Изменить {label}', callback_data=f'ad:edit:{did}:{field}')
    builder.button(text='🩺 Назначить услугу', callback_data=f'ad:services:{did}')
    builder.button(text='🔙 К списку врачей', callback_data='ad:list')
    builder.adjust(1)
    return text, builder.as_markup()


@router.message(F.text == '👨‍⚕️ Управление врачами')
async def doctors_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    with closing(get_connection()) as connection:
        count = connection.execute('SELECT COUNT(*) FROM doctors').fetchone()[0]
    await message.answer(f'👨‍⚕️ Управление врачами\nВсего специалистов: {count}', reply_markup=doctors_menu)


@router.message(F.text == '📋 Список врачей')
async def show_doctor_list(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    text, markup = doctor_list()
    await message.answer(text, reply_markup=markup)


@router.message(F.text == '➕ Добавить врача')
async def add_doctor_start(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await state.set_state(DoctorEdit.value)
    await state.update_data(mode='add', field='full_name')
    await message.answer('Введите ФИО нового врача:', reply_markup=make_menu([['🔙 Назад']]))


@router.callback_query(F.data.startswith('ad:'))
async def doctor_action(callback: CallbackQuery, state: FSMContext):
    if not isinstance(callback.message, Message) or callback.message.chat.type != 'private' or not is_admin(callback.from_user.id):
        await callback.answer('Нет прав администратора.', show_alert=True)
        return
    parts = callback.data.split(':')
    action = parts[1]
    await state.clear()
    if action == 'home':
        await callback.answer()
        await callback.message.edit_text('Просмотр врачей завершён.')
        await callback.message.answer('👨‍⚕️ Управление врачами', reply_markup=doctors_menu)
        return
    if action == 'list':
        text, markup = doctor_list()
    elif action == 'card':
        text, markup = doctor_card(int(parts[2]))
    elif action == 'edit':
        did, field = int(parts[2]), parts[3]
        if field not in ('full_name', 'specialization', 'experience'):
            await callback.answer('Неизвестное поле.', show_alert=True)
            return
        await state.set_state(DoctorEdit.value)
        await state.update_data(mode='edit', did=did, field=field)
        await callback.answer()
        await callback.message.edit_text('Введите новое значение: ' + {'full_name':'ФИО', 'specialization':'специализация', 'experience':'стаж в годах'}[field])
        return
    elif action == 'services':
        did = int(parts[2])
        with closing(get_connection()) as connection:
            rows = connection.execute('SELECT id, name FROM services WHERE duration = 30 AND id NOT IN (SELECT service_id FROM doctor_services WHERE doctor_id = ?) ORDER BY id', (did,)).fetchall()
        builder = InlineKeyboardBuilder()
        for sid, name in rows:
            builder.button(text=name, callback_data=f'ad:assign:{did}:{sid}')
        builder.button(text='🔙 К карточке', callback_data=f'ad:card:{did}')
        builder.adjust(1)
        text, markup = ('Выберите подходящую услугу (30 минут):' if rows else 'Нет доступных услуг для назначения.'), builder.as_markup()
    elif action == 'assign':
        did, sid = map(int, parts[2:4])
        with closing(get_connection()) as connection, connection:
            connection.execute('INSERT OR IGNORE INTO doctor_services (doctor_id, service_id) SELECT d.id, v.id FROM doctors d CROSS JOIN services v WHERE d.id = ? AND v.id = ? AND v.duration = 30', (did, sid))
        text, markup = doctor_card(did)
    else:
        await callback.answer('Неизвестное действие.', show_alert=True)
        return
    await callback.answer()
    if callback.message.text != text or callback.message.reply_markup != markup:
        await callback.message.edit_text(text, reply_markup=markup)




# Этап 18.9 — статистика клиники.
def clinic_statistics():
    now = datetime.now(ZoneInfo('Europe/Moscow'))
    today, moment = now.date().isoformat(), now.strftime('%Y-%m-%d %H:%M')
    with closing(get_connection()) as c:
        counts = tuple(c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                       for table in ('patients', 'doctors', 'services'))
        totals = c.execute("""
            SELECT COUNT(*),
              COUNT(CASE WHEN a.status='cancelled' THEN 1 END),
              COUNT(CASE WHEN a.status!='cancelled' AND s.date=? THEN 1 END),
              COUNT(CASE WHEN a.status='active' AND s.date||' '||s.time>? THEN 1 END),
              COUNT(CASE WHEN a.status='active' AND s.date||' '||s.time<=? THEN 1 END),
              COUNT(CASE WHEN a.status='completed' THEN 1 END),
              COUNT(CASE WHEN a.status='no_show' THEN 1 END),
              COALESCE(SUM(CASE WHEN a.status='active' AND s.date||' '||s.time>? THEN COALESCE(a.booked_price,v.price) ELSE 0 END),0),
              COALESCE(SUM(CASE WHEN a.status='completed' THEN COALESCE(a.booked_price,v.price) ELSE 0 END),0)
            FROM appointments a JOIN schedule s ON s.id=a.schedule_id
            JOIN services v ON v.id=a.service_id
        """, (today,moment,moment,moment)).fetchone()
        popular = c.execute("""
            SELECT v.name, COUNT(a.id) FROM services v JOIN appointments a
            ON a.service_id=v.id WHERE a.status!='cancelled'
            GROUP BY v.id ORDER BY COUNT(a.id) DESC,v.id LIMIT 10
        """).fetchall()
        workload = c.execute("""
            SELECT d.full_name, COUNT(CASE WHEN a.id IS NOT NULL THEN 1 END),
                   COUNT(CASE WHEN s.id IS NOT NULL AND (s.is_available=1 OR a.id IS NOT NULL) THEN 1 END)
            FROM doctors d LEFT JOIN schedule s ON s.doctor_id=d.id
              AND s.date||' '||s.time>? AND s.date<=date(?, '+13 days')
            LEFT JOIN appointments a ON a.schedule_id=s.id AND a.status='active'
            GROUP BY d.id ORDER BY COUNT(a.id) DESC,d.id
        """, (moment,today)).fetchall()
    return counts, totals, popular, workload


@router.message(F.text == '📊 Статистика клиники')
async def statistics_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    counts, totals, popular, workload = clinic_statistics()
    patients, doctors, services = counts
    total, cancelled, today, future, past, completed, no_show, planned, delivered = totals
    rate = cancelled / total * 100 if total else 0
    await message.answer(
        f'📊 Статистика клиники UpHp\n\n'
        f'Пациентов: {patients}\nВрачей: {doctors}\nУслуг: {services}\n\n'
        f'Всего записей: {total}\nНа сегодня (без отменённых): {today}\n'
        f'Предстоящих: {future}\nОжидают подтверждения: {past}\nЗавершённых: {completed}\nНеявок: {no_show}\nОтменённых: {cancelled}\n'
        f'Доля отмен: {rate:.1f}%\n\n'
        f'Стоимость предстоящих приёмов: {planned:,} ₽\nСтоимость оказанных услуг: {delivered:,} ₽ (не подтверждённая выручка)'.replace(',', ' '),
        reply_markup=admin_menu)
    lines = [f'{i}. {name} — {n} записей' for i,(name,n) in enumerate(popular,1)]
    await message.answer('🏆 Популярные услуги (без отменённых)\n\n' + ('\n'.join(lines) if lines else 'Записей пока нет.'))
    lines = [f'{name}: {booked}/{slots} интервалов ({booked/slots*100:.1f}%)' if slots else f'{name}: нет доступных интервалов' for name,booked,slots in workload]
    for i in range(0,max(1,len(lines)),10):
        await message.answer('👨‍⚕️ Загруженность врачей на ближайшие 14 дней\n\n' + ('\n'.join(lines[i:i+10]) or 'Врачей пока нет.'))


@router.message(DoctorEdit.value, F.text, ~F.text.startswith('/'))
async def doctor_value(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    data = await state.get_data()
    field = data['field']
    value = message.text.strip()
    if field == 'experience':
        if not value.isascii() or not value.isdigit() or len(value) > 2 or int(value) > 70:
            await message.answer('Введите целое число от 0 до 70.')
            return
        value = int(value)
    elif not 2 <= len(value) <= 100 or not any(c.isalpha() for c in value):
        await message.answer('Введите корректный текст (от 2 до 100 символов).')
        return
    if data['mode'] == 'add' and field != 'experience':
        next_field = 'specialization' if field == 'full_name' else 'experience'
        await state.update_data(**{field: value, 'field': next_field})
        await message.answer('Введите специализацию:' if next_field == 'specialization' else 'Введите стаж в годах (0–70):')
        return
    with closing(get_connection()) as connection, connection:
        if data['mode'] == 'add':
            cursor = connection.execute('INSERT INTO doctors (full_name, specialization, experience) VALUES (?, ?, ?)', (data['full_name'], data['specialization'], value))
            did = cursor.lastrowid
        else:
            did = data['did']
            if field not in ('full_name', 'specialization', 'experience'):
                await state.clear()
                return
            connection.execute(f'UPDATE doctors SET {field} = ? WHERE id = ?', (value, did))
    await state.clear()
    if data['mode'] == 'add':
        generate_schedule()
    await message.answer('✅ Данные сохранены.', reply_markup=doctors_menu)
    text, markup = doctor_card(did)
    await message.answer(text, reply_markup=markup)


@router.message(PatientSearch.query, F.text, ~F.text.startswith('/'))
async def search_patient_result(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    query = message.text.strip()
    if not query:
        await message.answer('Введите непустой запрос.')
        return
    await state.clear()
    await state.update_data(patient_query=query)
    text, markup = patient_list(find_patients(query))
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith('ap:'))
async def patient_action(callback: CallbackQuery, state: FSMContext):
    if not isinstance(callback.message, Message) or callback.message.chat.type != 'private' or not is_admin(callback.from_user.id):
        await callback.answer('Нет прав администратора.', show_alert=True)
        return
    parts = callback.data.split(':')
    action = parts[1]
    if action == 'home':
        await state.clear()
        await callback.answer()
        await callback.message.edit_text('Просмотр пациентов завершён.')
        await callback.message.answer(f'👥 Управление пациентами\nВсего зарегистрировано: {len(find_patients())}', reply_markup=patients_menu)
        return
    if action == 'page':
        data = await state.get_data()
        text, markup = patient_list(find_patients(data.get('patient_query', '')), int(parts[2]))
    elif action in ('card', 'history'):
        pid = int(parts[2])
        patient, records = patient_details(pid)
        if not patient:
            await callback.answer('Пациент не найден.', show_alert=True)
            return
        builder = InlineKeyboardBuilder()
        if action == 'card':
            statuses = [record_status(r) for r in records]
            text = (f'👤 Карточка пациента №{pid}\n\nФИО: {patient[0]}\nТелефон: {patient[1]}\nПол: {GENDER_LABELS.get(patient[2], "Не указан")}\n\n'
                    f'Всего записей: {len(records)}\nПредстоящих: {statuses.count("Предстоящая")}\n'
                    f'Ожидают подтверждения: {statuses.count("Время приёма прошло")}\nЗавершённых: {statuses.count("Завершена")}\nНеявок: {statuses.count("Неявка")}\nОтменённых: {statuses.count("Отменена")}')
            builder.button(text='📋 История записей', callback_data=f'ap:history:{pid}:0')
            builder.button(text='🔙 К списку', callback_data='ap:page:0')
            builder.adjust(1)
        else:
            pages = max(1, (len(records)+4)//5)
            page = max(0, min(int(parts[3]), pages-1))
            text = f'📋 История записей пациента №{pid}\nСтраница {page+1} из {pages}\n'
            if not records:
                text += '\nЗаписей пока нет.'
            for record in records[page*5:page*5+5]:
                aid, doctor, service, date, time, status = record
                text += f'\n№{aid} | {datetime.fromisoformat(date):%d.%m.%Y} {time}\n{doctor}\n{service}\nСтатус: {record_status(record)}\n'
            if page:
                builder.button(text='◀', callback_data=f'ap:history:{pid}:{page-1}')
            if page+1 < pages:
                builder.button(text='▶', callback_data=f'ap:history:{pid}:{page+1}')
            builder.adjust(2)
            builder.row(InlineKeyboardButton(text='🔙 К карточке', callback_data=f'ap:card:{pid}'))
        markup = builder.as_markup()
    else:
        await callback.answer('Неизвестное действие.', show_alert=True)
        return
    await callback.answer()
    if callback.message.text != text or callback.message.reply_markup != markup:
        await callback.message.edit_text(text, reply_markup=markup)


GENDER_LABELS = {"all": "Всем", "male": "Мужской", "female": "Женский"}
ACCESS_LABELS = {"all": "Всем пациентам", "male": "Только мужчинам", "female": "Только женщинам"}
ACCESS_INPUT = {"👥 Всем пациентам": "all", "👨 Только мужчинам": "male", "👩 Только женщинам": "female"}

def access_menu():
    return make_menu([[label] for label in ACCESS_INPUT] + [["🔙 Назад"]])


class ServiceEdit(StatesGroup):
    value = State()


services_menu = make_menu([['📋 Список услуг'], ['➕ Добавить услугу'], ['🔙 Назад']])


def service_list(page=0):
    with closing(get_connection()) as connection:
        rows = connection.execute('SELECT id, name, price FROM services ORDER BY id').fetchall()
    pages = max(1, (len(rows)+9)//10)
    page = max(0, min(page, pages-1))
    builder = InlineKeyboardBuilder()
    for sid, name, price in rows[page*10:page*10+10]:
        builder.button(text=f'{name[:80]} — {price} ₽', callback_data=f'av:card:{sid}')
    builder.adjust(1)
    if page:
        builder.row(InlineKeyboardButton(text='◀', callback_data=f'av:list:{page-1}'))
    if page+1 < pages:
        builder.row(InlineKeyboardButton(text='▶', callback_data=f'av:list:{page+1}'))
    return f'📋 Список услуг\nВсего: {len(rows)}\nСтраница {page+1} из {pages}', builder.as_markup() if rows else None


def service_card(sid):
    with closing(get_connection()) as connection:
        service = connection.execute('SELECT name, description, price, duration, gender_restriction FROM services WHERE id = ?', (sid,)).fetchone()
        doctors = connection.execute('SELECT d.full_name FROM doctors d JOIN doctor_services ds ON ds.doctor_id = d.id WHERE ds.service_id = ? ORDER BY d.id', (sid,)).fetchall()
    builder = InlineKeyboardBuilder()
    if not service:
        builder.button(text='🔙 К списку услуг', callback_data='av:list:0')
        return 'Услуга не найдена.', builder.as_markup()
    name, description, price, duration, restriction = service
    text = f'🩺 Карточка услуги №{sid}\n\nНазвание: {name}\nОписание: {description or "—"}\nСтоимость: {price} ₽\nПродолжительность: {duration} минут\nДоступность: {ACCESS_LABELS[restriction]}\n\nСпециалисты:\n'
    text += '\n'.join('• '+d[0] for d in doctors[:20]) if doctors else 'Пока не назначены.'
    if len(doctors)>20:
        text += f'\nИ ещё {len(doctors)-20}'
    for field, label in [('name','✏️ Изменить название'), ('description','✏️ Изменить описание'), ('price','💰 Изменить стоимость'), ('gender_restriction','👥 Изменить доступность')]:
        builder.button(text=label, callback_data=f'av:edit:{sid}:{field}')
    builder.button(text='🔙 К списку услуг', callback_data='av:list:0')
    builder.adjust(1)
    return text, builder.as_markup()


@router.message(F.text == '💳 Управление услугами')
async def services_panel(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    with closing(get_connection()) as connection:
        count = connection.execute('SELECT COUNT(*) FROM services').fetchone()[0]
    await message.answer(f'💳 Управление услугами\n\nВсего медицинских услуг: {count}', reply_markup=services_menu)


@router.message(F.text == '📋 Список услуг')
async def show_service_list(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    text, markup = service_list()
    await message.answer(text, reply_markup=markup)


@router.message(F.text == '➕ Добавить услугу')
async def add_service_start(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    await state.clear()
    await state.set_state(ServiceEdit.value)
    await state.update_data(mode='add', field='name')
    await message.answer('Введите название новой услуги:', reply_markup=make_menu([['🔙 Назад']]))


@router.callback_query(F.data.startswith('av:'))
async def service_action(callback: CallbackQuery, state: FSMContext):
    if not isinstance(callback.message, Message) or callback.message.chat.type != 'private' or not is_admin(callback.from_user.id):
        await callback.answer('Нет прав администратора.', show_alert=True)
        return
    parts = callback.data.split(':')
    await state.clear()
    if parts[1] == 'list':
        text, markup = service_list(int(parts[2]))
    elif parts[1] == 'card':
        text, markup = service_card(int(parts[2]))
    elif parts[1] == 'edit' and parts[3] in ('name','description','price','gender_restriction'):
        await state.set_state(ServiceEdit.value)
        await state.update_data(mode='edit', sid=int(parts[2]), field=parts[3])
        await callback.answer()
        if parts[3] == 'gender_restriction':
            await callback.message.edit_text('Изменение доступности услуги')
            await callback.message.answer('Выберите доступность:', reply_markup=access_menu())
            return
        await callback.message.edit_text('Введите новое значение: '+{'name':'название','description':'описание','price':'стоимость в рублях'}[parts[3]])
        return
    else:
        await callback.answer('Неизвестное действие.', show_alert=True)
        return
    await callback.answer()
    if callback.message.text != text or callback.message.reply_markup != markup:
        await callback.message.edit_text(text, reply_markup=markup)


@router.message(ServiceEdit.value, F.text, ~F.text.startswith('/'))
async def service_value(message: Message, state: FSMContext):
    if not await check_access(message):
        return
    data = await state.get_data()
    field = data['field']
    value = message.text.strip()
    if field == 'price':
        if not value.isascii() or not value.isdigit() or len(value)>7 or int(value)>1000000:
            await message.answer('Введите целую стоимость от 0 до 1000000 рублей.')
            return
        value = int(value)
    elif field == 'gender_restriction':
        if value not in ACCESS_INPUT:
            await message.answer('Выберите вариант с помощью кнопок.', reply_markup=access_menu())
            return
        value = ACCESS_INPUT[value]
    elif field in ('name','description'):
        limit = 100 if field == 'name' else 500
        if not 2 <= len(value) <= limit:
            await message.answer(f'Введите текст от 2 до {limit} символов.')
            return
    else:
        await state.clear()
        return
    if data['mode'] == 'add' and field == 'price':
        await state.update_data(price=value, field='gender_restriction')
        await message.answer('Выберите доступность услуги:', reply_markup=access_menu())
        return
    if data['mode'] == 'add' and field != 'gender_restriction':
        next_field = 'description' if field == 'name' else 'price'
        await state.update_data(**{field:value, 'field':next_field})
        await message.answer('Введите описание услуги:' if next_field == 'description' else 'Введите стоимость в рублях:')
        return
    with closing(get_connection()) as connection, connection:
        if data['mode'] == 'add':
            sid = connection.execute('INSERT INTO services (name, description, price, duration, gender_restriction) VALUES (?, ?, ?, 30, ?)', (data['name'], data['description'], data['price'], value)).lastrowid
        else:
            sid = data['sid']
            connection.execute(f'UPDATE services SET {field} = ? WHERE id = ?', (value, sid))
    await state.clear()
    await message.answer('✅ Данные услуги сохранены.', reply_markup=services_menu)
    text, markup = service_card(sid)
    await message.answer(text, reply_markup=markup)
