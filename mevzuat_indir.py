import time
import requests
from bs4 import BeautifulSoup
from pathlib import Path

ANA_KLASOR = Path(__file__).resolve().parent

HAM_VERI = ANA_KLASOR / "ham_veri"
TEMIZ_VERI = ANA_KLASOR / "temiz_veri"

HAM_VERI.mkdir(exist_ok=True)
TEMIZ_VERI.mkdir(exist_ok=True)

print("Klasörler başarıyla oluşturuldu.")

KANUNLAR = {
    "2004": "İcra ve İflas Kanunu",
    "2709": "Türkiye Cumhuriyeti Anayasası",
    "2918": "Karayolları Trafik Kanunu",
    "4721": "Türk Medeni Kanunu",
    "4857": "İş Kanunu",
    "5237": "Türk Ceza Kanunu",
    "5271": "Ceza Muhakemesi Kanunu",
    "5326": "Kabahatler Kanunu",
    "6098": "Türk Borçlar Kanunu",
    "6100": "Hukuk Muhakemeleri Kanunu",
    "6102": "Türk Ticaret Kanunu",
    "6325": "Hukuk Uyuşmazlıklarında Arabuluculuk Kanunu",
    "6502": "Tüketicinin Korunması Hakkında Kanun"
}

print(f"Toplam kanun sayısı: {len(KANUNLAR)}")

basarili = 0

for numara, isim in KANUNLAR.items():

    dosya = HAM_VERI / f"{numara}.htm"

    if not dosya.exists():
        print(f"❌ {isim} bulunamadı.")
        continue

    icerik = dosya.read_bytes()

    soup = BeautifulSoup(icerik, "html.parser")

    metin = soup.get_text(" ", strip=True)

    if numara in metin and len(metin) > 5000:
        print(f"✅ {numara} - {isim} | {len(metin)} karakter")
        basarili += 1
    else:
        print(f"⚠️ {numara} - İçerik kontrol edilmeli.")

print(f"\nBaşarılı ön kontrol: {basarili}/13")