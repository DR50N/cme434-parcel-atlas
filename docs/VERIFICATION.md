# Validation record · Karabük open geography

The reference run uses the 19 December OSM province boundary and the GLO-30 surface, replacing layers whose redistribution could not be established. The analysis origin moved 640 m west and 160 m north to cover the complete OSM shape and neighbourhood margin. The private classroom snapshot is separate. Its sample sites, simulation, fold counts and model scores cannot be interchanged with these results.

## Numerical checks

The seed-434 generator produced 420 observations with fictitious dates and prices. Five spatial test folds hold out 49 occupied 8 km blocks. The 1 km stress test excludes nearby training points from both tuning and testing. Errors below are TL/m² and use predictions made without training on the tested block.

| Method | Pooled R² | RMSE | RMSE with 1 km exclusion |
|---|---:|---:|---:|
| Training mean | −0.022 | 1,227.43 | 1,233.66 |
| Random Forest | 0.598 | 770.19 | 804.98 |
| LightGBM | 0.730 | 630.98 | 673.42 |
| XGBoost | 0.743 | 615.88 | 645.63 |
| Nested family selection | 0.736 | 624.27 | 650.48 |

XGBoost had the lowest pooled error among the three families. The nested selection row accounts for the choice of model inside training folds. Global Moran's I was 0.4434 for generated asking rates and 0.0740 for held-out residuals. Their permutation p values were 0.001 and 0.003 respectively, with eight neighbours and 999 permutations. Residual dependence persists. The price LISA map retains 34 high–high and one low–high observation after adjustment for multiple testing at 5%.

The index has a median of 100 over 157,631 interior grid centres, using a reference rate of 1,852.80 TL/m². 103,695 cells (65.8%) carry a support flag. Unflagged cells also have uncertainty. Neither the metrics nor the ±15% decision band quantify the accuracy of a market appraisal.

## Local software checks

The Windows CPython 3.12 suite passed 142 checks. It verifies coordinates, GeoTIFF alignment, feature extraction, spatial splitting, SHAP reconstruction, refitting, upload rejection, downloads, scenario results and session isolation. Two executable notebooks repeat numerical checks. Eight map plates were rendered from the baseline.

The release rehearsal started with the 92 files from the original Git snapshot. A fresh run used the 18 pinned application dependencies. All 15 CSV tables matched the prior open run byte for byte. The saved metrics matched after excluding the UTC run time. The updated server was tested with the generated data. Invalid uploads no longer reserve update slots. The hosted configuration rejects private mode and requires session cookies for validation.

The browser results below describe the earlier preview. The release rehearsal used in-process HTTP tests without operating a browser. Image builds, public HTTPS sessions and hosted browser checks require independent verification.

The four browser scripts run against the local synthetic server with a disposable Chromium profile. They take the browser executable, an existing axe-core JavaScript file, a screenshot directory and the local port as arguments. Together they perform 240 assertions and 46 targeted accessibility scans covering desktop and phone sizes, zoom up to 19, 3D selection and recovery, two independent sessions, validation, retraining and restoration. No violations were detected in those scans. Manual assistive technology testing, physical phones and hosted Linux operation remain separate checks.
