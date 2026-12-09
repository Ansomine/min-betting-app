import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timedelta

st.set_page_config(page_title="Min Spelscanner (Rå Fakta)", layout="wide")

LOSENORD = "helgen2026"

if "inloggad" not in st.session_state:
    st.session_state.inloggad = False

if not st.session_state.inloggad:
    st.markdown("## Min Spelscanner")
    st.caption("Logga in for att analysera verifierad matchstatistik och odds.")
    pwd = st.text_input("Ange losenord:", type="password")
    if st.button("Logga in", type="primary"):
        if pwd == LOSENORD:
            st.session_state.inloggad = True
            st.rerun()
        else:
            st.error("Fel losenord!")
    st.stop()

af_key = "e0becceb17104146178b5411cd09a42d"

with st.sidebar:
    st.markdown("### Installningar")
    liga_val = st.selectbox("Turnering (Live-API)", [
        "Premier League",
        "Champions League",
        "La Liga",
        "Serie A",
        "Landslag (VM / EM / Nations League)"
    ])
    insats = st.number_input("Din insats per spel (kr)", min_value=50, value=200, step=50)
    min_traff = st.slider("Krav pa historisk traff (%)", 50, 100, 70, step=10)
    st.divider()
    st.markdown("### Valj speltyper att visa")
    visa_hornor = st.checkbox("Hornor (Lag & Match)", value=True)
    visa_kort = st.checkbox("Kort (Min. 1,5 lag / 3,5 match)", value=True)
    visa_spelare = st.checkbox("Spelare (Mal & Skott)", value=True)
    visa_mal = st.checkbox("Mal & BLGM", value=True)
    visa_halvtid = st.checkbox("Halvtidstrender", value=True)
    st.divider()
    if st.button("Rensa alla rader", use_container_width=True):
        st.session_state["fakta_df"] = pd.DataFrame(columns=["Liga", "Tid", "Match", "Lag", "Kategori", "Objekt", "Spel", "Traffade", "Matcher", "Spelsidans_Odds"])
        st.rerun()
    if st.button("Logga ut", use_container_width=True):
        st.session_state.inloggad = False
        st.rerun()

LIGA_ID = {
    "Premier League": [39],
    "Champions League": [2],
    "La Liga": [140],
    "Serie A": [135],
    "Landslag (VM / EM / Nations League)": [1, 4, 5]
}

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
def hamta_kommande_matcher(api_key, liga_ids):
    idag = datetime.now().strftime("%Y-%m-%d")
    om_14_dagar = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
    matcher = {}
    for lid in liga_ids:
        res = anropa_api("fixtures", {"league": lid, "season": 2026, "from": idag, "to": om_14_dagar}, api_key)
        if res and res.get("response"):
            for m in res["response"]:
                dt_str = m["fixture"]["date"]
                tid_format = f"{dt_str[:10]} {dt_str[11:16]}"
                m_namn = f"{m['teams']['home']['name']} - {m['teams']['away']['name']}"
                etikett = f"{tid_format} | {m_namn}"
                matcher[etikett] = {
                    "tid": tid_format,
                    "match_namn": m_namn,
                    "home_id": m["teams"]["home"]["id"],
                    "home_name": m["teams"]["home"]["name"],
                    "away_id": m["teams"]["away"]["id"],
                    "away_name": m["teams"]["away"]["name"]
                }
    return matcher

