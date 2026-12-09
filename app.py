import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timedelta

st.set_page_config(page_title="Min Value Scanner", layout="wide")

LOSENORD = "helgen2026"

if "inloggad" not in st.session_state:
    st.session_state.inloggad = False

if not st.session_state.inloggad:
    st.title("Min Betting-App")
    st.write("Logga in for att skanna veckans matcher och hitta matematiskt plusvarde.")
    pwd = st.text_input("Losenord:", type="password")
    if st.button("Logga in", type="primary"):
        if pwd == LOSENORD:
            st.session_state.inloggad = True
            st.rerun()
        else:
            st.error("Fel losenord!")
    st.stop()

af_key = "e0becceb17104146178b5411cd09a42d"

with st.sidebar:
    st.header("API-Status")
    st.success("API-nyckel redo!")
    st.divider()
    st.header("Filter & Installningar")
    liga_val = st.selectbox("Valj turnering", ["Premier League", "Champions League", "Demo-matcher"])
    insats = st.number_input("Insats per spel (kr)", min_value=50, value=200, step=50)
    min_traff = st.slider("Minsta traffprocent (%)", 50, 100, 60, step=10)
    st.divider()
    st.subheader("Kategorier att hamta")
    hamta_lagstats = st.checkbox("Hornor & Kort (Lag)", value=True)
    hamta_spelarstats = st.checkbox("Skott pa mal (Spelare)", value=True)
    st.divider()
    if st.button("Logga ut"):
        st.session_state.inloggad = False
        st.rerun()

LIGA_ID = {"Premier League": 39, "Champions League": 2}

def anropa_api(endpoint, params, api_key):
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
                "match_namn": f"{m['teams']['home']['name']} - {m['teams']['away']['name']}",
                "home_id": m["teams"]["home"]["id"],
                "home_name": m["teams"]["home"]["name"],
                "away_id": m["teams"]["away"]["id"],
                "away_name": m["teams"]["away"]["name"],
                "datum": m["fixture"]["date"][:10]
            }
    return matcher

