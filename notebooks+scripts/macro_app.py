# macro_app.py
# Streamlit app for stacked-ensemble price prediction
# Requires:
#   pip install streamlit scikit-learn pandas numpy joblib

import json
import os
import numpy as np
import pandas as pd
import streamlit as st
import joblib

ARTIFACT_DIR = ".."
TRAINED_MODELS_PATH = os.path.join(ARTIFACT_DIR, "models/trained_models.pkl")
META_MODEL_PATH = os.path.join(ARTIFACT_DIR, "models/meta_model.pkl")
META_INFO_PATH = os.path.join(ARTIFACT_DIR, "models/model_names.json")

st.set_page_config(page_title="Price per qm Predictor", page_icon="🏠", layout="centered")

# ------------------------- Utilities -------------------------

@st.cache_resource(show_spinner=False)
def load_artifacts():
    if not (os.path.exists(TRAINED_MODELS_PATH) and os.path.exists(META_MODEL_PATH) and os.path.exists(META_INFO_PATH)):
        raise FileNotFoundError(
            "Missing artifacts. Ensure 'trained_models.pkl', 'meta_model.pkl', and 'model_names.json' "
            "are in the same directory as this script."
        )
    trained_models = joblib.load(TRAINED_MODELS_PATH)        # dict: name -> fitted TransformedTargetRegressor
    meta_model = joblib.load(META_MODEL_PATH)                # fitted RidgeCV (or similar)
    with open(META_INFO_PATH, "r") as f:
        meta_info = json.load(f)

    model_names = meta_info.get("model_names")
    features = meta_info.get("features", ["zimmer", "flaeche", "plz"])

    # Basic sanity checks
    missing = [m for m in model_names if m not in trained_models]
    if missing:
        raise RuntimeError(f"Models missing in trained_models.pkl: {missing}")

    return trained_models, meta_model, model_names, features

def format_eur(x: float) -> str:
    try:
        return f"{x:,.0f} €".replace(",", " ").replace(".", ",").replace(" ", ".")
    except Exception:
        return f"{x:.2f} €"

def build_input_df(plz: str, zimmer: int, flaeche: float, features_order):
    # Ensure PLZ is string (categorical), others numeric
    data = {
        "plz": str(plz).strip(),
        "zimmer": int(zimmer),
        "flaeche": float(flaeche),
    }
    df = pd.DataFrame([data])
    # Reorder columns to match training
    missing_feats = [c for c in features_order if c not in df.columns]
    if missing_feats:
        raise RuntimeError(f"Input is missing required features: {missing_feats}")
    return df[features_order]

def predict_stacked(new_df: pd.DataFrame, trained_models: dict, meta_model, model_names: list):
    # Base predictions from each trained model (already wrapped in TTR with preprocessing)
    base_preds = []
    per_model = {}
    for name in model_names:
        mdl = trained_models[name]
        # Each model returns prediction on original target scale due to TTR
        pred = float(mdl.predict(new_df)[0])
        base_preds.append(pred)
        per_model[name.upper()] = pred

    base_matrix = np.array(base_preds, dtype=float).reshape(1, -1)
    # Meta prediction
    final_pred = float(meta_model.predict(base_matrix)[0])
    return final_pred, per_model

# ------------------------- UI -------------------------

st.title("🏠 Real-Estate Price Predictor")
st.caption("Stacked ensemble over tuned base models (uses saved pipelines + meta model).")

with st.expander("ℹ️ About", expanded=False):
    st.write(
        "This app loads your trained base models (each with preprocessing + log-target transform via "
        "`TransformedTargetRegressor`) and a RidgeCV stacker trained on OOF predictions. "
        "Enter PLZ, number of rooms, and living area to get an estimated price."
    )

try:
    trained_models, meta_model, model_names, features = load_artifacts()
except Exception as e:
    st.error(str(e))
    st.stop()

# Default sensible values (adjust as you like)
col1, col2 = st.columns(2)
with col1:
    plz = st.text_input("PLZ (Postal Code)", value="80797", help="5-digit German postal code (string).")
with col2:
    zimmer = st.number_input("Zimmer (rooms)", min_value=0, max_value=20, value=3, step=1)

flaeche = st.number_input("Fläche (m²)", min_value=5.0, max_value=1000.0, value=75.0, step=1.0)

# Basic validation
valid_plz = plz.strip() != ""
if st.button("Predict price per qm", type="primary", disabled=not valid_plz):
    try:
        if not valid_plz:
            st.warning("Please provide a PLZ.")
            st.stop()

        # Build model-ready input
        input_df = build_input_df(plz, zimmer, flaeche, features_order=features)

        # Predict
        with st.spinner("Scoring models…"):
            final_pred, per_model = predict_stacked(input_df, trained_models, meta_model, model_names)

        st.success("Prediction complete!")
        st.metric("Estimated price", format_eur(final_pred))

        with st.expander("See individual model predictions"):
            # Show a small table of per-model predictions
            df_models = (
                pd.DataFrame({"Model": list(per_model.keys()), "Prediction": list(per_model.values())})
                .sort_values("Prediction", ascending=False)
                .reset_index(drop=True)
            )
            df_models["Prediction (EUR)"] = df_models["Prediction"].apply(format_eur)
            st.dataframe(df_models[["Model", "Prediction (EUR)"]], use_container_width=True, hide_index=True)

        with st.expander("Request details (debug)"):
            st.json(
                {
                    "input": {"plz": str(plz).strip(), "zimmer": int(zimmer), "flaeche": float(flaeche)},
                    "features_order": features,
                    "model_names_order": model_names,
                }
            )

    except Exception as e:
        st.error(f"Prediction failed: {e}")

st.divider()
st.caption(
    "Tip: Ensure 'trained_models.pkl', 'meta_model.pkl', and 'model_names.json' are in the same folder."
)
