# Parcel Atlas · Analytical data dictionary

**CME434 · Karabük Province, Türkiye**
**S01 contains 420 simulated asking prices and zero verified advertisements.** The 25 predictors combine five hypothetical parcel attributes with 20 measurements from real geographic layers. A price is a rate in Turkish lira per square metre of land unless marked as a total. These files cannot establish transaction prices, ownership, development rights or parcel boundaries.

[Source dates and processing](docs/SOURCES.md) · [Course requirements](docs/COURSE_ALIGNMENT.md) · [Map and terrain display](docs/INTERFACE.md) · [Disclosure rules](docs/RELEASE.md)

## 1 · Locate the right record

Paths below are relative to the run folder, normally outputs/simulation (`outputs/simulation/`). A listing is a point at a supplied position. The coordinate can be approximate. Each row represents an offer, with one sample per accepted location. A grid cell represents a different question about a fixed parcel profile.

| Product | Row or feature | How to use it |
|---|---|---|
| `model_input.csv` | One accepted input with derived target, location and features | Reconstruct a run. The estimator receives only the fields in section 3. |
| `regression_dataset.csv` | Identifier, geographic and projected coordinates, target and all 25 predictors | Fit a spatial model. A private batch includes `ilan_no`. Simulations have no ad numbers. |
| `value_points.csv`, `value_points.gpkg`, `value_points.shp`, `value_points.geojson` | All input fields plus held-out results, diagnostics and preference score | Join by `sample_id` within one run. Use the GeoPackage for full field names. |
| `out_of_fold.csv`, `fold_scores.csv`, `model_comparison.csv`, `tuning.csv` | One listing, one fold and method, one method, or one candidate per partition | Audit isolation, tuning and performance in section 5. |
| `shap_values.csv` | One full-model explanation per point | Names match predictors, but the numbers are **signed effects in TL/m²**. |
| `valuation.tif`, `price_index.tif` | One reference estimate per valid grid centre | Use the metre grid and the NoData mask in section 7. |
| `course/` | Spatial summaries, time bins and sensitivity tests | See section 6. |
| `private_appendix_NEVER_PUBLISH.csv` | Private batch only | Links `sample_id` with `ilan_no`, `url`, `ilan_tarihi`, `collected_on`, `location_method` and `accuracy_m`. No such appendix exists for S01. |

Use UTF-8 and decimal points in CSV. Blank optional values mean unknown. Calculations use unrounded values. The application rounds labels for readability. An empty block has zero observations and no fold or price statistic. Never treat an absent observation as a zero price.

## 2 · Provenance, input and location

**Source convention.** A listing field comes from the approved manual register for private work. In S01 the [generator](tools/make_demo.py) creates the equivalent non-identifying data with seed 434. The geographic inputs come from the dated [layer manifest](data/layers/sources.json). An **external correction** below means a matched point update explicitly staged in Data lab.

| Field | Unit or type | Meaning and source |
|---|---|---|
| `sample_id` | Text, run-local | Sequential identifier assigned by the pipeline, such as S0310. S denotes simulation and P denotes private work. The number depends on input order. |
| `data_mode`, `mode` | Text | Run origin, `simulation` or `private`. The application adds `data_mode` and `version` to its listing CSV. |
| `version`, `version_no` | Text, integer | Batch or session identifier and counter. Versions can repeat between sessions, so retain the run timestamp and file checksums. |
| `ilan_no` | Private text | Original ad code, 2–40 characters. Preserve leading zeros. |
| `ilan_tarihi` | YYYY-MM-DD | Ad date. S01 generated dates span 15 October to 5 December 2026. |
| `collected_on` | Private date | Date the person recorded the ad. It must be on or after the ad date. |
| `url` | Private text | Canonical public listing reference. No login details, query or fragment. |
| `kimden` | Private category | Seller class from the ad. Use Sahibinden, Emlak ofisi, İnşaat firması, Banka, Diğer or Belirtilmemiş. Never enter a name or telephone number. |
| `location_method` | Private category | `map_pin`, `parcel_centroid` or `gnss`. Use the actual observation method. |
| `accuracy_m` | Private metres, optional | Source-supported positional uncertainty from 0 to 10,000. Leave blank if unavailable. |
| `longitude`, `latitude` | Decimal degrees east, north | WGS 84 (EPSG:4326) observation. GeoJSON Point arrays use longitude first. CSV fields are named, including when the regression table lists latitude first. |
| `x`, `y` | Metres east, north | WGS 84 / UTM zone 36N (EPSG:32636), transformed with longitude first. Used for spatial operations and validation blocks. |
| `geometry` | GIS geometry | Listing point in EPSG:32636 in GeoPackage and Shapefile, EPSG:4326 in GeoJSON. The block layer uses clipped polygons in EPSG:32636. |
| `fiyat_tl` | Total TL | Asking price, 1 to 10¹² TL. Never pass the price to the estimator. |
| `unit_tl_m2` | TL/m² | Regression target computed as `fiyat_tl / area_m2`. Example S0310 gives 558,000 / 275 = 2,029.09 TL/m². |
| `feature_source` | Text | `local` for the stored geographic stack, otherwise the correction's `method`. |
| `feature_date` | Date | For `local` this is the Sentinel observation date only. For a correction it is `observed_on`. Other source dates remain distinct. |
| `dem_edge` | Boolean | True when the nearest 80 m terrain coverage cell lacks original DEM support. A single indicator cannot describe every neighbour used in a derivative. |
| `observed_on`, `method` | Date, category | Date and source of an external correction. Use `field`, `gee`, `gis` or `simulation`. Private mode rejects `simulation`. |

