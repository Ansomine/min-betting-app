import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timedelta

st.set_page_config(page_title="Min Spelscanner Pro", layout="wide")

LOSENORD = "helgen2026"

if "inloggad" not in st.session_state:
    st.session_state.inloggad = False

if not st.session_state.inloggad:
    st.markdown("## Min Spelscanner Pro")
    st.caption("Logga in for att filtrera statistik, lagsta odds och vardespel infor avspark.")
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
    liga_val = st.selectbox("Turnering", ["Alla matcher", "Premier League", "Champions League"])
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
    st.success("API-nyckel ansluten")
    if st.button("Logga ut", use_container_width=True):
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
    for sasong in (2026, 2024):
        res = anropa_api("fixtures", {"league": liga_id, "season": sasong, "from": idag, "to": om_7_dagar}, api_key)
        if res and res.get("response"):
            matcher = {}
            for m in res["response"]:
                namn = f"{m['teams']['home']['name']} - {m['teams']['away']['name']} ({m['fixture']['date'][:10]})"
                matcher[namn] = {
                    "match_namn": f"{m['teams']['home']['name']} - {m['teams']['away']['name']}",
                    "home_id": m["teams"]["home"]["id"],
                    "home_name": m["teams"]["home"]["name"],
                    "away_id": m["teams"]["away"]["id"],
                    "away_name": m["teams"]["away"]["name"]
                }
            return matcher
    return {}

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
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Mal", "Objekt": m_titel, "Spel": "Over 2,5 mal i matchen", "Traffade": sum(1 for x in mal_lista if x >= 3), "Matcher": antal_m, "Spelsidans_Odds": 1.65})
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Mal", "Objekt": m_titel, "Spel": "Bada lagen gor mal (BLGM)", "Traffade": sum(blgm_lista), "Matcher": antal_m, "Spelsidans_Odds": 1.70})
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Halvtid", "Objekt": m_titel, "Spel": "Over 0,5 mal i 1:a halvlek", "Traffade": sum(1 for x in ht_mal_lista if x >= 1), "Matcher": antal_m, "Spelsidans_Odds": 1.35})
            if ink_lag and len(hornor_lista) > 0:
                antal = len(hornor_lista)
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 4,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 5), "Matcher": antal, "Spelsidans_Odds": 1.50})
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 5,5 egna hornor", "Traffade": sum(1 for h in hornor_lista if h >= 6), "Matcher": antal, "Spelsidans_Odds": 1.85})
                rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Kort", "Objekt": lag_namn, "Spel": "Over 1,5 gula kort (lag)", "Traffade": sum(1 for k in kort_lista if k >= 2), "Matcher": antal, "Spelsidans_Odds": 1.55})
            if ink_spelare:
                for p_namn, s_lista in spelare_skott.items():
                    if len(s_lista) >= 3:
                        traff_sot = sum(1 for s in s_lista if s >= 1)
                        if traff_sot >= 3:
                            rader.append({"Liga": liga_val, "Match": m_titel, "Lag": lag_namn, "Kategori": "Spelare", "Objekt": f"{p_namn} ({lag_namn})", "Spel": "Over 0,5 skott pa mal", "Traffade": traff_sot, "Matcher": len(s_lista), "Spelsidans_Odds": 1.45})
    return pd.DataFrame(rader)

st.title(f"Veckans Spelscanner - {liga_val}")

with st.expander("Snabbguide: Sa hittar du vardespelen"):
    st.markdown("""
    * **Kryssrutorna till vanster:** Bocka ur speltyper du inte vill se sa uppdateras tabellen direkt.
    * **Lagsta odds att ta:** Din brytpunkt. Om spelsidan (Unibet, Bet365 m.fl.) har **hogre odds** an denna siffra har du ett matematiskt overtag.
    * **Spelsidans odds:** Klicka i kolumnen och skriv in oddset fran ditt spelbolag for att rakna ut din matematiska fordel i kronor och procent.
    """)

