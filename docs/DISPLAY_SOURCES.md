# Display sources and scale

| What appears | What the source supports | Limit |
|---|---|---|
| Street and water detail | © OpenStreetMap contributors, [Geofabrik Türkiye](https://download.geofabrik.de/europe/turkey.html), replication time 19 December 2026 21:20:56 UTC. 48,162 simplified or selected cartographic features in the context database. | Geometry coverage varies. These layers serve as context. Distances use the separate analytical snapshot. |
| Building outlines | [Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints), Türkiye, eight quadkeys in the February 2026 catalogue. 106,144 polygons intersect the province with a 0.02° margin and 98,090 have centroids inside. | These are image detections. Catalogue date is not acquisition date. Errors, omissions and offsets are possible. They supply neither parcel ownership nor building heights. |
| True colour | [Sentinel-2A](../data/display/rgb.json) TCI, 9 September 2026, 10 m, JPEG-compressed. Seven black cells checked against scene classification, three inside the province. All seven retained valid codes. | A close view enlarges pixels. It cannot resolve lots or confirm their condition. |
| 3D surface | [GLO-30](../data/display/surface.json) resampled to 30 m. 4,483,872 sample centres fall in the OSM polygon. No missing heights in the display rectangle. | Top surfaces include roofs, trees and artefacts. Exaggeration changes the view only. The model uses an 80 m resampling. |

The [display manifest](../data/display/vector_info.json) includes source checksums and retained classes. The vector renderer serves local geometry at view-dependent detail. Contours of value are never interpolated across parcels. The 3D shader indexes the same discrete price grid as the 2D readout. A 10 m background cannot turn a 160 m estimate into a parcel measurement.

Keep the [mandatory data credits and redistribution terms](../data/display/NOTICE.md) together with these layers. Leaflet is covered by the [bundled licence](../static/vendor/leaflet-LICENSE.txt). The locally served Manrope and Newsreader fonts retain the SIL Open Font License texts in the vendor directory.
