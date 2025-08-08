import re
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
import pandas as pd
import numpy as np
from sklearn.experimental import enable_iterative_imputer  # noqa
from sklearn.impute import IterativeImputer
from sklearn.ensemble import RandomForestRegressor
import time
import overpy
from geopy.distance import geodesic
from geopy.geocoders import Nominatim
import unicodedata

# --- Major POIs ---
MAJOR_PARKS = [
    {"name": "Englischer Garten", "coords": (48.1569, 11.5898)},
    {"name": "Olympiapark", "coords": (48.1758, 11.5497)},
    {"name": "Hirschgarten", "coords": (48.1466, 11.5273)},
    {"name": "Westpark", "coords": (48.1250, 11.5222)},
]

MAJOR_UNIS = [
    {"name": "LMU", "coords": (48.1485, 11.5796)},
    {"name": "TU München", "coords": (48.1491, 11.5684)},
    {"name": "Hochschule München", "coords": (48.1528, 11.5501)},
]

CITY_CENTER = (48.137154, 11.576124)


def parse_address(address):
    strasse = None
    hausnummer = None

    if pd.isna(address):
        return strasse, hausnummer

    clean_address = str(address).strip().replace('"', '')

    # PLZ am Ende entfernen
    plz_match = re.search(r',\s*(\d{5})$', clean_address)
    if plz_match:
        address_to_parse = clean_address[:plz_match.start()].strip()
    else:
        address_to_parse = clean_address

    # Hausnummer extrahieren
    hn_match = re.search(r'\s+(\d+[a-zA-Z]?(-?\d*[a-zA-Z]?)?)$', address_to_parse)
    if hn_match:
        hausnummer = hn_match.group(1).strip()
        strasse = address_to_parse[:hn_match.start()].strip()

    return strasse, hausnummer

def extract_plz_from_adresse(adresse_str):
    if pd.isna(adresse_str):
        return None
    match = re.search(r'\b(\d{5})\b', str(adresse_str))
    if match:
        return int(match.group(1)) # Konvertieren zu Integer
    return None


def geocode_missing_postal_codes(df, address_column='adresse', plz_column='plz', city_hint='München',
                                 user_agent='mein-immobilienprojekt'):
    """
    Ergänzt fehlende Postleitzahlen (PLZ) in einem DataFrame mithilfe von Geopy (Nominatim).

    Parameter:
    - df: pandas DataFrame mit Adressdaten
    - address_column: Spaltenname mit Adressen
    - plz_column: Spaltenname für die PLZ
    - city_hint: Stadt zur Einschränkung der Geokodierung (Standard: "München")
    - user_agent: User-Agent für Nominatim (muss gesetzt sein)

    Rückgabe:
    - Aktualisiertes DataFrame mit ergänzten PLZ
    """
    # Geocoder initialisieren
    geolocator = Nominatim(user_agent=user_agent)
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)

    # Zeilen mit fehlender PLZ
    rows_to_geocode = df[df[plz_column].isnull()]
    print(f"\nAnzahl der Adressen, die per Geokodierung ermittelt werden müssen: {len(rows_to_geocode)}")

    # Adressen extrahieren
    addresses_for_geocoding = rows_to_geocode[address_column].dropna().unique().tolist()
    found_plz = []

    for i, adresse in enumerate(addresses_for_geocoding):
        try:
            location = geocode(f"{adresse}, {city_hint}")
            if location and location.address:
                plz_match = re.search(r'\b(\d{5})\b', location.address)
                if plz_match:
                    found_plz.append({'adresse': adresse, 'plz': int(plz_match.group(1))})
                else:
                    found_plz.append({'adresse': adresse, 'plz': np.nan})
            else:
                found_plz.append({'adresse': adresse, 'plz': np.nan})
        except Exception as e:
            print(f"Fehler bei der Geokodierung von '{adresse}': {e}")
            found_plz.append({'adresse': adresse, 'plz': np.nan})

        if (i + 1) % 50 == 0:
            print(f"Fortschritt: {i + 1}/{len(addresses_for_geocoding)} Adressen verarbeitet.")

    # Ergebnisse ins DataFrame umwandeln
    plz_results_df = pd.DataFrame(found_plz)

    # Original-DataFrame aktualisieren
    for index, row in plz_results_df.iterrows():
        matching_indices = df[(df[address_column] == row['adresse']) & (df[plz_column].isnull())].index
        if not matching_indices.empty:
            df.loc[matching_indices, plz_column] = row['plz']

    print("\nAnzahl der Zeilen mit fehlender PLZ nach Geokodierung:")
    print(f"{df[plz_column].isnull().sum()} verbleibende fehlende PLZ-Werte.")

    print("\nBeispiele von Zeilen nach Geokodierung (wenn welche gefunden wurden):")
    print(df[df[plz_column].notnull()].tail())

    return df




