"""Допоміжні функції для роботи з PostgreSQL через psycopg2."""
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import g

import config


def connect():
    """Нове підключення (використовується й у init_db.py)."""
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        client_encoding="UTF8",
        cursor_factory=RealDictCursor,
    )


def get_db():
    """Одне підключення на один HTTP-запит."""
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query_all(sql, params=()):
    """SELECT, що повертає список рядків (словників)."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        conn.commit()
        return rows
    except Exception:
        conn.rollback()
        raise


def query_one(sql, params=()):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=(), returning=False):
    """INSERT/UPDATE/DELETE в окремій короткій транзакції.
    При помилці робить rollback і прокидає виняток далі."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            result = cur.fetchone() if returning else None
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise