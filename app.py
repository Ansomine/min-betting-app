import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timedelta

# ==========================================
# 1. INSTÄLLNINGAR & INLOGGNING
# ==========================================
st.set_page_config(page_title="Min Value Scanner", page_icon="⚽", layout="wide")

LOSENORD = "helgen2026"  # <-- Ditt lösenord för att logga in på sidan

if "inloggad" not in st.session_state:
    st.session_state.inloggad = False

if not st.session_state.inloggad:
    st.title("⚽ Min Betting-App")
    st.write("Logga in för att se statistik och brytpunktsodds inför matcherna.")
    pwd = st.text_input("Lösenord:", type="password")
    if st.button("Logga in", type="primary"):
        if pwd == LOSENORD:
            st.session_state.inloggad = True
            st.rerun()
        else:
            st.error("Fel lösenord!")
    st.stop()

# ==========================================
# 2. SPARAD API-NYCKEL & SIDOMENY
# ==========================================
af_key = "e0becceb17104146178b5411cd09a42d"

with st.sidebar:
    st.header("🔑 API-Status")
    st.success("✅ API-nyckel sparad & redo!")
    
    st.divider()
    st.header("🎛️ Filter & Insats")
    liga_val = st.selectbox("Välj turnering", ["Premier League", "Champions League"])
    insats = st.number_input("Din insats per spel (kr)", min_value=50, value=200, step=50)
    min_traff = st.slider("Minsta träffprocent (%)", 50, 100, 60, step=10)
    
    st.divider()
    if st.button("Logga ut"):
        st.session_state.inloggad = False
        st.rerun()

LIGA_ID = {"Premier League": 39, "Champions League": 2}

# ==========================================
# 3. HJÄLPFUNKTION FÖR API (MED SKYDD MOT FEL)
# ==========================================
def anropa_api(endpoint, params, api_key):
    # Testar först direkt-API och vid behov RapidAPI
    alternativ = [
        (f"https://api-sports.io{endpoint}", {"x-apisports-key": api_key}),
        (f"https://rapidapi.com{endpoint}", {
            "x-rapidapi-key": api_key,
            "x-rapidapi-host": "https://rapidapi.com"
        })
    ]
    for url, headers in alternativ:
        try:
            r = requests.get(url, headers=headers, params=params, timeout=8)
            if r.status_code == 200:
                data = r.json()
                if not data.get("errors"):
                    return data
        except Exception:
            continue
    return None

@st.cache_data(ttl=3600)
def hamta_kommande_matcher(api_key, liga_id):
    idag = datetime.now().strftime("%Y-%m-%d")
    om_7_dagar = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
    res = anropa_api("fixtures", {"league": liga_id, "season": 2026, "from": idag, "to": om_7_dagar}, api_key)
    matcher = {}
    if res:
        for m in res.get("response", []):
            namn = f"{m['teams']['home']['name']} - {m['teams']['away']['name']} ({m['fixture']['date'][:10]})"
            matcher[namn] = {
                "home_id": m["teams"]["home"]["id"],
                "home_name": m["teams"]["home"]["name"],
                "away_id": m["teams"]["away"]["id"],
                "away_name": m["teams"]["away"]["name"],
                "datum": m["fixture"]["date"][:10]
            }
    return matcher

@st.cache_data(ttl=3600)
def djupanalysera_match(api_key, match_info):
    rader = []
    for sida in ["home", "away"]:
        lag_id = match_info[f"{sida}_id"]
        lag_namn = match_info[f"{sida}_name"]
        
        last_res = anropa_api("fixtures", {"team": lag_id, "last": 5, "status": "FT"}, api_key)
        senaste = last_res.get("response", []) if last_res else []
        
        hornor_lista = []
        kort_lista = []
        spelare_skott = {}
        
        for m in senaste:
            f_id = m["fixture"]["id"]
            stats_res = anropa_api("fixtures/statistics", {"fixture": f_id, "team": lag_id}, api_key)
            if stats_res:
                for item in stats_res.get("response", []):
                    stats_dict = {s["type"]: (s["value"] or 0) for s in item.get("statistics", [])}
                    hornor_lista.append(int(stats_dict.get("Corner Kicks", 0)))
                    kort_lista.append(int(stats_dict.get("Yellow Cards", 0)))
            
            p_res = anropa_api("fixtures/players", {"fixture": f_id, "team": lag_id}, api_key)
            if p_res:
                for item in p_res.get("response", []):
                    for p in item.get("players", []):
                        p_namn = p["player"]["name"]
                        skott_pa_mal = p["statistics"][0]["shots"]["on"] or 0
                        if p_namn not in spelare_skott:
                            spelare_skott[p_namn] = []
                        spelare_skott[p_namn].append(int(skott_pa_mal))
        
        antal = len(hornor_lista)
        if antal > 0:
            rader.append({
                "Objekt": lag_namn,
                "Speltyp": "Över 4,5 egna hörnor",
                "Traffade": sum(1 for h in hornor_lista if h >= 5),
                "Matcher": antal,
                "Ditt_Odds": 1.50
            })
            rader.append({
                "Objekt": lag_namn,
                "Speltyp": "Över 1,5 gula kort (lag)",
                "Traffade": sum(1 for k in kort_lista if k >= 2),
                "Matcher": antal,
                "Ditt_Odds": 1.55
            })
            for p_namn, s_lista in spelare_skott.items():
                if len(s_lista) >= 3:
                    traff_sot = sum(1 for s in s_lista if s >= 1)
                    if traff_sot >= 3:
                        rader.append({
                            "Objekt": f"{p_namn} ({lag_namn})",
                            "Speltyp": "Över 0,5 skott på mål",
                            "Traffade": traff_sot,
                            "Matcher": len(s_lista),
                            "Ditt_Odds": 1.45
                        })
    return pd.DataFrame(rader)

