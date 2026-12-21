"""Shared, explicit model contract. Model input never includes a price, ID, URL or outcome."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / "data" / "layers"
DEMO = ROOT / "data" / "demo"
OUT = ROOT / "outputs"
CRS = 32636
SEED = 434
GRID = 160
BLOCK = 8000
TITLE = "A GIS and ML-Based Land Parcel Valuation System for Decision Support"
STUDENT = "Osamah Abdullah Omar Al Kubati"
SUPERVISOR = "Dr. Öğr. Üyesi Sohaib K. M. Abujayyab"
ZONES = ["Konut", "Ticaret", "Sanayi", "Turizm", "Tarla", "Diğer", "Belirtilmemiş"]
DEEDS = ["Müstakil", "Hisseli", "Kat irtifakı", "Kat mülkiyeti", "Diğer", "Belirtilmemiş"]
SELLERS = ["Sahibinden", "Emlak ofisi", "İnşaat firması", "Banka", "Diğer", "Belirtilmemiş"]
# Names and integer packing multipliers in the local feature raster.
RASTER = {
    "ndvi": 10000, "ndbi": 10000, "mndwi": 10000, "nbr": 10000, "bsi": 10000,
    "built_share": 10000, "tree_share": 10000, "water_share": 10000,
    "elevation_m": 10, "slope_deg": 100, "relief_m": 10,
}
ACCESS = {
    "centre_m": "centre", "town_m": "town", "road_m": "road", "transit_m": "transit",
    "school_m": "school", "hospital_m": "hospital", "park_m": "park",
    "river_m": "river", "university_m": "university",
}
SPATIAL = list(RASTER) + list(ACCESS)
ATTRS = ["area_m2", "imar_durumu", "emsal", "gabari_m", "tapu_durumu"]
FEATURES = ATTRS + SPATIAL
LABEL = "unit_tl_m2"
MANUAL = ["ilan_no", "ilan_tarihi", "collected_on", "url", "longitude", "latitude",
          "imar_durumu", "area_m2", "fiyat_tl", "emsal", "gabari_m", "tapu_durumu",
          "kimden", "location_method", "accuracy_m"]
# Public interface accepts only de-identified structured fields.
PUBLIC = ["ilan_tarihi", "longitude", "latitude", "imar_durumu", "area_m2", "fiyat_tl",
          "emsal", "gabari_m", "tapu_durumu"]
FEATURE_UPLOAD = ["longitude", "latitude", "observed_on", "method"] + SPATIAL
DEFAULT_PROFILE = dict(area_m2=500., imar_durumu="Konut", emsal=1.0, gabari_m=9.5, tapu_durumu="Müstakil")
PRETTY = dict(area_m2="Parcel area", imar_durumu="Zoning", emsal="Floor area ratio",
              gabari_m="Height limit", tapu_durumu="Title deed", ndvi="Vegetation (NDVI)",
              ndbi="Built-up signal (NDBI)", mndwi="Water signal (MNDWI)", nbr="NIR / SWIR2 (NBR)",
              bsi="Bare soil (BSI)", built_share="Built-up share", tree_share="Tree cover",
              water_share="Water share", elevation_m="Elevation", slope_deg="Slope",
              relief_m="Local relief", centre_m="City centre", town_m="Nearest urban centre",
              road_m="Main road", transit_m="Public transport", school_m="School",
              hospital_m="Hospital", park_m="Park", river_m="River or canal", university_m="University")
