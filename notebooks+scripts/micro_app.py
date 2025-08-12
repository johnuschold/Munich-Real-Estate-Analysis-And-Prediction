
# streamlit_app_weighted_with_inputs_zimmer.py
# Streamlit app to predict "preis_pro_qm" from address using macro + micro residual model.
# Uses saved linear weights (score_weights.json) to compute amenity_score & transport_score.
# Shows exactly what gets passed to macro and micro models.
# Run: streamlit run streamlit_app_weighted_with_inputs_zimmer.py

import os
import time
import json
import joblib
import numpy as np
import pandas as pd
import streamlit as st
from pathlib import Path
from typing import Dict, Any, Tuple, List, Optional
from functools import lru_cache

# --- Geocoding / OSM -----------------------------------------------------------
import unicodedata
import overpy
from geopy.distance import geodesic
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

# ---- Optional boosters (import-guarded; used only if present in trained macro) -
try:
    from xgboost import XGBRegressor  # noqa: F401
except Exception:
    pass
try:
    from lightgbm import LGBMRegressor  # noqa: F401
except Exception:
    pass
try:
    from catboost import CatBoostRegressor  # noqa: F401
except Exception:
    pass

# ======= Constants / POIs (Munich defaults; adjust as needed) ==================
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

# ======= Utilities =============================================================
def normalize_cols(df: pd.DataFrame) -> pd.DataFrame:
    X = df.copy()
    X.columns = [
        unicodedata.normalize("NFKD", str(col))
        .encode("ascii", "ignore").decode("utf-8")
        .replace(" ", "_").replace("[", "").replace("]", "")
        .replace("{", "").replace("}", "").replace("'", "").replace('"', "")
        .replace(":", "").replace(",", "")
        for col in X.columns
    ]
    return X

def robust_geocode(address: str, user_agent: str = "two-stage-pricing-app", retries: int = 3, delay: float = 2.0):
    geolocator = Nominatim(user_agent=user_agent, timeout=10)
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)
    for _ in range(retries):
        try:
            loc = geocode(address)
            if loc:
                return loc
        except Exception:
            time.sleep(delay)
    return None

def get_bbox(coord, delta=0.02) -> str:
    lat, lon = coord
    return f"({lat - delta},{lon - delta},{lat + delta},{lon + delta})"

def fetch_osm_data(query, api=None):
    if api is None:
        api = overpy.Overpass()
    try:
        return api.query(query)
    except overpy.exception.OverpassGatewayTimeout:
        time.sleep(10)
        return api.query(query)

def fetch_named_points(filter_str: str, bbox: str, api=None) -> List[Dict[str, Any]]:
    query = f"""[out:json][timeout:25];({filter_str}{bbox};);out center;"""
    result = fetch_osm_data(query, api=api)
    points = []
    for n in result.nodes:
        name = n.tags.get("name", "")
        if name:
            points.append({"name": name, "coords": (n.lat, n.lon)})
    for w in result.ways:
        name = w.tags.get("name", "")
        if name and w.center_lat and w.center_lon:
            points.append({"name": name, "coords": (w.center_lat, w.center_lon)})
    return points

def nearest_distance_km(origin: Tuple[float,float], places: List[Dict[str,Any]], default_km: float = 5.0) -> float:
    if not places:
        return float(default_km)
    dists = [geodesic(origin, p["coords"]).km for p in places]
    return float(np.min(dists)) if len(dists) else float(default_km)