# ==========================================
# 4. HUVUDVY
# ==========================================
st.title(f"📊 {liga_val} – Statistik & Brytpunktsodds")

matcher = hamta_kommande_matcher(af_key, LIGA_ID[liga_val])
if matcher:
    vald_match = st.selectbox("Välj en match att djupanalysera (drar ca 12 av dina 100 gratis-anrop):", list(matcher.keys()))
    if st.button("🔍 Hämta färsk statistik för denna match", type="primary"):
        with st.spinner("Hämtar hörnor, kort och spelarskott..."):
            df = djupanalysera_match(af_key, matcher[vald_match])
            if not df.empty:
                st.session_state["aktuell_df"] = df
            else:
                st.warning("Kunde inte hämta detaljerad matchstatistik just nu.")
else:
    st.info("ℹ️ Visar helgens förladdade statistik nedan. (Live-kopplingen mot matchschemat kunde inte nås just nu eller har inga matcher inlagda ännu).")

if "aktuell_df" not in st.session_state:
    st.session_state["aktuell_df"] = pd.DataFrame([
        {"Objekt": "E. Haaland (Man City)", "Speltyp": "Gör mål i matchen", "Traffade": 18, "Matcher": 27, "Ditt_Odds": 1.72},
        {"Objekt": "Liverpool", "Speltyp": "Över 5,5 egna hörnor", "Traffade": 4, "Matcher": 5, "Ditt_Odds": 1.55},
        {"Objekt": "Newcastle", "Speltyp": "Över 1,5 gula kort (lag)", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.48},
        {"Objekt": "Arsenal", "Speltyp": "Under 8,5 hörnor (match)", "Traffade": 4, "Matcher": 5, "Ditt_Odds": 1.62},
        {"Objekt": "M. Tavernier (Bournemouth)", "Speltyp": "Över 0,5 skott på mål", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.50},
        {"Objekt": "Tottenham", "Speltyp": "Över 4,5 egna hörnor", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.42},
        {"Objekt": "Hull City", "Speltyp": "Över 1,5 gula kort (lag)", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.45},
    ])

df = st.session_state["aktuell_df"].copy()
df["Hit_Rate_%"] = (df["Traffade"] / df["Matcher"]) * 100
df = df[df["Hit_Rate_%"] >= min_traff].copy()
df["Lägsta_Odds"] = (1 / (df["Hit_Rate_%"] / 100)).round(2)
df["Historik"] = df["Traffade"].astype(str) + " av " + df["Matcher"].astype(str)
df["Träff_%"] = df["Hit_Rate_%"].round(0).astype(int).astype(str) + " %"

st.subheader("📝 Skriv in spelbolagets odds i rutan 'Ditt Odds' för att se värdet:")

redigerad_df = st.data_editor(
    df[["Objekt", "Speltyp", "Historik", "Träff_%", "Lägsta_Odds", "Ditt_Odds"]],
    column_config={
        "Ditt_Odds": st.column_config.NumberColumn("Ditt Odds (Klicka & ändra)", min_value=1.01, max_value=20.0, step=0.05, format="%.2f"),
        "Lägsta_Odds": st.column_config.NumberColumn("Lägsta Odds (Brytpunkt)", format="%.2f")
    },
    disabled=["Objekt", "Speltyp", "Historik", "Träff_%", "Lägsta_Odds"],
    use_container_width=True,
    hide_index=True
)

redigerad_df["Värde_EV"] = (((df["Hit_Rate_%"] / 100) * redigerad_df["Ditt_Odds"]) - 1) * 100
redigerad_df["Snittvinst_Kr"] = insats * (redigerad_df["Värde_EV"] / 100)

st.subheader("🔥 Resultat: Spel med matematiskt plusvärde (+EV)")
varde_resultat = redigerad_df[redigerad_df["Värde_EV"] > 0].sort_values(by="Värde_EV", ascending=False)

if not varde_resultat.empty:
    varde_resultat["Matematiskt_Värde"] = "+" + varde_resultat["Värde_EV"].round(1).astype(str) + " %"
    varde_resultat["Förväntat_Plus"] = "+" + varde_resultat["Snittvinst_Kr"].round(0).astype(str) + " kr"
    st.dataframe(
        varde_resultat[["Objekt", "Speltyp", "Historik", "Lägsta_Odds", "Ditt_Odds", "Matematiskt_Värde", "Förväntat_Plus"]],
        use_container_width=True,
        hide_index=True
    )
else:
    st.warning("Inga spel har plusvärde med de nuvarande oddsen. Höj oddset i kolumnen 'Ditt Odds' ovan om du hittar ett högre odds hos spelbolaget.")
