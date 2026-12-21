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

## Scientific map and independent inspection

The public R06 map is a research visualization of modelled **asking** rates. It uses the open grid, not the private study geography. Neither the imagery nor the cells define cadastral parcels. The public screen passes 31,042 of 157,631 centres (19.7%). The fixed screen requires at least five study sites in the 10 km block, a water fraction at most 0.5 and no terrain edge flag. It does not measure predictive accuracy. Cross-validation in the [study](../docs/STUDY.md) holds out 8 km blocks for a different purpose. Public-grid accuracy has not been independently measured. See the [input dates and processing](../docs/SOURCES.md) and [licence notices](../data/display/NOTICE.md).

- **Coordinates** accepts WGS 84 latitude followed by longitude. The readout gives the offset to the nearest projected centre. At 160 m spacing the half-diagonal is about 113.14 m. This is a geometrical bound on snapping within a cell, not an estimate of survey accuracy. The reported elevation is surface height, including vegetation and roofs.
- **Compare** aligns a 40 m display derivative of Sentinel-2A (9 September 2026) or shaded relief against the active layer. Use the slider, or arrows when focused. **Offers** toggles symbols. Downward triangles indicate below-estimate examples, circles indicate fair examples and upward triangles indicate above-estimate examples. The ranked list gives text alternatives.
- **3D terrain** uses an orthographic view of the 160 m elevation feature derived from Copernicus GLO-30. Height is transmitted in decimetres. Bilinear interpolation and shading affect the display only. Vertical exaggeration defaults to 3× and can be set to 1×. Use 2D to read unshaded class colours and projected distances. The scale measures grid metres, not ground distance along slopes.
- **Add to comparison** keeps up to three profiles in tab memory. Sites are cleared when the fitted version changes. Scenario inputs do not change the reference grid. Comparisons with A use the lot estimate before hypothetical distance changes.
- **Cell GeoJSON** describes the reference polygon, even when the individual form uses different attributes. Each polygon is transformed from projected corners to [RFC 7946](https://www.rfc-editor.org/rfc/rfc7946.html) longitude, latitude order. The reference lot has 500 m², Emsal 1 and 9.5 m height. Its index equals 100 times the predicted rate divided by the province-wide median for that zoning profile, before class filtering. A map PNG captures the visible view, which may contain user selections. Treat exports as private if they contain your inputs.
- **Scientific notes & GIS downloads** supplies one ZIP per zoning profile. Open the three single-band Float32 rasters in QGIS. The [GeoTIFF](https://docs.ogc.org/is/19-008r4/19-008r4.html) files use WGS 84 / UTM zone 36N (EPSG:32636). Pixels represent areas. The top-left outer corner is 423680 E, 4604000 N. Cells outside the centre mask are −9999. Price is TRY/m², index is unitless and support is binary. Metadata includes SHA-256 checksums and the reference profile. Only the unfiltered R06 baseline is packaged. No uploaded examples enter these files.

Run `python -m unittest field.test_geography` for the raster values, corner geometry and display alignment. To rebuild the optional satellite view offline, use `python -m field.prepare_rgb` with Rasterio in the project GIS environment. The source mosaic uses 10 m pixels. An aligned window is averaged to four display pixels per prediction-cell side, then encoded as JPEG. The hosted service reads the prepared image locally. Geographic quality information follows the [W3C spatial data guidance](https://www.w3.org/TR/sdw-bp/) and symbol choices follow [WCAG guidance on colour](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html). These are design references, not formal certification.

### Coordinate frame

The 2D and split maps label WGS84 longitude on the top and bottom and latitude down both sides. The graticule is evaluated on the UTM plane so corresponding edge labels can differ in position. The alternative metric frame uses easting and northing in EPSG:32636. Grid lines can be hidden independently of the numbers. The north arrow shows **grid north**. Only the marginal labels use the local inverse projection series. The backend derives geographic coordinates and exported corners with PROJ via pyproj. The 3D surface has no planar coordinate frame. Inspect its selected cell instead.
