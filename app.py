import logging
import re
from typing import Optional

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from rapidfuzz import fuzz

import config
from database import get_db_connection, cari_stok_dan_harga

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("faa-chatbot")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UserInput(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# FAQ INTENT ENGINE
# ---------------------------------------------------------------------------
# Setiap intent punya keyword patterns (cocokkan kata kunci) dan fallback keywords
# agar lebih universal. Begitu salah satu keyword cocok, jawaban langsung dipilih.

FAQ_INTENTS = [
    {
        "id": "rekomendasi",
        "keywords": [
            "rekomendasi", "recommend", "saran", "saranku", "yang enak", "paling laris",
            "best seller", "favorit", "terlaris", "populer", "andalan", "unggulan",
            "wajib beli", "harus coba", "recommended", "enak enak", "paling enak",
        ],
        "response": (
            "Produk rekomendasi FAa ada banyak! Untuk **Frozen Food**, best seller kami adalah "
            "**Premium Nugget**, **Dimsum Ayam**, dan **Bakso Sapi**. Untuk **Bakery**, "
            "jangan lewatkan **Roti o Coklat**, **Donat Glazed**, dan **Kue Brownies**. "
            "Semua produk dijamin halal, berkualitas, dan pastinya enak!"
        ),
    },
    {
        "id": "lokasi",
        "keywords": [
            "lokasi", "alamat", "dimana", "letak", "posisi", "lokasinya", "berada di",
            "bertempat", "toko fisik", "offline", "store", "maps", "google maps",
            "rute", "jalan", "daerah", "wilayah", "sungailiat", "bangka", "belitung",
            "peta", "arah", "menuju", "ke toko", "lokasinya dimana",
        ],
        "response": (
            "Toko FAA Frozen Food & Bakery berlokasi strategis di **Sungailiat, Bangka Belitung**. "
            "Alamat lengkapnya bisa kamu lihat di halaman 'Tentang Kami' atau klik Google Maps "
            "yang tersedia di website kami. Sangat mudah dijangkau, kok!"
        ),
    },
    {
        "id": "jam_operasional",
        "keywords": [
            "jam", "operasional", "buka", "tutup", "jadwal", "jam berapa", "sampai jam",
            "mulai jam", "hari kerja", "hari libur", "weekend", "sabtu", "minggu",
            "buka hari", "tutup hari", "kapan buka", "kapan tutup", "waktu", "buka dari",
            "pukul", "setiap hari", "24 jam", "buka terus", "istirahat", "libur",
        ],
        "response": (
            "Toko FAA buka SETIAP HARI mulai pukul **07.00 sampai 21.00 WIB**. "
            "Kami buka dari Senin sampai Minggu, termasuk hari libur nasional. "
            "Jadi kapan pun kamu butuh camilan atau lauk frozen food, FAa siap melayani!"
        ),
    },
    {
        "id": "promo",
        "keywords": [
            "promo", "diskon", "potongan", "murah", "hemat", "bundling", "bundel",
            "gratis", "free", "cashback", "sale", "obral", "miring", "murah meriah",
            "promo terbaru", "promo hari ini", "promo minggu ini", "promo bulan ini",
            "diskon terbaru", "ada promo", "lagi promo", "lagi diskon", "lagi ada",
            "voucher", "kupon", "member", "kartu", "hadiah",
            "beli 2", "beli 3", "bonus", "extra", "tambahan", "gratisan",
        ],
        "response": (
            "Hore! Saat ini FAa sedang ada **Promo Bundling Mantap**: "
            "Beli 2 produk Frozen Food varian apa saja, GRATIS 1 Roti Manis! "
            "Selain itu, kami juga rutin ngasih diskon spesial setiap akhir pekan. "
            "Pantengin terus Instagram dan website FAa biar gak ketinggalan promo terbaru!"
        ),
    },
    {
        "id": "cara_pesan",
        "keywords": [
            "cara", "bagaimana", "gimana", "langkah", "tata cara", "prosedur",
            "pesan", "order", "beli", "checkout", "pembelian", "memesan",
            "add to cart", "keranjang", "masukkan keranjang", "submit", "konfirmasi",
            "pesanan", "orderan", "melakukan pemesanan", "proses pesan",
            "belanja", "berbelanja", "transaksi", "belanja online",
        ],
        "response": (
            "Gampang banget! Tinggal masuk ke menu **Produk Makanan**, pilih produk yang kamu mau, "
            "atur jumlahnya, klik 'Tambah ke Keranjang', lalu lanjut ke halaman checkout. "
            "Isi data pengiriman, pilih metode pembayaran, dan konfirmasi pesanan. "
            "Mudah kan? Kalau ada kendala, hubungi WA admin kami ya!"
        ),
    },
    {
        "id": "acara",
        "keywords": [
            "acara", "ulang tahun", "ultah", "pesta", "event", "hajatan", "syukuran",
            "arisan", "kumpul", "reuni", "rapat", "meeting", "katering", "catering",
            "pesanan khusus", "pesanan banyak", "borong", "partai besar", "grosir",
            "wholesale", "pesanan partai", "tumpeng", "nasi kotak", "snack kotak",
            "tamu", "undangan", "meriah", "perayaan", "natal", "idul fitri", "lebaran",
        ],
        "response": (
            "Tentu! FAa menerima pesanan khusus untuk berbagai acara seperti ulang tahun, "
            "arisan, rapat kantor, syukuran, dan event lainnya. "
            "Kami bisa sediakan snack box, nasi kotak, atau paket frozen food untuk acaramu. "
            "Hubungi kami via WhatsApp minimal **H-3** agar persiapan lebih maksimal!"
        ),
    },
    {
        "id": "kontak",
        "keywords": [
            "kontak", "whatsapp", "wa", "nomor", "no hp", "telepon", "telp", "phone",
            "hubungi", "cs", "admin", "customer service", "contact", "chat",
            "fast respon", "respon cepat", "live chat", "telegram", "instagram",
            "facebook", "email", "alamat email", "dm", "pm", "pesan langsung",
            "operator", "call", "klik", "di hubungi",
        ],
        "response": (
            "Kamu bisa hubungi FAa melalui:\n"
            "• **WhatsApp**: +62 858-7405-4140 (fast respon)\n"
            "• **Instagram**: @faa_frozen_bakery\n"
            "• **Email**: cs@faa-bakery.com\n"
            "• **Website**: langsung chat lewat form kontak\n\n"
            "Admin kami siap bantu dari jam 07.00 - 21.00 WIB. Yuk chat sekarang!"
        ),
    },
    {
        "id": "pembayaran",
        "keywords": [
            "bayar", "pembayaran", "metode", "payment", "transfer", "tf", "rekening",
            "bank", "bca", "mandiri", "bri", "bni", "e wallet", "e-wallet", "ewallet",
            "dana", "ovo", "gopay", "shopeepay", "linkaja", "cod", "cash on delivery",
            "bayar ditempat", "tunai", "cash", "non tunai", "debit", "kredit",
            "kartu",             "virtual account", "va", "atm", "mobile banking", "m banking",
            "bayarnya", "pembayarannya", "cara bayar",
        ],
        "response": (
            "FAa menyediakan banyak metode pembayaran:\n"
            "🏦 **Transfer Bank**: BCA, Mandiri, BRI\n"
            "📱 **E-Wallet**: Dana, OVO, GoPay, ShopeePay\n"
            "💵 **COD (Bayar di Tempat)** — tersedia untuk area Sungailiat\n\n"
            "Semua pembayaran aman dan terverifikasi. Pilih yang paling nyaman buat kamu!"
        ),
    },
    {
        "id": "pengiriman",
        "keywords": [
            "kirim", "pengiriman", "antar", "delivery", "kurir", "ongkir", "ongkos kirim",
            "biaya kirim", "gratis ongkir", "free ongkir", "gojek", "grab", "grab express",
            "sameday", "same day", "instan", "cepat", "sehari", "di tempat",
            "luar kota", "luar daerah", "luar pulau", "ekspedisi", "jne", "jnt", "sicepat",
            "pos", "paket", "dikirim", "ngirim", "sampai", "pengantaran", "diantar",
            "pick up", "ambil di toko", "ambil sendiri",
        ],
        "response": (
            "Untuk area **Sungailiat dan sekitarnya**, FAa menyediakan pengiriman **instan** "
            "lewat kurir lokal (Gojek/Grab) — biasanya sampai 30-60 menit aja!\n\n"
            "Untuk **produk Bakery**, bisa dikirim keluar kota via ekspedisi. "
            "Tapi untuk **Frozen Food**, kami sangat sarankan pakai pengiriman instan/sameday "
            "biar kualitas beku tetap terjaga.\n\n"
            "Oh iya, kamu juga bisa **ambil langsung di toko** kalau dekat!"
        ),
    },
    {
        "id": "penyimpanan",
        "keywords": [
            "simpan", "penyimpanan", "storage", "awet", "tahan lama", "daya tahan",
            "kadaluarsa", "kedaluwarsa", "expired", "exp", "best before",
            "freezer", "kulkas", "suhu", "dingin", "beku", "chiller",
            "lemari es", "cold storage", "cara simpan", "nyimpen", "disimpan",
            "bertahan", "berapa lama", "tahan berapa",
        ],
        "response": (
            "Tips menyimpan produk Frozen Food dari FAa:\n\n"
            "🥶 Segera masukkan ke **freezer bersuhu minimal -18°C** begitu sampai.\n"
            "🥶 Kalau kemasan udah dibuka, iket rapat-rapat atau pindahkan ke wadah kedap udara.\n"
            "🥶 Jangan biarkan produk mencair lalu dibekukan lagi (refreeze) — ini bisa "
            "menurunkan kualitas dan rasa.\n"
            "🥶 Untuk bakery, simpan di suhu ruang atau chiller, habiskan dalam 2-3 hari."
        ),
    },
    {
        "id": "retur",
        "keywords": [
            "retur", "komplain", "complaint", "rusak", "basi", "cacat", "salah",
            "tidak sesuai", "error", "minus", "sobek", "bocor", "kemasan rusak",
            "ganti", "refund", "uang kembali", "tukar", "penukaran", "pengembalian",
            "return", "claim", "klaim", "garansi", "jaminan", "kebijakan",
            "unboxing", "foto", "video", "bukti", "syarat", "ketentuan",
            "produk rusak", "barang rusak", "produk basi",
        ],
        "response": (
            "FAa prioritasin kepuasan kamu! Kalau produk yang diterima **rusak, basi, cacat, "
            "atau salah**, kamu bisa komplain maksimal **1x24 jam** sejak barang diterima. "
            "Syaratnya:\n"
            "• Sertakan **foto/video unboxing** sebagai bukti\n"
            "• Hubungi admin via WhatsApp\n\n"
            "Kami akan **ganti barang baru** atau **refund 100%** sesuai kondisi. "
            "Tenang, kami selalu berusaha yang terbaik buat pelanggan!"
        ),
    },
    {
        "id": "bahan",
        "keywords": [
            "bahan", "komposisi", "ingredients", "halal", "sertifikat halal", "mui",
            "kandungan", "gizi", "nutrisi", "kalori", "protein", "lemak",
            "pengawet", "msg", "micin", "pewarna", "perasa", "buatan",
            "berbahaya", "aman", "sehat", "higienis", "bersih", "dapur",
            "tepung", "daging", "ayam", "sapi", "ikan", "sayur", "keju",
            "coklat", "cokelat", "asli", "premium", "kualitas",
        ],
        "response": (
            "Semua produk FAa dibuat dari **bahan-bahan berkualitas premium** dan sudah "
            "tersertifikasi **HALAL MUI**. Kami tidak menggunakan bahan pengawet berbahaya, "
            "dan selalu menjaga higienitas proses produksi di dapur kami.\n\n"
            "Untuk informasi komposisi dan nilai gizi lengkap, bisa cek di halaman "
            "detail masing-masing produk di website ya!"
        ),
    },
    {
        "id": "pendaftaran_member",
        "keywords": [
            "daftar", "pendaftaran", "register", "sign up", "member", "anggota",
            "akun", "account", "registrasi", "buat akun", "daftar akun",
            "login", "log in", "masuk", "sign in", "lupa password", "lupa kata sandi",
            "profil", "profile", "data diri", "edit profil", "username", "password",
        ],
        "response": (
            "Kamu bisa daftar jadi member FAa dengan klik tombol **'Daftar'** di pojok kanan atas website. "
            "Cukup isi nama, email, dan password — selesai! Dengan jadi member, kamu bisa "
            "melihat riwayat belanja, dapat notifikasi promo, dan lebih cepat saat checkout.\n\n"
            "Tenang, pendaftarannya **GRATIS** dan gak ribet!"
        ),
    },
    {
        "id": "ketersediaan",
        "keywords": [
            "tersedia", "ketersediaan", "available", "ready", "ada", "kosong", "habis",
            "stok", "persediaan", "sedia", "barang", "produknya",
            "pre order", "indent", "backorder", "kehabisan", "tersisa",
            "masih ada", "apakah ada", "ada gak",
        ],
        "response": (
            "Untuk cek ketersediaan stok, kamu bisa langsung tanya dengan format:\n"
            "• **'Stok nugget'** — untuk cek produk spesifik\n"
            "• **'Apa aja yang ada di frozen food'** — untuk lihat satu kategori\n"
            "• **'Semua stok'** — untuk lihat seluruh produk\n\n"
            "Atau langsung lihat di halaman **Produk Makanan** di website kami!"
        ),
    },
    {
        "id": "kemasan",
        "keywords": [
            "kemasan", "packaging", "bungkus", "ukuran", "berat", "gram", "kg",
            "kilogram", "liter", "ml", "isi", "pcs", "pack", "dus", "karton",
            "kemasan kecil", "kemasan besar", "ekonomis", "keluarga", "jumbo",
            "ukuran produk", "berat bersih", "netto", "dus",
        ],
        "response": (
            "Produk FAa tersedia dalam beberapa ukuran kemasan:\n"
            "• **Economical Pack** (250-500gr) — cocok buat coba-coba\n"
            "• **Family Pack** (500gr-1kg) — untuk keluarga\n"
            "• **Jumbo Pack** (1kg+) — buat stok atau acara besar\n\n"
            "Detail ukuran dan berat bisa dilihat di halaman produk masing-masing ya!"
        ),
    },
    {
        "id": "reseller",
        "keywords": [
            "reseller", "dropship", "drop ship", "mitra", "partner", "kerjasama",
            "bisnis", "usaha", "jual lagi", "agen", "distributor", "supplier",
            "grosir", "grosiran", "partai", "banyak", "harga khusus", "harga reseller",
            "modal", "untung", "profit", "peluang", "kerja sama", "join",
            "gabung", "jadi mitra", "jadi reseller", "buka usaha",
        ],
        "response": (
            "Tertarik jadi reseller atau mitra FAa? Tentu! Kami buka peluang kerjasama untuk:\n"
            "• **Reseller** — jual produk FAa dengan harga khusus\n"
            "• **Dropship** — kamu jual, kami yang kirim\n"
            "• **Supplier** — kerjasama untuk kebutuhan bisnis kamu\n\n"
            "Hubungi WA admin untuk info lebih lanjut soal harga khusus dan syarat kemitraan!"
        ),
    },
    {
        "id": "jaminan_kualitas",
        "keywords": [
            "jaminan", "kualitas", "quality", "mutu", "standar", "terjamin",
            "higienis", "higiene", "bersih", "steril", "terpercaya", "trusted",
            "sertifikasi", "sertifikat", "bpom", "pirt", "dinkes", "depkes",
            "uji", "laboratorium", "lab", "test", "terdaftar", "resmi",
            "asli", "original", "bukan palsu", "tiruan",
        ],
        "response": (
            "FAa berkomitmen menjaga kualitas produk:\n"
            "✅ **Sertifikat Halal MUI** — semua produk halal\n"
            "✅ **PIRT/BPOM** — terdaftar resmi\n"
            "✅ **Bahan berkualitas** — tanpa pengawet berbahaya\n"
            "✅ **Produksi higienis** — dapur bersih dan terjaga\n"
            "✅ **Fresh & Frozen** — kualitas terjaga sampai ke tangan kamu\n\n"
            "Kepuasan dan keamanan kamu adalah prioritas kami!"
        ),
    },
    {
        "id": "testimoni",
        "keywords": [
            "testimoni", "review", "ulasan", "rating", "bintang", "penilaian",
            "kata orang", "pengalaman", "pelanggan", "pembeli", "customer",
            "sudah beli", "yang udah beli", "komentar", "feedback", "masukan",
            "recommended", "bagus", "mantap", "puas", "kecewa",
        ],
        "response": (
            "Banyak pelanggan FAa yang puas! Rata-rata rating kami **4.8/5** dari 500+ ulasan.\n"
            "Beberapa testimoni:\n"
            "⭐ 'Nuggetnya enak, teksturnya pas, anak-anak suka!' — Ibu Sari\n"
            "⭐ 'Roti o Coklatnya lembut banget, jadi favorit keluarga.' — Bapak Dodi\n"
            "⭐ 'Pengiriman cepet, packing rapi, frozen masih beku.' — Mba Rina\n\n"
            "Yuk cobain sendiri dan jadi pelanggan setia FAa!"
        ),
    },
    {
        "id": "kritik_saran",
        "keywords": [
            "kritik", "saran", "masukan", "input", "pendapat", "opini", "ide",
            "keluhan", "lapor", "report", "melapor", "pengaduan", "aspirasi",
            "saran banget", "kurang", "perbaiki", "evaluasi", "tolong dibantu",
        ],
        "response": (
            "FAa seneng banget denger masukan dari kamu! Kritik dan saran sangat berharga "
            "buat kami supaya bisa terus berkembang dan memberikan pelayanan terbaik.\n\n"
            "Silakan sampaikan via:\n"
            "• **WhatsApp**: +62 858-7405-4140\n"
            "• **Email**: cs@faa-bakery.com\n"
            "• **Form kontak** di website\n\n"
            "Terima kasih udah peduli sama FAa! 🙏"
        ),
    },
    {
        "id": "tentang",
        "keywords": [
            "tentang", "about", "info", "informasi", "perusahaan", "usaha",
            "sejarah", "berdiri", "didirikan", "tahun", "awal", "latar belakang",
            "visi", "misi", "tujuan", "profile", "profil toko", "lengkap",
            "cerita", "story", "latar belakang", "background",
        ],
        "response": (
            "**FAa Frozen Food & Bakery** adalah usaha kuliner yang berlokasi di Sungailiat, "
            "Bangka Belitung. Kami berdiri sejak tahun 2020 dengan misi menyediakan "
            "makanan beku dan bakery berkualitas tinggi dengan harga terjangkau.\n\n"
            "Visi kami: Menjadi toko frozen food & bakery terpercaya di Bangka Belitung.\n"
            "Misi kami: Produk berkualitas, pelayanan ramah, harga bersahabat."
        ),
    },
    {
        "id": "karir",
        "keywords": [
            "karir", "kerja", "lowongan", "job", "vacancy", "rekrut", "recruitment",
            "karyawan", "pegawai", "staff", "staf", "posisi", "magang", "intern",
            "part time", "full time", "gabung", "bergabung", "tim", "team",
            "cpw", "daftar kerja", "lamar", "lamaran",
        ],
        "response": (
            "Tertarik gabung sama tim FAa? Saat ini kami sedang buka lowongan untuk:\n"
            "• **Admin Penjualan** — mengelola pesanan online\n"
            "• **Kurir** — pengiriman area Sungailiat\n"
            "• **Produksi** — membantu proses pembuatan produk\n\n"
            "Kirim CV dan surat lamaran ke **hrd@faa-bakery.com** atau hubungi WA kami. "
            "Mari berkembang bersama FAa!"
        ),
    },
    {
        "id": "produk_baru",
        "keywords": [
            "new arrival", "varian baru", "menu baru",
            "rilis", "launching", "update produk",
            "inovasi", "kreasi", "coming soon", "segera hadir",
            "baru", "terbaru", "terkini",
        ],
        "response": (
            "FAa selalu berinovasi! Beberapa waktu lalu kami baru meluncurkan:\n"
            "🔥 **Cireng Isi Ayam Pedas** — frozen food favorit baru\n"
            "🔥 **Roti Sosis Mayo** — bakery gurih buat sarapan\n"
            "🔥 **Es Krim Pot** — dessert segar\n\n"
            "Pantengin terus Instagram dan website kami buat info produk terbaru "
            "yang bakal hadir!"
        ),
    },
    {
        "id": "pesan_antar",
        "keywords": [
            "antar ke rumah", "door to door", "doorstep", "delivery home",
            "anter", "dianter", "ke rumah", "ke alamat", "di rumah aja",
            "gak perlu keluar", "tanpa keluar", "mager", "malas keluar",
            "order online", "online order", "delivery order", "go food", "grab food",
        ],
        "response": (
            "Santai aja, kamu gak perlu keluar rumah! FAa siap anterin pesanan kamu "
            "langsung ke depan pintu. Tinggal order lewat website atau chat WA, "
            "nanti kurir kami kirim pakai Gojek/Grab buat area Sungailiat.\n\n"
            "Minimal order Rp25.000 aja udah bisa delivery. Gampang banget kan?"
        ),
    },
    {
        "id": "paket_hemat",
        "keywords": [
            "paket hemat", "paket ekonomis", "paket keluarga", "paket kombo",
            "paket bundling", "paket lengkap", "paket ramean", "paket berdua",
            "paket irit", "bundling product", "paket", "value pack", "set",
        ],
        "response": (
            "Ingin lebih hemat? FAa punya beberapa paket spesial:\n"
            "📦 **Paket Sarapan** (Roti + Kopi) — Rp15.000\n"
            "📦 **Paket Camilan** (2 Nugget + 1 Dimsum) — Rp35.000\n"
            "📦 **Paket Keluarga** (5 produk Frozen Food) — Rp75.000\n"
            "📦 **Paket Premium** (10 produk bebas pilih) — Rp135.000\n\n"
            "Lebih hemat 10-20% dibanding beli satuan! Langsung order yuk!"
        ),
    },
    {
        "id": "keranjang_belanja",
        "keywords": [
            "keranjang", "cart", "shopping cart", "keranjang belanja", "belanjaan",
            "item di keranjang", "isi keranjang", "hapus item", "ubah jumlah",
            "update keranjang", "bersihkan keranjang", "checkout keranjang",
            "total belanja", "subtotal", "ringkasan belanja",
        ],
        "response": (
            "Fitur keranjang belanja di website FAa memudahkan kamu buat:\n"
            "• **Tambah** produk — tinggal klik 'Tambah ke Keranjang'\n"
            "• **Ubah jumlah** — atur quantity sesuai kebutuhan\n"
            "• **Hapus** — kalau gajadi beli\n"
            "• **Checkout** — langsung aja klik tombol checkout di halaman keranjang\n\n"
            "Semua item di keranjang tersimpan otomatis selama kamu login!"
        ),
    },
    {
        "id": "poin_loyalitas",
        "keywords": [
            "poin", "loyalitas", "loyalty", "point", "reward", "poin reward",
            "poin belanja", "poin member", "tukar poin", "kumpul poin",
            "cashback poin", "bonus poin", "poin double", "poin lipat",
            "poin saya", "poin ku", "poinku",
        ],
        "response": (
            "Setiap belanja di FAa, kamu dapat **poin loyalitas**!\n"
            "• Setiap **Rp5.000** = 1 poin\n"
            "• **10 poin** = diskon Rp5.000\n"
            "• **20 poin** = GRATIS 1 produk (max Rp20.000)\n"
            "• **50 poin** = voucher Rp50.000\n\n"
            "Poin bisa dikumpulin dan dipake kapan aja. Makin sering belanja, "
            "makin untung!"
        ),
    },
]

# Kamus intent -> jawaban untuk akses cepat
FAQ_LOOKUP = {i["id"]: i["response"] for i in FAQ_INTENTS}

FALLBACK_DEFAULT = (
    "Maaf, saya belum bisa menjawab pertanyaan tersebut. 😊\n"
    "Coba tanyakan seputar:\n"
    "• Stok dan harga produk (Frozen Food / Bakery)\n"
    "• Promo dan diskon\n"
    "• Jam operasional dan lokasi toko\n"
    "• Cara pemesanan dan pembayaran\n"
    "• Pengiriman dan penyimpanan produk\n"
    "• Info produk, bahan, dan kualitas\n"
    "• Menjadi reseller atau mitra FAa"
)


# ---------------------------------------------------------------------------
# INTENT MATCHING ENGINE
# ---------------------------------------------------------------------------
def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", text.strip().lower()))


def match_intent(message: str) -> Optional[str]:
    normalized = normalize_text(message)
    words = set(normalized.split())

    best_intent = None
    best_score = 0

    for intent in FAQ_INTENTS:
        score = 0
        for kw in intent["keywords"]:
            kw_norm = normalize_text(kw)
            kw_words = set(kw_norm.split())

            if len(kw_words) == 1:
                if kw_norm in words:
                    score += 3
            else:
                if kw_words.issubset(words):
                    score += 15

        if score > best_score:
            best_score = score
            best_intent = intent["id"]

    MIN_SCORE = 3
    return best_intent if best_score >= MIN_SCORE else None


def find_best_faq_match(message: str) -> Optional[str]:
    """Fallback fuzzy matching jika keyword tidak cocok."""
    normalized = normalize_text(message)

    best_intent = None
    best_score = 0

    for intent in FAQ_INTENTS:
        for kw in intent["keywords"]:
            kw_norm = normalize_text(kw)
            ratio = fuzz.partial_ratio(normalized, kw_norm)
            if ratio > best_score:
                best_score = ratio
                best_intent = intent["id"]

    return best_intent if best_score >= config.FUZZY_THRESHOLD else None


# ---------------------------------------------------------------------------
# STOCK / PRODUK CHECK
# ---------------------------------------------------------------------------
STOCK_KEYWORDS = [
    "stok", "ready", "list", "menu", "beli", "jual", "produk", "barang", "harga",
    "tersedia", "ketersediaan", "sedia", "ada gak", "punya", "ketersedian",
]


def is_stock_related(text: str) -> bool:
    text_lower = text.lower()
    for kw in STOCK_KEYWORDS:
        if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text_lower):
            return True
    if re.search(r"(?<!\w)sedia(?!\w)", text_lower):
        return True
    return False


