"""Налаштування підключення до PostgreSQL.

Якщо в тебе інший пароль або порт, просто зміни значення нижче
(або задай змінні середовища DB_PASSWORD, DB_PORT і т.д.).
"""
import os

DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_NAME = os.environ.get("DB_NAME", "restaurant")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")   # <-- ТВІЙ пароль від PostgreSQL

SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")