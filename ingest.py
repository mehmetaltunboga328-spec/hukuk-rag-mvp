import os
import json
import glob
import chromadb
from chromadb.utils import embedding_functions

# Ayarlar
DATA_DIR = "./data"
DB_DIR = "./chroma_db"
COLLECTION_NAME = "turk_hukuku_mevzuat"

def get_embedding_function():
    # Türkçe hukuk metinleri için yerel ve hızlı çok dilli model
    # GTX 1650 ekran kartında rahatça çalışır, API kotası harcamaz
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="intfloat/multilingual-e5-small"
    )

def load_json_laws(data_dir):
    documents = []
    metadatas = []
    ids = []

    json_files = glob.glob(os.path.join(data_dir, "*.json"))
    print(f"📂 Bulunan JSON dosyası sayısı: {len(json_files)}")

    for file_path in json_files:
        filename = os.path.basename(file_path).replace(".json", "")
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                content = json.load(f)
            except Exception as e:
                print(f"⚠️ {file_path} okunamadı: {e}")
                continue

        # JSON yapısını esnek şekilde yakala (liste veya {"maddeler": [...]} gibi)
        items = []
        kanun_adi = filename
        if isinstance(content, list):
            items = content
        elif isinstance(content, dict):
            kanun_adi = content.get("kanun_adi") or content.get("ad") or filename
            for key in ["maddeler", "articles", "data", "items"]:
                if key in content and isinstance(content[key], list):
                    items = content[key]
                    break
            # Eğer sözlüğün kendisi doğrudan madde numaraları içeriyorsa
            if not items:
                for k, v in content.items():
                    if isinstance(v, str) and len(v) > 10:
                        items.append({"madde_no": k, "metin": v})

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue

            madde_no = str(item.get("madde_no") or item.get("madde") or item.get("no") or item.get("id") or idx + 1)
            baslik = str(item.get("baslik") or item.get("title") or "").strip()
            metin = str(item.get("metin") or item.get("icerik") or item.get("text") or item.get("content") or "").strip()

            if not metin or len(metin) < 10:
                continue

            # E5 modeli için 'passage: ' öneki retrieval kalitesini artırır
            doc_text = f"passage: Kanun: {kanun_adi} | Madde: {madde_no}"
            if baslik:
                doc_text += f" | Başlık: {baslik}"
            doc_text += f"\nMetin: {metin}"

            doc_id = f"{filename}_m_{madde_no}_{idx}"

            documents.append(doc_text)
            metadatas.append({
                "kanun": filename,
                "kanun_adi": kanun_adi,
                "madde_no": madde_no,
                "baslik": baslik
            })
            ids.append(doc_id)

    return documents, metadatas, ids

def main():
    os.makedirs(DB_DIR, exist_ok=True)
    client = chromadb.PersistentClient(path=DB_DIR)

    # Eski koleksiyon varsa temizleyip güncel veriyi yaz
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    emb_fn = get_embedding_function()
    collection = client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=emb_fn,
        metadata={"hnsw:space": "cosine"}
    )

    documents, metadatas, ids = load_json_laws(DATA_DIR)
    print(f"📑 Toplam işlenecek madde sayısı: {len(documents)}")

    if not documents:
        print("❌ Hiç madde bulunamadı! JSON dosyalarının formatını kontrol edelim.")
        return

    # ChromaDB'ye toplu (batch) ekleme
    batch_size = 100
    for i in range(0, len(documents), batch_size):
        collection.add(
            documents=documents[i:i + batch_size],
            metadatas=metadatas[i:i + batch_size],
            ids=ids[i:i + batch_size]
        )
        print(f"   ✅ {min(i + batch_size, len(documents))}/{len(documents)} madde yüklendi...")

    print(f"\n🎉 Tamamlandı! Vektör veritabanı '{DB_DIR}' klasörüne kaydedildi.")

if __name__ == "__main__":
    main()