standard_data = pd.DataFrame([
    {"Liga": "Premier League", "Match": "Man City - Chelsea", "Lag": "Man City", "Kategori": "Spelare", "Objekt": "E. Haaland (Man City)", "Spel": "Gor mal i matchen", "Traffade": 18, "Matcher": 27, "Spelsidans_Odds": 1.72},
    {"Liga": "Premier League", "Match": "Man City - Chelsea", "Lag": "Man City", "Kategori": "Hornor", "Objekt": "Man City", "Spel": "Over 5,5 egna hornor", "Traffade": 6, "Matcher": 10, "Spelsidans_Odds": 1.50},
    {"Liga": "Premier League", "Match": "Man City - Chelsea", "Lag": "Chelsea", "Kategori": "Kort", "Objekt": "Chelsea", "Spel": "Over 1,5 gula kort (lag)", "Traffade": 7, "Matcher": 10, "Spelsidans_Odds": 1.55},
    {"Liga": "Premier League", "Match": "Man City - Chelsea", "Lag": "Man City", "Kategori": "Mal", "Objekt": "Man City - Chelsea", "Spel": "Over 2,5 mal i matchen", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.60},
    {"Liga": "Premier League", "Match": "Liverpool - Brighton", "Lag": "Liverpool", "Kategori": "Hornor", "Objekt": "Liverpool", "Spel": "Over 5,5 egna hornor", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.55},
    {"Liga": "Premier League", "Match": "Liverpool - Brighton", "Lag": "Liverpool", "Kategori": "Spelare", "Objekt": "M. Salah (Liverpool)", "Spel": "Over 0,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.35},
    {"Liga": "Premier League", "Match": "Liverpool - Brighton", "Lag": "Liverpool", "Kategori": "Mal", "Objekt": "Liverpool - Brighton", "Spel": "Bada lagen gor mal (BLGM)", "Traffade": 7, "Matcher": 10, "Spelsidans_Odds": 1.65},
    {"Liga": "Premier League", "Match": "Sunderland - Newcastle", "Lag": "Newcastle", "Kategori": "Kort", "Objekt": "Newcastle", "Spel": "Over 1,5 gula kort (lag)", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.48},
    {"Liga": "Premier League", "Match": "Arsenal - Wolves", "Lag": "Arsenal", "Kategori": "Hornor", "Objekt": "Arsenal", "Spel": "Under 8,5 hornor (match)", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.62},
    {"Liga": "Premier League", "Match": "Nottingham - Tottenham", "Lag": "Tottenham", "Kategori": "Hornor", "Objekt": "Tottenham", "Spel": "Over 4,5 egna hornor", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.42},
    {"Liga": "Premier League", "Match": "Bournemouth - Burnley", "Lag": "Bournemouth", "Kategori": "Spelare", "Objekt": "M. Tavernier (Bournemouth)", "Spel": "Over 0,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.50},
    {"Liga": "Champions League", "Match": "Real Madrid - Villarreal", "Lag": "Real Madrid", "Kategori": "Spelare", "Objekt": "K. Mbappe (Real Madrid)", "Spel": "Over 1,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.60},
    {"Liga": "Champions League", "Match": "Real Madrid - Villarreal", "Lag": "Villarreal", "Kategori": "Kort", "Objekt": "Villarreal", "Spel": "Over 1,5 gula kort (lag)", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.50},
    {"Liga": "Champions League", "Match": "FC Barcelona - Inter", "Lag": "FC Barcelona", "Kategori": "Halvtid", "Objekt": "FC Barcelona", "Spel": "Ej oavgjort i 1:a halvlek", "Traffade": 9, "Matcher": 10, "Spelsidans_Odds": 1.45},
    {"Liga": "Champions League", "Match": "FC Barcelona - Inter", "Lag": "Inter", "Kategori": "Hornor", "Objekt": "Inter", "Spel": "Over 4,5 egna hornor", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.55},
    {"Liga": "Champions League", "Match": "FC Barcelona - Inter", "Lag": "FC Barcelona", "Kategori": "Mal", "Objekt": "FC Barcelona - Inter", "Spel": "Over 2,5 mal i matchen", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.52},
    {"Liga": "Champions League", "Match": "Bayern Munchen - Dortmund", "Lag": "Bayern Munchen", "Kategori": "Spelare", "Objekt": "H. Kane (Bayern)", "Spel": "Over 0,5 skott pa mal", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.30},
    {"Liga": "Champions League", "Match": "Bayern Munchen - Dortmund", "Lag": "Bayern Munchen", "Kategori": "Kort", "Objekt": "Bayern Munchen - Dortmund", "Spel": "Over 3,5 kort (match totalt)", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.55},
    {"Liga": "Champions League", "Match": "Bayern Munchen - Dortmund", "Lag": "Dortmund", "Kategori": "Hornor", "Objekt": "Dortmund", "Spel": "Over 10,5 hornor (match)", "Traffade": 8, "Matcher": 10, "Spelsidans_Odds": 1.85},
])

if "aktuell_df" not in st.session_state or "Liga" not in st.session_state["aktuell_df"].columns:
    st.session_state["aktuell_df"] = standard_data

if liga_val in LIGA_ID:
    live_matcher = hamta_kommande_matcher(af_key, LIGA_ID[liga_val])
    if live_matcher:
        with st.container(border=True):
            st.subheader("Live-sok fran API-Football")
            valda_live = st.multiselect("Valj matcher att skanna:", options=list(live_matcher.keys()), default=list(live_matcher.keys())[:2])
            if st.button("Hamta statistik for valda matcher", type="primary", disabled=len(valda_live) == 0):
                with st.spinner("Hamtar senaste matchernas statistik..."):
                    df_ny = djupanalysera_matcher(af_key, [live_matcher[n] for n in valda_live], (visa_hornor or visa_kort), visa_spelare)
                    if not df_ny.empty:
                        st.session_state["aktuell_df"] = df_ny

df = st.session_state["aktuell_df"].copy()

if liga_val != "Alla matcher" and "Liga" in df.columns:
    df = df[df["Liga"] == liga_val]

valda_kategorier = []
if visa_hornor: valda_kategorier.append("Hornor")
if visa_kort: valda_kategorier.append("Kort")
if visa_spelare: valda_kategorier.append("Spelare")
if visa_mal: valda_kategorier.append("Mal")
if visa_halvtid: valda_kategorier.append("Halvtid")

df = df[df["Kategori"].isin(valda_kategorier)].copy()

with st.container(border=True):
    st.subheader("Valj matcher & lag att visa")
    c_m, c_l = st.columns(2)
    alla_matcher = sorted(df["Match"].unique().tolist())
    valda_matcher = c_m.multiselect("Matcher:", options=alla_matcher, default=alla_matcher)
    df = df[df["Match"].isin(valda_matcher)]
    alla_lag = sorted(df["Lag"].unique().tolist())
    valda_lag = c_l.multiselect("Lag:", options=alla_lag, default=alla_lag)
    df = df[df["Lag"].isin(valda_lag)].copy()

if df.empty:
    st.warning("Inga spel matchar dina val. Bocka i minst en speltyp i vanstermenyn eller sank kravet pa historisk traff.")
    st.stop()

df["Hit_Rate_%"] = (df["Traffade"] / df["Matcher"]) * 100
df = df[df["Hit_Rate_%"] >= min_traff].copy()

if df.empty:
    st.warning("Inga spel klarar ditt krav pa historisk traff (%). Dra ner reglaget i menyn till vanster.")
    st.stop()

df["Lagsta_Odds"] = (1 / (df["Hit_Rate_%"] / 100)).round(2)
df["Historik"] = df["Traffade"].astype(str) + " av " + df["Matcher"].astype(str)
df["Traff_%"] = df["Hit_Rate_%"].round(0).astype(int).astype(str) + " %"
df["Varde_Procent"] = (((df["Hit_Rate_%"] / 100) * df["Spelsidans_Odds"]) - 1) * 100
bra_spel = df[df["Varde_Procent"] > 0]

k1, k2, k3 = st.columns(3)
k1.metric("Spel som klarar ditt krav", f"{len(df)} st")
k2.metric("Spel med plusvarde just nu", f"{len(bra_spel)} st")
k3.metric("Basta matematiska fordel", f"+{bra_spel['Varde_Procent'].max():.1f} %" if not bra_spel.empty else "0 %")

flik_alla, flik_hornor, flik_kort, flik_spelare, flik_mal = st.tabs([
    f"Alla ({len(df)})",
    f"Hornor ({len(df[df['Kategori'] == 'Hornor'])})",
    f"Kort ({len(df[df['Kategori'] == 'Kort'])})",
    f"Spelare ({len(df[df['Kategori'] == 'Spelare'])})",
    f"Mal & Halvtid ({len(df[df['Kategori'].isin(['Mal', 'Halvtid'])])})"
])

def visa_sektion(sub_df, unik_nyckel):
    if sub_df.empty:
        st.info("Inga spel i den har kategorin med dina nuvarande filter.")
        return

    st.caption("Klicka i kolumnen 'Spelsidans odds' och skriv in oddset du ser hos ditt spelbolag:")
    redigerad = st.data_editor(
        sub_df[["Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds", "Spelsidans_Odds"]],
        column_config={
            "Spelsidans_Odds": st.column_config.NumberColumn("Spelsidans odds (Klicka & andra)", min_value=1.01, max_value=20.0, step=0.05, format="%.2f"),
            "Lagsta_Odds": st.column_config.NumberColumn("Lagsta odds att ta", format="%.2f"),
            "Traff_%": st.column_config.TextColumn("Traff %")
        },
        disabled=["Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds"],
        use_container_width=True,
        hide_index=True,
        key=unik_nyckel
    )

    redigerad["Fordel_%"] = (((sub_df["Hit_Rate_%"] / 100) * redigerad["Spelsidans_Odds"]) - 1) * 100
    redigerad["Snittvinst"] = insats * (redigerad["Fordel_%"] / 100)
    plus_df = redigerad[redigerad["Fordel_%"] > 0].sort_values(by="Fordel_%", ascending=False)

    if not plus_df.empty:
        st.success(f"Toppval: {len(plus_df)} spel dar spelsidans odds ligger over brytpunkten:")
        plus_df["Matematisk fordel"] = "+" + plus_df["Fordel_%"].round(1).astype(str) + " %"
        plus_df["Snittvinst per spel"] = "+" + plus_df["Snittvinst"].round(0).astype(str) + " kr"
        st.dataframe(
            plus_df[["Match", "Objekt", "Spel", "Historik", "Lagsta_Odds", "Spelsidans_Odds", "Matematisk fordel", "Snittvinst per spel"]],
            column_config={
                "Lagsta_Odds": st.column_config.NumberColumn("Lagsta odds att ta", format="%.2f"),
                "Spelsidans_Odds": st.column_config.NumberColumn("Ditt inlagda odds", format="%.2f")
            },
            use_container_width=True,
            hide_index=True
        )
    else:
        st.warning("Inget spel har tillrackligt hogt odds just nu - hoppa over dessa eller leta hogre odds.")

with flik_alla:
    visa_sektion(df, "tab_alla")
with flik_hornor:
    visa_sektion(df[df["Kategori"] == "Hornor"], "tab_hornor")
with flik_kort:
    visa_sektion(df[df["Kategori"] == "Kort"], "tab_kort")
with flik_spelare:
    visa_sektion(df[df["Kategori"] == "Spelare"], "tab_spelare")
with flik_mal:
    visa_sektion(df[df["Kategori"].isin(["Mal", "Halvtid"])], "tab_mal")
