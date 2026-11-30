"""
Prototype nog niet helemaal klaar
"""
import sqlite3 
from datetime import date, time
from pathlib import Path
import pandas as pd
import streamlit as st

# Start pagina
st.set_page_config(page_title="Planner Theaterkerk Nes", layout="centered") 

# Bestanden enzo die nodig zijn voor de planner
BASIS = Path(__file__).parent #zo kan python de bestanden vinden
USERS_FILE = BASIS / "gebruikers.xlsx" #dit is een xlsx bestand waarin de manager zelf nieuwe vrijwilligers kan toevoegen of verwijderen en hun een unieke code geven. 
DB_FILE = BASIS / "diensten.db"
DAGEN = ["ma", "di", "wo", "do", "vr", "za", "zo"] 

# gebruikers
def laad_gebruikers() -> pd.DataFrame: 
    # leest gebruikers.xlsx opnieuw bij elke aanroep, dus wijzigingen gelden direct. 
    if not USERS_FILE.exists(): 
        st.error(f"Het bestand {USERS_FILE.name} is niet gevonden. zet het in dezelfde map als app.py.")
        st.stop()

    try: 
        df = pd.read_excel(USERS_FILE, dtype=str)
    except PermissionError:
        st.error("gebruikers.xlsx is in gebruik. Sla het op en sluit het in Excel, en probeer opnieuw.")
        st.stop()                  
    df.columns = [str(c).strip().lower() for c in df.columns]  
    ontbrekend = [k for k in ("code", "naam", "rol") if k not in df.columns] 
    if ontbrekend: 
        st.error(f"In gebruikers.xlsx ontbreken de kolommen: {', '.join(ontbrekend)}")
        st.stop()

    df = df[["code", "naam", "rol"]].fillna("")
    for kolom in df.columns: 
        df[kolom] = df[kolom].astype(str).str.strip()
    
    df = df[df["code"] != ""]   #negeert de lege rijen
    df["code_norm"] = df["code"].str.lower()
    df = df.drop_duplicates("code_norm")        # bij dubbele code telt de eerste 
    df["rol"]= df["rol"].str.lower()
    df.loc[df["rol"] != "beheerder", "rol"] = "vrijwilliger" #alles behalve manager is vrijwilliger
    df.loc[df["naam"] == "", "naam"] = df["code"]  # geen naam? toon de code
    return df
def zoek_gebruiker(code: str): 
    df= laad_gebruikers()
    treffer = df[df["code_norm"] == code.strip().lower()]
    if treffer.empty: 
        return None
    r = treffer.iloc[0]
    return {"code": r["code"], "naam": r["naam"], "rol": r["rol"]} 

def naam_van(code: str) -> str: 
    df = laad_gebruikers()
    t = df[df["code"] == code] 
    return t.iloc[0]["naam"] if not t.empty else code


# database
def db(): 
    conn = sqlite3.connect(DB_FILE) 
    conn.row_factory = sqlite3.Row
    return conn

def init_db(): 
    with db() as c: 
        c.execute(
            """CREATE TABLE IF NOT EXISTS diensten (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            titel TEXT NOT NULL, 
            datum TEXT NOT NULL,
            start  TEXT NOT NULL,
            eind TEXT NOT NULL, 
            aantal INTEGER NOT NULL, 
            open_vanaf TEXT NOT NULL)""")
        
        c.execute(
            """CREATE TABLE IF NOT EXISTS inschrijvingen (
            dienst_id INTEGER NOT NULL, 
            code TEXT NOT NULL, 
            PRIMARY KEY (dienst_id, code))""")

def maak_dienst(titel, datum, start, eind, aantal, open_vanaf): 
    with db() as c: 
        c.execute(
            "INSERT INTO diensten (titel, datum, start, eind, aantal, open_vanaf)"
            "VALUES (?, ?, ?, ?, ?, ?)", 
            (titel, datum.isoformat(), start.strftime("%H:%M"), 
             eind.strftime("%H:%M"), aantal, open_vanaf.isoformat()),)

def verwijder_dienst(dienst_id): 
    with db() as c: 
        c.execute("DELETE FROM inschrijvingen WHERE dienst_id=?", (dienst_id,))
        c.execute("DELETE FROM diensten WHERE id=?", (dienst_id,))

def inschrijven(dienst_id, code):         
    """Schrijft in, alleen als er nog plek is."""
    with db() as c:
        cur = c.execute(
            """INSERT OR IGNORE INTO inschrijvingen (dienst_id, code)
            SELECT ?, ?
            WHERE (SELECT COUNT(*) FROM inschrijvingen WHERE dienst_id=?)
                < (SELECT aantal FROM diensten WHERE id=? )""",
            (dienst_id, code, dienst_id, dienst_id),)
        if cur.rowcount == 0:              
            st.session_state["melding"] = "Helaas, deze dienst is inmiddels vol."

def uitschrijven(dienst_id, code): 
    with db() as c: 
        c.execute(
            "DELETE FROM inschrijvingen WHERE dienst_id=? AND code=?", 
            (dienst_id, code), 
        ) 


def haal_diensten(): 
    with db() as c: 
        return c.execute("SELECT * fROM diensten ORDER BY datum, start").fetchall()

def haal_inschrijvingen(dienst_id): 
    with db() as c: 
        rows = c.execute(
            "SELECT code FROM inschrijvingen WHERE dienst_id=?", (dienst_id,)).fetchall()
    return [r["code"] for r in rows] 

#datum
def mooie_datum(iso: str) -> str: 
    d = date.fromisoformat(iso)
    return f"{DAGEN[d.weekday()]} {d.day}-{d.month}-{d.year}"  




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

 
# manager scherm
def toon_beheerder():
    tab_nieuw, tab_overzicht = st.tabs([" Nieuwe dienst", " Overzicht"])
 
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
 
# medewerker scherm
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
init_db()
if "gebruiker" not in st.session_state:
    toon_login()
else:
    g = st.session_state["gebruiker"]
    kop, knop = st.columns([3, 1])
    kop.markdown(f"{g['naam']}")
    if knop.button("Uitloggen"):
        del st.session_state["gebruiker"]
        st.rerun()
 
    if "melding" in st.session_state:
        st.warning(st.session_state.pop("melding"))
 
    if g["rol"] == "beheerder":
        toon_beheerder()
    else:
        toon_vrijwilliger(g["code"])
 
            
        