def compute_basic_distances(lat: float, lon: float, api=None) -> Dict[str, float]:
    """
    Returns base distances (meters) keyed as in the earlier app.
    We'll later map to 'nearest_*_dist' names to match your training notebook.
    """
    origin = (lat, lon)
    bbox = get_bbox(origin, delta=0.02)  # ~2km box
    # Stations (railway/subway/tram)
    station_filter = 'node["railway"~"station|halt"]["public_transport"!="stop_position"]'
    stations = fetch_named_points(station_filter, bbox, api=api)
    # Schools
    school_filter = 'node["amenity"="school"]'
    schools = fetch_named_points(school_filter, bbox, api=api)
    # Kitas (kindergarten / childcare)
    kita_filter = 'node["amenity"~"kindergarten|childcare"]'
    kitas = fetch_named_points(kita_filter, bbox, api=api)
    # Supermarkets
    supermarket_filter = 'node["shop"="supermarket"]'
    supermarkets = fetch_named_points(supermarket_filter, bbox, api=api)
    # Distances to fixed POIs
    park_km = np.min([geodesic(origin, p["coords"]).km for p in MAJOR_PARKS])
    uni_km  = np.min([geodesic(origin, u["coords"]).km for u in MAJOR_UNIS])
    center_km = geodesic(origin, CITY_CENTER).km
    # Nearest dynamic OSM points
    station_km = nearest_distance_km(origin, stations, default_km=5.0)
    school_km = nearest_distance_km(origin, schools, default_km=3.0)
    kita_km = nearest_distance_km(origin, kitas, default_km=2.0)
    supermarket_km = nearest_distance_km(origin, supermarkets, default_km=2.0)
    return {
        "station_dist": station_km ,
        "school_dist": school_km ,
        "kita_dist": kita_km ,
        "supermarket_dist": supermarket_km,
        "park_dist": park_km ,
        "university_dist": uni_km ,
        "centre_dist": center_km ,
    }

# ======= Load learned score weights ===========================================
@lru_cache(maxsize=1)
def load_score_weights(weights_path: str | Path) -> Optional[dict]:
    p = Path(weights_path)
    if not p.exists():
        return None
    with open(p) as f:
        return json.load(f)

def linear_score_from_distances(feats: dict, intercept: float, coef_map: dict) -> float:
    y = float(intercept)
    for name, w in coef_map.items():
        val = feats.get(name, np.nan)
        y += float(w) * float(val) if val is not None and not (isinstance(val, float) and np.isnan(val)) else 0.0
    return float(y)

def compute_scores_from_distances(nearest_map: Dict[str, float], weights: Optional[dict]) -> Tuple[float, float]:
    """
    If weights are provided, use them (matches your notebook: LinearRegression predictions).
    Otherwise fall back to the inverse-distance heuristic (0..100).
    """
    if weights is not None and "amenity" in weights and "transport" in weights:
        a = linear_score_from_distances(nearest_map, weights["amenity"]["intercept"], weights["amenity"]["coef"])
        t = linear_score_from_distances(nearest_map, weights["transport"]["intercept"], weights["transport"]["coef"])
        return int(round(a)), int(round(t))

    # Fallback heuristic (using base names mapped below)
    amenity_terms = []
    for k in ["nearest_school_dist", "nearest_supermarket_dist", "nearest_minor_park_dist"]:
        d = max(1.0, float(nearest_map.get(k, 5000.0)))
        amenity_terms.append(1_000.0 / d)
    amenity_score = 100.0 * np.clip(np.mean(amenity_terms), 0.0, 1.0)

    transport_terms = []
    for k in ["nearest_minor_station_dist", "nearest_city_centre_dist"]:
        d = max(1.0, float(nearest_map.get(k, 5000.0)))
        transport_terms.append(1_000.0 / d)
    transport_score = 100.0 * np.clip(np.mean(transport_terms), 0.0, 1.0)
    return float(amenity_score), float(transport_score)

# ======= Macro helpers =========================================================
def load_macro_artifacts(trained_models_pkl: Path, model_meta_json: Path):
    trained = joblib.load(trained_models_pkl)  # dict: name -> fitted pipeline
    with open(model_meta_json) as f:
        meta = json.load(f)
    model_names = meta.get("model_names")
    macro_features = meta.get("features")
    meta_model = None
    mm_path = Path(model_meta_json).parent / "meta_model.pkl"
    if mm_path.exists():
        meta_model = joblib.load(mm_path)
    return trained, macro_features, model_names, meta_model

