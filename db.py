import os
from contextlib import contextmanager
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, '.env'))

class Database:
    def __init__(self):
        self.config = {
            'host': os.getenv('DB_HOST', 'localhost'), 'port': int(os.getenv('DB_PORT', '5432')),
            'dbname': os.getenv('DB_NAME', 'flower_network'), 'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', '')
        }

    def connect(self):
        return psycopg.connect(**self.config, row_factory=dict_row, connect_timeout=5)

    @contextmanager
    def transaction(self):
        conn = self.connect()
        try:
            with conn.transaction():
                yield conn
        finally:
            conn.close()

    def query(self, sql, params=()):
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                if cur.description:
                    return cur.fetchall()
                return []

    def execute(self, sql, params=()):
        with self.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchone() if cur.description else None

    def scalar(self, sql, params=(), default=None):
        rows = self.query(sql, params)
        return next(iter(rows[0].values())) if rows else default

    def ensure_admin(self):
        if self.scalar('SELECT COUNT(*) FROM users', default=0) == 0:
            import hashlib, os, base64
            salt = os.urandom(16)
            digest = hashlib.pbkdf2_hmac('sha256', b'admin123', salt, 310000)
            password_hash = 'pbkdf2_sha256$310000$' + base64.b64encode(salt).decode() + '$' + base64.b64encode(digest).decode()
            role_id = self.scalar("SELECT id FROM roles WHERE name='Администратор'")
            self.execute('INSERT INTO users(username,password_hash,role_id) VALUES (%s,%s,%s)',
                         ('admin', password_hash, role_id))