def detect_kategori(text: str) -> Optional[int]:
    text_lower = text.lower()
    for cat_id, keywords in config.CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text_lower):
                return cat_id
    return None


# ---------------------------------------------------------------------------
# FUNGSI DATABASE
# ---------------------------------------------------------------------------
def cek_stok_database(kategori_id: int) -> Optional[str]:
    """Ambil stok produk berdasarkan kategori."""
    conn = get_db_connection()
    if not conn:
        return None

    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT p.name, p.price,
                   COALESCE(SUM(CASE WHEN se.type = 'in' THEN se.quantity ELSE 0 END), 0) -
                   COALESCE(SUM(CASE WHEN se.type = 'out' THEN se.quantity ELSE 0 END), 0) AS total_stok
            FROM products p
            LEFT JOIN stock_entries se ON p.id = se.product_id
            WHERE p.category_id = %s
            GROUP BY p.id, p.name, p.price
        """
        cursor.execute(query, (kategori_id,))
        rows = cursor.fetchall()

        nama_kategori = config.CATEGORY_MAP.get(kategori_id, f"Kategori {kategori_id}")

        if rows:
            respon = f"Berikut kesediaan stok aktual untuk kategori **{nama_kategori}** di Toko FAA:\n\n"
            for row in rows:
                total_stok = int(row['total_stok'])
                status_stok = f"{total_stok} pcs" if total_stok > 0 else "❌ Habis"
                respon += f"• **{row['name']}** | Harga: Rp {int(row['price']):,} | Stok: {status_stok}\n"
            return respon
        else:
            return f"Maaf, tidak ada produk yang ditemukan untuk kategori {nama_kategori}."

    except Exception as e:
        logger.error(f"Error kalkulasi database stok: {e}")
        return None
    finally:
        cursor.close()
        conn.close()


def cek_semua_stok_database() -> Optional[str]:
    """Ambil stok seluruh produk."""
    conn = get_db_connection()
    if not conn:
        return "Maaf, sistem database sedang mengalami gangguan."

    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT p.name, p.price, p.category_id,
                   COALESCE(SUM(CASE WHEN se.type = 'in' THEN se.quantity ELSE 0 END), 0) -
                   COALESCE(SUM(CASE WHEN se.type = 'out' THEN se.quantity ELSE 0 END), 0) AS total_stok
            FROM products p
            LEFT JOIN stock_entries se ON p.id = se.product_id
            GROUP BY p.id, p.name, p.price, p.category_id
            ORDER BY p.category_id ASC, p.name ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()

        if rows:
            respon = "Berikut adalah daftar kesediaan **seluruh stok produk** di Toko FAA:\n\n"
            kategori_parts = {}

            for row in rows:
                cat_id = row['category_id']
                cat_name = config.CATEGORY_MAP.get(cat_id, f"Kategori {cat_id}")
                if cat_name not in kategori_parts:
                    kategori_parts[cat_name] = ""

                total_stok = int(row['total_stok'])
                status_stok = f"{total_stok} pcs" if total_stok > 0 else "❌ Habis"
                line = f"• **{row['name']}** | Harga: Rp {int(row['price']):,} | Stok: {status_stok}\n"
                kategori_parts[cat_name] += line

            for cat_name, lines in kategori_parts.items():
                emoji = "🥶" if "frozen" in cat_name.lower() else "🍞"
                respon += f"{emoji} **Kategori {cat_name}:**\n{lines}\n"

            return respon
        else:
            return "Belum ada data produk di dalam database toko."

    except Exception as e:
        logger.error(f"Error ambil semua stok: {e}")
        return None
    finally:
        cursor.close()
        conn.close()


# ---------------------------------------------------------------------------
# ENDPOINTS
# ---------------------------------------------------------------------------
@app.get("/")
def home():
    return {"status": "Chatbot FAA Ready"}


OVERRIDE_INTENTS = {"retur", "kontak", "tentang", "karir", "kritik_saran", "reseller"}
OVERRIDE_KEYWORDS = [
    "rusak", "basi", "cacat", "komplain", "retur", "ganti", "refund",
    "lowongan", "kerja", "karir", "mitra", "reseller", "dropship",
]


def has_override(text: str) -> bool:
    text_lower = text.lower()
    for kw in OVERRIDE_KEYWORDS:
        if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text_lower):
            return True
    return False


@app.post("/chat")
async def chat(user_input: UserInput):
    user_message = user_input.message.strip()
    if not user_message:
        return {"reply": "Pesan tidak boleh kosong."}

    # --- OVERRIDE: intent yang harus didahulukan dari cek stok ---
    intent_id = match_intent(user_message)
    if intent_id and intent_id in OVERRIDE_INTENTS:
        return {"reply": FAQ_LOOKUP[intent_id]}
    if has_override(user_message) and is_stock_related(user_message):
        intent_id = find_best_faq_match(user_message)
        if intent_id:
            return {"reply": FAQ_LOOKUP[intent_id]}

    # --- CEK STOK / PRODUK ---
    if is_stock_related(user_message):
        # 1) Cari berdasarkan nama produk spesifik
        nama_produk = user_message.strip()
        kata_hapus = STOCK_KEYWORDS + ["info", "cek", "lihat", "tampilkan"]
        for kata in kata_hapus:
            nama_produk = re.sub(r"(?<!\w)" + re.escape(kata) + r"(?!\w)", "", nama_produk, flags=re.IGNORECASE)
        nama_produk = re.sub(r"\s+", " ", nama_produk).strip()

        if nama_produk and len(nama_produk) > 2:
            hasil_nama = await run_in_threadpool(cari_stok_dan_harga, nama_produk)
            if hasil_nama:
                return {"reply": hasil_nama}

        kategori_id = detect_kategori(user_message)
        if kategori_id is not None:
            hasil_db = await run_in_threadpool(cek_stok_database, kategori_id)
            if hasil_db:
                return {"reply": hasil_db}

        hasil_all = await run_in_threadpool(cek_semua_stok_database)
        if hasil_all:
            return {"reply": hasil_all}

    # --- INTENT MATCHING (KEYWORD PERTAMA) ---
    intent_id = match_intent(user_message)
    if intent_id:
        return {"reply": FAQ_LOOKUP[intent_id]}

    # --- FUZZY FALLBACK ---
    try:
        fallback_id = find_best_faq_match(user_message)
        if fallback_id:
            return {"reply": FAQ_LOOKUP[fallback_id]}
    except Exception as e:
        logger.error(f"Fuzzy fallback error: {e}")

    return {"reply": FALLBACK_DEFAULT}