def macro_predict(df_feat: pd.DataFrame, trained: dict, model_names: list, meta_model, macro_key: str) -> np.ndarray:
    if macro_key.lower() == "stack":
        if meta_model is None:
            raise ValueError("macro_key='stack' but meta_model.pkl not found.")
        base_preds = []
        for name in model_names:
            if name not in trained:
                raise ValueError(f"Base model '{name}' missing from trained_models.pkl; cannot stack.")
            base_preds.append(np.asarray(trained[name].predict(df_feat)))
        X_meta = np.column_stack(base_preds)
        return np.asarray(meta_model.predict(X_meta))
    else:
        if macro_key not in trained:
            raise ValueError(f"macro_key '{macro_key}' not in trained_models.pkl keys: {list(trained.keys())}")
        return np.asarray(trained[macro_key].predict(df_feat))

# ======= Micro loader ==========================================================
def load_micro_pipeline(micro_dir: Path):
    pipe = joblib.load(micro_dir / "micro_model.pkl")
    with open(micro_dir / "micro_metadata.json") as f:
        meta = json.load(f)
    return pipe, meta

# ======= Build single-row features ============================================
def build_feature_row(street: str, hausnummer: str, plz: str, flaeche_qm: float,
                      zimmer: int, city_hint: str, weights: Optional[dict]) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    address = f"{street} {hausnummer}, {plz} {city_hint}"
    loc = robust_geocode(address, user_agent="two-stage-pricing-app")
    if loc is None:
        raise RuntimeError("Adresse konnte nicht geokodiert werden. Bitte prüfen Sie die Eingabe.")
    lat, lon = float(loc.latitude), float(loc.longitude)

    # OSM distances
    api = overpy.Overpass()
    base = compute_basic_distances(lat, lon, api=api)

    # Map to 'nearest_*_dist' names (as in training notebook)
    nearest_map = {
        "nearest_supermarket_dist": base["supermarket_dist"],
        "nearest_kita_dist": base["kita_dist"],
        "nearest_school_dist": base["school_dist"],
        "nearest_minor_station_dist": base["station_dist"],
        "nearest_major_station_dist": base["station_dist"],
        "nearest_minor_park_dist": base["park_dist"],
        "nearest_major_park_dist": base["park_dist"],
        "nearest_major_university_dist": base["university_dist"],
        "nearest_city_centre_dist": base["centre_dist"],
    }

    # Compute scores using saved linear weights (or fallback)
    amenity_score, transport_score = compute_scores_from_distances(nearest_map, weights=weights)

    feats = {
        "plz": str(plz),           # macro often expects string
        "latitude": lat,
        "longitude": lon,
        "flaeche": float(flaeche_qm) if flaeche_qm is not None else np.nan,
        "zimmer": int(zimmer) if zimmer is not None else np.nan,
        "amenity_score": amenity_score,
        "transport_score": transport_score,
        # base distances (meters)
        **base,
        # also include 'nearest_*' names in case pipelines expect them
        **nearest_map,
    }

    df_one = pd.DataFrame([feats])
    df_one = normalize_cols(df_one)
    aux = {
        "lat": lat, "lon": lon, "address_resolved": loc.address,
        "base_dists_m": base, "scores": {"amenity_score": amenity_score, "transport_score": transport_score}
    }
    return df_one, aux

# ======= Streamlit UI ==========================================================
st.set_page_config(page_title="Preis pro qm — Two-stage (Macro+Micro)", page_icon="🏠", layout="centered")
st.title("🏠 Preis pro qm — Two-stage (Macro + Micro Residuals)")
st.caption("Adresse → Geocoding & OSM → Linear-weighted scores → Macro prediction + Micro residuals → Final Preis pro qm")

with st.sidebar:
    st.header("⚙️ Pfade / Konfiguration")
    default_root = Path("../models")
    micro_dir = Path(st.text_input("Micro model directory", value=str(default_root / "two_stage"))).expanduser()
    trained_models_pkl = Path(st.text_input("trained_models.pkl (macro)", value=str(default_root / "trained_models.pkl"))).expanduser()
    model_meta_json = Path(st.text_input("model_names.json (macro meta)", value=str(default_root / "model_names.json"))).expanduser()
    weights_path = Path(st.text_input("score_weights.json", value=str(default_root / "two_stage" / "score_weights.json"))).expanduser()
    city_hint = st.text_input("City hint (for geocoding)", value="München")

    st.markdown("---")
    st.markdown("**Hinweis:** Dieses UI verwendet die in `score_weights.json` gespeicherten linearen Gewichte "
                "für `amenity_score` und `transport_score`, wie im Training-Notebook gelernt.")

