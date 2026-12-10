
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from database import get_connection


def generate_schedule(days=14):
    connection = get_connection()
    cursor = connection.cursor()

    # Получаем идентификаторы врачей
    cursor.execute("SELECT id FROM doctors")
    doctors = cursor.fetchall()

    # Текущая дата и время
    now = datetime.now(ZoneInfo("Europe/Moscow"))
    today = now.date()

    schedule = []

    for (doctor_id,) in doctors:

        for day in range(days):
            current_date = today + timedelta(days=day)

            # Режим работы в будни
            if current_date.weekday() < 5:
                start_hour = 8
                end_hour = 20

            # Режим работы в выходные
            else:
                start_hour = 9
                end_hour = 18

            # Формирование времени приёмов
            for hour in range(start_hour, end_hour):

                # Пропускаем обеденный перерыв
                if hour == 13:
                    continue

                for minute in (0, 30):

                    slot_datetime = datetime(
                        current_date.year,
                        current_date.month,
                        current_date.day,
                        hour,
                        minute,
                        tzinfo=now.tzinfo
                    )

                    # Пропускаем прошедшее время
                    if slot_datetime <= now:
                        continue

                    time_slot = f"{hour:02d}:{minute:02d}"

                    schedule.append((
                        doctor_id,
                        current_date.isoformat(),
                        time_slot,
                        1
                    ))

    cursor.executemany("""
        INSERT OR IGNORE INTO schedule
        (doctor_id, date, time, is_available)
        VALUES (?, ?, ?, ?)
    """, schedule)

    connection.commit()
    connection.close()

    print("Расписание врачей успешно обновлено!")
