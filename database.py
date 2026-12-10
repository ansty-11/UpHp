from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import sqlite3
from pathlib import Path

# Путь к файлу бд
DB_NAME = Path(__file__).parent / "clinic.db"


# Подключение к бд
def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# Создание таблиц
def init_db():
    connection = get_connection()
    cursor = connection.cursor()

    # Таблица пациентов
    #Создание объекта для выполнения SQL-запросов
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            phone TEXT NOT NULL
        )
    """)

    # Таблица врачей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            specialization TEXT NOT NULL,
            experience INTEGER NOT NULL
        )
    """)

    # Таблица медицинских услуг
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            price INTEGER NOT NULL,
            duration INTEGER NOT NULL
        )
    """)

    # Таблица расписания
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schedule (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doctor_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1,
            UNIQUE (doctor_id, date, time),
            FOREIGN KEY (doctor_id) REFERENCES doctors(id)
        )
    """)

    # Таблица записей на приём
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            schedule_id INTEGER NOT NULL,
            service_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            FOREIGN KEY (patient_id) REFERENCES patients(id),
            FOREIGN KEY (schedule_id) REFERENCES schedule(id),
            FOREIGN KEY (service_id) REFERENCES services(id)
        )
    """)

    # Запрет двух активных записей на одно время
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS unique_active_slot
        ON appointments (schedule_id)
        WHERE status = 'active'
    """)

    # Связь врачей и медицинских услуг
    cursor.execute("""
           CREATE TABLE IF NOT EXISTS doctor_services (
               doctor_id INTEGER NOT NULL,
               service_id INTEGER NOT NULL,

               PRIMARY KEY (doctor_id, service_id),

               FOREIGN KEY (doctor_id)
                   REFERENCES doctors(id),

               FOREIGN KEY (service_id)
                   REFERENCES services(id)
           )
       """)

    connection.commit()
    connection.close()

    print("База данных успешно создана!")


# Получение списка врачей
def get_doctors():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT full_name, specialization, experience
        FROM doctors
        ORDER BY id
    """)

    doctors = cursor.fetchall()
    connection.close()

    return doctors


# Получение списка медицинских услуг
def get_services():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT name, description, price, duration
        FROM services
        ORDER BY id
    """)

    services = cursor.fetchall()
    connection.close()

    return services


# Получение пациента по Telegram ID
def get_patient(telegram_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, full_name, phone
        FROM patients
        WHERE telegram_id = ?
    """, (telegram_id,))

    patient = cursor.fetchone()
    connection.close()

    return patient

# Регистрация нового пациента
def add_patient(telegram_id, full_name, phone):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO patients
        (telegram_id, full_name, phone)
        VALUES (?, ?, ?)
        ON CONFLICT(telegram_id) DO NOTHING
    """, (telegram_id, full_name, phone))

    connection.commit()
    connection.close()


