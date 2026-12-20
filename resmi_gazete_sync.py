import os
import json
import requests
from bs4 import BeautifulSoup
from datetime import datetime

DATA_DIR = os.path.join("data", "resmi_gazete")
LOG_FILE = os.path.join("data", "last_sync.json")
os.makedirs(DATA_DIR, exist_ok=True)


def fetch_daily_resmi_gazete(target_date=None):
    """Belirtilen tarihin (varsayılan: bugün) Resmi Gazete başlıklarını çeker."""
    if target_date is None:
        target_date = datetime.now()

    date_str = target_date.strftime("%Y%m%d")
    year = target_date.strftime("%Y")
    month = target_date.strftime("%m")
    url = f"https://www.resmigazete.gov.tr/eskiler/{year}/{month}/{date_str}.htm"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Kontrol ediliyor: {url}")
    response = requests.get(url, headers=headers, timeout=20)
    response.encoding = response.apparent_encoding or "utf-8"

    if response.status_code != 200:
        raise RuntimeError(f"Resmi Gazete sayfasına ulaşılamadı (HTTP {response.status_code})")

    soup = BeautifulSoup(response.text, "html.parser")
    items = []
    keywords = ["kanun", "yönetmelik", "tebliğ", "karar", "değişiklik", "teşvik"]

    for link in soup.find_all("a", href=True):
        title = " ".join(link.get_text().split())
        href = link["href"]

        if not title or len(title) < 10:
            continue

        lower_title = title.lower()
        if any(k in lower_title for k in keywords):
            full_url = href if href.startswith("http") else f"https://www.resmigazete.gov.tr/eskiler/{year}/{month}/{href.lstrip('./')}"
            items.append({
                "tarih": target_date.strftime("%Y-%m-%d"),
                "baslik": title,
                "url": full_url,
                "durum": "yeni_tespit"
            })

    # Tekrar edenleri temizle
    unique_items = list({item["url"]: item for item in items}.values())

    output_path = os.path.join(DATA_DIR, f"rg_{date_str}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(unique_items, f, ensure_ascii=False, indent=2)

    sync_status = {
        "son_kontrol": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tarih": target_date.strftime("%Y-%m-%d"),
        "bulunan_kayit": len(unique_items),
        "dosya": output_path,
        "durum": "Basarili"
    }
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(sync_status, f, ensure_ascii=False, indent=2)

    print(f"Tamamlandı! {len(unique_items)} ilgili kayıt kaydedildi -> {output_path}")
    return unique_items


if __name__ == "__main__":
    try:
        fetch_daily_resmi_gazete()
    except Exception as e:
        error_status = {
            "son_kontrol": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "durum": f"Hata: {e}"
        }
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(error_status, f, ensure_ascii=False, indent=2)
        print(f"HATA OLUŞTU: {e}")