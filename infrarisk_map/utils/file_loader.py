"""File loading and layer classification helpers for InfraRisk Map."""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

RECOGNISED_TYPES = {
    "fuel_station",
    "school",
    "hospital",
    "factory",
    "industrial_site",
    "river",
    "road",
    "flood_zone",
    "substation",
    "residential",
    "building",
    "unknown",
}

TYPE_ALIASES = {
    "fuel": "fuel_station",
    "fuel_station": "fuel_station",
    "fuelstation": "fuel_station",
    "petrol": "fuel_station",
    "petrol_station": "fuel_station",
    "gas": "fuel_station",
    "gas_station": "fuel_station",
    "gasstation": "fuel_station",
    "school": "school",
    "schools": "school",
    "primary_school": "school",
    "secondary_school": "school",
    "primary": "school",
    "secondary": "school",
    "academy": "school",
    "factory": "factory",
    "factories": "factory",
    "industrial": "factory",
    "industrial_site": "factory",
    "industrialsite": "factory",
    "works": "factory",
    "river": "river",
    "rivers": "river",
    "watercourse": "river",
    "stream": "river",
    "canal": "river",
    "hospital": "hospital",
    "hospitals": "hospital",
    "healthcare": "hospital",
    "health_care": "hospital",
    "clinic": "hospital",
    "road": "road",
    "roads": "road",
    "flood": "flood_zone",
    "flood_zone": "flood_zone",
    "floodzone": "flood_zone",
    "substation": "substation",
    "substations": "substation",
    "electricity_substation": "substation",
    "residential": "residential",
    "residential_area": "residential",
    "house": "residential",
    "housing": "residential",
    "building": "building",
    "buildings": "building",
}

REQUIRED_CSV_COLUMNS = {"latitude", "longitude"}


def normalise_type(value: object) -> str:
    """Normalise a free-text layer/entity name to a recognised InfraRisk type."""
    if value is None or pd.isna(value):
        return "unknown"

    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if not text:
        return "unknown"

    if text in TYPE_ALIASES:
        return TYPE_ALIASES[text]
    if text in RECOGNISED_TYPES:
        return text

    # Try contains matching for filenames such as "watford_fuel_points.csv".
    for alias, canonical in sorted(TYPE_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if alias in text:
            return canonical
    return "unknown"


def _ensure_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Ensure a GeoDataFrame has a CRS and is projected to EPSG:4326."""
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    return gdf.to_crs("EPSG:4326")


def _classify_from_columns_or_name(gdf: gpd.GeoDataFrame, filename: str) -> gpd.GeoDataFrame:
    """Add/normalise an ``infrarisk_type`` column from the type column or filename."""
    gdf = gdf.copy()
    filename_type = normalise_type(Path(filename).stem)

    if "type" in gdf.columns:
        gdf["infrarisk_type"] = gdf["type"].apply(normalise_type)
        if filename_type != "unknown":
            gdf.loc[gdf["infrarisk_type"] == "unknown", "infrarisk_type"] = filename_type
    else:
        gdf["type"] = filename_type
        gdf["infrarisk_type"] = filename_type

    gdf["infrarisk_type"] = gdf["infrarisk_type"].fillna("unknown")
    return gdf


def load_csv(uploaded_file) -> gpd.GeoDataFrame:
    """Read a CSV upload and convert latitude/longitude columns into point geometry."""
    df = pd.read_csv(uploaded_file)
    lower_to_original = {column.lower(): column for column in df.columns}
    missing = REQUIRED_CSV_COLUMNS - set(lower_to_original)
    if missing:
        raise ValueError(
            "CSV must include latitude and longitude columns. "
            f"Missing: {', '.join(sorted(missing))}."
        )

    lat_col = lower_to_original["latitude"]
    lon_col = lower_to_original["longitude"]
    df[lat_col] = pd.to_numeric(df[lat_col], errors="coerce")
    df[lon_col] = pd.to_numeric(df[lon_col], errors="coerce")
    invalid = df[df[[lat_col, lon_col]].isna().any(axis=1)]
    if not invalid.empty:
        raise ValueError(f"CSV contains {len(invalid)} rows with invalid latitude/longitude values.")

    geometry = [Point(xy) for xy in zip(df[lon_col], df[lat_col])]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")
    return _classify_from_columns_or_name(gdf, uploaded_file.name)


def load_geojson(uploaded_file) -> gpd.GeoDataFrame:
    """Read a GeoJSON/JSON upload into EPSG:4326."""
    gdf = gpd.read_file(uploaded_file)
    gdf = _ensure_wgs84(gdf)
    return _classify_from_columns_or_name(gdf, uploaded_file.name)


def load_shapefile_zip(uploaded_file) -> gpd.GeoDataFrame:
    """Extract and read the first shapefile found in an uploaded ZIP archive."""
    with tempfile.TemporaryDirectory() as tmpdir:
        zip_path = Path(tmpdir) / uploaded_file.name
        zip_path.write_bytes(uploaded_file.getbuffer())

        extract_dir = Path(tmpdir) / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(extract_dir)
        except zipfile.BadZipFile as exc:
            raise ValueError("Uploaded ZIP could not be read as a valid archive.") from exc

        shp_files = list(extract_dir.rglob("*.shp"))
        if not shp_files:
            raise ValueError("No .shp file was found in the uploaded ZIP archive.")

        gdf = gpd.read_file(shp_files[0])
        gdf = _ensure_wgs84(gdf)
        return _classify_from_columns_or_name(gdf, uploaded_file.name)


def load_uploaded_file(uploaded_file) -> gpd.GeoDataFrame:
    """Dispatch an uploaded file to the correct loader by file extension."""
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix == ".csv":
        return load_csv(uploaded_file)
    if suffix in {".geojson", ".json"}:
        return load_geojson(uploaded_file)
    if suffix == ".zip":
        return load_shapefile_zip(uploaded_file)
    raise ValueError(f"Unsupported file type: {suffix}")


def combine_layers(layers: Iterable[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """Combine loaded layers into one EPSG:4326 GeoDataFrame."""
    layers = [layer for layer in layers if layer is not None and not layer.empty]
    if not layers:
        return gpd.GeoDataFrame(columns=["geometry", "infrarisk_type"], geometry="geometry", crs="EPSG:4326")
    return gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), crs="EPSG:4326")