# Получение врачей и их услуг для записи
def get_booking_doctors():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            doctors.id,
            doctors.full_name,
            doctors.specialization,
            services.id,
            services.name,
            services.price
        FROM doctors

        JOIN doctor_services
            ON doctors.id = doctor_services.doctor_id

        JOIN services
            ON doctor_services.service_id = services.id

        WHERE services.duration = 30

        ORDER BY doctors.id, services.id
    """)

    doctors = cursor.fetchall()
    connection.close()

    return doctors


# Получение доступных дат приёма
def get_available_dates(doctor_id):
    connection = get_connection()
    cursor = connection.cursor()

    now = datetime.now(ZoneInfo("Europe/Moscow"))

    today = now.date().isoformat()
    current_time = now.strftime("%H:%M")
    last_date = (now.date() + timedelta(days=13)).isoformat()

    cursor.execute("""
        SELECT DISTINCT date
        FROM schedule

        WHERE doctor_id = ?
            AND is_available = 1
            AND date <= ?
            AND (
                date > ?
                OR (date = ? AND time > ?)
            )
            AND NOT EXISTS (
                SELECT 1
                FROM appointments
                WHERE appointments.schedule_id = schedule.id
                    AND appointments.status = 'active'
            )

        ORDER BY date
    """, (doctor_id, last_date, today, today, current_time))

    dates = cursor.fetchall()
    connection.close()

    return dates


# Получение свободного времени на выбранную дату
def get_available_times(doctor_id, selected_date):
    connection = get_connection()
    cursor = connection.cursor()

    now = datetime.now(ZoneInfo("Europe/Moscow"))

    today = now.date().isoformat()
    current_time = now.strftime("%H:%M")
    last_date = (now.date() + timedelta(days=13)).isoformat()

    cursor.execute("""
        SELECT id, time
        FROM schedule

        WHERE doctor_id = ?
            AND date = ?
            AND is_available = 1
            AND date <= ?
            AND (
                date > ?
                OR (date = ? AND time > ?)
            )
            AND NOT EXISTS (
                SELECT 1
                FROM appointments
                WHERE appointments.schedule_id = schedule.id
                    AND appointments.status = 'active'
            )

        ORDER BY time
    """, (
        doctor_id,
        selected_date,
        last_date,
        today,
        today,
        current_time
    ))

    times = cursor.fetchall()
    connection.close()

    return times


def create_appointment(telegram_id, schedule_id, doctor_id, service_id):
    connection = get_connection()
    try:
        connection.execute('BEGIN IMMEDIATE')
        patient = connection.execute('SELECT id FROM patients WHERE telegram_id = ?', (telegram_id,)).fetchone()
        if not patient:
            return 'patient', None
        now = datetime.now(ZoneInfo('Europe/Moscow'))
        slot = connection.execute('''SELECT s.date, s.time FROM schedule s
            JOIN doctor_services ds ON ds.doctor_id = s.doctor_id
            JOIN services v ON v.id = ds.service_id
            WHERE s.id = ? AND s.doctor_id = ? AND ds.service_id = ?
            AND v.duration = 30 AND s.is_available = 1
            AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.schedule_id = s.id AND a.status = 'active')''',
            (schedule_id, doctor_id, service_id)).fetchone()
        if not slot or ' '.join(slot) <= now.strftime('%Y-%m-%d %H:%M') or slot[0] > (now.date() + timedelta(days=13)).isoformat():
            return 'unavailable', None
        conflict = connection.execute('''SELECT 1 FROM appointments a JOIN schedule s ON s.id = a.schedule_id
            WHERE a.patient_id = ? AND a.status = 'active' AND s.date = ? AND s.time = ?''',
            (patient[0], *slot)).fetchone()
        if conflict:
            return 'conflict', None
        cursor = connection.execute('INSERT INTO appointments (patient_id, schedule_id, service_id) VALUES (?, ?, ?)',
            (patient[0], schedule_id, service_id))
        connection.commit()
        return 'ok', cursor.lastrowid
    except sqlite3.IntegrityError:
        return 'unavailable', None
    finally:
        connection.close()


def get_patient_appointments(telegram_id):
    connection = get_connection()
    try:
        return connection.execute('''SELECT a.id, d.full_name, v.name, s.date, s.time, v.price, a.status
            FROM appointments a JOIN patients p ON p.id = a.patient_id
            JOIN schedule s ON s.id = a.schedule_id JOIN doctors d ON d.id = s.doctor_id
            JOIN services v ON v.id = a.service_id WHERE p.telegram_id = ?
            ORDER BY s.date, s.time''', (telegram_id,)).fetchall()
    finally:
        connection.close()


def cancel_patient_appointment(telegram_id, appointment_id):
    connection = get_connection()
    try:
        now = datetime.now(ZoneInfo('Europe/Moscow')).strftime('%Y-%m-%d %H:%M')
        cursor = connection.execute('''UPDATE appointments SET status = 'cancelled'
            WHERE id = ? AND status = 'active'
            AND patient_id IN (SELECT id FROM patients WHERE telegram_id = ?)
            AND schedule_id IN (SELECT id FROM schedule WHERE date || ' ' || time > ?)''',
            (appointment_id, telegram_id, now))
        connection.commit()
        return cursor.rowcount == 1
    finally:
        connection.close()



