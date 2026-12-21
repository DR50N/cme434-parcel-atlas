# Parcel Atlas field inference

The R05 Log Ridge model was fitted on 184 screened Karabük asking prices. It uses a single-title profile. The public service supports Konut, Tarla and Diğer. Commercial zoning had only three examples and is excluded. The model contains no address book, training rows, listing IDs, seller details, URLs or parcel polygons.

## Run from the repository root

Use Python 3.12 in a clean virtual environment.

```sh
python -m pip install -r field/requirements.txt
python -m unittest field.test_public field.test_lab
python -m field.server
```

Open http://127.0.0.1:8462/ locally. On Render use the Python runtime, the install command above and the same server command. The server reads PORT. The health endpoint is /health. There are no runtime map or data API calls.

## Interpretation

The numerical export combines the fitted standardization and regression coefficients. For each input, apply log1p only to the listed variables, multiply by its weight and add the intercept and zoning effect. Apply expm1 and a minimum of 1 TL/m². The original private fit used alpha 15. The export matched predictions across all 181 supported training profiles and the public grid using identical inputs.

The public 160 m grid uses the existing open layers described in [the source notes](../docs/SOURCES.md). At 152,395 shared centres the median absolute relative difference from the private reference map was 5.1% and the 90th percentile was 14.5%. The original nested spatial R² of 0.770 and RMSE of 2,029 TL/m² describe validation with private inputs. They do not establish accuracy for this public grid. Coarse coverage uses 10 km blocks with at least five observations and water and terrain checks. It never returns distances to private samples.

## Model updates and privacy

The private register never enters this application. The 72 generated offers and the 36 synthetic benchmark cases occupy disjoint public cells. A seeded generator chooses supported cells and perturbs R05 totals. These examples illustrate interaction and cannot establish accuracy against real sales. The initial R05 model is unchanged.

Upload hypothetical labels, access measurements or both. Each update starts from R05. Features replace distances at the selected cells. The server refits all 26 coefficients and the intercept using uploaded labels or, for feature-only edits, the 72 generated offers. Private training rows remain offline. The objective minimizes squared error in log(1 + TL/m²) plus 15 times the squared change from R05 in standardized coordinates, including the intercept at the reference profile. Scaling uses public grid variation and fixed attribute scales. The server recomputes rates, medians, indices and rankings. The grid filter hides cells outside the selected rate range on both maps. The site panel retains a Konut reference index.

Every update uses a separate 36-case synthetic benchmark. For uploads spanning at least three 8 km blocks, sorted blocks rotate through up to five folds. Each label is predicted once without training on its block. The before score uses original R05 inputs and the after score includes any supplied access changes. R² is undefined for constant rates. Model IDs include the software version and a digest of the uploaded text. Dates use UTC. The example templates slightly increase held-out RMSE, from 194.5641 to 194.6617 TL/m². Neither comparison measures sale-price accuracy.

No accounts or persistent training storage are needed. The tab resends its update for each calculation. Restore or reload to clear it. Never send private records. For CSV use the exact template headers. GeoJSON uses Point features in WGS84 longitude and latitude with the remaining fields as properties. Do not add identification or contact fields.

The original simulation remains separate for full model rebuilds. Guidance only. This is not an official appraisal by a licensed valuation expert.
