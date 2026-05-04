import sqlite3
from datetime import datetime
from config import DB_PATH

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # Таблиця тварин
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            animal_type TEXT,
            breed TEXT,
            age INTEGER,
            price REAL,
            description TEXT,
            photo_id TEXT,
            available INTEGER DEFAULT 1
        )
    """)

    # Таблиця замовлень
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            pet_id INTEGER,
            pet_name TEXT,
            price REAL,
            status TEXT DEFAULT 'pending',
            phone TEXT,
            address TEXT,
            created_at TEXT
        )
    """)

    # Таблиця відгуків
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feedbacks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            text TEXT,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()
    print("✅ База даних успішно ініціалізована!")

if __name__ == "__main__":
    init_db()