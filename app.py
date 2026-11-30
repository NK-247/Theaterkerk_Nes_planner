"""
Planner Theaterkerk Nes
Gegevens staan in Supabase (PostgreSQL)
"""

import html
import io
from datetime import date, time, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor
import streamlit as st

# Start pagina
st.set_page_config(page_title="Planner Theaterkerk Nes", page_icon="🎭", layout="centered")

DAGEN = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MAANDEN = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MAANDEN_LANG = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
                "augustus", "september", "oktober", "november", "december"]

# stijl: pas deze kleuren aan naar de kleuren van de website
KLEUR_HEADER = "#1F2A37"   # donkere achtergrond van de kop en het datumblokje
KLEUR_TITEL = "#1F2A37"    # kleur van de koppen
LOGO_URL = "https://theaterkerknes.nl/wp-content/uploads/2023/12/theaterkerk-nes-logo-wit.svg"


def toon_stijl_en_header():
    st.markdown(
        f"""
        <style>
        footer {{ visibility: hidden; }}
        .block-container {{ max-width: 760px; padding-top: 2rem; padding-bottom: 4rem; }}
        h1, h2, h3, h4 {{
            font-family: Georgia, 'Times New Roman', serif;
            color: {KLEUR_TITEL};
        }}
        h3 {{ margin-top: 1rem; }}
        .stTabs [data-baseweb="tab-list"] {{ gap: 1.5rem; }}

        .tk-header {{
            background: {KLEUR_HEADER};
            padding: 1.4rem 1rem;
            border-radius: 12px;
            margin-bottom: 1.5rem;
            text-align: center;
        }}
        .tk-header img {{ height: 52px; }}
        .tk-header p {{
            color: rgba(255, 255, 255, 0.8);
            margin: 0.6rem 0 0 0;
            font-size: 0.9rem;
            letter-spacing: 0.04em;
        }}

        .dienst {{ display: flex; align-items: center; gap: 1rem; margin-bottom: 0.5rem; }}
        .datum-blok {{
            background: {KLEUR_HEADER};
            color: #ffffff;
            border-radius: 10px;
            min-width: 3.8rem;
            padding: 0.5rem 0.4rem;
            text-align: center;
            line-height: 1.15;
        }}
        .datum-blok span {{ display: block; }}
        .datum-blok .dag, .datum-blok .mnd {{
            font-size: 0.7rem;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            opacity: 0.85;
        }}
        .datum-blok .nr {{
            font-family: Georgia, 'Times New Roman', serif;
            font-size: 1.6rem;
            font-weight: 600;
        }}
        .dienst-titel {{
            font-family: Georgia, 'Times New Roman', serif;
            font-size: 1.15rem;
            font-weight: 600;
            color: {KLEUR_TITEL};
        }}
        .dienst-tijd {{ color: #6b7280; font-size: 0.95rem; }}
        </style>
        <div class="tk-header">
            <img src="{LOGO_URL}" alt="Theaterkerk Nes">
            <p>Vrijwilligersplanner voor Theaterkerk Nes</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


toon_stijl_en_header()


# database
def run(sql, params=(), fetch=False):
    """Voert één query uit op Supabase. Met fetch=True krijg je de rijen terug."""
    conn = psycopg2.connect(st.secrets["db"]["url"], cursor_factory=RealDictCursor)
    try:
        with conn:  # commit aan het eind, rollback bij een fout
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall() if fetch else cur.rowcount
    finally:
        conn.close()


def run_meerdere(queries):
    """Voert meerdere queries in één keer uit: ze lukken allemaal of geen enkele."""
    conn = psycopg2.connect(st.secrets["db"]["url"], cursor_factory=RealDictCursor)
    try:
        with conn:
            with conn.cursor() as cur:
                for sql, params in queries:
                    cur.execute(sql, params)
    finally:
        conn.close()


# gebruikers
def laad_gebruikers() -> pd.DataFrame:
    rows = run("SELECT code, naam, rol FROM gebruikers", fetch=True)
    df = pd.DataFrame(rows, columns=["code", "naam", "rol"]).fillna("")
    for kolom in df.columns:
        df[kolom] = df[kolom].astype(str).str.strip()

    df = df[df["code"] != ""]  # negeert lege rijen
    df["code_norm"] = df["code"].str.lower()
    df = df.drop_duplicates("code_norm")  # bij dubbele code telt de eerste
    df["rol"] = df["rol"].str.lower()
    df.loc[df["rol"] != "beheerder", "rol"] = "vrijwilliger"  # alles behalve beheerder is vrijwilliger
    df.loc[df["naam"] == "", "naam"] = df["code"]  # geen naam? toon de code
    return df


def zoek_gebruiker(code: str):
    df = laad_gebruikers()
    treffer = df[df["code_norm"] == code.strip().lower()]
    if treffer.empty:
        return None
    r = treffer.iloc[0]
    return {"code": r["code"], "naam": r["naam"], "rol": r["rol"]}


def namen_map() -> dict:
    """Geeft {code: naam} voor alle gebruikers, met één databasevraag."""
    df = laad_gebruikers()
    return dict(zip(df["code"], df["naam"]))


def voeg_gebruiker_toe(code: str, naam: str, rol: str):
    run("INSERT INTO gebruikers (code, naam, rol) VALUES (%s, %s, %s)",
        (code, naam, rol))


def verwijder_gebruiker(code: str):
    run_meerdere([
        ("DELETE FROM inschrijvingen WHERE code=%s", (code,)),
        ("DELETE FROM gebruikers WHERE code=%s", (code,)),
    ])


def wijzig_code(oude_code: str, nieuwe_code: str):
    """Geeft een vrijwilliger een nieuw wachtwoord. Inschrijvingen gaan mee."""
    run_meerdere([
        ("UPDATE inschrijvingen SET code=%s WHERE code=%s", (nieuwe_code, oude_code)),
        ("UPDATE gebruikers SET code=%s WHERE code=%s", (nieuwe_code, oude_code)),
    ])


def wachtwoord_wijzigen(oude_code: str):
    """Wordt aangeroepen door de knop 'Opslaan' bij Wachtwoord wijzigen."""
    nieuw = st.session_state.get(f"nw_{oude_code}", "").strip()
    if not nieuw:
        st.session_state["beheer_melding"] = ("error", "Vul een nieuw wachtwoord in.")
        return
    bestaande = laad_gebruikers()
    if nieuw.lower() in bestaande["code_norm"].values and nieuw.lower() != oude_code.lower():
        st.session_state["beheer_melding"] = ("error", "Dit wachtwoord is al in gebruik. Kies een ander.")
        return
    wijzig_code(oude_code, nieuw)
    if st.session_state["gebruiker"]["code"] == oude_code:  # de beheerder wijzigt zijn eigen wachtwoord
        st.session_state["gebruiker"]["code"] = nieuw
    st.session_state["beheer_melding"] = ("success", "Het wachtwoord is gewijzigd.")


# diensten
def maak_dienst(titel, datum, start, eind, aantal, open_vanaf):
    run("""INSERT INTO diensten (titel, datum, start, eind, aantal, open_vanaf)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (titel, datum.isoformat(), start.strftime("%H:%M"),
         eind.strftime("%H:%M"), aantal, open_vanaf.isoformat()))


