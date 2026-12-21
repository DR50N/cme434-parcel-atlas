# Spatial validation in Karabük

The private study located 297 of 303 advertisements inside the study mask. The exploratory model used 184 single-title observations. None of those rows, their coordinates, labels or private maps is included here.

| Method | Spatial R² | RMSE (TL/m²) | MAE (TL/m²) |
|---|---:|---:|---:|
| Training mean | -0.041 | 4317 | 2287 |
| Random forest | 0.314 | 3504 | 1656 |
| XGBoost | 0.415 | 3236 | 1594 |
| LightGBM | 0.493 | 3012 | 1561 |
| Log Ridge | 0.757 | 2088 | 1090 |
| Nested selection | 0.740 | 2159 | 1088 |

R06 retains the classroom Sentinel-2 neighbourhoods and replaces the original course terrain with Copernicus GLO-30. The course raster lacks a documented observation date and vertical datum. The same 184 observations and five spatial folds gave Log Ridge RMSE 2,007.53 under the original terrain and 2,087.70 TL/m² under GLO-30. We chose the latter for documented provenance despite the higher error. The public grid also uses open optical inputs and a different boundary. See [geographic sources](SOURCES.md).

The five outer folds held out entire 8 km blocks. The nested result evaluates the choice among four families using three inner folds. These are provisional asking prices. Remaining spatial dependence and weak coverage prevent reliable appraisal. A public simulation cannot reproduce private field scores.

## Reproduce the method

Use Python 3.12 from the repository root with the root requirements installed. Run these commands in a clean working copy. Choose a fresh output directory for every run.

```sh
python -m tools.study --output outputs/comparison
```

The offline runner joins local layers, tunes four families, scores spatially held-out blocks, checks additive explanations, and writes point files, GeoTIFFs, SHAP values, tuning results, predictions, Moran statistics and validation tables. The runner generates 420 examples in memory. With the locked environment, Log Ridge achieved synthetic R² 0.764813 and RMSE 588.78 TL/m². These describe the generator only. Public layers and their licences are documented in [SOURCES.md](SOURCES.md).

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

## Reproduce the released model without private rows

Install the smaller field requirements and run `python -m field.reproduce` in the repository root. The script loads the public raster feature grid, checks the R06 median and exercises update, block validation and evaluation-only inputs. It recomputes pooled metrics from [aggregate totals](../field/validation.json). For n observations, RMSE = sqrt(SSE/n), MAE = SAE/n and R² = 1 − SSE/SST, where SSE and SAE sum squared and absolute errors respectively and SST sums squared deviations of observed rates from their mean. This checks arithmetic, not the underlying observations. The separate synthetic run rebuilds all four families from scratch. Only the restricted package supports refitting the original observations.