@st.cache_data(ttl=3600)
def djupanalysera_matcher(api_key, valda_match_list, ink_lag, ink_spelare):
    rader = []
    for match_info in valda_match_list:
        m_titel = match_info["match_namn"]
        m_tid = match_info["tid"]
        for sida in ["home", "away"]:
            lag_id = match_info[f"{sida}_id"]
            lag_namn = match_info[f"{sida}_name"]
            # Hamtar upp till 10 matcher fran pgaende sasong 2026 - men raknar pa exakt antal spelade!
            last_res = anropa_api("fixtures", {"team": lag_id, "season": 2026, "last": 10, "status": "FT"}, api_key)
            senaste = last_res.get("response", []) if last_res else []
            hornor_lista, kort_lista, mal_lista, blgm_lista, ht_mal_lista, spelare_skott = [], [], [], [], [], {}
            for m in senaste:
                f_id = m["fixture"]["id"]
                gh = m["goals"]["home"] or 0
                ga = m["goals"]["away"] or 0
                mal_lista.append(gh + ga)
                blgm_lista.append(1 if (gh > 0 and ga > 0) else 0)
                ht_h = m["score"]["halftime"]["home"] or 0
                ht_a = m["score"]["halftime"]["away"] or 0
                ht_mal_lista.append(ht_h + ht_a)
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
            antal_m = len(senaste)
            if antal_m > 0:
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Mal", "Objekt": m_titel, "Spel": "Over 2,5 mal i matchen", "Traffade": sum(1 for x in mal_lista if x >= 3), "Matcher": antal_m, "Spelsidans_Odds": 1.01})
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Mal", "Objekt": m_titel, "Spel": "Bada lagen gor mal (BLGM)", "Traffade": sum(blgm_lista), "Matcher": antal_m, "Spelsidans_Odds": 1.01})
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Halvtid", "Objekt": m_titel, "Spel": "Over 0,5 mal i 1:a halvlek", "Traffade": sum(1 for x in ht_mal_lista if x >= 1), "Matcher": antal_m, "Spelsidans_Odds": 1.01})
            if ink_lag and len(hornor_lista) > 0:
                antal = len(hornor_lista)
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 4,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 5), "Matcher": antal, "Spelsidans_Odds": 1.01})
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 5,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 6), "Matcher": antal, "Spelsidans_Odds": 1.01})
                rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Kort", "Objekt": lag_namn, "Spel": "Over 1,5 gula kort (lag)", "Traffade": sum(1 for k in kort_lista if k >= 2), "Matcher": antal, "Spelsidans_Odds": 1.01})
            if ink_spelare:
                for p_namn, s_lista in spelare_skott.items():
                    antal_p = len(s_lista)
                    if antal_p > 0:
                        traff_sot = sum(1 for s in s_lista if s >= 1)
                        if traff_sot > 0:
                            rader.append({"Liga": liga_val, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Spelare", "Objekt": f"{p_namn} ({lag_namn})", "Spel": "Over 0,5 skott pa mal", "Traffade": traff_sot, "Matcher": antal_p, "Spelsidans_Odds": 1.01})
    return pd.DataFrame(rader)

st.title(f"Spelscanner (100 % Verifierad Fakta) - {liga_val}")

if "fakta_df" not in st.session_state:
    st.session_state["fakta_df"] = pd.DataFrame(columns=["Liga", "Tid", "Match", "Lag", "Kategori", "Objekt", "Spel", "Traffade", "Matcher", "Spelsidans_Odds"])

# 1. LIVE-HAMTNING FRAN API
live_matcher = hamta_kommande_matcher(af_key, LIGA_ID[liga_val])
if live_matcher:
    with st.container(border=True):
        st.subheader("Hamta live-statistik fran API-Football (Sasong 2026)")
        valda_live = st.multiselect("Kommande matcher:", options=list(live_matcher.keys()))
        if st.button("Hamta statistik for valda matcher", type="primary", disabled=len(valda_live) == 0):
            with st.spinner("Hamtar statistik fran sasongens spelade matcher..."):
                df_ny = djupanalysera_matcher(af_key, [live_matcher[n] for n in valda_live], (visa_hornor or visa_kort), visa_spelare)
                if not df_ny.empty:
                    st.session_state["fakta_df"] = pd.concat([st.session_state["fakta_df"], df_ny], ignore_index=True)
else:
    st.info("Live-API:t ar just nu last till äldre sasonger pa gratisplanen (eller saknar matcher de narmaste 14 dagarna). Lagg till dina verifierade matchrader nedan:")

# 2. LAGG TILL RIKTIG MATCH MANUELLT
with st.expander("Lagg till verifierad matchstatistik manuellt", expanded=st.session_state["fakta_df"].empty):
    with st.form("ny_rad_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        f_liga = c1.selectbox("Liga", ["Premier League", "Champions League", "La Liga", "Serie A", "Landslag"])
        f_tid = c2.text_input("Datum & Tid (t.ex. Lor 12 dec 18:30)", placeholder="Lor 12 dec 18:30")
        f_match = c3.text_input("Match (t.ex. Man City - Chelsea)", placeholder="Man City - Chelsea")
        
        c4, c5, c6 = st.columns(3)
        f_lag = c4.text_input("Lag", placeholder="Man City")
        f_kat = c5.selectbox("Kategori", ["Hornor", "Kort", "Spelare", "Mal", "Halvtid"])
        f_objekt = c6.text_input("Objekt (Lag eller Spelare)", placeholder="E. Haaland")
        
        c7, c8, c9, c10 = st.columns(4)
        f_spel = c7.text_input("Speltyp", placeholder="Gor mal / Over 5,5 hornor")
        f_traff = c8.number_input("Antal traffade matcher", min_value=0, max_value=50, value=4)
        f_antal = c9.number_input("Totalt spelade matcher (t.ex. 5 eller 10)", min_value=1, max_value=50, value=5)
        f_odds = c10.number_input("Spelsidans odds", min_value=1.01, max_value=50.0, value=1.65, step=0.05)
        
        if st.form_submit_button("Spara rad i tabellen", type="primary"):
            if f_match and f_spel and f_traff <= f_antal:
                ny_rad = pd.DataFrame([{
                    "Liga": f_liga, "Tid": f_tid or "-", "Match": f_match, "Lag": f_lag or f_match,
                    "Kategori": f_kat, "Objekt": f_objekt or f_lag, "Spel": f_spel,
                    "Traffade": int(f_traff), "Matcher": int(f_antal), "Spelsidans_Odds": float(f_odds)
                }])
                st.session_state["fakta_df"] = pd.concat([st.session_state["fakta_df"], ny_rad], ignore_index=True)
                st.rerun()
            else:
                st.error("Fyll i match och speltyp, och se till att traffade matcher inte ar fler an totalt spelade.")

df = st.session_state["fakta_df"].copy()

if df.empty:
    st.stop()

valda_kategorier = []
if visa_hornor: valda_kategorier.append("Hornor")
if visa_kort: valda_kategorier.append("Kort")
if visa_spelare: valda_kategorier.append("Spelare")
if visa_mal: valda_kategorier.append("Mal")
if visa_halvtid: valda_kategorier.append("Halvtid")

df = df[df["Kategori"].isin(valda_kategorier)].copy()
df["Hit_Rate_%"] = (df["Traffade"] / df["Matcher"]) * 100
df = df[df["Hit_Rate_%"] >= min_traff].copy()

if df.empty:
    st.warning("Inga tillagda rader matchar dina filter i sidomenyn.")
    st.stop()

df["Lagsta_Odds"] = (1 / (df["Hit_Rate_%"] / 100)).round(2)
df["Historik"] = df["Traffade"].astype(str) + " av " + df["Matcher"].astype(str)
df["Traff_%"] = df["Hit_Rate_%"].round(0).astype(int).astype(str) + " %"
df["Varde_Procent"] = (((df["Hit_Rate_%"] / 100) * df["Spelsidans_Odds"]) - 1) * 100
bra_spel = df[df["Varde_Procent"] > 0]

k1, k2, k3 = st.columns(3)
k1.metric("Sparade spel som klarar kravet", f"{len(df)} st")
k2.metric("Spel med matematisk fordel", f"{len(bra_spel)} st")
k3.metric("Basta matematiska fordel", f"+{bra_spel['Varde_Procent'].max():.1f} %" if not bra_spel.empty else "0 %")

st.caption("Klicka i kolumnen 'Spelsidans odds' for att uppdatera oddset:")
redigerad = st.data_editor(
    df[["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds", "Spelsidans_Odds"]],
    column_config={
        "Tid": st.column_config.TextColumn("Avspark"),
        "Spelsidans_Odds": st.column_config.NumberColumn("Spelsidans odds", min_value=1.01, max_value=50.0, step=0.05, format="%.2f"),
        "Lagsta_Odds": st.column_config.NumberColumn("Lagsta odds att ta", format="%.2f")
    },
    disabled=["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds"],
    use_container_width=True,
    hide_index=True
)

redigerad["Fordel_%"] = (((df["Hit_Rate_%"] / 100) * redigerad["Spelsidans_Odds"]) - 1) * 100
redigerad["Snittvinst"] = insats * (redigerad["Fordel_%"] / 100)
plus_df = redigerad[redigerad["Fordel_%"] > 0].sort_values(by="Fordel_%", ascending=False)

if not plus_df.empty:
    st.success(f"Toppval ({len(plus_df)} st) dar spelsidans odds slar brytpunkten:")
    plus_df["Matematisk fordel"] = "+" + plus_df["Fordel_%"].round(1).astype(str) + " %"
    plus_df["Snittvinst per spel"] = "+" + plus_df["Snittvinst"].round(0).astype(str) + " kr"
    st.dataframe(
        plus_df[["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Lagsta_Odds", "Spelsidans_Odds", "Matematisk fordel", "Snittvinst per spel"]],
        use_container_width=True,
        hide_index=True
    )
