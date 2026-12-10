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
    st.caption("Logga in for att skanna dagens matcher, statistik och odds hos Bet365 & LeoVegas.")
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
    st.markdown("### 1. Valj dag & liga")
    dag_val = st.selectbox("Nar spelas matcherna?", [
        "Idag",
        "Imorgon",
        "Kommande 3 dagar",
        "Kommande 7 dagar"
    ])
    liga_val = st.selectbox("Turnering", [
        "Alla stora ligor",
        "Premier League",
        "Champions League",
        "Europa League",
        "La Liga",
        "Serie A",
        "Bundesliga",
        "Allsvenskan"
    ])
    insats = st.number_input("Din insats per spel (kr)", min_value=50, value=200, step=50)
    min_traff = st.slider("Krav pa historisk traff (%)", 50, 100, 70, step=10)
    st.divider()
    st.markdown("### 2. Valj speltyper")
    visa_hornor = st.checkbox("Hornor (Lag & Match)", value=True)
    visa_kort = st.checkbox("Kort (Min. 1,5 lag / 3,5 match)", value=True)
    visa_spelare = st.checkbox("Spelare (Mal & Skott)", value=True)
    visa_mal = st.checkbox("Mal & BLGM", value=True)
    visa_halvtid = st.checkbox("Halvtidstrender", value=True)
    st.divider()
    st.info("Spelbolag: Bet365 & LeoVegas")
    if st.button("Rensa tabell", use_container_width=True):
        st.session_state["pro_df"] = pd.DataFrame()
        st.session_state["raw_stats"] = {}
        st.rerun()
    if st.button("Logga ut", use_container_width=True):
        st.session_state.inloggad = False
        st.rerun()

ALLA_LIGOR = {
    39: "Premier League",
    2: "Champions League",
    3: "Europa League",
    140: "La Liga",
    135: "Serie A",
    78: "Bundesliga",
    113: "Allsvenskan"
}

LIGA_NAMN_TILL_ID = {
    "Alla stora ligor": tuple(ALLA_LIGOR.keys()),
    "Premier League": (39,),
    "Champions League": (2,),
    "Europa League": (3,),
    "La Liga": (140,),
    "Serie A": (135,),
    "Bundesliga": (78,),
    "Allsvenskan": (113,)
}
def anropa_api(endpoint, params, api_key):
    doman1 = "v3.football." + "api-sports.io"
    doman2 = "api-football-v1.p." + "rapidapi.com"
    alternativ = [
        (f"https://{doman1}/{endpoint}", {"x-apisports-key": api_key}),
        (f"https://{doman2}/v3/{endpoint}", {
            "x-rapidapi-key": api_key,
            "x-rapidapi-host": doman2
        })
    ]
    for url, headers in alternativ:
        try:
            r = requests.get(url, headers=headers, params=params, timeout=10)
            if r.status_code == 200:
                data = r.json()
                if not data.get("errors"):
                    return data
        except Exception:
            continue
    return None

