import sqlite3
from datetime import datetime

DB_NAME = "music_mood.db"

def get_connection():
    connection = sqlite3.connect(DB_NAME)
    return connection

def init_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS mood_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                mood TEXT NOT NULL,
                genre TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                event TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()

def save_mood(user_id, mood, genre):
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO mood_history (user_id, mood, genre, created_at) VALUES (?, ?, ?, ?)",
            (user_id, mood, genre, datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        connection.commit()

def get_mood_history(user_id, limit=10):
    with get_connection() as connection:
        cursor = connection.execute(
            """SELECT mood, genre, created_at FROM mood_history
               WHERE user_id = ? ORDER BY id DESC LIMIT ?""",
            (user_id, limit)
        )
        return cursor.fetchall()

def log_event(user_id, event, details=""):
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO events (user_id, event, details, created_at) VALUES (?, ?, ?, ?)",
            (user_id, event, details, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        connection.commit()
