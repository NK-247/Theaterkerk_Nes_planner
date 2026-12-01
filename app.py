"""
Planner Theaterkerk Nes
Gegevens staan in Supabase (PostgreSQL)
"""

import calendar
import html
import io
from datetime import date, time, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor
import streamlit as st

# Start pagina
st.set_page_config(
    page_title="Planner Theaterkerk Nes",
    page_icon="🎭",
    layout="centered",
    initial_sidebar_state="expanded",
)

DAGEN = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MAANDEN = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MAANDEN_LANG = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
                "augustus", "september", "oktober", "november", "december"]

# stijl: pas deze kleuren aan naar wens
ACCENT = "#C00000"      # rood: actieve menuknop, datumblokje en vandaag in de agenda
DONKER = "#1E1E1E"      # achtergrond van het menu en de kop
MENU_HOVER = "#333333"  # kleur van een menuknop als je er met de muis op staat
GEEL = "#F2C230"        # bolletje: dienst nog niet helemaal vol
GROEN = "#2EB872"       # bolletje: dienst is vol
LOGO_URL = "https://theaterkerknes.nl/wp-content/uploads/2023/12/theaterkerk-nes-logo-wit.svg"

MENU = ["Start", "Nieuwe dienst +", "Komende diensten", "Alle diensten", "Vrijwilligers"]
TIJDEN = [f"{uur:02d}:{min:02d}" for uur in range(24) for min in (0, 30)]

