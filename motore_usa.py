import yfinance as yf
import json
import os
import pytz
from datetime import datetime, time

FILE_MEMORIA = "stato_usa.json"
TITOLI = ['NVDA', 'TSLA', 'AMD', 'PLTR', 'AAPL', 'MSFT', 'AMZN', 'META', 'COIN']

IMPORTO_STEP = 6.0      # 6 $ a livello (azioni frazionate)
MAX_LIVELLI = 3         # Massimo 3 livelli (18 $ per titolo)
SOGLIA_MEDIATA = -1.80  # Media al -1.80% dal prezzo medio
COMM = 0.001            # 0.10% simulazione spread/commissione
SOGLIA_ATT = 0.75       # Entra in caccia dopo -0.75%
GUADAGNO_MIN = 0.65     # Vende solo con almeno +0.65%
MICRO_PASSO = 0.15      # +0.15% per ogni conferma
CONFERME_REQ = 2        # 2 conferme consecutive (+0.30% dal minimo)
AGGIORNA_RIF = 0.80     # Aggiorna riferimento al rialzo dopo +0.80%

def borsa_usa_aperta():
    tz_ny = pytz.timezone('America/New_York')
    ora_ny = datetime.now(tz_ny)
    # 0=Lunedì ... 4=Venerdì (5=Sabato, 6=Domenica)
    if ora_ny.weekday() >= 5:
        return False
    # Festività principali USA (Natale e Capodanno)
    if (ora_ny.month == 12 and ora_ny.day == 25) or (ora_ny.month == 1 and ora_ny.day == 1):
        return False
    apertura = time(9, 30)
    chiusura = time(16, 0)
    return apertura <= ora_ny.time() <= chiusura