### Accepted transfers

- The simulation label template contains `ilan_tarihi`, `longitude`, `latitude`, `imar_durumu`, `area_m2`, `fiyat_tl`, `emsal`, `gabari_m` and `tapu_durumu`. The private version adds the six private fields in the table. Real observations belong only in a private run.
- Feature corrections contain `longitude`, `latitude`, `observed_on`, `method` and all 20 fields from sections 3b and 3c. A match must be within 0.5 m of an existing listing. A correction replaces those 20 values at the matched point. The base raster, network and terrain coverage indicator remain unchanged. Any wider change in predictions comes from refitting.
- GeoJSON requires a FeatureCollection of 2D Points. Use geometry for the coordinate pair and the other fields in properties. CSV accepts comma or semicolon delimiters. Both formats reject duplicate or unexpected field names. App limits are 500 rows per file, 3,000,000 bytes and 2,000 total listings per session after an addition. Batch import accepts up to 10,000 rows within the same byte limit.
- The application CSV is an allowed subset of the point attributes, with mode and version. Its private-run coordinates and prices still require restricted handling. The server reads the active cohort for export. Filtering the display does not create a new training subset.

## 3 · Predictors

### 3a · Five attributes from the listing

| Field | Unit or type | Definition and constraints |
|---|---|---|
| `area_m2` | m² of land | Enter 1–10,000,000. Use the area corresponding to the total ask. |
| `imar_durumu` | Category | Stated zoning. Konut, Ticaret, Sanayi, Turizm, Tarla, Diğer or Belirtilmemiş. A recognised code alone cannot establish the ad's eligibility. |
| `emsal` | Ratio | Stated KAKS, permitted floor area divided by land area. Range 0–20. Unknown is blank. |
| `gabari_m` | m | Stated height limit from 0 to 1,000 m. A storey count alone does not supply metres. Unknown is blank. |
| `tapu_durumu` | Category | Stated deed status. Müstakil, Hisseli, Kat irtifakı, Kat mülkiyeti, Diğer or Belirtilmemiş. |

The 38-column training matrix holds 23 numeric variables, two missing-value indicators for planning limits, seven zoning indicators and six deed indicators. Each indicator is 0 or 1. Training-partition medians fill missing numbers. If an entire partition lacks a field, the implementation uses zero with the missing flag set. This is a calculation convention. It grants no planning entitlement. See [encoding and estimation](atlas/model.py).

### 3b · Eleven sampled raster variables

Names follow the band order in `data/layers/features.tif`. The raster stores signed integers. Divide by the indicated factor **once** to obtain physical or index units. CSV values are already decoded. The five spectral indices and three fractions use 120 m neighbourhoods on a 40 m grid followed by aggregation to 80 m. Point extraction uses bilinear sampling. Read [the sequence and masks](docs/SOURCES.md) before attempting a direct comparison with a satellite pixel.

