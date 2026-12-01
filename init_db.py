"""Створює таблиці, функцію й тригери та (за бажанням) наповнює БД демо-даними.

Запуск:
    python init_db.py            # схема + демо-дані
    python init_db.py --no-seed  # лише схема (порожня БД)

УВАГА: скрипт видаляє старі таблиці проєкту і створює їх заново.
"""
import sys
from pathlib import Path

import db

SQL_DIR = Path(__file__).parent / "sql"


def run_file(cur, name):
    sql = (SQL_DIR / name).read_text(encoding="utf-8")
    cur.execute(sql)
    print(f"  виконано {name}")


def main():
    seed = "--no-seed" not in sys.argv
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            run_file(cur, "schema.sql")
            if seed:
                run_file(cur, "seed.sql")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print("Готово: база даних ініціалізована.")


if __name__ == "__main__":
    main()