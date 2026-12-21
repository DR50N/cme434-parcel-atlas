# Hosting the Karabük simulation

This release uses the geographic inputs documented in [Sources](SOURCES.md). Use a clean copy of the reviewed release. Never upload the surrounding workstation folder. Private course files, ad references, signed-in screenshots and the classroom model stay outside the deployment.

## Build and start

The [Dockerfile](../Dockerfile) selects the app, open layers and three offline preparation modules. At build time it prepares 420 simulated observations, runs spatial validation, generates the 160 m surface and performs the 1 km exclusion check. The Python process runs under an unprivileged account on port 7860. The managed host must forward the original request host and terminate HTTPS. No Earth Engine, imagery, map or valuation service is called during a prediction.

The prepared repository card for a Docker Space uses the following configuration.

```yaml
---
title: Parcel Atlas
sdk: docker
app_port: 7860
---
```

Binary rasters and GeoPackages are required at build time. Compare the downloaded files with their release hashes. A small pointer file in place of a raster will prevent startup. Preserve the geographic notices and the licences for Leaflet and the bundled fonts. Keep the hosting provider's own storage configuration separate from GitHub attributes.

The default container command expects a secure proxy. For a local HTTP test only, bind the published port to loopback and override the secure entry command.

```sh
docker build -t parcel-atlas-check .
docker run --rm -p 127.0.0.1:7860:7860 parcel-atlas-check python run.py --container --port 7860
```

## Acceptance checks on the actual host

1. Open the direct HTTPS application address in a signed-out browser. Confirm the course title, student and supervisor, simulation statement and appraisal disclaimer on Explore, Model evidence and Data lab. Check the keyboard and mobile layouts.
2. GET `/health` must report `ok=true`, `mode=simulation`, the application identifier `parcel-atlas-cme434` and 157,631 cells. The initial state should show 420 examples. A classroom run with 161,794 cells has a different boundary.
3. Check the budget and zoning filters, a point selection, the ±15% comparison and an emsal scenario. Inspect a price cell in 2D and 3D. If WebGL 2 is unavailable, the 2D map must remain usable.
4. Follow both [Data lab exercises](../README.md#test-a-model-update). Compare version dates, scores, model name and download results. Verify the GeoTIFF has three bands, EPSG 32636 and median index 100. A second browser session must remain on S01. Invalid files must leave the active model unchanged.
5. Run a cold start and repeat the checks. Record the tested revision, time, host, public URL and results. Confirm the free resource limits can support fitting before sharing the address. The application keeps sessions in one process. Use one instance unless session storage is redesigned.

## Session and data boundaries

In hosted mode the session cookie requires HTTPS. Embedded and direct views can have separate cookies. If a browser blocks embedded cookies, open the app in its own tab before validating. Only the session identifier is stored in the signed cookie. The application keeps the model state in server memory and expires idle workspaces when handling subsequent requests. A restart clears the process. Hosting providers can keep their own operational logs.

Use synthetic examples only. There are eight update slots and one training job at a time. These controls limit capacity. They do not authenticate users. Monitor resource usage. If health, data, privacy or version checks fail, stop distribution and return to a previously verified deployment.
