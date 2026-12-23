import streamlit as st
import yfinance as yf
import json
import os
import pytz
from datetime import datetime, time

st.set_page_config(page_title="Dashboard Wall Street v1", page_icon="🗽", layout="wide")

PASSWORD_SEGRETA = st.secrets.get("PASSWORD", "set2026")
FILE_MEMORIA = "stato_usa.json"
TITOLI = ['NVDA', 'TSLA', 'AMD', 'PLTR', 'AAPL', 'MSFT', 'AMZN', 'META', 'COIN']

def borsa_usa_aperta():
    tz_ny = pytz.timezone('America/New_York')
    ora_ny = datetime.now(tz_ny)
    if ora_ny.weekday() >= 5:
        return False
    if (ora_ny.month == 12 and ora_ny.day == 25) or (ora_ny.month == 1 and ora_ny.day == 1):
        return False
    return time(9, 30) <= ora_ny.time() <= time(16, 0)

def crea_stato_iniziale():
    titoli_dict = {
        t: {'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0, 'in_caccia': False, 'estremo': None, 'conferme': 0}
        for t in TITOLI
    }
    return {
        'attivo': True,
        'saldo_iniziale': 180.0,
        'saldo_dollari': 180.0,
        'cassetto_tasse': 0.0,
        'cassetto_recupero': 0.0,
        'cassetto_reinvestito': 0.0,
        'op_chiuse': 0,
        'profitti_titolo': {t: 0.0 for t in TITOLI},
        'diario': [],
        'titoli': titoli_dict
    }

def carica_stato():
    if os.path.exists(FILE_MEMORIA):
        try:
            with open(FILE_MEMORIA, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return crea_stato_iniziale()

if 'autenticato' not in st.session_state:
    st.session_state.autenticato = False

if not st.session_state.autenticato:
    st.title("🔒 Accesso Riservato — Laboratorio Wall Street")
    pwd_inserita = st.text_input("Inserisci la password:", type="password")
    if st.button("Entra", type="primary"):
        if pwd_inserita == PASSWORD_SEGRETA:
            st.session_state.autenticato = True
            st.rerun()
        else:
            st.error("❌ Password errata.")
    st.stop()

stato = carica_stato()
aperta = borsa_usa_aperta()

st.title("🗽 Laboratorio Wall Street — Bot 3-6-9 (Simulazione)")
ultimo_agg = stato.get('ultimo_aggiornamento', 'In attesa del primo ciclo GitHub')
st.caption(f"Memoria GitHub (JSON) | Ultimo battito (Ora Italiana): **{ultimo_agg}**")

if st.button("🔄 Aggiorna Dati", type="primary"):
    st.rerun()

if aperta:
    st.success("🟢 Mercato Wall Street: **APERTO** (15:30 – 22:00 Ora Italiana) | Motore attivo")
else:
    st.warning("🟡 Mercato Wall Street: **CHIUSO** (Il bot riprenderà automaticamente all'apertura)")

valore_titoli = 0.0
dati_tabella = []

for symbol in TITOLI:
    dati = stato['titoli'].get(symbol, {'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0, 'in_caccia': False, 'conferme': 0})
    try:
        ticker = yf.Ticker(symbol)
        prezzo = float(ticker.fast_info['last_price'])
    except Exception:
        prezzo = float(dati['riferimento']) if dati['riferimento'] else 0.0

    rif = float(dati['riferimento']) if dati['riferimento'] is not None else 0.0
    var = ((prezzo - rif) / rif) * 100 if rif > 0 else 0.0

    if dati['livello'] > 0:
        valore_titoli += dati['qta'] * prezzo

    in_caccia = dati.get('in_caccia', False)
    conferme = dati.get('conferme', 0)
    estremo = dati.get('estremo')

    if dati['livello'] == 0:
        if in_caccia:
            min_str = f" | Min: {estremo:.2f}$" if estremo else ""
            stato_etichetta = f"🎯 CACCIA BUY ({conferme}/2){min_str}"
        else:
            stato_etichetta = "⚪ IN ATTESA (-0.75%)"
    else:
        if in_caccia:
            max_str = f" | Max: {estremo:.2f}$" if estremo else ""
            stato_etichetta = f"🎯 CACCIA SELL [{dati['livello']}/3] ({conferme}/2){max_str}"
        else:
            stato_etichetta = f"🟢 POS {dati['livello']}/3 ({dati['spesa']:.0f}$)"

    dati_tabella.append({
        "Titolo": symbol,
        "Prezzo Live ($)": f"{prezzo:.2f}",
        "Rif / P.Medio ($)": f"{rif:.2f}",
        "Var (%)": f"{var:+.2f}%",
        "Stato": stato_etichetta
    })

cassetti_accantonati = stato.get('cassetto_tasse', 0.0) + stato.get('cassetto_recupero', 0.0)
patrimonio = stato['saldo_dollari'] + valore_titoli + cassetti_accantonati
bilancio = patrimonio - stato['saldo_iniziale']
top_titolo = max(stato['profitti_titolo'], key=stato['profitti_titolo'].get)
top_val = stato['profitti_titolo'][top_titolo]

m1, m2, m3, m4 = st.columns(4)
m1.metric("💵 Cassa Liquida", f"{stato['saldo_dollari']:.2f} $")
m2.metric("📈 Valore Azioni", f"{valore_titoli:.2f} $")
m3.metric("🏆 Patrimonio Totale", f"{patrimonio:.2f} $", delta=f"{bilancio:+.2f} $")
m4.metric("📊 Op. Chiuse", f"{stato['op_chiuse']}", delta=f"Top: {top_titolo} ({top_val:+.2f}$)" if stato['op_chiuse'] > 0 else "In attesa")

st.subheader("🗄️ Ripartizione Profitti (Regola 26% Tasse / 24% Recupero / 50% Cassa)")
c1, c2, c3 = st.columns(3)
c1.metric("🏛️ Cassetto Tasse (26%)", f"{stato.get('cassetto_tasse', 0.0):.2f} $")
c2.metric("🏠 Recupero Capitale (24%)", f"{stato.get('cassetto_recupero', 0.0):.2f} $", delta=f"Mancano {max(0.0, 180.0 - stato.get('cassetto_recupero', 0.0)):.2f} $")
c3.metric("🚀 Reinvestito in Cassa (50%)", f"{stato.get('cassetto_reinvestito', 0.0):.2f} $")

st.subheader("📊 Stato Titoli Wall Street in Tempo Reale")
st.dataframe(dati_tabella, use_container_width=True, hide_index=True)

st.subheader("📝 Diario Operazioni USA")
if stato['diario']:
    for riga in stato['diario']:
        st.text(riga)
else:
    st.info("Nessuna operazione ancora registrata. Il motore monitora i prezzi durante l'orario di Wall Street.")
