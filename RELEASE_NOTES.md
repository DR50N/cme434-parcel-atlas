# Parcel Atlas 1.4.1

The 2D map and PNG now carry a dynamic WGS84 or UTM coordinate frame. The R06 model and update algorithm are unchanged from 1.4.0.

R06 adopts Copernicus GLO-30 terrain with documented observation period and vertical datum. The public app combines aggregate training statistics with uploaded examples, accepts separate evaluation labels and exports accuracy scores. An offline reproduction command checks the public model and recomputes study metrics from error totals. All example offers are generated. Real records remain private.

[Open the service](https://cme434-parcel-atlas.onrender.com/) · [Reproduction guide](docs/STUDY.md)

# Parcel Atlas 1.3.0

Refit the public Log Ridge coefficients and intercept with a penalty toward R05. Compare held-out blocks for hypothetical uploads and view the separate synthetic benchmark at higher precision. Filter both maps by predicted price range while retaining the full-zone median. Temporary model IDs include the release version. The underlying field fit is unchanged. The release contains no private listing records.

[Hosted application](https://cme434-parcel-atlas.onrender.com/) · [Methods](field/README.md)

# Parcel Atlas 1.2.0

Parcel Atlas 1.2.0 uses an R05 Log Ridge model trained on 184 screened asking prices in Karabük. The public service combines open geography with synthetic offers, location and price comparisons, scenario testing, temporary ridge updates and exports. The offline research workflow compares four models using spatial cross-validation. Private listings are excluded.

[Open the service](https://cme434-parcel-atlas.onrender.com/) · [Replication guide](docs/STUDY.md)

# Parcel Atlas 1.1.0

Parcel Atlas 1.1.0 serves a Log Ridge model fitted to 184 provisionally screened Karabük asking prices. The public map uses open geographic inputs at 160 m resolution. Private observations are excluded. The separate simulation supports retraining with generated offers. Research use only. Public grid accuracy has not been independently established.

[Live application](https://cme434-parcel-atlas.onrender.com/) · [Model limitations and installation](field/README.md)

# Parcel Atlas for Karabük · Simulation edition 1.0.0

This academic software demonstrates GIS and machine learning methods for land valuation in Karabük Province, Türkiye. All 420 example offers, their dates and prices are generated. The geographic data come from documented public sources. No verified advertisements or private field records are distributed.

## Explore the application

Compare a selected offer with a prediction from a model trained outside its spatial block. Search by area, budget and zoning. Inspect the ±15% buyer rule, change the floor area ratio and switch between the 2D map and terrain. The price index uses a provincial reference median of 100. A 160 m grid cell represents a hypothetical reference lot. Zooming cannot resolve parcel boundaries or the value of a specific property.

## Reproduce the analysis

The open geography uses an OpenStreetMap boundary and Copernicus GLO-30 elevation. The workflow generates 25 predictors and compares Random Forest, XGBoost and LightGBM using five spatial folds over 49 occupied blocks. The reference XGBoost run produced a pooled R² of 0.743 and a root mean squared error of 615.88 TL/m² on generated examples. These metrics describe the simulation only. Across 157,631 cell centres, 103,695 have limited support. The classroom Earth Engine comparison uses a different grid.

The Python backend works with stored geographic layers. Demo CSV and GeoJSON inputs exercise validation, retraining, version comparison, map regeneration and exports. Never upload real listings or private data. Use the project README for reproducible commands, the source register for data terms and the verification record for limitations.

## Scope

AI assistance supported engineering, documentation and software checks. No assisted lead was admitted to this simulation. The manual collection requirement remains open. This software provides educational guidance only. It is not an official appraisal by a licensed valuation expert.