| Band and field | Unit | Divisor | Measurement and source |
|---|---|---:|---|
| 1 `ndvi` | Index −1 to 1 | 10,000 | Vegetation contrast, Sentinel-2A B08 vs B04, 9 Sep 2026. |
| 2 `ndbi` | Index −1 to 1 | 10,000 | Built-surface signal, B11 vs B08, same acquisition. Bare ground may also score high. |
| 3 `mndwi` | Index −1 to 1 | 10,000 | Open-water signal, B03 vs B11, same acquisition. |
| 4 `nbr` | Index −1 to 1 | 10,000 | Near-infrared vs shortwave infrared B08 and B12, same acquisition. One date cannot establish fire damage. |
| 5 `bsi` | Index −1 to 1 | 10,000 | Bare-soil contrast, B11 + B04 vs B08 + B02, same acquisition. |
| 6 `built_share` | Fraction 0–1 | 10,000 | ESA WorldCover 2021 v200, class 50 built-up. |
| 7 `tree_share` | Fraction 0–1 | 10,000 | Same map, class 10 tree cover. |
| 8 `water_share` | Fraction 0–1 | 10,000 | Same map, class 80 permanent water. Shares omit other classes. Their sum can be less than one. |
| 9 `elevation_m` | m | 10 | Copernicus GLO-30 DSM, EGM2008, resampled to 80 m. Correction range −100 to 4,000 m. |
| 10 `slope_deg` | Degrees | 100 | Terrain gradient angle from the resampled DEM, 0–90°. |
| 11 `relief_m` | m | 10 | Maximum minus minimum across a 5 × 5 window of 80 m cells. Correction range 0–4,000 m. |

### 3c · Nine distances to OpenStreetMap features

The [20 December 2026 analytical snapshot](data/layers/sources.json) includes surrounding features to reduce border bias. All nine distances are planar metres from a point to the nearest matching **geometry** in `access.gpkg`. A point inside an amenity polygon has distance zero. Travel time, routing, opening times and capacity are unmeasured. Corrections accept 0–200,000 m per field.

| Field | Nearest target | Eligible source features |
|---|---|---|
| `centre_m` | Karabük centre | Unique named Karabük city or town point. |
| `town_m` | Urban centre | Any mapped city or town in the source window. |
| `road_m` | Main road | Motorway, trunk, primary, secondary or tertiary way. |
| `transit_m` | Public transport | Bus station or stop, rail station or halt. |
| `school_m` | School | School amenity node or way. |
| `hospital_m` | Hospital | Hospital amenity node or way. |
| `park_m` | Park | Park leisure node or way. |
| `river_m` | Watercourse | River or canal way. |
| `university_m` | University | University amenity node or way. |

The vector attributes `kind` (analytical class), `place` (town name if present), `road_type` (road class), `osm_type` (node or way) and `osm_id` (OSM element number) come from the tagged features. Use type and ID together. `province` is the OSM boundary label. Display simplification never feeds these distances.

## 4 · Listing results

| Field | Unit or type | Definition and origin |
|---|---|---|
| `block` | Integer ID | `floor(x / 8000) × 10000 + floor(y / 8000)`, an 8 km projected square. |
| `fold` | Integer 1–5 | Grouped outer test split containing that block. All points in the same block share a fold. |
| `oof_tl_m2` | TL/m² | Selected family's prediction from an outer fit excluding this fold. Family comparison itself uses all outer predictions. Use nested selection to assess the full selection procedure. |
| `fitted_tl_m2` | TL/m² | Model fitted on all records, including the current one. This is the scenario reference for a matching profile. |
| `residual_tl_m2` | TL/m² | `unit_tl_m2 − oof_tl_m2`. Positive means the ask exceeds the held-out estimate. |
| `gap_pct` | % | `100 × (unit_tl_m2 / oof_tl_m2 − 1)` for listings. A custom quote uses the full fit as denominator. |
| `verdict` | Decision label | Underpriced below −15%, Fair from −15% through +15%, Overpriced above +15%. This tolerance is a decision rule. |
| `lag_z` | Standardised score | Mean of eight nearest neighbours' standardised asking rates. |
| `local_i` | Unitless | Local Moran statistic. Multiply the focal standardised rate by `lag_z`. |
| `local_p` | Probability scale | Two-sided conditional permutation result, 9,999 draws and a plus-one correction. |
| `local_q` | Adjusted probability scale | Benjamini–Hochberg adjustment over all local tests. |
| `quadrant` | Category | HH, HL, LH or LL. First letter compares the focal price to the mean, second compares the lag to zero. H includes equality. |
| `lisa` | Category | Retain `quadrant` for `local_q ≤ 0.05`. NS means the test did not meet that threshold. |
| `preference` | Points 0–100 | Weighted buyer score. A high score reflects these preferences, with no probability interpretation. |
| `rank_lo`, `rank_hi` | Ordinal ranks, 1 best | Full-cohort 5th and 95th rank percentiles rounded outward, computed from 500 weight trials. The map's visible rank follows the current filter and sort. |

**Buyer score.** Convert each cost to a benefit between zero and one. Clamp each result to that interval. Use `(30 − gap_pct) / 60` for the discount, `1 − road_m / 2500` for access and `1 − slope_deg / 25` for terrain. Multiply the weighted sum by 100 with weights 0.55, 0.30 and 0.15. Each sensitivity trial multiplies the three weights independently by uniform factors from 0.8 to 1.2 and divides by their new sum. These choices are illustrative. See [spatial tests and preference calculations](atlas/spatial.py).

