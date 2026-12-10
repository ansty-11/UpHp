from database import get_connection, init_db


def seed_db():
    connection = get_connection()
    cursor = connection.cursor()

    # Список врачей
    doctors = [
        (1, "Иванова Анна Сергеевна", "Терапевт", 12),
        (2, "Петров Алексей Викторович", "Кардиолог", 15),
        (3, "Смирнова Елена Андреевна", "Гинеколог", 10),
        (4, "Кузнецов Дмитрий Олегович", "Невролог", 8),
        (5, "Соколова Мария Игоревна", "Эндокринолог", 11),
        (6, "Волкова Ольга Павловна", "Дерматолог", 9)
    ]

    # Добавление врачей
    cursor.executemany("""
        INSERT OR IGNORE INTO doctors
        (id, full_name, specialization, experience)
        VALUES (?, ?, ?, ?)
    """, doctors)

    # Список медицинских услуг
    services = [
        (1, "Приём терапевта",
         "Консультация и первичный осмотр", 1800, 30),

        (2, "Приём кардиолога",
         "Консультация по заболеваниям сердца", 2500, 30),

        (3, "Приём гинеколога",
         "Консультация и гинекологический осмотр", 2300, 30),

        (4, "Приём невролога",
         "Консультация по заболеваниям нервной системы", 2200, 30),

        (5, "Приём эндокринолога",
         "Консультация по эндокринным заболеваниям", 2400, 30),

        (6, "Приём дерматолога",
         "Консультация по заболеваниям кожи", 2000, 30)
    ]

    # Добавление медицинских услуг
    cursor.executemany("""
        INSERT OR IGNORE INTO services
        (id, name, description, price, duration)
        VALUES (?, ?, ?, ?, ?)
    """, services)

    # Связь врачей с услугами
    doctor_services = [
        (1, 1),
        (2, 2),
        (3, 3),
        (4, 4),
        (5, 5),
        (6, 6)
    ]

    cursor.executemany("""
            INSERT OR IGNORE INTO doctor_services
            (doctor_id, service_id)
            VALUES (?, ?)
        """, doctor_services)

    connection.commit()
    connection.close()

    print("База данных успешно заполнена!")


if __name__ == "__main__":
    init_db()
    seed_db()
