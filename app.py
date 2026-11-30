"""
Planner Theaterkerk Nes
Gegevens staan in Supabase (PostgreSQL)
"""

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

# stijl: pas deze kleuren aan naar de kleuren van de website
KLEUR_HEADER = "#1F2A37"   # donkere achtergrond van de kop
KLEUR_TITEL = "#1F2A37"    # kleur van de koppen
LOGO_URL = "https://theaterkerknes.nl/wp-content/uploads/2023/12/theaterkerk-nes-logo-wit.svg"


def toon_stijl_en_header():
    st.markdown(
        f"""
        <style>
        h1, h2, h3 {{
            font-family: Georgia, 'Times New Roman', serif;
            color: {KLEUR_TITEL};
        }}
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
        </style>
        <div class="tk-header">
            <img src="{LOGO_URL}" alt="Theaterkerk Nes">
            <p>Vrijwilligersplanner · Het noordelijkste culturele bolwerk aan de vaste wal</p>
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


def naam_van(code: str) -> str:
    df = laad_gebruikers()
    t = df[df["code"] == code]
    return t.iloc[0]["naam"] if not t.empty else code


def voeg_gebruiker_toe(code: str, naam: str, rol: str):
    run("INSERT INTO gebruikers (code, naam, rol) VALUES (%s, %s, %s)",
        (code, naam, rol))


def verwijder_gebruiker(code: str):
    run("DELETE FROM inschrijvingen WHERE code=%s", (code,))
    run("DELETE FROM gebruikers WHERE code=%s", (code,))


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


def haal_inschrijvingen(dienst_id):
    rows = run("SELECT code FROM inschrijvingen WHERE dienst_id=%s",
               (dienst_id,), fetch=True)
    return [r["code"] for r in rows]


# datum
def mooie_datum(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{DAGEN[d.weekday()]} {d.day}-{d.month}-{d.year}"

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


# excel-export
def diensten_als_excel() -> bytes:
    rijen = []
    for d in haal_diensten():
        namen = [naam_van(c) for c in haal_inschrijvingen(d["id"])]
        rijen.append({
            "Datum": mooie_datum(d["datum"]),
            "Dienst": d["titel"],
            "Start": d["start"],
            "Eind": d["eind"],
            "Nodig": d["aantal"],
            "Ingeschreven": len(namen),
            "Namen": ", ".join(namen),
        })
    buf = io.BytesIO()
    pd.DataFrame(rijen).to_excel(buf, index=False, sheet_name="Diensten")
    return buf.getvalue()


# inloggen
def toon_login():
    st.title("Inloggen")
    with st.form("login"):
        code = st.text_input("Vul je persoonlijke code in", type="password")
        ok = st.form_submit_button("Inloggen", use_container_width=True)
    if ok:
        gebruiker = zoek_gebruiker(code)
        if gebruiker:
            st.session_state["gebruiker"] = gebruiker
            st.rerun()
        else:
            st.error("Code niet herkend.")


# beheerder scherm
def toon_beheerder():
    tab_nieuw, tab_overzicht, tab_mensen = st.tabs(
        [" Nieuwe dienst", " Overzicht", " Vrijwilligers"]
    )

    with tab_nieuw:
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
            opslaan = st.form_submit_button("Dienst opslaan", use_container_width=True)
        if opslaan:
            if not titel.strip():
                st.error("Geef de dienst een naam.")
            elif open_vanaf > datum:
                st.error("De inschrijving kan niet pas openen ná de dienst.")
            else:
                maak_dienst(titel.strip(), datum, start, eind, int(aantal), open_vanaf)
                st.success("Dienst opgeslagen.")

    with tab_overzicht:
        st.download_button(
            "Download diensten als Excel",
            data=diensten_als_excel(),
            file_name="diensten.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        diensten = haal_diensten()
        if not diensten:
            st.info("Nog geen diensten.")
        for d in diensten:
            namen = [naam_van(c) for c in haal_inschrijvingen(d["id"])]
            vol = len(namen) >= d["aantal"]
            icoon = "🟢" if vol else "🟡"
            with st.expander(
                f"{icoon} {mooie_datum(d['datum'])} · {d['titel']} · {len(namen)}/{d['aantal']}"
            ):
                st.write(f"**Tijd:** {d['start']} – {d['eind']}")
                st.write(f"**Inschrijven vanaf:** {mooie_datum(d['open_vanaf'])}")
                st.write("**Ingeschreven:** " + (", ".join(namen) if namen else "nog niemand"))
                st.button(
                    "Dienst verwijderen",
                    key=f"del_{d['id']}",
                    on_click=verwijder_dienst,
                    args=(d["id"],),
                )

    with tab_mensen:
        st.subheader("Nieuwe vrijwilliger toevoegen")
        with st.form("nieuwe_gebruiker", clear_on_submit=True):
            naam = st.text_input("Naam")
            code = st.text_input("Wachtwoord (persoonlijke code)")
            rol = st.selectbox("Rol", ["vrijwilliger", "beheerder"])
            toevoegen = st.form_submit_button("Toevoegen", use_container_width=True)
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

        st.subheader("Huidige vrijwilligers")
        for _, r in laad_gebruikers().iterrows():
            c1, c2 = st.columns([3, 1])
            c1.write(f"{r['naam']} ({r['rol']})")
            if r["code"] != st.session_state["gebruiker"]["code"]:
                c2.button("Verwijderen", key=f"delg_{r['code']}",
                          on_click=verwijder_gebruiker, args=(r["code"],))


# vrijwilliger scherm
def toon_vrijwilliger(code: str):
    vandaag = date.today().isoformat()
    diensten = haal_diensten()

    open_diensten = [d for d in diensten if d["open_vanaf"] <= vandaag and d["datum"] >= vandaag]
    nog_niet_open = [d for d in diensten if d["open_vanaf"] > vandaag]

    st.subheader("Open diensten")
    if not open_diensten:
        st.info("Er zijn nu geen diensten waarvoor je je kunt inschrijven.")

    for d in open_diensten:
        ingeschreven = haal_inschrijvingen(d["id"])
        ik_sta_erin = code in ingeschreven
        vol = len(ingeschreven) >= d["aantal"]
        with st.container(border=True):
            st.markdown(f"**{d['titel']}**")
            st.write(f"{mooie_datum(d['datum'])} · {d['start']} – {d['eind']}")
            st.progress(min(len(ingeschreven) / d["aantal"], 1.0),
                        text=f"{len(ingeschreven)} van {d['aantal']} plekken bezet")
            if ik_sta_erin:
                st.button("Uitschrijven", key=f"uit_{d['id']}", on_click=uitschrijven,
                          args=(d["id"], code), use_container_width=True)
            elif vol:
                st.button("Vol", key=f"vol_{d['id']}", disabled=True, use_container_width=True)
            else:
                st.button("Inschrijven", key=f"in_{d['id']}", type="primary",
                          on_click=inschrijven, args=(d["id"], code),
                          use_container_width=True)

    mijn = [d for d in diensten if code in haal_inschrijvingen(d["id"])]
    st.subheader("Mijn diensten")
    if not mijn:
        st.caption("Je staat nog nergens voor ingeschreven.")
    for d in mijn:
        st.write(f" {mooie_datum(d['datum'])} · {d['start']} – {d['eind']} · {d['titel']}")

    if nog_niet_open:
        st.subheader("Binnenkort open")
        for d in nog_niet_open:
            st.caption(f"{d['titel']} ({mooie_datum(d['datum'])}) – "
                       f"inschrijven kan vanaf {mooie_datum(d['open_vanaf'])}")


# main
if "gebruiker" not in st.session_state:
    toon_login()
else:
    g = st.session_state["gebruiker"]
    kop, knop = st.columns([3, 1])
    kop.markdown(f"{begroeting()}, **{g['naam'].split()[0]}**!")
    if knop.button("Uitloggen"):
        del st.session_state["gebruiker"]
        st.rerun()

    if "melding" in st.session_state:
        st.warning(st.session_state.pop("melding"))

    if g["rol"] == "beheerder":
        toon_beheerder()
    else:
        toon_vrijwilliger(g["code"])
