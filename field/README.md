# Parcel Atlas field inference

The R05 Log Ridge model was fitted on 184 screened Karabük asking prices. It uses a single-title profile. The public service supports Konut, Tarla and Diğer. Commercial zoning had only three examples and is excluded. The model contains no address book, training rows, listing IDs, seller details, URLs or parcel polygons.

## Run from the repository root

Use Python 3.12 in a clean virtual environment.

```sh
python -m pip install -r field/requirements.txt
python -m unittest field.test_public
python -m field.server
```

Open http://127.0.0.1:8462/ locally. On Render use the Python runtime, the install command above and the same server command. The server reads PORT. The health endpoint is /health. There are no runtime map or data API calls.

## Interpretation

The numerical export combines the fitted standardization and regression coefficients. For each input, apply log1p only to the listed variables, multiply by its weight and add the intercept and zoning effect. Apply expm1 and a minimum of 1 TL/m². The original private fit used alpha 15. The export matched predictions across all 181 supported training profiles and the public grid using identical inputs.

The public 160 m grid uses the existing open layers described in [the source notes](../docs/SOURCES.md). At 152,395 shared centres the median absolute relative difference from the private reference map was 5.1% and the 90th percentile was 14.5%. The original nested spatial R² of 0.770 and RMSE of 2,029 TL/m² describe validation with private inputs. They do not establish accuracy for this public grid. Coarse coverage uses 10 km blocks with at least five observations and water and terrain checks. It never returns distances to private samples.

Only the fixed model and public grid are served. The original simulation remains separate for upload and retraining exercises. Do not upload private listing evidence. The public package cannot reconstruct the training register.

Guidance only. This is not an official appraisal by a licensed valuation expert.
