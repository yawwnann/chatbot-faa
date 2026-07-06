import os
from dotenv import load_dotenv

# Memuat file .env
load_dotenv()

# ==========================
# CONFIG DATABASE
# ==========================
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "4000"))
DB_NAME = os.getenv("DB_DATABASE", "dbtokofaa")
DB_USER = os.getenv("DB_USERNAME", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# ==========================
# PEMBATAS AMBANG FUZZY MATCH
# ==========================
FUZZY_THRESHOLD = 65.0

# ==========================
# KATEGORI PRODUK
# ==========================
CATEGORY_MAP = {
    1: "Frozen Food",
    2: "Bakery",
}

# Kata kunci untuk mendeteksi kategori dari pertanyaan user
CATEGORY_KEYWORDS = {
    1: ["frozen", "beku", "ayam", "nugget", "sosis", "bakso", "dimsum"],
    2: ["bakery", "roti", "kue", "donut", "donat", "coklat", "cokelat", "manis"],
}