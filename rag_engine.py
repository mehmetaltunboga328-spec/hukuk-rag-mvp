import os
import chromadb
from chromadb.utils import embedding_functions
from google import genai
from dotenv import load_dotenv

load_dotenv()

DB_DIR = "./chroma_db"
COLLECTION_NAME = "turk_hukuku_mevzuat"
MODEL_NAME = "gemini-3.5-flash-lite"


def get_collection():
    client = chromadb.PersistentClient(path=DB_DIR)
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="intfloat/multilingual-e5-small"
    )
    return client.get_collection(name=COLLECTION_NAME, embedding_function=emb_fn)


def rewrite_query_for_search(client: genai.Client, question: str) -> str:
    """
    Kullanıcının günlük veya kısa/sayısal sorularını (örn. 'anayasanın ilk 3 maddesi')
    vektör aramadan (ChromaDB) önce kanun dili ve anahtar kelimelere çevirir.
    """
    rewrite_prompt = f"""Sen bir Türk hukuku arama sorgusu optimize edicisisin.
Görevin, kullanıcının sorusunu mevzuat vektör veritabanında (ChromaDB) en doğru kanun maddelerini bulacak şekilde anahtar kelimelere ve hukuki terimlere dönüştürmektir.

Kurallar:
- Sadece arama sorgusunu yaz, açıklama veya cevap YAZMA.
- Eğer soru "ilk 3 madde", "madde 1" gibi sayısal/sırasal ifade içeriyorsa o maddelerin konusunu (örneğin Anayasa ilk 3 madde için: devletin şekli Cumhuriyet, Cumhuriyetin nitelikleri, devletin bütünlüğü resmi dili bayrağı milli marşı başkenti) sorguya mutlaka ekle.
- Günlük dili hukuki terime çevir (örneğin "kovuldum" -> "iş sözleşmesinin feshi ihbar tazminatı", "senet ödenmedi" -> "kambiyo senetlerine mahsus haciz bono ödeme emri").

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
        # Herhangi bir API hatasında orijinal soruyla devam et
        return question


def search_laws(query: str, top_k: int = 5):
    collection = get_collection()
    # E5 modeli için sorgu başına 'query: ' öneki retrieval kalitesini artırır
    results = collection.query(
        query_texts=[f"query: {query}"],
        n_results=top_k
    )
    return results


def ask_legal_assistant(question: str, top_k: int = 5):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return "⚠️ GEMINI_API_KEY bulunamadı. Lütfen .env dosyasını kontrol edin.", []

    client = genai.Client(api_key=api_key)

    # 1. ADIM: Akıllı sorgu çevirme (Query Rewriting)
    search_query = rewrite_query_for_search(client, question)

    # 2. ADIM: Zenginleştirilmiş sorgu ile ChromaDB'de arama
    results = search_laws(search_query, top_k=top_k)

    docs = results["documents"][0] if results["documents"] else []
    metas = results["metadatas"][0] if results["metadatas"] else []

    if not docs:
        return "İlgili mevzuat maddesi bulunamadı.", []

    context_blocks = []
    sources = []
    for doc, meta in zip(docs, metas):
        clean_doc = doc.replace("passage: ", "")
        kanun_adi = meta.get("kanun_adi", meta.get("kanun", "Bilinmeyen Kanun"))
        madde_no = meta.get("madde_no", "?")
        context_blocks.append(f"[{kanun_adi} - Madde {madde_no}]\n{clean_doc}")
        sources.append({"kanun": kanun_adi, "madde": madde_no, "metin": clean_doc})

    context = "\n\n---\n\n".join(context_blocks)

    system_prompt = """Sen Türk hukuku alanında çalışan, kaynak odaklı bir yapay zeka hukuk asistanısın.
Kurallar:
1. Yalnızca aşağıda verilen kanun maddelerine (BAĞLAM) dayanarak cevap ver.
2. Bağlamda yer almayan hiçbir bilgi, madde numarası veya içtihat UYDURMA.
3. Eğer sorunun cevabı verilen maddelerde yoksa açıkça "Bu soruya kesin cevap verecek madde mevcut veritabanında bulunamadı." de.
4. Cevabında mutlaka dayandığın kanun adını ve madde numarasını belirt.
5. Profesyonel, net ve hukuki üslupla yanıt ver."""

    user_prompt = f"BAĞLAM:\n{context}\n\nSORU:\n{question}"

    # 3. ADIM: Sadece gerçek kanun metinlerine dayanarak cevap üret
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=f"{system_prompt}\n\n{user_prompt}"
    )

    return response.text, sources


if __name__ == "__main__":
    # Hızlı test
    soru = "anayasanın ilk 3 maddesi nedir"
    cevap, kaynaklar = ask_legal_assistant(soru, top_k=5)
    print("\nCEVAP:\n", cevap)
    print("\nKAYNAKLAR:", [(k["kanun"], k["madde"]) for k in kaynaklar])