from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from database import get_connection
import sqlite3


def migrate_booking_prices(): #добавляет в БД поле для сохранения стоимости услуги на момент записи
    with closing(get_connection()) as c, c:
        c.execute('BEGIN IMMEDIATE')
        if 'booked_price' not in [r[1] for r in c.execute('PRAGMA table_info(appointments)')]:
            c.execute('ALTER TABLE appointments ADD COLUMN booked_price INTEGER')
        c.execute('UPDATE appointments SET booked_price = (SELECT price FROM services WHERE id = appointments.service_id) WHERE booked_price IS NULL')


def migrate_service_access(): # возможность ограничения доступности услуг по полу пациент
    with closing(get_connection()) as c, c:
        c.execute('BEGIN IMMEDIATE')
        if 'gender_restriction' not in [r[1] for r in c.execute('PRAGMA table_info(services)')]:
            c.execute("ALTER TABLE services ADD COLUMN gender_restriction TEXT NOT NULL DEFAULT 'all' CHECK(gender_restriction IN ('all','male','female'))")
            c.execute("UPDATE services SET gender_restriction='female' WHERE name='Приём гинеколога'")


def services_for_booking(telegram_id): #список доступных пациенту медицинских услуг
    with closing(get_connection()) as c:
        return c.execute("SELECT DISTINCT v.id, v.name, v.price FROM services v JOIN doctor_services ds ON ds.service_id=v.id JOIN patients p ON p.telegram_id=? WHERE v.duration=30 AND p.gender IN ('male','female') AND (v.gender_restriction='all' OR v.gender_restriction=p.gender) ORDER BY v.id", (telegram_id,)).fetchall()


def doctors_for_service(sid): # список врачей, оказывающих выбранную услугу
    with closing(get_connection()) as c:
        return c.execute('SELECT d.id,d.full_name,d.specialization,d.experience,v.name,v.price FROM doctors d JOIN doctor_services ds ON ds.doctor_id=d.id JOIN services v ON v.id=ds.service_id WHERE v.id=? AND v.duration=30 ORDER BY d.id',(sid,)).fetchall()


def book(telegram_id, slot_id, doctor_id, service_id, expected_price): #проверяет возможность записи и сохраняет её в базу данных и предотвращает двойное бронирование
    with closing(get_connection()) as c:
        try:
            c.execute('BEGIN IMMEDIATE')
            patient=c.execute('SELECT id, gender FROM patients WHERE telegram_id=?',(telegram_id,)).fetchone()
            if not patient: return 'patient', None
            if patient[1] not in ('male','female'): return 'gender', None
            access=c.execute('SELECT gender_restriction FROM services WHERE id=?',(service_id,)).fetchone()
            if not access or access[0] not in ('all',patient[1]): return 'restricted', None
            now=datetime.now(ZoneInfo('Europe/Moscow'))
            slot=c.execute('''SELECT s.date,s.time,v.price FROM schedule s JOIN doctor_services ds ON ds.doctor_id=s.doctor_id JOIN services v ON v.id=ds.service_id WHERE s.id=? AND s.doctor_id=? AND v.id=? AND v.duration=30 AND s.is_available=1 AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.schedule_id=s.id AND a.status='active')''',(slot_id,doctor_id,service_id)).fetchone()
            if not slot or ' '.join(slot[:2])<=now.strftime('%Y-%m-%d %H:%M') or slot[0]>(now.date()+timedelta(days=13)).isoformat(): return 'unavailable',None
            if slot[2]!=expected_price: return 'price',None
            if c.execute("SELECT 1 FROM appointments a JOIN schedule s ON s.id=a.schedule_id WHERE a.patient_id=? AND a.status='active' AND s.date=? AND s.time=?",(patient[0],*slot[:2])).fetchone(): return 'conflict',None
            aid=c.execute('INSERT INTO appointments(patient_id,schedule_id,service_id,booked_price) VALUES (?,?,?,?)',(patient[0],slot_id,service_id,slot[2])).lastrowid
            c.commit()
            return 'ok',aid
        except sqlite3.IntegrityError:
            return 'unavailable',None


def patient_records(telegram_id): #получает список записей конкретного пациента.
    with closing(get_connection()) as c:
        return c.execute('''SELECT a.id,d.full_name,v.name,s.date,s.time,COALESCE(a.booked_price,v.price),a.status FROM appointments a JOIN patients p ON p.id=a.patient_id JOIN schedule s ON s.id=a.schedule_id JOIN doctors d ON d.id=s.doctor_id JOIN services v ON v.id=a.service_id WHERE p.telegram_id=? ORDER BY s.date,s.time''',(telegram_id,)).fetchall()
