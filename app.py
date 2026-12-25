from __future__ import annotations

import re

import streamlit as st
import streamlit.components.v1 as components

from agent import llm
from agent.analyze import analyze
from agent.dashboard import build_dashboard
from agent.data import load, profile
from agent.plan import KINDS, Plan, suggest, valid
from agent.report import build_deck, build_excel

st.set_page_config(page_title="Analitik AI Agent", layout="wide")
st.title("Analitik AI Agent")

uploaded = st.file_uploader("CSV ya da Excel dosyası yükle", type=["csv", "xlsx", "xls"])
if uploaded is None:
    st.info("Dosyanı yükle: veriyi temizleyip tanıyacağım, planı sana onaylatıp dashboard, sunum ve rapor hazırlayacağım.")
    st.stop()

state = st.session_state
data = uploaded.getvalue()
signature = f"{uploaded.name}:{hash(data)}"
if state.get("signature") != signature:
    try:
        df, fixes = load(data, uploaded.name)
    except Exception as exc:
        st.error(f"Dosya okunamadı: {exc}")
        st.stop()
    plan = suggest(df)
    if plan is None:
        st.error("Analiz edilebilecek sayısal ya da 0/1 sütun bulunamadı.")
        st.stop()
    with st.spinner("Veri tanınıyor..."):
        plan = llm.refine_plan(df, plan)
    state.update(signature=signature, df=df, fixes=fixes, plan=plan, chat=[], decisions=[], ideas=None)

df, plan = state["df"], state["plan"]
if state["fixes"]:
    st.info("**Veride yapılan düzeltmeler**\n\n" + "\n".join(f"- {x}" for x in state["fixes"]))

# --- Planı onayla / düzelt ---
roles = profile(df)
numbers = roles["number"] + roles["flag"]
with st.expander(f"Analiz planı: {plan.title}  (yanlışsa buradan düzelt)", expanded=bool(plan.note)):
    with st.form("plan_form"):
        kind = st.selectbox("Gösterge türü", KINDS, index=KINDS.index(plan.kind),
                            help="oran: hatalı/üretilen · ikili: 0/1 sütunu · toplam: ciro gibi · ortalama: süre gibi")
        value = st.selectbox("Ana sütun", numbers, index=numbers.index(plan.value))
        bases = ["-"] + roles["number"]
        base = st.selectbox("Payda (yalnız oran için)", bases, index=bases.index(plan.base) if plan.base in bases else 0)
        dates = ["-"] + roles["date"]
        date = st.selectbox("Tarih sütunu", dates, index=dates.index(plan.date) if plan.date in dates else 0)
        dims = st.multiselect("Kırılımlar", roles["category"] + roles["flag"], default=plan.dims, max_selections=6)
        lower = st.checkbox("Düşük değer daha iyi", value=plan.lower_is_better)
        if st.form_submit_button("Planı uygula"):
            new = Plan(kind, value, base if kind == "oran" and base != "-" else None, None if date == "-" else date,
                       [d for d in dims if d != value], lower)
            if valid(new, df):
                state.update(plan=new, ideas=None)
                st.rerun()
            st.error("Bu seçim uygun değil. Oran için farklı bir payda, ikili için 0/1 sütunu seç.")

try:
    result = analyze(df, plan)
except Exception as exc:
    st.error(f"Analiz yapılamadı: {exc}")
    st.stop()
if state["ideas"] is None:
    with st.spinner("Yorumlar hazırlanıyor..."):
        state["ideas"] = llm.ideas(result)

stem = uploaded.name.rsplit(".", 1)[0]
html = build_dashboard(result, uploaded.name)
deck = build_deck(result, uploaded.name, state["decisions"], state["ideas"])
excel = build_excel(df, result, state["decisions"])


def downloads(key: str) -> None:
    a, b, c, d = st.columns(4)
    a.download_button("Sunum (PPTX)", deck, f"{stem}_sunum.pptx", key=f"p{key}", use_container_width=True)
    b.download_button("Rapor (Excel)", excel, f"{stem}_rapor.xlsx", key=f"x{key}", use_container_width=True)
    c.download_button("Dashboard (HTML)", html.encode("utf-8"), f"{stem}_dashboard.html", key=f"h{key}", use_container_width=True)
    d.download_button("Temiz veri (CSV)", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                      f"{stem}_temiz.csv", key=f"c{key}", use_container_width=True)


downloads("top")
components.html(html, height=1900, scrolling=True)

st.divider()
st.subheader("Agent'a sor")
st.caption("Gemini anahtarı tanımlı." if llm.api_key() else "Gemini anahtarı yok: yalnızca hesaplanan sonuçlarla yanıt verilir.")


def add_decision(text: str) -> None:
    if text and text not in state["decisions"]:
        state["decisions"].append(text)


for i, message in enumerate(state["chat"]):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("files"):
            downloads(str(i))
        elif message["role"] == "assistant":
            st.button("Karar olarak ekle", key=f"d{i}", on_click=add_decision, args=(message["content"],))

if state["decisions"]:
    with st.expander(f"Alınan kararlar ({len(state['decisions'])})", expanded=True):
        for decision in state["decisions"]:
            st.markdown(f"- {decision}")

question = st.chat_input("Soru sor, 'karar: ...' yaz ya da 'sunum hazırla' de")
if question:
    history = list(state["chat"])
    state["chat"].append({"role": "user", "content": question})
    reply = {"role": "assistant"}
    if question.lower().startswith("karar:"):
        add_decision(question[6:].strip())
        reply["content"] = "Kararı kaydettim; sunum ve rapora eklenecek."
    elif re.search(r"(sunum|rapor|dashboard).*(hazırla|oluştur|indir|çıkar)", question.lower()):
        reply.update(content="Dosyalar hazır:", files=True)
    else:
        with st.spinner("Düşünüyorum..."):
            reply["content"] = llm.answer(question, result, history, state["decisions"])
    state["chat"].append(reply)
    st.rerun()