## 5 · Models and explanations

| Field | Unit or type | Computation or source |
|---|---|---|
| `Random Forest`, `XGBoost`, `LightGBM` | TL/m² | Per-family estimates on each point's held-out fold. Also present in `course/buffered_predictions.csv` after the 1 km exclusion. |
| `Training mean` | TL/m² | Mean of the eligible training targets, constant for that fold. |
| `Nested selection` | TL/m² | Prediction from the family and settings selected within each outer training set. |
| `model`, `family` | Text | Method being scored or family under tuning. |
| `n_train`, `n_test` | Records | Outer training and test counts. |
| `test_blocks`, `shared_blocks` | Blocks | Count in test and count in both train and test. The latter must be zero. |
| `inner_winner` | Text | Family with the lowest inner pooled RMSE. |
| `partition` | Label | `outer_1` through `outer_5` identify the outer training split used for inner tuning. `final` is five-fold tuning using all rows for the refit. |
| `candidate` | Integer 1–3 | Configuration within the family. Blank when there is no single family-specific setting to report. |
| `r2` | Unitless | 1 minus squared-error sum divided by total target variation. Blank for an undefined fold. Negative values are possible. |
| `rmse`, `inner_rmse` | TL/m² | Square root of mean squared prediction error in the specified test or tuning partition. |
| `mae` | TL/m² | Mean absolute prediction error. |
| `fold_rmse_sd` | TL/m² | Sample standard deviation of the five outer fold RMSEs. The pooled RMSE uses point errors, not the mean of those five RMSEs. |
| `n_estimators` | Trees or boosting rounds | Number specified for the family in [candidate definitions](atlas/model.py). |
| `min_samples_leaf`, `max_features` | Samples, fraction | Random Forest minimum leaf count and fraction of available predictors considered at a split. |
| `max_depth`, `min_child_weight` | Levels, Hessian sum | XGBoost depth limit and minimum child sum of loss curvature. |
| `learning_rate` | Multiplier | Shrinkage per boosting step. |
| `num_leaves`, `min_child_samples` | Leaves, samples | LightGBM leaf limit and minimum child sample parameter. |
| `base_tl_m2`, `raw_tl_m2` | TL/m² | Full-model TreeSHAP baseline and raw prediction. Add the 25 signed effects to the baseline to reconstruct the raw output. The estimator applies a 1 TL/m² lower bound to reported predictions. |

In `shap_values.csv` each predictor column is a contribution, including any associated dummy variables and missingness flag. A positive value raises the raw estimate from its baseline. This decomposition describes the fitted model's behaviour and cannot isolate a causal effect.

## 6 · Course diagnostics and run metadata

| Field | Unit or type | File and origin |
|---|---|---|
| `week_start` | YYYY-MM-DD | Monday of the ad week. `listing_weeks.csv` and `space_time_counts.csv` count ad dates. The first and last weeks can be partial. |
| `min_date`, `max_date` | Dates | Earliest and latest ad date in the week. |
| `n` | Count | Listings in the run, week, clipped block or occupied block-week. In the `grid` object it counts valid cell centres. |
| `median_ask` | TL/m² | Median unit ask in the week or block. |
| `mean_error` | TL/m² | Mean signed held-out residual by block. |
| `km2`, `points_per_km2` | km², count/km² | Province-clipped area and `n / km2` in `report_blocks.csv` and `report_blocks.gpkg`. |
| `radius_m` | m | In `position_sensitivity.csv` this is 10, 30 or 100 m. In `buffered_check.json` it is the 1,000 m exclusion distance. |
| `bearing_from_east_deg` | Degrees | Displacement direction counterclockwise from projected east, in 45° steps. Only in-province displacements are exported. |
| `change_pct` | % | Position table uses `100 × (displaced estimate / full fit − 1)`. Buffered model scores use `100 × (buffered RMSE / original RMSE − 1)`. |