@st.cache_data(ttl=1800)
def hamta_matcher_for_period(api_key, dag_period, valda_liga_ids):
    nu = datetime.now()
    if dag_period == "Idag":
        datum_lista = [nu.strftime("%Y-%m-%d")]
    elif dag_period == "Imorgon":
        datum_lista = [(nu + timedelta(days=1)).strftime("%Y-%m-%d")]
    elif dag_period == "Kommande 3 dagar":
        datum_lista = [(nu + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(3)]
    else:
        datum_lista = [(nu + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]

    matcher = {}
    for d_str in datum_lista:
        res = anropa_api("fixtures", {"date": d_str, "timezone": "Europe/Stockholm"}, api_key)
        if res and res.get("response"):
            for m in res["response"]:
                lid = m["league"]["id"]
                if lid in valda_liga_ids:
                    liga_namn = ALLA_LIGOR.get(lid, m["league"]["name"])
                    dt_str = m["fixture"]["date"]
                    tid_format = f"{dt_str[:10]} {dt_str[11:16]}"
                    m_namn = f"{m['teams']['home']['name']} - {m['teams']['away']['name']}"
                    etikett = f"{tid_format} | {liga_namn} | {m_namn}"
                    matcher[etikett] = {
                        "fixture_id": m["fixture"]["id"],
                        "liga": liga_namn,
                        "tid": tid_format,
                        "match_namn": m_namn,
                        "home_id": m["teams"]["home"]["id"],
                        "home_name": m["teams"]["home"]["name"],
                        "away_id": m["teams"]["away"]["id"],
                        "away_name": m["teams"]["away"]["name"]
                    }
    return matcher
def hamta_basta_odds_for_match(api_key, fixture_id):
    res = anropa_api("odds", {"fixture": fixture_id}, api_key)
    odds_map = {}
    if not res or not res.get("response"):
        return odds_map

    dina_bolag = ("bet365", "leovegas")

    for item in res["response"]:
        for bm in item.get("bookmakers", []):
            bolag = bm["name"]
            if not any(s in bolag.lower() for s in dina_bolag):
                continue

            for bet in bm.get("bets", []):
                b_name = bet["name"]
                for val in bet.get("values", []):
                    v_str = str(val["value"])
                    pris = float(val["odd"])
                    nyckel = None
                    if b_name == "Goals Over/Under" and v_str == "Over 2.5":
                        nyckel = "Over 2,5 mal i matchen"
                    elif b_name == "Both Teams Score" and v_str == "Yes":
                        nyckel = "Bada lagen gor mal (BLGM)"
                    elif b_name == "Goals Over/Under First Half" and v_str == "Over 0.5":
                        nyckel = "Over 0,5 mal i 1:a halvlek"
                    elif b_name == "Corners Over Under" and v_str == "Over 8.5":
                        nyckel = "Over 8,5 hornor (match totalt)"
                    elif b_name == "Cards Over/Under" and v_str == "Over 3.5":
                        nyckel = "Over 3,5 kort (match totalt)"
                    if nyckel:
                        if nyckel not in odds_map or pris > odds_map[nyckel][0]:
                            odds_map[nyckel] = (pris, bolag)
    return odds_map

@st.cache_data(ttl=3600)
def djupanalysera_matcher(api_key, valda_match_list, ink_lag, ink_spelare):
    rader = []
    raw_stats = {}

    for match_info in valda_match_list:
        m_titel = match_info["match_namn"]
        m_tid = match_info["tid"]
        m_liga = match_info["liga"]
        f_id_kommande = match_info["fixture_id"]
        odds_karta = hamta_basta_odds_for_match(api_key, f_id_kommande)

        def get_odds(spel_namn):
            return odds_karta.get(spel_namn, (1.01, "Kolla Bet365/LeoVegas"))

        match_mal_tot, match_blgm, match_ht_mal, match_hornor_tot, match_kort_tot = [], [], [], [], []
        lag_raw = {}
        spelare_raw = {}

        for sida in ["home", "away"]:
            lag_id = match_info[f"{sida}_id"]
            lag_namn = match_info[f"{sida}_name"]
            last_res = anropa_api("fixtures", {"team": lag_id, "last": 10, "status": "FT"}, api_key)
            senaste = last_res.get("response", []) if last_res else []
            egna_hornor, egna_kort, spelare_skott, spelare_mal = [], [], {}, {}

            for m in senaste:
                f_id = m["fixture"]["id"]
                gh = m["goals"]["home"] or 0
                ga = m["goals"]["away"] or 0
                match_mal_tot.append(gh + ga)
                match_blgm.append(1 if (gh > 0 and ga > 0) else 0)
                ht_h = m["score"]["halftime"]["home"] or 0
                ht_a = m["score"]["halftime"]["away"] or 0
                match_ht_mal.append(ht_h + ht_a)

                if ink_lag:
                    stats_res = anropa_api("fixtures/statistics", {"fixture": f_id}, api_key)
                    if stats_res and len(stats_res.get("response", [])) >= 2:
                        h_sum, k_sum = 0, 0
                        for item in stats_res["response"]:
                            sd = {s["type"]: (s["value"] or 0) for s in item.get("statistics", [])}
                            c_val = int(sd.get("Corner Kicks", 0))
                            y_val = int(sd.get("Yellow Cards", 0))
                            h_sum += c_val
                            k_sum += y_val
                            if item["team"]["id"] == lag_id:
                                egna_hornor.append(c_val)
                                egna_kort.append(y_val)
                        match_hornor_tot.append(h_sum)
                        match_kort_tot.append(k_sum)

                if ink_spelare:
                    p_res = anropa_api("fixtures/players", {"fixture": f_id, "team": lag_id}, api_key)
                    if p_res:
                        for item in p_res.get("response", []):
                            for p in item.get("players", []):
                                p_namn = p["player"]["name"]
                                min_spel = p["statistics"][0]["games"]["minutes"] or 0
                                if min_spel > 0:
                                    skott = p["statistics"][0]["shots"]["on"] or 0
                                    mal_p = p["statistics"][0]["goals"]["total"] or 0
                                    spelare_skott.setdefault(p_namn, []).append(int(skott))
                                    spelare_mal.setdefault(p_namn, []).append(int(mal_p))

            lag_raw[lag_namn] = {"egna_hornor": egna_hornor, "egna_kort": egna_kort}
            for p_namn, s_lista in spelare_skott.items():
                spelare_raw[f"{p_namn} ({lag_namn})"] = {"skott_pa_mal": s_lista, "mal": spelare_mal.get(p_namn, [])}

            if ink_lag and len(egna_hornor) > 0:
                antal_h = len(egna_hornor)
                rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 4,5 egna hornor", "Traffade": sum(1 for h in egna_hornor if h >= 5), "Matcher": antal_h, "Spelsidans_Odds": 1.01, "Bolag": "Kolla Bet365/LeoVegas"})
                rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Hornor", "Objekt": lag_namn, "Spel": "Over 5,5 egna hornor", "Traffade": sum(1 for h in egna_hornor if h >= 6), "Matcher": antal_h, "Spelsidans_Odds": 1.01, "Bolag": "Kolla Bet365/LeoVegas"})
                rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Kort", "Objekt": lag_namn, "Spel": "Over 1,5 gula kort (lag)", "Traffade": sum(1 for k in egna_kort if k >= 2), "Matcher": len(egna_kort), "Spelsidans_Odds": 1.01, "Bolag": "Kolla Bet365/LeoVegas"})

            if ink_spelare:
                for p_namn, s_lista in spelare_skott.items():
                    if len(s_lista) >= 4:
                        traff_sot = sum(1 for s in s_lista if s >= 1)
                        if (traff_sot / len(s_lista)) >= 0.6:
                            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Spelare", "Objekt": f"{p_namn} ({lag_namn})", "Spel": "Over 0,5 skott pa mal", "Traffade": traff_sot, "Matcher": len(s_lista), "Spelsidans_Odds": 1.01, "Bolag": "Kolla Bet365/LeoVegas"})
                for p_namn, m_lista in spelare_mal.items():
                    if len(m_lista) >= 4:
                        traff_g = sum(1 for g in m_lista if g >= 1)
                        if (traff_g / len(m_lista)) >= 0.5:
                            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": lag_namn, "Kategori": "Spelare", "Objekt": f"{p_namn} ({lag_namn})", "Spel": "Gor mal i matchen", "Traffade": traff_g, "Matcher": len(m_lista), "Spelsidans_Odds": 1.01, "Bolag": "Kolla Bet365/LeoVegas"})

        antal_m = len(match_mal_tot)
        if antal_m > 0:
            o_25, b_25 = get_odds("Over 2,5 mal i matchen")
            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": "Hela matchen", "Kategori": "Mal", "Objekt": m_titel, "Spel": "Over 2,5 mal i matchen", "Traffade": sum(1 for x in match_mal_tot if x >= 3), "Matcher": antal_m, "Spelsidans_Odds": o_25, "Bolag": b_25})
            o_bl, b_bl = get_odds("Bada lagen gor mal (BLGM)")
            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": "Hela matchen", "Kategori": "Mal", "Objekt": m_titel, "Spel": "Bada lagen gor mal (BLGM)", "Traffade": sum(match_blgm), "Matcher": antal_m, "Spelsidans_Odds": o_bl, "Bolag": b_bl})
            o_ht, b_ht = get_odds("Over 0,5 mal i 1:a halvlek")
            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": "Hela matchen", "Kategori": "Halvtid", "Objekt": m_titel, "Spel": "Over 0,5 mal i 1:a halvlek", "Traffade": sum(1 for x in match_ht_mal if x >= 1), "Matcher": antal_m, "Spelsidans_Odds": o_ht, "Bolag": b_ht})

        if ink_lag and len(match_hornor_tot) > 0:
            o_h85, b_h85 = get_odds("Over 8,5 hornor (match totalt)")
            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": "Hela matchen", "Kategori": "Hornor", "Objekt": m_titel, "Spel": "Over 8,5 hornor (match totalt)", "Traffade": sum(1 for h in match_hornor_tot if h >= 9), "Matcher": len(match_hornor_tot), "Spelsidans_Odds": o_h85, "Bolag": b_h85})
            o_k35, b_k35 = get_odds("Over 3,5 kort (match totalt)")
            rader.append({"Liga": m_liga, "Tid": m_tid, "Match": m_titel, "Lag": "Hela matchen", "Kategori": "Kort", "Objekt": m_titel, "Spel": "Over 3,5 kort (match totalt)", "Traffade": sum(1 for k in match_kort_tot if k >= 4), "Matcher": len(match_kort_tot), "Spelsidans_Odds": o_k35, "Bolag": b_k35})

        raw_stats[m_titel] = {
            "match_mal": match_mal_tot,
            "match_hornor": match_hornor_tot,
            "match_kort": match_kort_tot,
            "lag": lag_raw,
            "spelare": spelare_raw
        }

    return pd.DataFrame(rader), raw_stats

st.title(f"Live Spelscanner Pro - {dag_val} ({liga_val})")

if "pro_df" not in st.session_state:
    st.session_state["pro_df"] = pd.DataFrame()
if "raw_stats" not in st.session_state:
    st.session_state["raw_stats"] = {}

with st.container(border=True):
    st.subheader(f"1. Matcher som spelas: {dag_val}")
    valda_liga_ids = LIGA_NAMN_TILL_ID[liga_val]
    live_matcher = hamta_matcher_for_period(af_key, dag_val, valda_liga_ids)
    if live_matcher:
        valda_live = st.multiselect("Valj en eller flera matcher att skanna:", options=list(live_matcher.keys()), default=list(live_matcher.keys())[:3])
        if st.button("Hamta senaste 10 matchernas statistik & Bet365/LeoVegas-odds", type="primary", disabled=len(valda_live) == 0):
            with st.spinner("Analyserar senaste 10 matcherna och jamfor odds hos Bet365 & LeoVegas..."):
                df_ny, raw_ny = djupanalysera_matcher(af_key, [live_matcher[n] for n in valda_live], (visa_hornor or visa_kort), visa_spelare)
                if not df_ny.empty:
                    st.session_state["pro_df"] = df_ny
                    st.session_state["raw_stats"] = raw_ny
                else:
                    st.warning("Ingen historik hittades for de valda lagen.")
    else:
        st.info(f"Inga matcher hittades under '{dag_val}' for '{liga_val}'. Byt dag eller turnering till vanster.")

df = st.session_state["pro_df"].copy()
if df.empty:
    st.stop()

valda_kategorier = [k for k, v in [("Hornor", visa_hornor), ("Kort", visa_kort), ("Spelare", visa_spelare), ("Mal", visa_mal), ("Halvtid", visa_halvtid)] if v]
df = df[df["Kategori"].isin(valda_kategorier)].copy()

with st.container(border=True):
    st.subheader("2. Filtrera pa lag")
    alla_lag = sorted(df["Lag"].unique().tolist())
    valda_lag = st.multiselect("Visa lag / matchspel:", options=alla_lag, default=alla_lag)
    df = df[df["Lag"].isin(valda_lag)].copy()

df["Hit_Rate_%"] = (df["Traffade"] / df["Matcher"]) * 100
df = df[df["Hit_Rate_%"] >= min_traff].copy()

if not df.empty:
    df["Lagsta_Odds"] = (1 / (df["Hit_Rate_%"] / 100)).round(2)
    df["Historik"] = df["Traffade"].astype(str) + " av " + df["Matcher"].astype(str)
    df["Traff_%"] = df["Hit_Rate_%"].round(0).astype(int).astype(str) + " %"
    df["Varde_Procent"] = (((df["Hit_Rate_%"] / 100) * df["Spelsidans_Odds"]) - 1) * 100
    bra_spel = df[df["Varde_Procent"] > 0]

    k1, k2, k3 = st.columns(3)
    k1.metric("Spel som klarar kravet", f"{len(df)} st")
    k2.metric("Spel med plusvarde (Bet365/LeoVegas)", f"{len(bra_spel)} st")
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
            st.info("Inga spel i den har kategorin med dina filter.")
            return
        st.caption("Odds hamtas automatiskt fran Bet365 & LeoVegas. Dar det star 'Kolla Bet365/LeoVegas' klickar du i rutan och fyller i oddset:")
        redigerad = st.data_editor(
            sub_df[["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds", "Spelsidans_Odds", "Bolag"]],
            column_config={
                "Tid": st.column_config.TextColumn("Avspark (CET)"),
                "Spelsidans_Odds": st.column_config.NumberColumn("Hogsta Odds", min_value=1.01, max_value=50.0, step=0.05, format="%.2f"),
                "Lagsta_Odds": st.column_config.NumberColumn("Lagsta odds att ta", format="%.2f"),
                "Bolag": st.column_config.TextColumn("Spelsida")
            },
            disabled=["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Traff_%", "Lagsta_Odds", "Bolag"],
            use_container_width=True,
            hide_index=True,
            key=unik_nyckel
        )
        redigerad["Fordel_%"] = (((sub_df["Hit_Rate_%"] / 100) * redigerad["Spelsidans_Odds"]) - 1) * 100
        redigerad["Snittvinst"] = insats * (redigerad["Fordel_%"] / 100)
        plus_df = redigerad[redigerad["Fordel_%"] > 0].sort_values(by="Fordel_%", ascending=False)
        if not plus_df.empty:
            st.success(f"Toppval ({len(plus_df)} st) dar oddset slar brytpunkten:")
            plus_df["Matematisk fordel"] = "+" + plus_df["Fordel_%"].round(1).astype(str) + " %"
            plus_df["Snittvinst per spel"] = "+" + plus_df["Snittvinst"].round(0).astype(str) + " kr"
            st.dataframe(plus_df[["Liga", "Tid", "Match", "Objekt", "Spel", "Historik", "Lagsta_Odds", "Spelsidans_Odds", "Bolag", "Matematisk fordel", "Snittvinst per spel"]], use_container_width=True, hide_index=True)

    with flik_alla: visa_sektion(df, "tab_alla")
    with flik_hornor: visa_sektion(df[df["Kategori"] == "Hornor"], "tab_hornor")
    with flik_kort: visa_sektion(df[df["Kategori"] == "Kort"], "tab_kort")
    with flik_spelare: visa_sektion(df[df["Kategori"] == "Spelare"], "tab_spelare")
    with flik_mal: visa_sektion(df[df["Kategori"].isin(["Mal", "Halvtid"])], "tab_mal")
else:
    st.warning("Inga standardspel klarade ditt krav pa historisk traff (%). Anvand kalkylatorn nedan eller sank reglaget.")

if st.session_state["raw_stats"]:
    st.divider()
    with st.container(border=True):
        st.subheader("3. Hittar du en annan lina pa Bet365 / LeoVegas? Testa den har!")
        st.caption("T.ex. om appen foreslog Over 8,5 hornor men Bet365 bara erbjuder Over 9,5 hornor - kolla direkt om den nya linan ger plusvarde:")
        raw = st.session_state["raw_stats"]
        c1, c2 = st.columns(2)
        vald_m_test = c1.selectbox("1. Valj match:", list(raw.keys()))
        m_data = raw[vald_m_test]

        typ_test = c2.selectbox("2. Vad vill du testa?", [
            "Match totalt: Hornor (t.ex. Over 9,5 eller 10,5)",
            "Match totalt: Kort (t.ex. Over 4,5)",
            "Match totalt: Mal (t.ex. Over 1,5 eller 3,5)",
            "Enskilt lag: Egna hornor (t.ex. Over 6,5)",
            "Enskilt lag: Egna gula kort (t.ex. Over 2,5)",
            "Enskild spelare: Skott pa mal (t.ex. Over 1,5)",
            "Enskild spelare: Mal i matchen"
        ])

        c3, c4, c5 = st.columns(3)
        lista_att_mata = []
        lina = 0.5

        if "Match totalt: Hornor" in typ_test:
            lina = c3.number_input("Valj lina (Over X hornor):", min_value=3.5, max_value=18.5, value=9.5, step=1.0)
            lista_att_mata = m_data["match_hornor"]
        elif "Match totalt: Kort" in typ_test:
            lina = c3.number_input("Valj lina (Over X kort):", min_value=1.5, max_value=10.5, value=4.5, step=1.0)
            lista_att_mata = m_data["match_kort"]
        elif "Match totalt: Mal" in typ_test:
            lina = c3.number_input("Valj lina (Over X mal):", min_value=0.5, max_value=6.5, value=1.5, step=1.0)
            lista_att_mata = m_data["match_mal"]
        elif "Enskilt lag: Egna hornor" in typ_test:
            valt_lag_t = c3.selectbox("Valj lag:", list(m_data["lag"].keys()))
            lina = c4.number_input("Over X egna hornor:", min_value=2.5, max_value=12.5, value=6.5, step=1.0)
            lista_att_mata = m_data["lag"][valt_lag_t]["egna_hornor"]
        elif "Enskilt lag: Egna gula kort" in typ_test:
            valt_lag_t = c3.selectbox("Valj lag:", list(m_data["lag"].keys()))
            lina = c4.number_input("Over X egna kort:", min_value=0.5, max_value=6.5, value=2.5, step=1.0)
            lista_att_mata = m_data["lag"][valt_lag_t]["egna_kort"]
        elif "Enskild spelare: Skott pa mal" in typ_test:
            sp_lista = sorted(list(m_data["spelare"].keys()))
            if sp_lista:
                vald_sp = c3.selectbox("Valj spelare:", sp_lista)
                lina = c4.number_input("Over X skott pa mal:", min_value=0.5, max_value=5.5, value=1.5, step=1.0)
                lista_att_mata = m_data["spelare"][vald_sp]["skott_pa_mal"]
        elif "Enskild spelare: Mal" in typ_test:
            sp_lista = sorted(list(m_data["spelare"].keys()))
            if sp_lista:
                vald_sp = c3.selectbox("Valj spelare:", sp_lista)
                lina = 0.5
                lista_att_mata = m_data["spelare"][vald_sp]["mal"]

        test_odds = c5.number_input("Oddset du ser pa Bet365 / LeoVegas:", min_value=1.01, max_value=50.0, value=1.80, step=0.05)

        if len(lista_att_mata) > 0:
            traff_antal = sum(1 for v in lista_att_mata if v > lina)
            tot_antal = len(lista_att_mata)
            pct = (traff_antal / tot_antal) * 100
            bryt = (1 / (pct / 100)) if pct > 0 else 99.0
            ev = (((pct / 100) * test_odds) - 1) * 100
            vinst_kr = insats * (ev / 100)

            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Ny historik", f"{traff_antal} av {tot_antal} ({pct:.0f} %)")
            r2.metric("Nytt lagsta odds", f"{bryt:.2f}" if pct > 0 else "Ej spelbart")
            r3.metric("Ditt odds", f"{test_odds:.2f}")
            r4.metric("Matematisk fordel", f"+{ev:.1f} % (+{vinst_kr:.0f} kr)" if ev > 0 else f"{ev:.1f} % (For lagt odds)")
        else:
            st.info("Ingen statistik tillganglig for det har valet (se till att 'Spelare' eller 'Hornor & Kort' ar ikryssat i sidomenyn nar du skannar).")