def verwijder_dienst(dienst_id):
    # inschrijvingen verdwijnen vanzelf door "on delete cascade"
    run("DELETE FROM diensten WHERE id=%s", (dienst_id,))


def inschrijven(dienst_id, code):
    """Schrijft in, alleen als er nog plek is."""
    n = run("""INSERT INTO inschrijvingen (dienst_id, code)
               SELECT %s, %s
               WHERE (SELECT COUNT(*) FROM inschrijvingen WHERE dienst_id=%s)
                   < (SELECT aantal FROM diensten WHERE id=%s)
               ON CONFLICT DO NOTHING""",
            (dienst_id, code, dienst_id, dienst_id))
    if n == 0:
        st.session_state["melding"] = "Helaas, deze dienst is inmiddels vol."


def uitschrijven(dienst_id, code):
    run("DELETE FROM inschrijvingen WHERE dienst_id=%s AND code=%s", (dienst_id, code))


def haal_diensten():
    return run("SELECT * FROM diensten ORDER BY datum, start", fetch=True)


def haal_alle_inschrijvingen() -> dict:
    """Geeft {dienst_id: [codes]} voor alle diensten, met één databasevraag."""
    rows = run("SELECT dienst_id, code FROM inschrijvingen", fetch=True)
    uit = {}
    for r in rows:
        uit.setdefault(r["dienst_id"], []).append(r["code"])
    return uit


