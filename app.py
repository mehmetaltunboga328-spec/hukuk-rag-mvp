import os
import json
import glob
import streamlit as st
import pandas as pd
from pypdf import PdfReader
from rag_engine import ask_legal_assistant

st.set_page_config(page_title="Kurumsal Hukuk ve Teşvik Asistanı", page_icon="⚖️", layout="wide")

st.markdown(
    """
    <style>
    section[data-testid="stSidebar"] a {
        color: #E0E0E0 !important;
        text-decoration: none !important;
        font-size: 0.88rem !important;
        line-height: 1.4 !important;
        display: block;
        padding: 4px 0;
        border-bottom: 1px solid #2a2a2a;
    }
    section[data-testid="stSidebar"] a:hover {
        color: #FFFFFF !important;
        padding-left: 4px;
        transition: all 0.2s ease;
    }
    section[data-testid="stSidebar"] ul {
        list-style: none !important;
        padding-left: 0 !important;
        margin: 0 !important;
    }
    section[data-testid="stSidebar"] li {
        margin-bottom: 4px !important;
    }
    </style>
    """,
    unsafe_allow_html=True
)

st.title("⚖️ Kurumsal Hukuk, Sözleşme ve Teşvik Asistanı")
st.caption("4 katmanlı mevzuat + Yargıtay içtihat araması, sözleşme risk analizi ve şirket teşvik analizi aracı")


def render_sources(sources):
    """Kanun maddeleri ve Yargıtay emsal kararlarını ayrı açılır kutularda gösterir."""
    if not sources:
        return

    kanun_kaynaklari = [s for s in sources if s.get("tur", "kanun") != "yargitay"]
    yargitay_kaynaklari = [s for s in sources if s.get("tur") == "yargitay"]

    if kanun_kaynaklari:
        with st.expander(f"📘 Dayanak Kanun Maddelerini Göster ({len(kanun_kaynaklari)})"):
            for s in kanun_kaynaklari:
                st.markdown(f"**{s['kanun']} - Madde {s['madde']}**")
                st.caption(s["metin"])

    if yargitay_kaynaklari:
        with st.expander(f"🏛️ İlgili Yargıtay Emsal Kararlarını Göster ({len(yargitay_kaynaklari)})"):
            for s in yargitay_kaynaklari:
                st.markdown(f"**{s['kanun']}** — *{s['madde']}*")
                st.caption(s["metin"])


def resmi_gazete_kayitlarini_bul(sync_info):
    """Windows/Linux yol farklarını tolere ederek Resmi Gazete JSON dosyasını bulur."""
    aday_yollar = []
    dosya_yolu = str(sync_info.get("dosya", "")).strip()
    if dosya_yolu:
        norm_yol = dosya_yolu.replace("\\", "/")
        aday_yollar.append(norm_yol)
        aday_yollar.append(os.path.join("data", os.path.basename(norm_yol)))
        aday_yollar.append(os.path.join("data", "resmi_gazete", os.path.basename(norm_yol)))

    for yol in aday_yollar:
        if os.path.exists(yol) and os.path.isfile(yol):
            return yol

    for desen in [
        os.path.join("data", "resmi_gazete", "*.json"),
        os.path.join("data", "*gazete*.json"),
        os.path.join("data", "*rg*.json"),
    ]:
        bulunanlar = sorted(glob.glob(desen), reverse=True)
        if bulunanlar:
            return bulunanlar[0]

    return None


