# Spatial validation in Karabük

The private study located 297 of 303 advertisements inside the study mask. The exploratory model used 184 single-title observations. None of those rows, their coordinates, labels or private maps is included here.

| Method | Spatial R² | RMSE (TL/m²) | MAE (TL/m²) |
|---|---:|---:|---:|
| Training mean | -0.041 | 4317 | 2287 |
| Random forest | 0.323 | 3483 | 1657 |
| XGBoost | 0.397 | 3285 | 1635 |
| LightGBM | 0.486 | 3034 | 1606 |
| Log Ridge | 0.775 | 2008 | 1063 |
| Nested selection | 0.770 | 2029 | 1053 |

The five outer folds held out entire 8 km blocks. The nested result evaluates the choice among four families using three inner folds. These are provisional asking prices. Remaining spatial dependence and weak coverage prevent reliable appraisal. A public simulation cannot reproduce private field scores.

## Reproduce the method

Use Python 3.12 from the repository root with the root requirements installed. Run these commands in a clean working copy. Choose a fresh output directory for every run.

```sh
python -m tools.make_demo
python -m tools.study --output outputs/comparison
```

The offline runner joins local layers, tunes four families, scores spatially held-out blocks, checks additive explanations, and writes point files, GeoTIFFs, SHAP values, tuning results, predictions, Moran statistics and validation tables. The generated run uses 420 examples. Public layers and their licences are documented in [SOURCES.md](SOURCES.md).

## Independent local field run

Raw ads and the private course layers are excluded. To repeat the procedure with data you are authorized to use, manually collect public asking prices over a short recorded period. Keep references in a separate restricted register. Check cadastral matches, area, property type, title and sale scope. Flag unusual prices for manual review before model fitting. Use one verified whole-property interest per site. Transform projected UTM 36N parcel centroids to WGS84. Retain missing planning values as blanks. The input CSV must use exactly these columns.

```text
ilan_tarihi,longitude,latitude,imar_durumu,area_m2,fiyat_tl,emsal,gabari_m,tapu_durumu
```

Dates are ISO YYYY-MM-DD. Use total asking TL, square metres, dimensionless floor ratio and metres of permitted height. Use zoning and deed categories from atlas/config.py. Keep local inputs and output folders outside Git. Pass a compatible locally authorized layer folder with --layers to substitute the course geography.

```sh
python -m tools.study --screened ../restricted/screened.csv --output ../restricted/evaluation
```

The target is total asking price divided by advertised area. Missing-value handling and scaling use training folds. The study excludes 113 located offers pending review and six unresolved locations. The reported cohort is provisional. Reproducing exact field numbers requires the original screened rows and matching classroom layers. Do not publish either. The public service applies exported coefficients to an alternative open grid.
