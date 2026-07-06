"""
Modul utilitas untuk koneksi dan query database dbtokofaa.
Digunakan oleh app.py untuk operasi database.
"""
import mysql.connector
from mysql.connector import Error
import config


def get_db_connection():
    """Fungsi koneksi ke database dbtokofaa"""
    try:
        return mysql.connector.connect(
            host=config.DB_HOST,
            port=config.DB_PORT,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
            database=config.DB_NAME,
        )
    except Error as err:
        print(f"Koneksi ke {config.DB_NAME} Gagal: {err}")
        return None


def cari_stok_dan_harga(nama_barang: str):
    """Fungsi untuk mencari harga produk berdasarkan nama/keyword"""
    connection = get_db_connection()
    if not connection:
        return "Maaf, sistem toko sedang mengalami gangguan koneksi database."

    try:
        cursor = connection.cursor(dictionary=True)

        # MENCARI PRODUK menggunakan nama tabel 'products' dan kolom 'name'
        query = "SELECT name, price FROM products WHERE name LIKE %s"
        cursor.execute(query, (f"%{nama_barang}%",))
        hasil = cursor.fetchall()

        cursor.close()
        connection.close()

        if not hasil:
            return None  # Tidak ditemukan

        # Menyusun data dari tabel menjadi teks rapi untuk AI
        daftar_produk = []
        for produk in hasil:
            # Mengubah harga decimal menjadi angka bulat agar rapi saat dicetak
            harga_bulat = int(produk["price"])
            daftar_produk.append(
                f"- {produk['name']}: Harga Rp{harga_bulat:,} (Status: Ready)"
            )

        return "\n".join(daftar_produk)

    except Error as err:
        return f"Gagal membaca data dari database: {err}"

    finally:
        if 'connection' in locals() and connection.is_connected():
            connection.close()