@st.cache_data(ttl=3600)
def djupanalysera_matcher(api_key, valda_match_list, ink_lag, ink_spelare):
    rader = []
    for match_info in valda_match_list:
        m_titel = match_info["match_namn"]
        for sida in ["home", "away"]:
            lag_id = match_info[f"{sida}_id"]
            lag_namn = match_info[f"{sida}_name"]
            last_res = anropa_api("fixtures", {"team": lag_id, "last": 5, "status": "FT"}, api_key)
            senaste = last_res.get("response", []) if last_res else []
            hornor_lista, kort_lista, spelare_skott = [], [], {}
            for m in senaste:
                f_id = m["fixture"]["id"]
                if ink_lag:
                    stats_res = anropa_api("fixtures/statistics", {"fixture": f_id, "team": lag_id}, api_key)
                    if stats_res:
                        for item in stats_res.get("response", []):
                            sd = {s["type"]: (s["value"] or 0) for s in item.get("statistics", [])}
                            hornor_lista.append(int(sd.get("Corner Kicks", 0)))
                            kort_lista.append(int(sd.get("Yellow Cards", 0)))
                if ink_spelare:
                    p_res = anropa_api("fixtures/players", {"fixture": f_id, "team": lag_id}, api_key)
                    if p_res:
                        for item in p_res.get("response", []):
                            for p in item.get("players", []):
                                p_namn = p["player"]["name"]
                                skott = p["statistics"][0]["shots"]["on"] or 0
                                spelare_skott.setdefault(p_namn, []).append(int(skott))
            if ink_lag and len(hornor_lista) > 0:
                antal = len(hornor_lista)
                rader.append({"Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Speltyp": "Over 4,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 5), "Matcher": antal, "Ditt_Odds": 1.50})
                rader.append({"Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Speltyp": "Over 5,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 6), "Matcher": antal, "Ditt_Odds": 1.85})
                rader.append({"Match": m_titel, "Lag": lag_namn, "Kategori": "Kort", "Objekt": lag_namn, "Speltyp": "Over 1,5 gula kort (lag)", "Traffade": sum(1 for k in kort_lista if k >= 2), "Matcher": antal, "Ditt_Odds": 1.55})
                rader.append({"Match": m_titel, "Lag": lag_namn, "Kategori": "Kort", "Objekt": lag_namn, "Speltyp": "Over 2,5 gula kort (lag)", "Traffade": sum(1 for k in kort_lista if k >= 3), "Matcher": antal, "Ditt_Odds": 2.10})
            if ink_spelare:
                for p_namn, s_lista in spelare_skott.items():
                    if len(s_lista) >= 3:
                        traff_sot = sum(1 for s in s_lista if s >= 1)
                        if traff_sot >= 3:
                            rader.append({"Match": m_titel, "Lag": lag_namn, "Kategori": "Spelare", "Objekt": f"{p_namn} ({lag_namn})", "Speltyp": "Over 0,5 skott pa mal", "Traffade": traff_sot, "Matcher": len(s_lista), "Ditt_Odds": 1.45})
    return pd.DataFrame(rader)

st.title(f"Veckans Matchscanner - {liga_val}")

matcher = hamta_kommande_matcher(af_key, LIGA_ID[liga_val]) if (liga_val in LIGA_ID and af_key) else {}

if matcher:
    st.subheader("Steg 1: Valj vilka matcher du vill granska")
    valda_namn = st.multiselect("Kommande matcher (7 dagar):", options=list(matcher.keys()), default=list(matcher.keys())[:2])
    if st.button("Analysera valda matcher", type="primary", disabled=len(valda_namn) == 0):
        with st.spinner("Hamtar statistik..."):
            df_ny = djupanalysera_matcher(af_key, [matcher[n] for n in valda_namn], hamta_lagstats, hamta_spelarstats)
            if not df_ny.empty:
                st.session_state["aktuell_df"] = df_ny
            else:
                st.warning("Hittade ingen detaljerad statistik just nu.")
else:
    st.info("Visar helgens forladdade stormatcher och statistik.")

standard_data = pd.DataFrame([
    {"Match": "Man City - Chelsea", "Lag": "Man City", "Kategori": "Spelare", "Objekt": "E. Haaland (Man City)", "Speltyp": "Gor mal i matchen", "Traffade": 18, "Matcher": 27, "Ditt_Odds": 1.72},
    {"Match": "Man City - Chelsea", "Lag": "Man City", "Kategori": "Hornor", "Objekt": "Man City", "Speltyp": "Over 5,5 egna hornor", "Traffade": 6, "Matcher": 10, "Ditt_Odds": 1.50},
    {"Match": "Man City - Chelsea", "Lag": "Chelsea", "Kategori": "Kort", "Objekt": "Chelsea", "Speltyp": "Over 1,5 gula kort (lag)", "Traffade": 7, "Matcher": 10, "Ditt_Odds": 1.55},
    {"Match": "Liverpool - Brighton", "Lag": "Liverpool", "Kategori": "Hornor", "Objekt": "Liverpool", "Speltyp": "Over 5,5 egna hornor", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.55},
    {"Match": "Liverpool - Brighton", "Lag": "Liverpool", "Kategori": "Spelare", "Objekt": "M. Salah (Liverpool)", "Speltyp": "Over 0,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.35},
    {"Match": "Sunderland - Newcastle", "Lag": "Newcastle", "Kategori": "Kort", "Objekt": "Newcastle", "Speltyp": "Over 1,5 gula kort (lag)", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.48},
    {"Match": "Arsenal - Wolves", "Lag": "Arsenal", "Kategori": "Hornor", "Objekt": "Arsenal", "Speltyp": "Under 8,5 hornor (match)", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.62},
    {"Match": "Nottingham - Tottenham", "Lag": "Tottenham", "Kategori": "Hornor", "Objekt": "Tottenham", "Speltyp": "Over 4,5 egna hornor", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.42},
    {"Match": "Bournemouth - Burnley", "Lag": "Bournemouth", "Kategori": "Spelare", "Objekt": "M. Tavernier (Bournemouth)", "Speltyp": "Over 0,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Ditt_Odds": 1.50},
])

if "aktuell_df" not in st.session_state or "Lag" not in st.session_state["aktuell_df"].columns:
    st.session_state["aktuell_df"] = standard_data

df = st.session_state["aktuell_df"].copy()

st.divider()
st.subheader("Steg 2: Filtrera pa lag och valj kategori under flikarna")

alla_lag = sorted(df["Lag"].unique().tolist())
valda_lag = st.multiselect("Filtrera pa specifika lag:", options=alla_lag, default=alla_lag)

df = df[df["Lag"].isin(valda_lag)].copy()
df["Hit_Rate_%"] = (df["Traffade"] / df["Matcher"]) * 100
df = df[df["Hit_Rate_%"] >= min_traff].copy()
df["Lagsta_Odds"] = (1 / (df["Hit_Rate_%"] / 100)).round(2)
df["Historik"] = df["Traffade"].astype(str) + " av " + df["Matcher"].astype(str)
df["Traff_%"] = df["Hit_Rate_%"].round(0).astype(int).astype(str) + " %"

flik_alla, flik_hornor, flik_kort, flik_spelare = st.tabs([
    f"Alla spel ({len(df)})",
    f"Hornor ({len(df[df['Kategori'] == 'Hornor'])})",
    f"Kort ({len(df[df['Kategori'] == 'Kort'])})",
    f"Spelare / Skott ({len(df[df['Kategori'] == 'Spelare'])})"
])

def visa_kategori_tabell(sub_df, unik_nyckel):
    if sub_df.empty:
        st.info("Inga spel matchar dina nuvarande filter.")
        return
    redigerad = st.data_editor(
        sub_df[["Match", "Objekt", "Speltyp", "Historik", "Traff_%", "Lagsta_Odds", "Ditt_Odds"]],
        column_config={
            "Ditt_Odds": st.column_config.NumberColumn("Ditt Odds (Andra)", min_value=1.01, max_value=20.0, step=0.05, format="%.2f"),
            "Lagsta_Odds": st.column_config.NumberColumn("Brytpunkt", format="%.2f")
        },
        disabled=["Match", "Objekt", "Speltyp", "Historik", "Traff_%", "Lagsta_Odds"],
        use_container_width=True,
        hide_index=True,
        key=unik_nyckel
    )
    redigerad["Varde_EV"] = (((sub_df["Hit_Rate_%"] / 100) * redigerad["Ditt_Odds"]) - 1) * 100
    redigerad["Snittvinst_Kr"] = insats * (redigerad["Varde_EV"] / 100)
    plus_df = redigerad[redigerad["Varde_EV"] > 0].sort_values(by="Varde_EV", ascending=False)
    if not plus_df.empty:
        st.markdown("**Spel med matematiskt plusvarde (+EV) i denna flik:**")
        plus_df["+EV (%)"] = "+" + plus_df["Varde_EV"].round(1).astype(str) + " %"
        plus_df["Forvantad vinst"] = "+" + plus_df["Snittvinst_Kr"].round(0).astype(str) + " kr"
        st.dataframe(plus_df[["Match", "Objekt", "Speltyp", "Historik", "Lagsta_Odds", "Ditt_Odds", "+EV (%)", "Forvantad vinst"]], use_container_width=True, hide_index=True)
    else:
        st.caption("Inga spel over brytpunkten just nu - hoj oddset i kolumnen 'Ditt Odds' om spelbolaget erbjuder mer.")

with flik_alla:
    visa_kategori_tabell(df, "tab_alla")
with flik_hornor:
    visa_kategori_tabell(df[df["Kategori"] == "Hornor"], "tab_hornor")
with flik_kort:
    visa_kategori_tabell(df[df["Kategori"] == "Kort"], "tab_kort")
with flik_spelare:
    visa_kategori_tabell(df[df["Kategori"] == "Spelare"], "tab_spelare")