- Run metadata (`outputs/simulation/metrics.json`) includes `created_utc` (ISO time), `dates` (first and last ad date), `collection_period` (collection bounds, null in S01), `seed` (random seed), `n_blocks` (occupied count), `block_m` (side in metres), `winner`, `parameters`, `comparison` and `folds`. `abs_error_p90` is the 90th percentile of **nested-selection** absolute held-out errors in TL/m². It supplies no individual prediction interval.
- `moran`, `sensitivity` and `residual_moran` contain global statistics `I`, null `expected`, neighbour count `k`, number of `permutations` and two-sided `p`. `flags` in the run summary counts buyer labels, `lisa` counts adjusted local classes, `shap` gives mean absolute grouped effects in TL/m² and `shap_max_error` gives the largest absolute reconstruction discrepancy in TL/m².
- `geo_hash` is SHA-256 over the ordered boundary, feature raster, access GeoPackage, DEM mask and source manifest bytes. `input_digest` covers model input CSV, full point CSV and valuation GeoTIFF in that order. `model_spec.json` records `name`, `params`, ordered `numeric` fields, categorical `levels`, training `medians` and `random_state`. `booster.json` or `booster.txt` is the fitted boosting library's native format when available.
- Diagnostics (`outputs/simulation/course/diagnostics.json`) summarise `weeks`, cumulative `road_buffers` (point counts by radius in m), `proximity` (counts for the paired road and school threshold or area over 1,000 m²), `blocks` (counts and clipped areas), `position` (attempted, used and outside counts plus median, 95th and maximum absolute percentage changes), `fixed_specification` (scores by side length in m using fixed model settings) and `rank_stability` (count whose upper rank bound is ≤10 and median rank interval width).
- Buffered check (`outputs/simulation/course/buffered_check.json`) records `n_original` training points, `removed` and `retained` counts, `tested` points, `min_distance_m` between retained training and test points, `nested_rmse` in TL/m² and pooled `scores`. Buffered tuning (`outputs/simulation/course/buffered_tuning.csv`) uses the same candidate numbers as section 5. Preference sensitivity (`outputs/simulation/course/preference_sensitivity.csv`) contains the corresponding columns from sections 3 and 4, ordered by score.

## 7 · Grid and exchange details

The 160 m grid starts at 423,360 m E and 4,604,160 m N. Rows increase south and columns east. There are 550 rows and 563 columns. A cell is valid when its centre lies in the study polygon. Raster values are Float32 with NoData −9999. An in-province pin can fall in a peripheral cell whose centre is outside. In this case the app reports no reference cell.

| Band | Field | Unit and source |
|---|---|---|
| 1 | `tl_m2` | TL/m² from the full model for the reference profile at the grid centre. |
| 2 | `index100` | Unitless `100 × tl_m2 / median`. Median over valid cells of this version and zoning profile. |
| 3 | `nearest_m` | Metres to the nearest training location. |
| 4 | `outside_training_count` | Count of numeric predictors beyond fitted ranges and categories absent from training. |
| 5 | `limited_support` | 1 if distance exceeds 5 km, any training limit fails, `dem_edge` is true or `water_share` exceeds 0.5. Otherwise 0. This is a screening flag. |

**Profiles and exports.** The default profile is a 500 m² Konut lot, emsal 1.0, height limit 9.5 m and Müstakil title. The application can substitute an observed zoning class. Its three-band download uses bands 1, 2 and 5 above. `price_index.tif` holds only `index100`. The price chart's reference breaks correspond to indices 75, 90, 100, 115, 140 and 190, with equality in the higher class. The listing filter uses `100 × oof_tl_m2 / grid median`, so a listing and its background cell can occupy different classes. The complete grid supplies legend shares even after filters.

**Reading the other rasters.** `dem_valid.tif` contains `original_coverage`, 1 for original support and 0 for filled or unavailable terrain. `sentinel_rgb.tif` holds 8-bit Red, Green and Blue display channels at 40 m. `grid_features.npz` stores a named centre table (`features`, `columns`), `digest` of the analytical inputs and `step` in metres. The grid object in the metrics includes `profile`, `median`, `range` and `quantiles` (20th through 80th percentiles in 20-point steps, all TL/m²), `limited_pct` (%) and `weak_n` (cell count). See the [interface guide](docs/INTERFACE.md) for separate imagery, streets and terrain.

**Shapefile exchange.** Keep .shp, .shx, .dbf, .prj and .cpg together. The names in shapefile_fields.json (`outputs/simulation/shapefile_fields.json`) are authoritative for the matching run. A long name uses the column's one-based position and first six characters. S01 shortens `ilan_tarihi` → `c01_ilan_t`, `imar_durumu` → `c06_imar_d`, `tapu_durumu` → `c09_tapu_d`, `built_share` → `c18_built_`, `water_share` → `c20_water_`, `elevation_m` → `c21_elevat`, `university_m` → `c32_univer`, `feature_source` → `c34_featur`, `feature_date` → `c35_featur`, `fitted_tl_m2` → `c41_fitted` and `residual_tl_m2` → `c42_residu`. Private runs can shift these positions. Concatenate any ordered `url_01`, `url_02` and subsequent chunks privately using that run's alias file.
