import json
import os
import chromadb
from sentence_transformers import SentenceTransformer

DATA_PATH = os.path.join("data", "yargitay", "emsal_kararlar.json")
CHROMA_DIR = "chroma_db"
COLLECTION_NAME = "yargitay_kararlari"
EMBED_MODEL = "intfloat/multilingual-e5-small"

def main():
    if not os.path.exists(DATA_PATH):
        print(f"Hata: {DATA_PATH} bulunamadı.")
        return

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        kararlar = json.load(f)

    if not kararlar:
        print("Emsal kararlar listesi boş.")
        return

    print(f"Embedding modeli yükleniyor: {EMBED_MODEL}")
    model = SentenceTransformer(EMBED_MODEL)

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    ids, documents, metadatas = [], [], []
    for k in kararlar:
        text_for_embed = f"passage: {k['daire']} | {k['konu']} | {k['metin']}"
        ids.append(k["id"])
        documents.append(text_for_embed)
        metadatas.append({
            "daire": k["daire"],
            "esas_no": k["esas_no"],
            "karar_no": k["karar_no"],
            "tarih": k["tarih"],
            "konu": k["konu"],
            "metin": k["metin"]
        })

    embeddings = model.encode(documents, normalize_embeddings=True).tolist()

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas
    )
    print(f"Başarılı! '{COLLECTION_NAME}' koleksiyonunda toplam {collection.count()} karar var.")

if __name__ == "__main__":
    main()