def toon_stijl():
    st.markdown(
        f"""
        <style>
        footer {{ visibility: hidden; }}
        .block-container {{ max-width: 820px; padding-top: 2rem; padding-bottom: 4rem; }}
        .stTabs [data-baseweb="tab-list"] {{ gap: 1.5rem; }}

        /* menu links (alleen zichtbaar voor de beheerder) */
        section[data-testid="stSidebar"],
        section[data-testid="stSidebar"] > div {{ background: {DONKER}; }}
        section[data-testid="stSidebar"] .stButton > button {{
            width: 100%;
            justify-content: flex-start;
            text-align: left;
            border: none;
            border-radius: 8px;
            padding: 0.7rem 1rem;
            min-height: 3rem;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"],
        section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"] {{
            background: transparent;
            color: #E5E5E5;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover,
        section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"]:hover {{
            background: {MENU_HOVER};
            color: #FFFFFF;
        }}
        .sb-logo {{ padding: 0.5rem 0.25rem 1.25rem 0.25rem; }}
        .sb-logo img {{ height: 46px; }}
        .sb-logo p {{
            color: rgba(255, 255, 255, 0.65);
            margin: 0.5rem 0 0 0;
            font-size: 0.8rem;
            letter-spacing: 0.04em;
        }}

        /* kop boven inlogscherm en vrijwilligersscherm */
        .tk-header {{
            background: {DONKER};
            border-bottom: 3px solid {ACCENT};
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

        /* dienstkaarten */
        .dienst {{ display: flex; align-items: center; gap: 1rem; margin-bottom: 0.5rem; }}
        .datum-blok {{
            background: {ACCENT};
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
            opacity: 0.9;
        }}
        .datum-blok .nr {{ font-size: 1.6rem; font-weight: 700; }}
        .dienst-titel {{ font-size: 1.15rem; font-weight: 700; }}
        .dienst-tijd {{ color: #B5B5B5; font-size: 0.95rem; }}

        /* bolletjes: geel = nog niet vol, groen = vol */
        .bol {{
            width: 0.8rem; height: 0.8rem;
            border-radius: 50%;
            display: inline-block;
            flex-shrink: 0;
        }}
        .bol.geel {{ background: {GEEL}; }}
        .bol.groen {{ background: {GROEN}; }}

        /* agenda van de maand */
        table.agenda {{
            width: 100%;
            table-layout: fixed;
            border-collapse: separate;
            border-spacing: 4px;
            border: none;
        }}
        table.agenda th {{
            border: none;
            background: transparent;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #B5B5B5;
            font-weight: 600;
            text-align: center;
            padding: 0.25rem 0;
        }}
        table.agenda td {{
            background: rgba(255, 255, 255, 0.06);
            border: 2px solid transparent;
            border-radius: 8px;
            height: 4.2rem;
            vertical-align: top;
            padding: 0.35rem 0.4rem;
        }}
        table.agenda td.leeg {{ background: transparent; }}
        table.agenda td.vandaag {{ border-color: {ACCENT}; }}
        table.agenda .dagnr {{ font-size: 0.85rem; color: #E5E5E5; }}
        table.agenda .bollen {{ margin-top: 0.3rem; display: flex; flex-wrap: wrap; gap: 4px; }}

        .legenda {{ color: #B5B5B5; font-size: 0.85rem; margin-top: 0.5rem; }}
        .legenda .bol {{ margin: 0 0.3rem 0 0.8rem; vertical-align: middle; }}
        .legenda .bol:first-child {{ margin-left: 0; }}

        .lijst-item {{ display: flex; align-items: center; gap: 0.6rem; padding: 0.35rem 0; }}
        .lijst-item .tijd {{ color: #B5B5B5; }}

        @media (max-width: 600px) {{
            table.agenda {{ border-spacing: 2px; }}
            table.agenda td {{ height: 3rem; padding: 0.2rem; }}
            table.agenda .dagnr {{ font-size: 0.75rem; }}
            .bol {{ width: 0.6rem; height: 0.6rem; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def toon_header():
    st.markdown(
        f"""
        <div class="tk-header">
            <img src="{LOGO_URL}" alt="Theaterkerk Nes">
            <p>Vrijwilligersplanner voor Theaterkerk Nes</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


toon_stijl()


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


def wachtwoord_instellen(oude_code: str, nieuw: str):
    """Geeft een foutmelding (tekst) terug, of None als het gelukt is."""
    nieuw = nieuw.strip()
    if not nieuw:
        return "Vul een nieuw wachtwoord in."
    bestaande = laad_gebruikers()
    if nieuw.lower() in bestaande["code_norm"].values and nieuw.lower() != oude_code.lower():
        return "Dit wachtwoord is al in gebruik. Kies een ander."
    wijzig_code(oude_code, nieuw)
    if st.session_state["gebruiker"]["code"] == oude_code:  # de beheerder wijzigt zijn eigen wachtwoord
        st.session_state["gebruiker"]["code"] = nieuw
    return None


# diensten
def maak_dienst(titel, datum, start, eind, aantal, open_vanaf):
    run("""INSERT INTO diensten (titel, datum, start, eind, aantal, open_vanaf)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (titel, datum.isoformat(), start, eind, aantal, open_vanaf.isoformat()))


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
        return "Goeie nacht"
    elif uur < 12:
        return "Goeie moarn"
    elif uur < 18:
        return "Goeie middei"
    else:
        return "Goeie jûn"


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


def bol_kleur(aantal_ingeschreven: int, nodig: int) -> str:
    """'groen' als de dienst vol is, anders 'geel'."""
    return "groen" if aantal_ingeschreven >= nodig else "geel"


def toon_maand_agenda(diensten, alle, jaar: int, maand: int):
    """Maandkalender met per dag een bolletje voor elke dienst."""
    vandaag = vandaag_nl()
    prefix = f"{jaar}-{maand:02d}"

    per_dag = {}
    for d in diensten:
        if d["datum"][:7] == prefix:
            per_dag.setdefault(int(d["datum"][8:10]), []).append(d)

    kop = "".join(f"<th>{dag}</th>" for dag in DAGEN)
    rijen = ""
    for week in calendar.monthcalendar(jaar, maand):  # weken beginnen op maandag
        cellen = ""
        for dag in week:
            if dag == 0:
                cellen += '<td class="leeg"></td>'
                continue
            klasse = "vandaag" if f"{prefix}-{dag:02d}" == vandaag else ""
            bolletjes = ""
            for d in per_dag.get(dag, []):
                n = len(alle.get(d["id"], []))
                bolletjes += (
                    f'<span class="bol {bol_kleur(n, d["aantal"])}" '
                    f'title="{html.escape(d["titel"])} · {n}/{d["aantal"]}"></span>'
                )
            cellen += (
                f'<td class="{klasse}"><div class="dagnr">{dag}</div>'
                f'<div class="bollen">{bolletjes}</div></td>'
            )
        rijen += f"<tr>{cellen}</tr>"

    st.markdown(
        f'<table class="agenda"><thead><tr>{kop}</tr></thead><tbody>{rijen}</tbody></table>'
        f'<div class="legenda"><span class="bol geel"></span>nog niet helemaal ingevuld'
        f'<span class="bol groen"></span>vol</div>',
        unsafe_allow_html=True,
    )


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


# inloggen en uitloggen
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


def uitloggen():
    st.session_state.pop("gebruiker", None)
    st.session_state.pop("beheer_pagina", None)


# beheerder: pagina's
def wijzig_dienst(dienst_id, titel, datum, start, eind, aantal, open_vanaf):
    run("""UPDATE diensten
           SET titel=%s, datum=%s, start=%s, eind=%s, aantal=%s, open_vanaf=%s
           WHERE id=%s""",
        (titel, datum.isoformat(), start, eind, aantal, open_vanaf.isoformat(), dienst_id))


def tijd_opties(*extra):
    """Hele en halve uren, plus eventuele andere tijden die al in een dienst staan."""
    return sorted(set(TIJDEN) | set(extra))


def open_dialoog(soort: str, dienst_id: int):
    """Onthoudt welk venster (wijzigen of verwijderen) geopend moet worden."""
    st.session_state["dialoog"] = (soort, dienst_id)


@st.dialog("Dienst wijzigen", width="large")
def dialoog_wijzigen(d, aantal_ingeschreven):
    opties = tijd_opties(d["start"], d["eind"])
    with st.form(f"wijzig_form_{d['id']}"):
        titel = st.text_input("Naam van de dienst", value=d["titel"])
        datum = st.date_input("Datum van de dienst", value=date.fromisoformat(d["datum"]),
                              format="DD-MM-YYYY")
        c1, c2 = st.columns(2)
        start = c1.selectbox("Starttijd", opties, index=opties.index(d["start"]))
        eind = c2.selectbox("Eindtijd", opties, index=opties.index(d["eind"]))
        aantal = st.number_input("Aantal personen nodig", min_value=1,
                                 value=int(d["aantal"]), step=1)
        open_vanaf = st.date_input("Inschrijven mogelijk vanaf",
                                   value=date.fromisoformat(d["open_vanaf"]),
                                   format="DD-MM-YYYY")
        opslaan = st.form_submit_button("Wijzigingen opslaan", type="primary",
                                        use_container_width=True)
    if aantal_ingeschreven:
        st.caption(f"Er staan nu {aantal_ingeschreven} vrijwilligers ingeschreven. "
                   f"Zij blijven ingeschreven.")
    if opslaan:
        if not titel.strip():
            st.error("Geef de dienst een naam.")
        elif eind <= start:
            st.error("De eindtijd moet na de starttijd liggen.")
        elif open_vanaf > datum:
            st.error("De inschrijving kan niet pas openen ná de dienst.")
        elif int(aantal) < aantal_ingeschreven:
            st.error(f"Er staan al {aantal_ingeschreven} mensen ingeschreven. "
                     f"Het aantal kan niet lager zijn.")
        else:
            wijzig_dienst(d["id"], titel.strip(), datum, start, eind, int(aantal), open_vanaf)
            st.rerun()


@st.dialog("Dienst verwijderen")
def dialoog_verwijderen(d, aantal_ingeschreven):
    st.write(f"Weet je zeker dat je **{d['titel']}** op {mooie_datum(d['datum'])} "
             f"wilt verwijderen?")
    if aantal_ingeschreven:
        st.warning(f"Er staan {aantal_ingeschreven} vrijwilligers ingeschreven. "
                   f"Hun inschrijvingen verdwijnen ook.")
    c1, c2 = st.columns(2)
    if c1.button("Ja, verwijderen", type="primary", use_container_width=True):
        verwijder_dienst(d["id"])
        st.rerun()
    if c2.button("Annuleren", use_container_width=True):
        st.rerun()


def beheer_kaart(d, alle, namen):
    codes = alle.get(d["id"], [])
    with st.container(border=True):
        kop, tand = st.columns([5, 1], vertical_alignment="center")
        with kop:
            dienst_kop(d)
        with tand:
            with st.popover("⚙️"):
                st.button("Dienst wijzigen", key=f"wijzig_{d['id']}",
                          on_click=open_dialoog, args=("wijzig", d["id"]),
                          use_container_width=True)
                st.button("Dienst verwijderen", key=f"del_{d['id']}",
                          on_click=open_dialoog, args=("verwijder", d["id"]),
                          use_container_width=True)
        voortgang(len(codes), d["aantal"])
        st.caption("Ingeschreven: " + (", ".join(namen.get(c, c) for c in codes) if codes else "nog niemand"))
        st.caption(f"Inschrijven kan vanaf {mooie_datum(d['open_vanaf'])}")


def pagina_komende_diensten():
    st.subheader("Komende diensten")
    vandaag = vandaag_nl()
    diensten = haal_diensten()
    alle = haal_alle_inschrijvingen()
    namen = namen_map()

    # open het gekozen venster (wijzigen of verwijderen), als er een gekozen is
    dialoog = st.session_state.pop("dialoog", None)
    if dialoog:
        soort, dienst_id = dialoog
        d = next((x for x in diensten if x["id"] == dienst_id), None)
        if d:
            n = len(alle.get(d["id"], []))
            if soort == "wijzig":
                dialoog_wijzigen(d, n)
            else:
                dialoog_verwijderen(d, n)

    komend = [d for d in diensten if d["datum"] >= vandaag]
    if not komend:
        st.info("Nog geen komende diensten.")
    for d in komend:
        beheer_kaart(d, alle, namen)


def pagina_start(voornaam: str):
    st.markdown(f"## {begroeting()} {voornaam}!")

    vandaag = vandaag_nl()
    jaar, maand = int(vandaag[:4]), int(vandaag[5:7])
    diensten = haal_diensten()
    alle = haal_alle_inschrijvingen()
    deze_maand = [d for d in diensten if d["datum"][:7] == vandaag[:7]]

    with st.container(border=True):
        st.markdown(f"**Agenda {MAANDEN_LANG[maand - 1]} {jaar}**")
        toon_maand_agenda(diensten, alle, jaar, maand)

    st.markdown("#### Diensten deze maand")
    if not deze_maand:
        st.info("Er zijn deze maand geen diensten.")
    for d in deze_maand:
        n = len(alle.get(d["id"], []))
        st.markdown(
            f'<div class="lijst-item"><span class="bol {bol_kleur(n, d["aantal"])}"></span>'
            f'<div><b>{mooie_datum(d["datum"])}</b> · {html.escape(d["titel"])} · {n}/{d["aantal"]} '
            f'<span class="tijd">({d["start"]} – {d["eind"]})</span></div></div>',
            unsafe_allow_html=True,
        )


def pagina_nieuwe_dienst():
    st.subheader("Nieuwe dienst toevoegen")
    with st.form("nieuwe_dienst", clear_on_submit=True):
        titel = st.text_input("Naam van de dienst", placeholder="Bijv. Evenement zaterdag")
        datum = st.date_input("Datum van de dienst", value=date.today(), format="DD-MM-YYYY")
        c1, c2 = st.columns(2)
        start = c1.selectbox("Starttijd", TIJDEN, index=TIJDEN.index("09:00"))
        eind = c2.selectbox("Eindtijd", TIJDEN, index=TIJDEN.index("17:00"))
        aantal = st.number_input("Aantal personen nodig", min_value=1, value=2, step=1)
        open_vanaf = st.date_input(
            "Inschrijven mogelijk vanaf", value=date.today(), format="DD-MM-YYYY"
        )
        opslaan = st.form_submit_button("Dienst opslaan", type="primary",
                                        use_container_width=True)
    if opslaan:
        if not titel.strip():
            st.error("Geef de dienst een naam.")
        elif eind <= start:
            st.error("De eindtijd moet na de starttijd liggen.")
        elif open_vanaf > datum:
            st.error("De inschrijving kan niet pas openen ná de dienst.")
        else:
            maak_dienst(titel.strip(), datum, start, eind, int(aantal), open_vanaf)
            st.success("Dienst opgeslagen.")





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



 def open_vrijwilliger_dialoog(soort: str, code: str):
    """Onthoudt welk venster (wachtwoord of verwijderen) bij welke vrijwilliger geopend moet worden."""
    st.session_state["dialoog_vrijwilliger"] = (soort, code)


@st.dialog("Wachtwoord wijzigen")
def dialoog_wachtwoord(persoon):
    st.write(f"Nieuw wachtwoord voor **{persoon['naam']}**")
    nieuw = st.text_input("Nieuw wachtwoord")
    c1, c2 = st.columns(2)
    if c1.button("Opslaan", type="primary", use_container_width=True):
        fout = wachtwoord_instellen(persoon["code"], nieuw)
        if fout:
            st.error(fout)
        else:
            st.session_state["beheer_melding"] = (
                "success", f"Het wachtwoord van {persoon['naam']} is gewijzigd.")
            st.rerun()
    if c2.button("Annuleren", use_container_width=True):
        st.rerun()


@st.dialog("Vrijwilliger verwijderen")
def dialoog_verwijder_vrijwilliger(persoon):
    st.write(f"Weet je zeker dat je **{persoon['naam']}** wilt verwijderen? "
             f"De inschrijvingen van deze vrijwilliger verdwijnen ook.")
    c1, c2 = st.columns(2)
    if c1.button("Ja, verwijderen", type="primary", use_container_width=True):
        verwijder_gebruiker(persoon["code"])
        st.rerun()
    if c2.button("Annuleren", use_container_width=True):
        st.rerun()


def pagina_vrijwilligers():
    st.subheader("Vrijwilligers")

    if "beheer_melding" in st.session_state:
        soort, tekst = st.session_state.pop("beheer_melding")
        (st.success if soort == "success" else st.error)(tekst)

    gebruikers = laad_gebruikers()

    # open het gekozen venster (wachtwoord wijzigen of verwijderen), als er een gekozen is
    dialoog = st.session_state.pop("dialoog_vrijwilliger", None)
    if dialoog:
        soort, gekozen_code = dialoog
        treffer = gebruikers[gebruikers["code"] == gekozen_code]
        if not treffer.empty:
            persoon = {"code": treffer.iloc[0]["code"], "naam": treffer.iloc[0]["naam"]}
            if soort == "wachtwoord":
                dialoog_wachtwoord(persoon)
            else:
                dialoog_verwijder_vrijwilliger(persoon)

    with st.expander("Nieuwe vrijwilliger toevoegen"):
        with st.form("nieuwe_gebruiker", clear_on_submit=True):
            naam = st.text_input("Naam")
            code = st.text_input("Wachtwoord (persoonlijke code)")
            rol = st.selectbox("Rol", ["vrijwilliger", "beheerder"])
            toevoegen = st.form_submit_button("Toevoegen", type="primary",
                                              use_container_width=True)
        if toevoegen:
            code = code.strip()
            if not naam.strip() or not code:
                st.error("Vul een naam en een wachtwoord in.")
            elif code.lower() in gebruikers["code_norm"].values:
                st.error("Deze code bestaat al. Kies een andere.")
            else:
                voeg_gebruiker_toe(code, naam.strip(), rol)
                st.success(f"{naam.strip()} is toegevoegd.")

    st.markdown("#### Huidige vrijwilligers")
    eigen_code = st.session_state["gebruiker"]["code"]
    for _, r in gebruikers.iterrows():
        with st.container(border=True):
            tekst, tand = st.columns([5, 1], vertical_alignment="center")
            with tekst:
                st.markdown(f"**{r['naam']}**")
                st.caption(r["rol"])
            with tand:
                with st.popover("⚙️"):
                    st.button("Wachtwoord wijzigen", key=f"gw_{r['code']}",
                              on_click=open_vrijwilliger_dialoog, args=("wachtwoord", r["code"]),
                              use_container_width=True)
                    if r["code"] != eigen_code:
                        st.button("Verwijderen", key=f"gv_{r['code']}",
                                  on_click=open_vrijwilliger_dialoog, args=("verwijder", r["code"]),
                                  use_container_width=True)


# beheerder: menu en pagina kiezen
def ga_naar(pagina: str):
    st.session_state["beheer_pagina"] = pagina


def toon_beheerder(g):
    huidig = st.session_state.setdefault("beheer_pagina", "Start")

    with st.sidebar:
        st.markdown(
            f'<div class="sb-logo"><img src="{LOGO_URL}" alt="Theaterkerk Nes">'
            f'<p>Vrijwilligersplanner</p></div>',
            unsafe_allow_html=True,
        )
        for naam in MENU:
            st.button(naam, key=f"menu_{naam}",
                      type="primary" if naam == huidig else "secondary",
                      on_click=ga_naar, args=(naam,))
        st.divider()
        st.button("Uitloggen", key="menu_uitloggen", on_click=uitloggen)

    if huidig == "Start":
        pagina_start(g["naam"].split()[0])
    elif huidig == "Nieuwe dienst +":
        pagina_nieuwe_dienst()
    elif huidig == "Komende diensten":
        pagina_komende_diensten()
    elif huidig == "Alle diensten":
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
    toon_header()
    toon_login()
else:
    g = st.session_state["gebruiker"]

    if g["rol"] == "beheerder":
        toon_beheerder(g)
    else:
        toon_header()
        kop, knop = st.columns([3, 1], vertical_alignment="center")
        kop.markdown(f"### {begroeting()}, {g['naam'].split()[0]}!")
        knop.button("Uitloggen", on_click=uitloggen, use_container_width=True)

        if "melding" in st.session_state:
            st.warning(st.session_state.pop("melding"))

        toon_vrijwilliger(g["code"])