def crea_stato_iniziale():
    titoli_dict = {
        t: {
            'riferimento': None, 'livello': 0, 'qta': 0.0, 'spesa': 0.0,
            'in_caccia': False, 'estremo': None, 'ultimo_check': None, 'conferme': 0
        }
        for t in TITOLI
    }
    return {
        'attivo': True,
        'saldo_iniziale': 180.0,
        'saldo_dollari': 180.0,
        'cassetto_tasse': 0.0,       # 26% tassazione azioni in Italia
        'cassetto_recupero': 0.0,    # 24% recupero capitale iniziale
        'cassetto_reinvestito': 0.0, # 50% reinvestito in cassa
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

def salva_stato(stato):
    with open(FILE_MEMORIA, "w", encoding="utf-8") as f:
        json.dump(stato, f, indent=2)

def aggiungi_log(stato, msg):
    tz_it = pytz.timezone('Europe/Rome')
    ora = datetime.now(tz_it).strftime("%Y-%m-%d %H:%M:%S")
    stato['diario'].insert(0, f"[{ora}] {msg}")
    stato['diario'] = stato['diario'][:100]

def esegui_ciclo():
    stato = carica_stato()
    if not stato.get('attivo', True):
        print("Bot USA in pausa.")
        return

    # Se il file non esiste ancora, inizializza i prezzi anche a borsa chiusa
    prima_volta = not os.path.exists(FILE_MEMORIA)
    if not borsa_usa_aperta() and not prima_volta:
        print("Wall Street chiusa. Nessuna operazione eseguita.")
        return

    for symbol in TITOLI:
        dati = stato['titoli'][symbol]
        try:
            ticker = yf.Ticker(symbol)
            prezzo = float(ticker.fast_info['last_price'])
        except Exception as e:
            print(f"Errore prezzo {symbol}: {e}")
            continue

        if dati['riferimento'] is None and prezzo > 0:
            dati['riferimento'] = prezzo

        rif = float(dati['riferimento']) if dati['riferimento'] is not None else 0.0
        var = ((prezzo - rif) / rif) * 100 if rif > 0 else 0.0

        if prezzo > 0 and rif > 0 and borsa_usa_aperta():
            # FASE 1: FUORI DAL MERCATO
            if dati['livello'] == 0:
                if not dati['in_caccia']:
                    if var >= AGGIORNA_RIF:
                        dati['riferimento'] = prezzo
                        aggiungi_log(stato, f"⬆️ {symbol}: Riferimento aggiornato al rialzo a {prezzo:.2f}$")
                    elif var <= -SOGLIA_ATT:
                        dati['in_caccia'] = True
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                else:
                    if prezzo < dati['estremo']:
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                    else:
                        rimbalzo = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                        ult = dati.get('ultimo_check') or dati['estremo']
                        if rimbalzo >= MICRO_PASSO and prezzo > ult:
                            dati['conferme'] += 1
                            dati['ultimo_check'] = prezzo
                    
                    if dati['conferme'] >= CONFERME_REQ and stato['saldo_dollari'] >= IMPORTO_STEP:
                        qta_acq = (IMPORTO_STEP * (1 - COMM)) / prezzo
                        stato['saldo_dollari'] -= IMPORTO_STEP
                        dati['qta'] = qta_acq
                        dati['spesa'] = IMPORTO_STEP
                        dati['riferimento'] = prezzo
                        dati['livello'] = 1
                        dati['in_caccia'] = False
                        aggiungi_log(stato, f"📉 1° ACQUISTO {symbol}: Spesi {IMPORTO_STEP:.2f}$ a {prezzo:.2f}$ | Cassa: {stato['saldo_dollari']:.2f}$")

            # FASE 2: DENTRO IL MERCATO
            else:
                if dati['livello'] < MAX_LIVELLI and var <= SOGLIA_MEDIATA and stato['saldo_dollari'] >= IMPORTO_STEP:
                    qta_extra = (IMPORTO_STEP * (1 - COMM)) / prezzo
                    tot_qta = dati['qta'] + qta_extra
                    nuovo_pm = ((rif * dati['qta']) + (prezzo * qta_extra)) / tot_qta
                    stato['saldo_dollari'] -= IMPORTO_STEP
                    dati['qta'] = tot_qta
                    dati['spesa'] += IMPORTO_STEP
                    dati['riferimento'] = nuovo_pm
                    dati['livello'] += 1
                    dati['in_caccia'] = False
                    aggiungi_log(stato, f"🛡️ {dati['livello']}° ACQUISTO {symbol}: Mediato a {prezzo:.2f}$ (Nuovo P.Medio: {nuovo_pm:.2f}$)")
                
                elif not dati['in_caccia']:
                    if var >= SOGLIA_ATT:
                        dati['in_caccia'] = True
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                else:
                    if prezzo > dati['estremo']:
                        dati['estremo'] = prezzo
                        dati['ultimo_check'] = prezzo
                        dati['conferme'] = 0
                    else:
                        ritraccio = ((prezzo - dati['estremo']) / dati['estremo']) * 100
                        ult = dati.get('ultimo_check') or dati['estremo']
                        if ritraccio <= -MICRO_PASSO and prezzo < ult:
                            dati['conferme'] += 1
                            dati['ultimo_check'] = prezzo
                    
                    if dati['conferme'] >= CONFERME_REQ and var >= GUADAGNO_MIN:
                        incasso = (dati['qta'] * prezzo) * (1 - COMM)
                        prof = incasso - dati['spesa']
                        
                        if prof > 0:
                            quota_tasse = round(prof * 0.26, 4)    # 26% Tasse azioni Italia
                            quota_recupero = round(prof * 0.24, 4) # 24% Recupero capitale
                            quota_reinvesti = prof - quota_tasse - quota_recupero # 50% Reinvestito
                            stato['cassetto_tasse'] += quota_tasse
                            stato['cassetto_recupero'] += quota_recupero
                            stato['cassetto_reinvestito'] += quota_reinvesti
                            stato['saldo_dollari'] += dati['spesa'] + quota_reinvesti
                        else:
                            stato['saldo_dollari'] += incasso

                        stato['op_chiuse'] += 1
                        stato['profitti_titolo'][symbol] += prof
                        
                        liv_chiuso = dati['livello']
                        dati['qta'] = 0.0
                        dati['spesa'] = 0.0
                        dati['riferimento'] = prezzo
                        dati['livello'] = 0
                        dati['in_caccia'] = False
                        aggiungi_log(
                            stato,
                            f"📈 VENDITA {symbol} [{liv_chiuso}/3]: Profitto {prof:+.3f}$ "
                            f"(Tasse 26%: {prof*0.26:.3f}$ | Rec: {prof*0.24:.3f}$ | Reinv: {prof*0.50:.3f}$)"
                        )

    tz_it = pytz.timezone('Europe/Rome')
    stato['ultimo_aggiornamento'] = datetime.now(tz_it).strftime("%Y-%m-%d %H:%M:%S")
    salva_stato(stato)
    print(f"Ciclo USA completato alle {stato['ultimo_aggiornamento']} (ora italiana)")

if __name__ == "__main__":
    esegui_ciclo()
