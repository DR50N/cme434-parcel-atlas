# Karabük Province · Geographic sources

The reproducible unit is the [frozen layer bundle](../data/layers/). All geoprocessing at runtime uses local data. Earth Engine and public object storage are preparation routes only. [Source metadata](../data/layers/sources.json) records acquisition details and input hashes. [Display notices](../data/display/NOTICE.md) accompany the data.

| Input | Observation and support | Processing and interpretation |
|---|---|---|
| [Karabük, OSM relation 223455](https://www.openstreetmap.org/relation/223455) | Geofabrik Türkiye, 19 Dec 2026 21:20:56 UTC, vector | Administrative level 4 polygon, projected to WGS 84 / UTM zone 36N. Projected area 4,035.508 km². A community boundary, without cadastral authority. |
| [Sentinel-2A L2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) | 9 Sep 2026, orbit 64, tiles 36TVL, 36TWL, 36TVM and 36TWM. Visible and NIR at 10 m. SWIR and SCL at 20 m. | Element 84 cloud-optimised GeoTIFFs. Use harmonised stored values once. The [mosaic](../tools/acquire_sentinel.py) is on a 40 m grid. The scene classification mask retains classes 2, 4, 5, 6 and 7, with positive signal checks. Mask completeness cannot rule out cloud, haze or shadow. |
| [ESA WorldCover v200](https://esa-worldcover.org/en/data-access) | 2021, nominal 10 m, N39E030 and N39E033 | Nearest-neighbour reprojection. Tree, built and permanent water fractions are neighbourhood descriptors. The time gap limits inference on recent development. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) | WorldDEM source observations principally 2011–2015, one arc second, EGM2008 | Surface model including roofs and canopy. Reprojected to 30 m and stored as tenths of a metre. Bilinear resampling to 80 m for elevation, gradient-based slope and a five-by-five-cell elevation range. No unsupported interior heights required filling. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Overpass 20 Dec 2026 21:51:51 UTC, 6,000 features, variable positional accuracy | [Query](../tools/acquire_access.py) covers a margin beyond the province. Nine distances to the nearest geometry, including the Karabük place point for the centre. Straight-line metres can underestimate network travel. Coverage can be incomplete. |
| [Natural Earth](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-0-countries-2/) | 1:50 million Admin 0, v5.1.1 | Simplified Türkiye locator. Public domain. |

© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.

Contains modified Copernicus Sentinel data 2026. © OpenStreetMap contributors. The adapted OSM databases, including the boundary, access, towns, context and OSM-derived spatial data, are made available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Download the complete machine-readable databases here under [layers](../data/layers/) and [display](../data/display/). Separate components retain their own terms and attribution. Keep the [GLO-30 derivative and liability notices](../data/display/NOTICE.md) with uses of the elevation data.

## Scale and registration

The analysis frame runs from 423,360 to 513,360 m E and 4,516,160 to 4,604,160 m N. The 120 m neighbourhood fits within the frame at all borders. The optical indices and cover proportions are averaged over a circular 120 m neighbourhood on the 40 m working grid, then averaged over four working cells per 80 m cell. Bilinear sampling supplies the point features. The 160 m prediction grid retains centres inside the province, including a partial final column where applicable. The elevation geometry for 3D is independent of price. Pan and zoom do not add observations.

## Reproduction

Run the code against the bundled layers for repeatability. A new extraction is a new geographic version. For an independent rebuild, use a fresh working copy and a separate staging directory. Retrieve the [Türkiye PBF](https://download.geofabrik.de/europe/turkey.html) and [Natural Earth country archive](https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_0_countries.zip). Save the latter as `natural.zip`. Extract relation 223455 from the PBF multipolygons, preserving `osm_id`, `name` and `admin_level` in `province.geojson`. The program checks the OSM ID and coverage. Use `tools.acquire_access`, `tools.acquire_cover` and `tools.acquire_sentinel` to stage `access.json`, `cover_2021.tif` and `s2/sentinel_20260909.tif`. The [preparation code](../tools/prepare_layers.py) also needs the supplied 30 m surface. Use `--layers` to target a fresh directory. Place the actual PBF replication date in `boundary-date.txt` in the staging directory in YYYY-MM-DD format. Update the notes on sources when changing extracts. Live endpoints may change. Compare hashes before claiming an identical run.

The authenticated classroom session of 21 December 2026 confirmed one Karabük feature and these four scene records in `COPERNICUS/S2_SR_HARMONIZED`. The capture and the two tasks belong to the classroom grid. This repository reprojects the independent AWS observations onto the open frame.

| Tile | UTC on 9 September 2026 | Full-tile cloud (%) | Level-2A product |
|---|---|---:|---|
| 36TWM | 08:48:47 | 0.000849 | `S2A_MSIL2A_20260909T084501_N0512_R064_T36TWM_20260909T134008` |
| 36TWL | 08:49:02 | 0.000060 | `S2A_MSIL2A_20260909T084501_N0512_R064_T36TWL_20260909T134008` |
| 36TVM | 08:48:51 | 0.069565 | `S2A_MSIL2A_20260909T084501_N0512_R064_T36TVM_20260909T134008` |
| 36TVL | 08:49:06 | 0.000438 | `S2A_MSIL2A_20260909T084501_N0512_R064_T36TVL_20260909T134008` |

The two [Earth Engine exports](../gee/karabuk.js) require a registered project. The script uses geoBoundaries for the on-screen reference only. The OSM polygon controls the local analysis. Independently verify the image IDs, acquisition date, both completed task records and the annotated RGB capture. [The importer](../tools/use_gee.py) tests band order, registration, coverage, range and agreement with the independent image. Numerical checks alone cannot authenticate an export.