def impute_missing_values(
        df,
        target_column='zimmer',
        feature_columns=['flaeche', 'preis', 'plz'],
        estimator=None,
        max_iter=10,
        initial_strategy='mean',
        round_target=True
):
    """
    Führt modellbasierte Imputation (MICE) durch für eine Zielspalte mit Hilfe von angegebenen Feature-Spalten.

    Parameter:
    - df: pandas DataFrame mit den Daten
    - target_column: Name der Spalte, die imputiert werden soll (z. B. 'zimmer')
    - feature_columns: Liste von Spalten, die zur Imputation verwendet werden
    - estimator: Modell zur Vorhersage (Standard: RandomForestRegressor)
    - max_iter: Anzahl der Iterationen für die Imputation
    - initial_strategy: Startstrategie für fehlende Werte ('mean', 'median', etc.)
    - round_target: Gibt an, ob die Zielspalte am Ende gerundet und in Ganzzahlen umgewandelt werden soll

    Rückgabe:
    - df: aktualisiertes DataFrame mit imputierter Zielspalte
    """
    # Sicherstellen, dass numerische Typen korrekt sind
    for col in feature_columns + [target_column]:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    # Fehlende Werte in den Feature-Spalten vorab füllen (z. B. Median oder Modus)
    for col in feature_columns:
        if df[col].isnull().any():
            if df[col].dtype == 'object':
                df[col].fillna(df[col].mode()[0], inplace=True)
            else:
                df[col].fillna(df[col].median(), inplace=True)

    # Standard-Estimator, falls keiner angegeben
    if estimator is None:
        estimator = RandomForestRegressor(random_state=42)

    # Imputer initialisieren
    imputer = IterativeImputer(
        estimator=estimator,
        initial_strategy=initial_strategy,
        max_iter=max_iter,
        random_state=42
    )

    # Daten zur Imputation auswählen
    df_for_imputation = df[feature_columns + [target_column]].copy()

    # Imputation durchführen
    imputed_data = imputer.fit_transform(df_for_imputation)

    # In DataFrame umwandeln
    df_imputed = pd.DataFrame(imputed_data, columns=df_for_imputation.columns, index=df_for_imputation.index)

    # Aktualisierte Zielspalte zurück ins Original-DataFrame schreiben
    df[target_column] = df_imputed[target_column]

    # Optional: auf ganze Zahlen runden
    if round_target:
        df[target_column] = df[target_column].round().astype('Int64')

    print(f"Nullwerte in '{target_column}' nach Imputation: {df[target_column].isnull().sum()}")
    return df





# Initialize external services
geolocator = Nominatim(user_agent="real_estate_app", timeout=10)
api = overpy.Overpass()

def robust_geocode(address, retries=3, delay=2):
    for _ in range(retries):
        try:
            loc = geolocator.geocode(address)
            if loc:
                return loc
        except Exception:
            time.sleep(delay)
    return None

def fetch_osm_data(query):
    try:
        return api.query(query)
    except overpy.exception.OverpassGatewayTimeout:
        time.sleep(10)
        return api.query(query)

def get_bbox(coord, delta=0.02):
    lat, lon = coord
    return f"({lat - delta},{lon - delta},{lat + delta},{lon + delta})"

def fetch_named_coords(filter_str, bbox):
    query = f"""[out:json][timeout:25];({filter_str}{bbox};);out center;"""
    result = fetch_osm_data(query)
    points = []
    for n in result.nodes:
        if (name := n.tags.get("name", "")):
            points.append({"name": name, "coords": (n.lat, n.lon)})
    for w in result.ways:
        if (name := w.tags.get("name", "")) and w.center_lat and w.center_lon:
            points.append({"name": name, "coords": (w.center_lat, w.center_lon)})
    return points

def fetch_schools(bbox):
    query = f"""
    [out:json][timeout:25];
    (
      node["amenity"="school"]["isced:level"~"^[123]$"]{bbox};
      way["amenity"="school"]["isced:level"~"^[123]$"]{bbox};
      node["amenity"="school"]{bbox};
      way["amenity"="school"]{bbox};
    );
    out center;
    """
    result = fetch_osm_data(query)
    schools = []
    def is_valid(name): return name and any(k in name.lower() for k in ["grundschule", "realschule", "gymnasium", "hauptschule", "mittelschule", "förderschule"])
    for n in result.nodes:
        name = n.tags.get("name", "")
        if n.tags.get("isced:level", "") in ["1", "2", "3"] or is_valid(name):
            schools.append({"name": name, "coords": (n.lat, n.lon)})
    for w in result.ways:
        name = w.tags.get("name", "")
        if w.center_lat and w.center_lon and (w.tags.get("isced:level", "") in ["1", "2", "3"] or is_valid(name)):
            schools.append({"name": name, "coords": (w.center_lat, w.center_lon)})
    return schools

def find_nearest_distance(origin, places, fallback="3"):
    if not places:
        return fallback
    nearest = min(places, key=lambda p: geodesic(origin, p["coords"]).km)
    return f"{round(geodesic(origin, nearest['coords']).km, 2)}"

def fully_clean_column_names(X):
    X = X.copy()
    X.columns = [
        unicodedata.normalize("NFKD", str(col))
        .encode("ascii", "ignore")
        .decode("utf-8")
        .replace(" ", "_")
        .replace("[", "")
        .replace("]", "")
        .replace("{", "")
        .replace("}", "")
        .replace("'", "")
        .replace('"', "")
        .replace(":", "")
        .replace(",", "")
        for col in X.columns
    ]
    return X

