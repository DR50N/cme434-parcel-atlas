# Parcel Atlas field inference

The R06 Log Ridge model was fitted on 184 screened Karabük asking prices. It uses a single-title profile. The public service supports Konut, Tarla and Diğer. Commercial zoning had only three examples and is excluded. The model contains no address book, training rows, listing IDs, seller details, URLs or parcel polygons.

## Run from the repository root

Use Python 3.12 in a clean virtual environment.

```sh
python -m pip install -r field/requirements.txt
python -m unittest field.test_public field.test_lab
python -m field.server
```

Open http://127.0.0.1:8462/ locally. On Render use the Python runtime, the install command above and the same server command. The server reads PORT. The health endpoint is /health. There are no runtime map or data API calls.

## Interpretation

The private R06 study combines classroom GEE neighbourhood means with documented Copernicus GLO-30 terrain. The open 160 m grid uses the [published layers](../docs/SOURCES.md). At 152,395 shared centres, the median absolute relative difference between reference maps was 0.82% and the 90th percentile was 2.52%. The private nested spatial R² of 0.740 and RMSE of 2,159 TL/m² describe the original observations. Public inference uses the nearest supported grid cell. Coarse coverage uses 10 km blocks with at least five observations and water and terrain checks.

## Model updates and privacy

The service uses 72 generated offers, 36 separate benchmark sites, 12 example updates and 12 separate evaluation sites. A seeded generator perturbs model totals. Use hypothetical data only. Both the hosting provider and the backend receive uploaded inputs. The tab resends the update for each calculation. Restore or reload to clear it. CSV headers must match the templates. GeoJSON uses WGS84 Point features in longitude, latitude order. Do not add identifiers or contact fields.

R06 uses log(1 + TL/m²), a log transform for area and access distances and a ridge penalty of 15. The public model stores coefficients and aggregated predictor statistics, with no individual training rows or response vector. Standardization, missing-value handling and unsupported categorical coefficients remain fixed. The intercept and 26 supported slopes are refitted. For the original standardized design X, the exported slope block is XᵀX + 15I. The original intercept has weight 184 and no penalty. With new rows Z including an intercept and log residuals r relative to R06, solve (blockdiag(184, XᵀX + 15I) + ZᵀZ) Δ = Zᵀr. Add the increment to the fitted model. This is the joint fixed-preprocessing least-squares solution because the original optimum has zero gradient. A private direct fit agreed for batches of 1, 5, 12 and 72 rows. Feature-only edits use 72 generated labels. The application recomputes surfaces, zone medians, indices and rankings. No private row can be edited online.

Upload labels across at least three 8 km blocks for up to five spatial folds. Each new label is scored once with its block held out from the update. The original fit stays fixed and may contain observations from the same region. Feature edits are applied to the after scores. For a separate final-fit test, provide an evaluation file using the listing schema. Evaluation rows must avoid update cells, edited cells, reserved benchmark cells and within-file repeats. Evaluation data never affect training, model ID, maps or rankings. Different cells can still be geographically close. R² is undefined for constant rates. Dates use UTC.

With all templates, block RMSE changes from 213.0205 to 209.2196 and the separate evaluation RMSE from 340.2396 to 341.7985 TL/m². The two directions differ. Neither measures market accuracy. Run `python -m field.reproduce` for an offline check. See [study methods](../docs/STUDY.md) for the four-model experiment.

Research guidance only. This is not an official appraisal by a licensed valuation expert.
