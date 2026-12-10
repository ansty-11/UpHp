import asyncio
import logging
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from database import get_connection


REMINDER_MINUTES = (1440, 120)
#REMINDER_MINUTES = (1440, 120)
CHECK_SECONDS = 30
TZ = ZoneInfo('Europe/Moscow')
logger = logging.getLogger(__name__)


def init_reminders():
    with closing(get_connection()) as c, c:
        c.execute('''CREATE TABLE IF NOT EXISTS sent_reminders (
            appointment_id INTEGER NOT NULL,
            minutes_before INTEGER NOT NULL,
            sent_at TEXT NOT NULL,
            PRIMARY KEY (appointment_id, minutes_before),
            FOREIGN KEY (appointment_id) REFERENCES appointments(id)
        )''')


def pending_reminders(now):
    with closing(get_connection()) as c:
        rows = c.execute('''SELECT a.id, p.telegram_id, s.date, s.time
            FROM appointments a JOIN patients p ON p.id=a.patient_id
            JOIN schedule s ON s.id=a.schedule_id
            WHERE a.status='active' AND s.date || ' ' || s.time > ?
            AND s.date || ' ' || s.time <= ?''',
            (now.strftime('%Y-%m-%d %H:%M'),
             (now + timedelta(minutes=max(REMINDER_MINUTES))).strftime('%Y-%m-%d %H:%M'))).fetchall()
        sent = set(c.execute('SELECT appointment_id, minutes_before FROM sent_reminders'))
    result = []
    for aid, uid, date, time in rows:
        start = datetime.fromisoformat(f'{date}T{time}').replace(tzinfo=TZ)
        remaining = (start-now).total_seconds()/60
        # Отправляем только ближайшее актуальное напоминание.
        for minutes in sorted(REMINDER_MINUTES):
            if 0 < remaining <= minutes:
                if (aid, minutes) not in sent:
                    result.append((aid, uid, date, time, minutes))
                break
    return result


def still_active(aid, minutes):
    with closing(get_connection()) as c:
        return c.execute('''SELECT 1 FROM appointments a JOIN schedule s ON s.id=a.schedule_id
            WHERE a.id=? AND a.status='active' AND s.date || ' ' || s.time > ?
            AND NOT EXISTS (SELECT 1 FROM sent_reminders r WHERE r.appointment_id=a.id AND r.minutes_before=?)''',
            (aid, datetime.now(TZ).strftime('%Y-%m-%d %H:%M'), minutes)).fetchone() is not None


def mark_sent(aid, minutes):
    with closing(get_connection()) as c, c:
        c.execute('INSERT OR IGNORE INTO sent_reminders VALUES (?, ?, ?)',
                  (aid, minutes, datetime.now(TZ).isoformat()))


async def reminder_loop(bot):
    while True:
        try:
            for aid, uid, date, time, minutes in pending_reminders(datetime.now(TZ)):
                if not still_active(aid, minutes):
                    continue
                try:
                    # Не включаем медицинскую специальность и ФИО в уведомление.
                    await bot.send_message(uid, '🔔 Напоминание о записи в UpHp\n\n'
                        f'Дата: {datetime.fromisoformat(date).strftime("%d.%m.%Y")}\n'
                        f'Время: {time} (МСК)\n\n'
                        'Подробности доступны в разделе «📋 Мои записи».', parse_mode=None)
                    mark_sent(aid, minutes)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning('Не удалось отправить напоминание №%s: %s', aid, type(exc).__name__)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('Ошибка проверки напоминаний')
        await asyncio.sleep(CHECK_SECONDS)