st.subheader("Adresseingabe")

c1, c2 = st.columns(2)
with c1:
    street = st.text_input("Straße", placeholder="z. B. Leopoldstraße")
    hausnummer = st.text_input("Hausnummer", placeholder="z. B. 50")
with c2:
    plz = st.text_input("PLZ", placeholder="z. B. 80802")
    flaeche_qm = st.number_input("Wohnfläche (qm)", min_value=5.0, max_value=1000.0, value=70.0, step=1.0)
zimmer = st.number_input("Zimmer", min_value=1, max_value=20, value=3, step=1)

run = st.button("Preis schätzen", type="primary")

# ======= Main action ===========================================================
if run:
    try:
        # Load weights (amenity/transport)
        weights = load_score_weights(weights_path)

        # Load micro pipeline + meta
        micro_pipe, micro_meta = load_micro_pipeline(micro_dir)
        macro_key = micro_meta.get("macro_key")
        macro_features = micro_meta.get("macro_features", [])
        micro_features = micro_meta.get("micro_features", [])

        # Build features for this address
        df_one, aux = build_feature_row(street, hausnummer, plz, flaeche_qm, zimmer, city_hint=city_hint, weights=weights)

        # Prepare macro features frame
        macro_df = pd.DataFrame(index=df_one.index)
        for col in macro_features:
            if col in df_one.columns:
                macro_df[col] = df_one[col]
            elif col == "plz":
                macro_df[col] = df_one["plz"].astype(str)
            else:
                macro_df[col] = np.nan  # pipeline should handle
        macro_df = normalize_cols(macro_df)
        macro_df = macro_df[macro_features]

        # Load macro models and predict
        trained, macro_feat_list_from_meta, model_names, meta_model = load_macro_artifacts(trained_models_pkl, model_meta_json)
        macro_pred = macro_predict(macro_df, trained, model_names, meta_model, macro_key=macro_key)

        # Prepare micro features frame exactly as expected
        micro_df = pd.DataFrame(index=df_one.index)
        for col in micro_features:
            if col in df_one.columns:
                micro_df[col] = df_one[col]
            else:
                micro_df[col] = np.nan
        micro_df = normalize_cols(micro_df)

        # Predict micro residual and final
        micro_pred = micro_pipe.predict(micro_df)
        final_pred = float(macro_pred[0] + micro_pred[0])

        st.success("Schätzung erfolgreich!")
        st.metric(label="Preis pro qm (geschätzt)", value=f"{final_pred:,.2f} €".replace(",", " ").replace(".", ","))

        with st.expander("Details"):
            # Show exactly what is being passed to macro and micro models
            st.write("**Macro model input DataFrame:**")
            st.dataframe(macro_df)
            st.write("**Micro model input DataFrame:**")
            st.dataframe(micro_df)
            # Additional info
            st.write("**Aufgelöste Adresse:**", aux.get("address_resolved"))
            st.write("**Koordinaten:**", f"{aux['lat']:.6f}, {aux['lon']:.6f}")
            st.write("**Distanzen (m):**", aux["base_dists_m"])
            st.write("**Scores (linear, gerundet):**", aux["scores"])
            st.write("**Macro-Modell:**", macro_key)
            st.write("**Macro-Features (erwartet):**", macro_features)
            st.write("**Micro-Features (erwartet):**", micro_features)
            if weights is None:
                st.warning("Kein score_weights.json gefunden — Fallback-Heuristik für Scores verwendet.")

    except Exception as e:
        st.error(f"Fehler: {e}")

else:
    st.info("Geben Sie Straße, Hausnummer, PLZ, Wohnfläche und Zimmer an und klicken Sie auf **Preis schätzen**.")
