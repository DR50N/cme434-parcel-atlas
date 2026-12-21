# A GIS and ML-Based Land Parcel Valuation System for Decision Support

**Parcel Atlas · Karabük Province, Türkiye**

CME434 Geographic Information Systems, Karabük University · Department of Computer Engineering

> **Research software preview.** This repository provides code, reproducible open geography and an offline generator for testing. There are **zero verified advertisements** here. The generated prices cannot be used for property, tax or planning decisions. Guidance only. This is not an official appraisal by a licensed valuation expert.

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

Open http://127.0.0.1:8458/ on the same computer. Check `/health` for the workload mode and grid count. Rebuild in a fresh folder to preserve older runs. The [container recipe](Dockerfile) uses the same commands at build time and serves with Waitress on port 7860. It excludes private files, observations and earlier results from its build context. The server recomputes the estimator from numeric model inputs and verifies it against saved predictions on startup. It never unpickles uploaded models.

## Reproduce and inspect

- [Notebook 1](notebooks/01_spatial_support.ipynb) checks the spatial join, target arithmetic, Moran statistic and local clusters. [Notebook 2](notebooks/02_model_audit.ipynb) reconstructs pooled errors, tests split isolation, checks SHAP additivity and maps limited support.
- [Data dictionary](data_dictionary.md) defines predictors, labels, outputs, units, missing values and uncertainty flags. [Sources](docs/SOURCES.md) describe the processing grid and [map data terms](data/display/NOTICE.md).
- [Validation](docs/VERIFICATION.md) covers the reference checks and differences from the private classroom analysis. Run `python -m pytest -q` in the [review environment](requirements-review.txt) after building the example.
- Run `python -m tools.print_atlas --dest ../map-plates` for the A3 atlas. The local run produces the regression CSV, GeoPackage, GeoJSON, Shapefile, price and index GeoTIFFs, spatial diagnostics, fold and tuning records and SHAP contributions.

## Field and release status

This source preview uses a separate OpenStreetMap boundary and Copernicus surface model. An authenticated Earth Engine session confirmed the four scenes and dated RGB map for the classroom grid. This open build uses a different grid and the AWS mosaic. The field study still requires 300 or more qualifying manual entries, a matched geographic stack and separate model validation. See [course alignment](docs/COURSE_ALIGNMENT.md) and [release boundaries](docs/RELEASE.md). Academic credits, the original-code licence, a verified public application URL and the final Zenodo DOI remain pending in this preview. Third-party data and software retain their stated licences.
