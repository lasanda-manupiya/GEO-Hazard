"""Folium map construction for InfraRisk Map."""

from __future__ import annotations

import json
from typing import Any

import folium
import geopandas as gpd

TYPE_STYLES: dict[str, dict[str, str]] = {
    "fuel_station": {"color": "red", "icon": "fire"},
    "school": {"color": "blue", "icon": "graduation-cap"},
    "hospital": {"color": "darkred", "icon": "plus-square"},
    "factory": {"color": "gray", "icon": "industry"},
    "industrial_site": {"color": "darkpurple", "icon": "industry"},
    "river": {"color": "cadetblue", "icon": "tint"},
    "road": {"color": "black", "icon": "road"},
    "flood_zone": {"color": "lightblue", "icon": "tint"},
    "substation": {"color": "orange", "icon": "bolt"},
    "residential": {"color": "green", "icon": "home"},
    "building": {"color": "lightgreen", "icon": "building"},
    "unknown": {"color": "purple", "icon": "info-sign"},
}


def _safe_value(row: Any, column: str, default: str = "") -> str:
    if column in row and row[column] is not None:
        value = str(row[column])
        if value.lower() != "nan":
            return value
    return default


def _popup_html(row: Any) -> str:
    name = _safe_value(row, "name", _safe_value(row, "Name", "Unnamed asset"))
    asset_type = _safe_value(row, "infrarisk_type", _safe_value(row, "type", "unknown"))
    asset_id = _safe_value(row, "id", _safe_value(row, "ID", ""))
    risk_category = _safe_value(row, "risk_category", "")

    lines = [f"<strong>{name}</strong>", f"Type: {asset_type}"]
    if asset_id:
        lines.append(f"ID: {asset_id}")
    if risk_category:
        lines.append(f"Risk category: {risk_category}")
    return "<br>".join(lines)


def _style_function(feature: dict[str, Any]) -> dict[str, Any]:
    layer_type = feature.get("properties", {}).get("infrarisk_type", "unknown")
    color = TYPE_STYLES.get(layer_type, TYPE_STYLES["unknown"])["color"]
    fill_opacity = 0.2 if layer_type == "flood_zone" else 0.1
    return {"color": color, "weight": 3, "fillColor": color, "fillOpacity": fill_opacity}


def _buffer_style(_: dict[str, Any]) -> dict[str, Any]:
    return {"color": "#ff7800", "weight": 2, "fillColor": "#ff7800", "fillOpacity": 0.12, "dashArray": "5,5"}


def _centre_from_bounds(gdf: gpd.GeoDataFrame) -> tuple[float, float]:
    if gdf is None or gdf.empty:
        return 51.6565, -0.3903  # Watford, UK default.
    minx, miny, maxx, maxy = gdf.total_bounds
    return (miny + maxy) / 2, (minx + maxx) / 2


def create_map(gdf: gpd.GeoDataFrame | None, buffers: gpd.GeoDataFrame | None = None) -> folium.Map:
    """Create an interactive Folium map with asset layers and optional risk buffers."""
    if gdf is None or gdf.empty:
        fmap = folium.Map(location=[51.6565, -0.3903], zoom_start=13, tiles="OpenStreetMap")
        folium.LayerControl().add_to(fmap)
        return fmap

    display_gdf = gdf[gdf.geometry.notna()].copy()
    if display_gdf.crs is None:
        display_gdf = display_gdf.set_crs("EPSG:4326")
    display_gdf = display_gdf.to_crs("EPSG:4326")

    fmap = folium.Map(location=_centre_from_bounds(display_gdf), zoom_start=13, tiles="OpenStreetMap")

    for layer_type in sorted(display_gdf["infrarisk_type"].fillna("unknown").unique()):
        subset = display_gdf[display_gdf["infrarisk_type"].fillna("unknown") == layer_type]
        feature_group = folium.FeatureGroup(name=f"{layer_type} ({len(subset)})", show=True)
        point_subset = subset[subset.geometry.geom_type.isin(["Point", "MultiPoint"])]
        shape_subset = subset[~subset.geometry.geom_type.isin(["Point", "MultiPoint"])]
        style = TYPE_STYLES.get(layer_type, TYPE_STYLES["unknown"])

        for _, row in point_subset.iterrows():
            geometry = row.geometry
            points = list(geometry.geoms) if geometry.geom_type == "MultiPoint" else [geometry]
            for point in points:
                folium.Marker(
                    location=[point.y, point.x],
                    popup=folium.Popup(_popup_html(row), max_width=300),
                    icon=folium.Icon(color=style["color"], icon=style["icon"], prefix="fa"),
                ).add_to(feature_group)

        if not shape_subset.empty:
            geojson_kwargs = {
                "data": json.loads(shape_subset.to_json()),
                "name": f"{layer_type} shapes",
                "style_function": _style_function,
            }
            if "name" in shape_subset.columns:
                geojson_kwargs["tooltip"] = folium.GeoJsonTooltip(fields=["name"])
            folium.GeoJson(**geojson_kwargs).add_to(feature_group)

        feature_group.add_to(fmap)

    if buffers is not None and not buffers.empty:
        buffer_group = folium.FeatureGroup(name="Risk buffers", show=True)
        folium.GeoJson(
            data=json.loads(buffers.to_crs("EPSG:4326").to_json()),
            name="Risk buffers",
            style_function=_buffer_style,
            tooltip=folium.GeoJsonTooltip(fields=["hazard_type", "threshold_m"]),
        ).add_to(buffer_group)
        buffer_group.add_to(fmap)

    try:
        minx, miny, maxx, maxy = display_gdf.total_bounds
        fmap.fit_bounds([[miny, minx], [maxy, maxx]])
    except Exception:
        pass

    folium.LayerControl(collapsed=False).add_to(fmap)
    return fmap
