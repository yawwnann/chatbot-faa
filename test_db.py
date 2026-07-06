import mysql.connector
from dotenv import load_dotenv
import os

load_dotenv()

config = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "4000")),
    "user": os.getenv("DB_USERNAME"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_DATABASE"),
    "ssl_ca": os.path.join(os.path.dirname(__file__), "isrgrootx1.pem"),
    "ssl_verify_cert": True,
}

try:
    conn = mysql.connector.connect(**config)
    cursor = conn.cursor()
    cursor.execute("SELECT 1 AS test, VERSION() AS version")
    row = cursor.fetchone()
    print(f"Koneksi berhasil!")
    print(f"Test query: {row[0]}")
    print(f"TiDB version: {row[1]}")

    cursor.execute("SHOW DATABASES")
    dbs = [r[0] for r in cursor.fetchall()]
    print(f"Databases: {dbs}")

    cursor.close()
    conn.close()
except Exception as e:
    print(f"Koneksi gagal: {e}")