# datum en begroeting
def mooie_datum(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{DAGEN[d.weekday()]} {d.day}-{d.month}-{d.year}"


def vandaag_nl() -> str:
    """Vandaag in Nederlandse tijd (de server draait op een andere tijdzone)."""
    return datetime.now(ZoneInfo("Europe/Amsterdam")).date().isoformat()


def begroeting() -> str:
    uur = datetime.now(ZoneInfo("Europe/Amsterdam")).hour
    if uur < 6:
        return "Goedenacht"
    elif uur < 12:
        return "Goedemorgen"
    elif uur < 18:
        return "Goedemiddag"
    else:
        return "Goedenavond"


# onderdelen van het scherm
def dienst_kop(d):
    """Datumblokje met titel en tijd, gebruikt door alle schermen."""
    d_datum = date.fromisoformat(d["datum"])
    blokje = (
        f'<div class="datum-blok"><span class="dag">{DAGEN[d_datum.weekday()]}</span>'
        f'<span class="nr">{d_datum.day}</span>'
        f'<span class="mnd">{MAANDEN[d_datum.month - 1]}</span></div>'
    )
    st.markdown(
        f'<div class="dienst">{blokje}'
        f'<div><div class="dienst-titel">{html.escape(d["titel"])}</div>'
        f'<div class="dienst-tijd">{d["start"]} – {d["eind"]}</div></div></div>',
        unsafe_allow_html=True,
    )


def voortgang(aantal_ingeschreven: int, nodig: int):
    st.progress(min(aantal_ingeschreven / nodig, 1.0),
                text=f"{aantal_ingeschreven} van {nodig} plekken bezet")


# excel-export
def diensten_df(lijst, alle, namen) -> pd.DataFrame:
    """Maakt een tabel van een lijst diensten (voor het scherm en voor Excel)."""
    rijen = []
    for d in lijst:
        codes = alle.get(d["id"], [])
        rijen.append({
            "Datum": mooie_datum(d["datum"]),
            "Dienst": d["titel"],
            "Start": d["start"],
            "Eind": d["eind"],
            "Nodig": d["aantal"],
            "Ingeschreven": len(codes),
            "Namen": ", ".join(namen.get(c, c) for c in codes),
        })
    return pd.DataFrame(rijen)


def df_als_excel(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Diensten")
        ws = writer.sheets["Diensten"]
        for kolom in ws.columns:  # kolombreedte aanpassen aan de inhoud
            breedte = max(len(str(c.value)) if c.value is not None else 0 for c in kolom)
            ws.column_dimensions[kolom[0].column_letter].width = min(breedte + 2, 50)
    return buf.getvalue()


EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# inloggen
def toon_login():
    st.subheader("Wolkom! Log in met je persoonlijke code")
    with st.form("login"):
        code = st.text_input("Persoonlijke code", type="password")
        ok = st.form_submit_button("Inloggen", type="primary", use_container_width=True)
    if ok:
        gebruiker = zoek_gebruiker(code)
        if gebruiker:
            st.session_state["gebruiker"] = gebruiker
            st.rerun()
        else:
            st.error("Code niet herkend.")


# beheerder scherm
def beheer_kaart(d, alle, namen):
    codes = alle.get(d["id"], [])
    with st.container(border=True):
        dienst_kop(d)
        voortgang(len(codes), d["aantal"])
        st.caption("Ingeschreven: " + (", ".join(namen.get(c, c) for c in codes) if codes else "nog niemand"))
        st.caption(f"Inschrijven kan vanaf {mooie_datum(d['open_vanaf'])}")
        with st.popover("Dienst verwijderen"):
            st.write("Weet je het zeker? De inschrijvingen voor deze dienst verdwijnen ook.")
            st.button("Ja, verwijderen", key=f"del_{d['id']}", type="primary",
                      on_click=verwijder_dienst, args=(d["id"],))


def pagina_nieuwe_dienst():
    st.subheader("Nieuwe dienst toevoegen")
    with st.form("nieuwe_dienst", clear_on_submit=True):
        titel = st.text_input("Naam van de dienst", placeholder="Bijv. Evenement zaterdag")
        datum = st.date_input("Datum van de dienst", value=date.today(), format="DD-MM-YYYY")
        c1, c2 = st.columns(2)
        start = c1.time_input("Starttijd", value=time(9, 0), step=900)
        eind = c2.time_input("Eindtijd", value=time(17, 0), step=900)
        aantal = st.number_input("Aantal personen nodig", min_value=1, value=2, step=1)
        open_vanaf = st.date_input(
            "Inschrijven mogelijk vanaf", value=date.today(), format="DD-MM-YYYY"
        )
        opslaan = st.form_submit_button("Dienst opslaan", type="primary",
                                        use_container_width=True)
    if opslaan:
        if not titel.strip():
            st.error("Geef de dienst een naam.")
        elif open_vanaf > datum:
            st.error("De inschrijving kan niet pas openen ná de dienst.")
        else:
            maak_dienst(titel.strip(), datum, start, eind, int(aantal), open_vanaf)
            st.success("Dienst opgeslagen.")


def pagina_komende_diensten():
    st.subheader("Komende diensten")
    vandaag = vandaag_nl()
    alle = haal_alle_inschrijvingen()
    namen = namen_map()
    komend = [d for d in haal_diensten() if d["datum"] >= vandaag]
    if not komend:
        st.info("Nog geen komende diensten.")
    for d in komend:
        beheer_kaart(d, alle, namen)


def pagina_alle_diensten():
    st.subheader("Alle diensten")
    diensten = haal_diensten()
    if not diensten:
        st.info("Nog geen diensten.")
        return

    alle = haal_alle_inschrijvingen()
    namen = namen_map()

    st.download_button(
        "Download alle diensten als Excel",
        data=df_als_excel(diensten_df(diensten, alle, namen)),
        file_name="diensten_alle.xlsx",
        mime=EXCEL_MIME,
    )

    # groeperen per maand (datum staat als 'JJJJ-MM-DD', dus de eerste 7 tekens zijn jaar-maand)
    per_maand = {}
    for d in diensten:
        per_maand.setdefault(d["datum"][:7], []).append(d)

    huidige_maand = vandaag_nl()[:7]
    for sleutel in sorted(per_maand, reverse=True):
        lijst = per_maand[sleutel]
        jaar, maand = int(sleutel[:4]), int(sleutel[5:7])
        titel = f"{MAANDEN_LANG[maand - 1].capitalize()} {jaar}"
        with st.expander(f"{titel} · {len(lijst)} diensten", expanded=(sleutel == huidige_maand)):
            df = diensten_df(lijst, alle, namen)
            st.dataframe(df, hide_index=True)
            st.download_button(
                f"Download {titel} als Excel",
                data=df_als_excel(df),
                file_name=f"diensten_{sleutel}.xlsx",
                mime=EXCEL_MIME,
                key=f"dl_{sleutel}",
            )


def pagina_vrijwilligers():
    st.subheader("Vrijwilligers")

    if "beheer_melding" in st.session_state:
        soort, tekst = st.session_state.pop("beheer_melding")
        (st.success if soort == "success" else st.error)(tekst)

    with st.expander("Nieuwe vrijwilliger toevoegen"):
        with st.form("nieuwe_gebruiker", clear_on_submit=True):
            naam = st.text_input("Naam")
            code = st.text_input("Wachtwoord (persoonlijke code)")
            rol = st.selectbox("Rol", ["vrijwilliger", "beheerder"])
            toevoegen = st.form_submit_button("Toevoegen", type="primary",
                                              use_container_width=True)
        if toevoegen:
            code = code.strip()
            bestaande = laad_gebruikers()
            if not naam.strip() or not code:
                st.error("Vul een naam en een wachtwoord in.")
            elif code.lower() in bestaande["code_norm"].values:
                st.error("Deze code bestaat al. Kies een andere.")
            else:
                voeg_gebruiker_toe(code, naam.strip(), rol)
                st.success(f"{naam.strip()} is toegevoegd.")

    st.markdown("#### Huidige vrijwilligers")
    for _, r in laad_gebruikers().iterrows():
        with st.container(border=True):
            st.markdown(f"**{r['naam']}**")
            st.caption(r["rol"])
            c1, c2 = st.columns(2)
            with c1:
                with st.popover("Wachtwoord wijzigen"):
                    st.text_input(f"Nieuw wachtwoord voor {r['naam']}", key=f"nw_{r['code']}")
                    st.button("Opslaan", key=f"nwknop_{r['code']}", type="primary",
                              on_click=wachtwoord_wijzigen, args=(r["code"],))
            with c2:
                if r["code"] != st.session_state["gebruiker"]["code"]:
                    with st.popover("Verwijderen"):
                        st.write(f"Weet je zeker dat je {r['naam']} wilt verwijderen?")
                        st.button("Ja, verwijderen", key=f"delg_{r['code']}", type="primary",
                                  on_click=verwijder_gebruiker, args=(r["code"],))


def toon_beheerder():
    st.sidebar.markdown("### Beheer")
    keuze = st.sidebar.radio(
        "Menu",
        ["Nieuwe dienst toevoegen", "Komende diensten", "Alle diensten", "Vrijwilligers"],
        index=1,
        key="beheer_menu",
        label_visibility="collapsed",
    )
    if keuze == "Nieuwe dienst toevoegen":
        pagina_nieuwe_dienst()
    elif keuze == "Komende diensten":
        pagina_komende_diensten()
    elif keuze == "Alle diensten":
        pagina_alle_diensten()
    else:
        pagina_vrijwilligers()


# vrijwilliger scherm
def toon_vrijwilliger(code: str):
    vandaag = vandaag_nl()
    diensten = haal_diensten()
    alle = haal_alle_inschrijvingen()

    open_diensten = [d for d in diensten if d["open_vanaf"] <= vandaag and d["datum"] >= vandaag]
    nog_niet_open = [d for d in diensten if d["open_vanaf"] > vandaag]
    mijn = [d for d in diensten if code in alle.get(d["id"], []) and d["datum"] >= vandaag]

    tab_open, tab_mijn, tab_binnenkort = st.tabs(
        ["Open diensten", f"Mijn diensten ({len(mijn)})", "Binnenkort open"]
    )

    with tab_open:
        if not open_diensten:
            st.info("Er zijn nu geen diensten waarvoor je je kunt inschrijven.")
        for d in open_diensten:
            ingeschreven = alle.get(d["id"], [])
            ik_sta_erin = code in ingeschreven
            vol = len(ingeschreven) >= d["aantal"]
            with st.container(border=True):
                dienst_kop(d)
                voortgang(len(ingeschreven), d["aantal"])
                if ik_sta_erin:
                    st.caption("✓ Je staat op deze dienst")
                    st.button("Uitschrijven", key=f"uit_{d['id']}", on_click=uitschrijven,
                              args=(d["id"], code), use_container_width=True)
                elif vol:
                    st.button("Vol", key=f"vol_{d['id']}", disabled=True,
                              use_container_width=True)
                else:
                    st.button("Inschrijven", key=f"in_{d['id']}", type="primary",
                              on_click=inschrijven, args=(d["id"], code),
                              use_container_width=True)

    with tab_mijn:
        if not mijn:
            st.info("Je staat nog nergens voor ingeschreven.")
        for d in mijn:
            with st.container(border=True):
                dienst_kop(d)
                st.button("Uitschrijven", key=f"mijnuit_{d['id']}", on_click=uitschrijven,
                          args=(d["id"], code), use_container_width=True)

    with tab_binnenkort:
        if not nog_niet_open:
            st.info("Er zijn geen diensten die binnenkort open gaan.")
        for d in nog_niet_open:
            with st.container(border=True):
                dienst_kop(d)
                st.caption(f"Inschrijven kan vanaf {mooie_datum(d['open_vanaf'])}")


# main
if "gebruiker" not in st.session_state:
    toon_login()
else:
    g = st.session_state["gebruiker"]
    kop, knop = st.columns([3, 1], vertical_alignment="center")
    kop.markdown(f"### {begroeting()}, {g['naam'].split()[0]}!")
    if knop.button("Uitloggen", use_container_width=True):
        del st.session_state["gebruiker"]
        st.rerun()

    if "melding" in st.session_state:
        st.warning(st.session_state.pop("melding"))

    if g["rol"] == "beheerder":
        toon_beheerder()
    else:
        toon_vrijwilliger(g["code"])

    if g["rol"] == "beheerder":
        toon_beheerder()
    else:
        toon_vrijwilliger(g["code"])
