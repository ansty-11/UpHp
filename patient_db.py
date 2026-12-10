from database import get_connection


def migrate_patients():
    with get_connection() as conn:
        columns = {row[1] for row in conn.execute('PRAGMA table_info(patients)')}
        if 'gender' not in columns:
            conn.execute("ALTER TABLE patients ADD COLUMN gender TEXT CHECK(gender IN ('male', 'female'))")
    conn.close()


def get_profile(telegram_id):
    conn = get_connection()
    try:
        return conn.execute('SELECT id, full_name, phone, gender FROM patients WHERE telegram_id = ?', (telegram_id,)).fetchone()
    finally:
        conn.close()


def register_patient(telegram_id, full_name, phone, gender):
    conn = get_connection()
    try:
        with conn:
            conn.execute('INSERT INTO patients (telegram_id, full_name, phone, gender) VALUES (?, ?, ?, ?) ON CONFLICT(telegram_id) DO NOTHING', (telegram_id, full_name, phone, gender))
    finally:
        conn.close()


def update_profile(telegram_id, field, value):
    if field not in ('full_name', 'phone', 'gender'):
        raise ValueError('Unknown profile field')
    conn = get_connection()
    try:
        with conn:
            conn.execute(f'UPDATE patients SET {field} = ? WHERE telegram_id = ?', (value, telegram_id))
    finally:
        conn.close()
