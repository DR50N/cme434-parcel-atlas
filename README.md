# A GIS and ML-Based Land Parcel Valuation System for Decision Support

**Parcel Atlas · Karabük Province, Türkiye · Field model and update lab 1.4.1**

CME434 Geographic Information Systems, Karabük University · Department of Computer Engineering

**Osamah Abdullah Omar Al Kubati** · Student number 2110213617

Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab

[Source repository](https://github.com/DR50N/cme434-parcel-atlas) · [Geographic data and licences](docs/SOURCES.md)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25493825.svg)](https://doi.org/10.5281/zenodo.25493825)

This DOI links all versions. Use the version-specific DOI on Zenodo when citing an individual release.

## Trained model

[Open Parcel Atlas](https://cme434-parcel-atlas.onrender.com/) · [Run the field service locally](field/README.md)

Choose a point in Karabük, enter a lot profile and compare an asking price with the R06 Log Ridge estimate. The model learned from 184 provisionally screened asking prices. The public baseline uses fixed coefficients and open geographic layers. It accepts three zoning categories and excludes private listings and parcel boundaries. Use hypothetical inputs. The hosting provider receives your request.

The public grid differs from the study grid. Private validation scores do not establish public map accuracy. Review the coverage warning before interpreting a result. This research tool does not provide official appraisals. The free service may take time to wake up.

## Try the public workflow

1. Filter the 72 generated offers by zone, budget, size and price class. Select a marker or ranked row. The price map uses the chosen zone for a reference lot. Coverage describes geographic support for R06.
2. Enter a hypothetical asking price and change park or transit distance. Export an estimate, the filtered offers or a map.
3. Under Model updates, download the template files or try both templates. Review the new version, date, map and scores. Restore R06 when finished. The 36-case comparison uses generated observations. With labels in at least three 8 km blocks, a second comparison holds out entire blocks of uploaded examples. Use Grid to filter both prediction maps by TL/m² without changing the full-zone median. See [update methods](field/README.md#model-updates-and-privacy).

Run `python -m field.reproduce` after installing `field/requirements.txt`. This checks the published map, recovers scores from aggregate error totals and runs a pooled update without private records. In the browser, use the listing, feature and evaluation templates together, then download the accuracy JSON. The evaluation file is excluded from fitting.

[Reproduce the four-family study](docs/STUDY.md) · [Service setup and update method](field/README.md)

## Separate simulation and retraining workflow

The following instructions and the root Dockerfile cover the original simulation.

> **Software demonstration with simulated prices.** The geographic layers describe Karabük. The 420 offers, prices and parcel attributes are generated for testing. There are **zero verified advertisements** here. Do not use these estimates for property, tax or planning decisions. This is not an official appraisal by a licensed valuation expert.

## Software release

[Release notes](RELEASE_NOTES.md) · [Citation](CITATION.cff) · [MIT licence for original code](LICENSE)

The open edition uses 157,631 reference cells at 160 m spacing. The reference XGBoost run scored R² 0.743 with a root mean squared error of 615.88 TL/m² across five spatial folds. These are simulation results. The separate classroom Earth Engine experiment uses a different boundary and grid.

## Explore a valuation

Search by budget, area and zoning. Inspect a point in 2D, switch to the terrain view, and compare three distinct numbers. A listing has an asking rate and a prediction from a model that did not train on its spatial block. The 160 m map cell instead describes a fixed reference lot. The buyer tool can also refit the comparison to the selected lot's attributes. [Reading the map](docs/INTERFACE.md) explains the difference.

## Run locally

Use CPython 3.12 x64 with the [pinned environment](requirements.txt) available. The following commands start from a clean checkout. They generate a demonstration locally. No listing site, map service, Earth Engine session or API key is needed.

```sh
python -m tools.make_demo
python -m atlas.pipeline --simulation
python -m tools.course_analysis --run outputs/simulation
python -m tools.transfer_check --run outputs/simulation
python run.py --port 8458 --open
```

Open http://127.0.0.1:8458/ on the same computer. Check `/health` for mode `simulation` and 157,631 grid centres. Rebuild in a fresh folder to preserve older runs. The [container recipe](Dockerfile) uses the same commands at build time and serves with Waitress on port 7860 behind HTTPS. The server reconstructs the estimator from numeric inputs and verifies it against saved predictions on startup. It never unpickles uploaded models.

## Test a model update

1. Open **Data lab** in a direct session. Use **Demo · CSV** under new listings, then validate and train. The expected change is S01 with 420 examples to S02 with 432. Compare the scores, version date, price map and median-normalised index. Download a result.
2. Restore the baseline. Switch to feature corrections, download **Demo · GeoJSON** and repeat. Three examples change and the count stays at 420. Restore the baseline again.
3. Use only generated examples. Uploads go to the Python server. Session updates are temporary. Never upload real ads, personal details or private coordinates. This separate simulator accepts feature corrections labelled `simulation` only.

The [deployment guide](docs/HOSTING.md) describes the isolated build, HTTPS session requirements, health checks and release verification.

## Reproduce and inspect

- [Notebook 1](notebooks/01_spatial_support.ipynb) checks the spatial join, target arithmetic, Moran statistic and local clusters. [Notebook 2](notebooks/02_model_audit.ipynb) reconstructs pooled errors, tests split isolation, checks SHAP additivity and maps limited support.
- [Data dictionary](data_dictionary.md) defines predictors, labels, outputs, units, missing values and uncertainty flags. [Sources](docs/SOURCES.md) describe the processing grid and [map data terms](data/display/NOTICE.md).
- [Validation](docs/VERIFICATION.md) covers the reference checks and differences from the private classroom analysis. Run `python -m pytest -q` in the [review environment](requirements-review.txt) after building the example.
- Run `python -m tools.print_atlas --dest ../map-plates` for the A3 atlas. The local run produces the regression CSV, GeoPackage, GeoJSON, Shapefile, price and index GeoTIFFs, spatial diagnostics, fold and tuning records and SHAP contributions.

## Scope and licences

The field study located 297 of 303 advertisements and screened 184 for exploratory modelling. Six locations remain unresolved. Public training examples cannot reproduce private scores. The original classroom layers differ from this open grid. Earlier deployment and verification notes in docs describe the separate simulator unless marked otherwise.

AI assistance supported implementation, documentation and testing. The MIT licence covers original code. Geographic layers, library code and fonts retain their [specific terms](data/display/NOTICE.md).
