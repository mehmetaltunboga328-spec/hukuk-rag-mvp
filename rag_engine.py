import os
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
import chromadb
from chromadb.utils import embedding_functions
from sentence_transformers import SentenceTransformer
from google import genai
from dotenv import load_dotenv

load_dotenv()

DB_DIR = "./chroma_db"
LAW_COLLECTION_NAME = "turk_hukuku_mevzuat"
YARGITAY_COLLECTION_NAME = "yargitay_kararlari"
MODEL_NAME = "gemini-3.5-flash-lite"

_chroma_client = None
_yargitay_model = None


_chroma_lock = Lock()

def get_chroma_client():
    global _chroma_client

    with _chroma_lock:
        if _chroma_client is None:
            _chroma_client = chromadb.PersistentClient(
                path=DB_DIR
            )

        return _chroma_client


def get_embedding_function():
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="intfloat/multilingual-e5-small"
    )


def get_law_collection():
    client = get_chroma_client()
    emb_fn = get_embedding_function()
    return client.get_collection(name=LAW_COLLECTION_NAME, embedding_function=emb_fn)


def get_yargitay_model():
    global _yargitay_model
    if _yargitay_model is None:
        _yargitay_model = SentenceTransformer("intfloat/multilingual-e5-small")
    return _yargitay_model


def rewrite_query_for_search(client: genai.Client, question: str) -> str:
    rewrite_prompt = f"""Sen bir Türk hukuku arama sorgusu optimize edicisisin.
Görevin, kullanıcının sorusunu mevzuat ve Yargıtay vektör veritabanlarında en doğru kanun maddelerini ve emsal kararları bulacak şekilde anahtar kelimelere ve hukuki terimlere dönüştürmektir.

Kurallar:
- Sadece arama sorgusunu yaz, açıklama veya cevap YAZMA.
- Günlük dili hukuki terime çevir.

Kullanıcı Sorusu: {question}
Optimize Edilmiş Arama Sorgusu:"""

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=rewrite_prompt
        )
        rewritten = response.text.strip()
        return rewritten if rewritten else question
    except Exception:
        return question


def search_laws(query: str, top_k: int = 5):
    collection = get_law_collection()
    return collection.query(
        query_texts=[f"query: {query}"],
        n_results=top_k
    )


def search_yargitay(query: str, top_k: int = 3):
    try:
        client = get_chroma_client()
        collection = client.get_collection(name=YARGITAY_COLLECTION_NAME)
        if collection.count() == 0:
            return {"documents": [[]], "metadatas": [[]]}

        model = get_yargitay_model()
        query_embedding = model.encode(
            [f"query: {query}"],
            normalize_embeddings=True
        ).tolist()

        return collection.query(
            query_embeddings=query_embedding,
            n_results=min(top_k, collection.count())
        )
    except Exception as e:
        print(f"Yargıtay arama hatası: {e}")
        return {"documents": [[]], "metadatas": [[]]}


def ask_legal_assistant(question: str, top_k: int = 5, yargitay_top_k: int = 3):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return "⚠️ GEMINI_API_KEY bulunamadı. Lütfen .env dosyasını kontrol edin.", []

    client = genai.Client(api_key=api_key)
    search_query = rewrite_query_for_search(client, question)

    with ThreadPoolExecutor(max_workers=2) as executor:
        law_future = executor.submit(search_laws, search_query, top_k)
        yargitay_future = executor.submit(search_yargitay, search_query, yargitay_top_k)
        law_results = law_future.result()
        yargitay_results = yargitay_future.result()

    law_docs = law_results["documents"][0] if law_results["documents"] else []
    law_metas = law_results["metadatas"][0] if law_results["metadatas"] else []

    y_docs = yargitay_results["documents"][0] if yargitay_results["documents"] else []
    y_metas = yargitay_results["metadatas"][0] if yargitay_results["metadatas"] else []

    if not law_docs and not y_docs:
        return "İlgili mevzuat maddesi veya emsal karar bulunamadı.", []

    law_context_blocks = []
    sources = []
    for doc, meta in zip(law_docs, law_metas):
        clean_doc = doc.replace("passage: ", "")
        kanun_adi = meta.get("kanun_adi", meta.get("kanun", "Bilinmeyen Kanun"))
        madde_no = meta.get("madde_no", "?")
        law_context_blocks.append(f"[{kanun_adi} - Madde {madde_no}]\n{clean_doc}")
        sources.append({
            "tur": "kanun",
            "kanun": kanun_adi,
            "madde": madde_no,
            "metin": clean_doc
        })

    yargitay_context_blocks = []
    for doc, meta in zip(y_docs, y_metas):
        clean_doc = meta.get("metin", doc.replace("passage: ", ""))
        daire = meta.get("daire", "Yargıtay")
        esas_no = meta.get("esas_no", "?")
        karar_no = meta.get("karar_no", "?")
        tarih = meta.get("tarih", "")
        konu = meta.get("konu", "")
        baslik = f"{daire} (E. {esas_no}, K. {karar_no}, T. {tarih})"
        yargitay_context_blocks.append(f"[{baslik} - Konu: {konu}]\n{clean_doc}")
        sources.append({
            "tur": "yargitay",
            "kanun": baslik,
            "madde": konu if konu else "Emsal Karar",
            "metin": clean_doc
        })

    law_context = "\n\n---\n\n".join(law_context_blocks) if law_context_blocks else "Bulunamadı."
    yargitay_context = "\n\n---\n\n".join(yargitay_context_blocks) if yargitay_context_blocks else "Bulunamadı."

    system_prompt = """Sen Türk hukuku alanında çalışan, sıfır halüsinasyon odaklı bir yapay zeka hukuk asistanısın.
Cevabını aşağıdaki 4 KATMANLI HİYERARŞİK DÜZENDE oluştur:

KATMAN 1 (Kanunlar - Ana Kural): Önce sadece "KANUN MADDELERİ" bölümünde verilen maddelere dayanarak temel kuralı açıkla ve kanun adı ile madde numarasını belirt.
KATMAN 2 (Uygulama / Yargıtay Emsalleri): Eğer "EMSAL YARGITAY KARARLARI" bölümünde soruyla doğrudan ilgili bir karar varsa, bunu Daire, Esas No ve Karar No vererek açıkla. Soruyla ilgisizse bu bölümü zorlama, atla.
KATMAN 3 (Öz-Doğrulama / Guardrail):
- Bağlamda yer almayan hiçbir bilgi, madde numarası veya Yargıtay kararı UYDURMA.
- Eğer sorunun cevabı verilen maddelerde ve kararlarda yoksa açıkça "Bu soruya kesin cevap verecek madde mevcut veritabanında bulunamadı." de.
KATMAN 4 (Üslup): Profesyonel, net, yapılandırılmış ve hukuki üslupla yanıt ver."""

    user_prompt = f"""=== KANUN MADDELERİ (KATMAN 1) ===
{law_context}

=== EMSAL YARGITAY KARARLARI (KATMAN 3) ===
{yargitay_context}

=== KULLANICI SORUSU ===
{question}"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=f"{system_prompt}\n\n{user_prompt}"
    )

    return response.text, sources


if __name__ == "__main__":
    soru = "Fazla mesai ücretim ödenmediği için işten ayrılırsam kıdem ve ihbar tazminatı alabilir miyim?"
    cevap, kaynaklar = ask_legal_assistant(soru, top_k=5)
    print("\nCEVAP:\n", cevap)
    print("\nKAYNAKLAR:", [(k["tur"], k["kanun"], k["madde"]) for k in kaynaklar])