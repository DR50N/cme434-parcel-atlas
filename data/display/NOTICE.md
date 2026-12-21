# Parcel Atlas | Display data notices

Keep these notices with the local map data and derived views. Each source retains its own terms. This academic project has no endorsement from the data providers.

## Streets, water, land use and place names

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The edited geographic database in `context.gpkg` is available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The source is the [Geofabrik Türkiye extract](https://download.geofabrik.de/europe/turkey.html), replication time 19 December 2026 at 21:20:56 UTC. Parcel Atlas selects, repairs, clips and groups map features. Keep the credit visible on maps and retain the licence link. Public use of an adapted database or a work made from it may also require an offer of the underlying database or alterations. See ODbL sections 4.2–4.6 and the [OSMF attribution guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines).

## Building outlines

[Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints), Türkiye. The geometry in `footprints.gpkg` is a separate extract of machine-detected outlines under the [Community Data License Agreement, Permissive 2.0](https://cdla.dev/permissive-2-0/). Supply the [full agreement](CDLA-Permissive-2.0.txt) with shared copies, including modified data. The outlines have no cadastral status.

## Satellite imagery

Contains modified Copernicus Sentinel data 2026.

`rgb.tif` is a cropped, mosaicked and compressed Sentinel-2A Level-2A true-colour image from 9 September 2026. Source accessed on 20 December 2026 UTC through [Element 84 on AWS](https://registry.opendata.aws/sentinel-2-l2a-cogs/). Retain the source and year under the [Copernicus Sentinel data licence](https://cds.climate.copernicus.eu/licences/ec-sentinel).

## Elevation surface

`surface.tif` and the views based on it are derivatives of [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) via the [AWS Open Data Registry](https://registry.opendata.aws/copernicus-dem/). The derivative attribution and liability notices below follow [COP-DEM-GLO-30-F, Article 6, page 23](https://dataspace.copernicus.eu/sites/default/files/media/files/2025-06/copernicus_contributing_mission_data_access_v2_cop_dem_licenses.pdf#page=23).

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.

Subsequent users must preserve the applicable Article 6 obligations if they distribute or communicate these data to the public. No right to use provider logos or imply endorsement is granted.

See the [display source assessment](../../docs/DISPLAY_SOURCES.md) for scope, dates, transformations and limitations. See the [analytical sources](../../docs/SOURCES.md) for the analytical layers.
