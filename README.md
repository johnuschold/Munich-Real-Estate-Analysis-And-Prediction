# Munich Real Estate Scraping, Analysis & Two-Stage Price Prediction

## 📌 Project Overview
This repository contains a **full end-to-end pipeline** for collecting, cleaning, analyzing, and modeling real estate data for the Munich area.  
It starts with robust web scraping, performs preprocessing & exploratory data analysis (EDA), and builds **machine learning models** — including a **two-stage “macro + micro residual” prediction system** for price-per-square-meter.

---

## 🗂️ Repository Structure

```plaintext
.
├── 01-scraper.py                                  # Scrapes overview listing data from ImmobilienScout24
├── 01-address-scraper.py                          # Enriches records with full addresses from detail pages
├── 02-data-preprocessing.ipynb                    # Data cleaning & feature preparation
├── 03-EDA-Dataset-Basic.ipynb                     # Exploratory Data Analysis
├── 03-EDA-Dataset_Fine.ipynb                      # Exploratory Data Analysis
├── 04_macro_model.ipynb                           # Macro model for predicting price per m²
├── 05_ensemble_tests.ipynb                        # Quick ensemble experiments
├── 06_micro_residual_model.ipynb                  # Two-stage macro + micro residual model (**detailed below**)
└── data/                                          # Data files (scraped CSVs, processed datasets)
```

---

## ⚙️ Pipeline Stages

### 1️⃣ Basic Scraping — `01-scraper.py`
- **Scrapes** Munich apartment listings from [immobilienscout24.de](https://www.immobilienscout24.de).
- Uses **Selenium** (anti-bot measures) and/or `requests` + BeautifulSoup.
- Extracts key fields: `adresse`, `preis`, `flaeche`, `zimmer`, `plz`, listing `link`.
- Outputs: `munich_real_estate.csv`.

### 2️⃣ Detailed Scraping — `01-address-scraper.py`
- **Reads** `munich_real_estate.csv`.
- For rows missing an address, visits the **detail page** and scrapes full street + PLZ.
- Runs in headless Chrome with anti-automation flags.
- Updates CSV in-place after each row.

### 3️⃣ Preprocessing — `02-data-preprocessing.ipynb`
- Cleans scraped dataset:
  - Fixes numeric formats (prices, m²).
  - Extracts structured fields from addresses.
  - Handles missing values.
- Outputs a clean dataset for EDA/modeling.

### 4️⃣ Exploratory Data Analysis — `03-EDA-Dataset-Basic.ipynb` & `03-EDA-Dataset_Fine.ipynb` (EDA section)
- Visualizes price/m² distributions, room & area histograms.
- Correlation analysis.
- PLZ- and neighborhood-level aggregations.

### 5️⃣ Macro Modeling — `05_macro_model.ipynb`
- Trains **macro-level model** (large dataset) to predict **price per m²**.
- Models tested: XGBoost, LightGBM, CatBoost, HistGradientBoosting, Random Forest, ElasticNet, SVR.
- Includes hyperparameter tuning and evaluation.

### 6️⃣ Ensemble Experiments — `06_ensemble_tests.ipynb`
- Tests stacking/bagging/boosting ensembles.
- Compares results to single macro models.

---

## 7️⃣ **Two-Stage Residual Modeling** — `07_micro_residual_model.ipynb`

### 🎯 Purpose
Enhance predictions for a **smaller, richer dataset** by:
1. Using the **macro model**’s predictions as a baseline (`macro_pred`).
2. Training a **micro model** on the **residual** (`actual - macro_pred`).
3. Producing final predictions as **`macro_pred + micro_pred`**.

### 📥 Inputs
- Detailed dataset: `../data/Immoscout_detailed.csv`
- Macro model artifacts:
  - `../models/trained_models.pkl`
  - `../models/oof_data.pkl`
  - `../models/model_names.json`
  - `meta_model.pkl`

### 🏗 Workflow
1. **Load macro model(s)** & optionally OOF predictions for leakage-safe residual computation.
2. **Feature engineering**:
   - Distance transformations for all `*_dist` columns (caps, logs, proximity flags).
   - Retain only numeric “restricted micro features”:
     - `flaeche`, `zimmer`, `longitude`, `latitude`, `amenity_score`, `transport_score`, all `*_dist` features.
     - Excludes target, `macro_pred`, and other leaky variables.
3. **Residual target creation**:
   ```python
   micro_target = actual_preis_pro_qm - macro_pred
   ```
4. **Model training & tuning**:
   - Split into train/test (and inner validation for tuning).
   - Supported micro models: CatBoostRegressor, LGBMRegressor, XGBRegressor, HistGradientBoostingRegressor, RandomForestRegressor, ElasticNet, SVR.
   - **Optuna** hyperparameter search with MAE minimization.
5. **Evaluation**:
   - Reports:
     - Macro-only MAE
     - Micro residual R² and MAE
     - Final MAE (macro + micro)
6. **Save artifacts**:
   - `micro_model.pkl` — trained residual model
   - `micro_metadata.json` — keys, features, target/metric info

### 📊 Example Output Metrics
```text
=== Two-Stage Pricing (Restricted Features) — Test Metrics ===
Macro model key:                          xgb
Micro model key:                          cat
Test MAE (macro → preis_pro_qm):           820.45
Test R^2 (micro_pred → micro_target):      0.4721
Test MAE (macro + micro → preis_pro_qm):   725.38
```

## Additional: Simple Tableau Dashboard
<img width="1686" height="908" alt="image" src="https://github.com/user-attachments/assets/1ab0f132-0370-42fe-9c53-542e7571c268" />