# --- Yan Panel ---
with st.sidebar:
    st.header("Ayarlar")
    top_k = st.slider("İncelenecek Madde Sayısı (Top-K)", 3, 15, 8)
    yargitay_top_k = st.slider("İncelenecek Yargıtay Kararı Sayısı", 1, 5, 3)
    if st.button("Sohbeti Temizle", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.subheader("Mevzuat ve İçtihat Kapsamı")
    st.caption(
        "Sistem 13 temel kanunu (5.284 madde) ve Yargıtay emsal kararlarını paralel tarar; "
        "yalnızca bağlamda yer alan kaynaklara dayanarak 4 katmanlı yanıt üretir."
    )

    st.divider()
    st.subheader("Resmi Gazete Senkronizasyonu")
    sync_file = os.path.join("data", "last_sync.json")
    if os.path.exists(sync_file):
        try:
            with open(sync_file, "r", encoding="utf-8") as f:
                sync_info = json.load(f)
            st.caption(f"**Son Kontrol:** {sync_info.get('son_kontrol', '-')}")
            st.caption(f"**Bulunan Kayıt:** {sync_info.get('bulunan_kayit', 0)}")
            if sync_info.get("durum") == "Basarili":
                st.success("Durum: Güncel")
            else:
                st.error(f"Durum: {sync_info.get('durum', '-')}")

            bulunan_dosya = resmi_gazete_kayitlarini_bul(sync_info)
            if bulunan_dosya:
                with st.expander("Günün Resmi Gazete Başlıkları", expanded=True):
                    with open(bulunan_dosya, "r", encoding="utf-8") as rf:
                        kayitlar = json.load(rf)
                    if isinstance(kayitlar, list) and kayitlar:
                        for k in kayitlar:
                            baslik = k.get("baslik") or k.get("title") or "Kayıt"
                            url = k.get("url") or k.get("link") or ""
                            if url:
                                st.markdown(f"- [{baslik}]({url})")
                            else:
                                st.markdown(f"- {baslik}")
                    else:
                        st.caption("Kayıt dosyası boş görünüyor.")
            else:
                st.caption("Başlık dosyası sunucuda bulunamadı.")
        except Exception as e:
            st.warning(f"Senkronizasyon okunamadı: {e}")
    else:
        st.info("Henüz senkronizasyon yapılmadı.")

    st.divider()
    st.subheader("Hızlı Demo Soruları")
    for q in [
        "Fazla mesai ücretim ödenmediği için işten ayrılırsam kıdem ve ihbar tazminatı alabilir miyim?",
        "4857 sayılı İş Kanunu'na göre işçinin haklı nedenle derhal fesih sebepleri nelerdir?",
        "Kiracı kirasını ödemezse ev sahibinin hakları nelerdir?",
    ]:
        if st.button(q, use_container_width=True):
            st.session_state["pending_prompt"] = q
            st.rerun()

tab1, tab2, tab3 = st.tabs([
    "Mevzuat Asistanı",
    "Sözleşme Risk Analizi (PDF)",
    "Şirket Teşvik Analizi (Excel/CSV)"
])

# --- Sekme 1: Mevzuat Asistanı ---
with tab1:
    st.caption("13 temel Türk kanununda ve Yargıtay emsal kararlarında kaynaklı hukuki sorular sorabilirsiniz.")
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                render_sources(msg["sources"])

    prompt = st.chat_input("Hukuki sorunuzu yazın...")
    if "pending_prompt" in st.session_state:
        prompt = st.session_state.pop("pending_prompt")

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Mevzuat ve Yargıtay emsalleri taranıyor..."):
                answer, sources = ask_legal_assistant(
                    prompt,
                    top_k=top_k,
                    yargitay_top_k=yargitay_top_k
                )
            st.markdown(answer)
            render_sources(sources)
        st.session_state.messages.append({"role": "assistant", "content": answer, "sources": sources})

# --- Sekme 2: Sözleşme Risk Analizi (PDF) ---
with tab2:
    st.subheader("Sözleşme PDF Yükle ve Risk Analizi Yap")
    st.caption("PDF formatındaki sözleşmenizi yükleyin; riskli maddeleri, eksikleri ve önerilen düzenlemeleri raporlayalım.")
    pdf = st.file_uploader("Sözleşme dosyası (.pdf)", type=["pdf"])
    odak = st.selectbox("Analiz Odağı", ["Genel Risk Analizi (TBK / TTK)", "Kira Sözleşmesi (TBK)", "İş Sözleşmesi (4857)"])
    if pdf is not None:
        try:
            reader = PdfReader(pdf)
            text = "\n\n".join(p.extract_text() or "" for p in reader.pages).strip()
            if not text:
                st.warning("PDF dosyasından metin okunamadı.")
            else:
                st.success(f"PDF okundu ({len(reader.pages)} sayfa).")
                if st.button("Sözleşmeyi Analiz Et", type="primary"):
                    q = f"Aşağıdaki sözleşmeyi '{odak}' çerçevesinde incele. Yüksek riskli maddeleri, eksikleri, dayanak kanun maddelerini ve önerilen revizyonları raporla:\n\n{text[:12000]}"
                    with st.spinner("Sözleşme analiz ediliyor..."):
                        rapor, kaynaklar = ask_legal_assistant(
                            q,
                            top_k=max(top_k, 10),
                            yargitay_top_k=yargitay_top_k
                        )
                    st.markdown(rapor)
                    render_sources(kaynaklar)
        except Exception as e:
            st.error(f"PDF hatası: {e}")

# --- Sekme 3: Şirket Teşvik Analizi (Excel/CSV) ---
with tab3:
    st.subheader("Şirket Teşvik Analizi")
    st.caption("Şirket listenizi (.xlsx veya .csv) yükleyin; her firma için uygun devlet desteklerini listeleyelim ve isterseniz mevzuat dayanaklı AI raporu üretelim.")
    sablon = pd.DataFrame([{
        "Firma Adi": "Örnek Firma A.Ş.", "Sektor": "Yazılım / Bilişim", "Calisan Sayisi": 25,
        "Ar-Ge Var Mi (Evet/Hayir)": "Evet", "Teknopark Hedefi (Evet/Hayir)": "Evet",
        "Ihracat Var Mi (Evet/Hayir)": "Evet", "Yatirim Plani (Evet/Hayir)": "Hayır",
        "Yeni Istihdam (Evet/Hayir)": "Evet",
    }])
    st.download_button("Örnek Şablon İndir (.csv)", sablon.to_csv(index=False).encode("utf-8-sig"), "sablon.csv", "text/csv")

    dosya = st.file_uploader("Müşteri Listesi Yükle (.xlsx veya .csv)", type=["xlsx", "csv"])

    def evet_mi(val):
        return str(val).strip().lower() in ["evet", "e", "1", "true", "var"]

    def tesvik_bul(r):
        d = []
        s = str(r.get("Sektor", "")).lower()
        c = int(r.get("Calisan Sayisi", 0)) if str(r.get("Calisan Sayisi", "0")).isdigit() else 0
        if evet_mi(r.get("Ar-Ge Var Mi (Evet/Hayir)", "")):
            d.append("TÜBİTAK")
            if c >= 15:
                d.append("Ar-Ge Merkezi")
        if evet_mi(r.get("Teknopark Hedefi (Evet/Hayir)", "")) or any(k in s for k in ["yazılım", "yazilim", "bilişim", "bilisim"]):
            d.append("Teknopark (4691)")
        if 0 < c < 250:
            d.append("KOSGEB")
        if evet_mi(r.get("Yatirim Plani (Evet/Hayir)", "")):
            d.append("Yatırım Teşvik Belgesi")
        if evet_mi(r.get("Ihracat Var Mi (Evet/Hayir)", "")):
            d.append("E-Turquality" if any(k in s for k in ["yazılım", "e-ticaret", "dijital"]) else "İhracat Destekleri")
        if evet_mi(r.get("Yeni Istihdam (Evet/Hayir)", "")):
            d.append("İŞKUR Teşvikleri")
        return ", ".join(d) if d else "Manuel İnceleme"

    if dosya is not None:
        try:
            df = pd.read_csv(dosya) if dosya.name.endswith(".csv") else pd.read_excel(dosya)
            df = df.dropna(how="all").reset_index(drop=True)
            df["Uygun Destekler"] = df.apply(tesvik_bul, axis=1)
            st.dataframe(df, use_container_width=True)
            st.download_button("Sonuçları İndir (.csv)", df.to_csv(index=False).encode("utf-8-sig"), "sonuclar.csv", "text/csv")

            st.divider()
            st.markdown("### Seçili Firma İçin Mevzuat Dayanaklı AI Raporu")
            if "Firma Adi" in df.columns and len(df) > 0:
                secilen = st.selectbox("Firma seçin:", df["Firma Adi"].astype(str).tolist())
                satir = df[df["Firma Adi"].astype(str) == secilen].iloc[0]
                if st.button("Mevzuat Dayanaklı AI Raporu Üret", type="primary"):
                    ozet = "\n".join(f"{col}: {satir[col]}" for col in df.columns)
                    ai_q = f"Aşağıdaki firma profili için kurumsal ön değerlendirme raporu hazırla. Yalnızca bağlamdaki kanun maddelerine dayan; veritabanında olmayan teşvik tebliğleri için güncel tebliğ kontrolü önerilir notu düş:\n\n{ozet}"
                    with st.spinner(f"{secilen} için AI raporu hazırlanıyor..."):
                        rapor, kaynaklar = ask_legal_assistant(
                            ai_q,
                            top_k=max(top_k, 10),
                            yargitay_top_k=yargitay_top_k
                        )
                    st.markdown(rapor)
                    render_sources(kaynaklar)
        except Exception as e:
            st.error(f"Dosya hatası: {e}")