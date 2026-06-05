"""Folium map construction for SafeRoute Twin."""

from __future__ import annotations

import json
from typing import Any

import folium
import geopandas as gpd

TYPE_STYLES: dict[str, dict[str, str]] = {
    "stadium": {"color": "darkblue", "icon": "users"},
    "concert_hall": {"color": "darkblue", "icon": "music"},
    "shopping_mall": {"color": "darkblue", "icon": "shopping-cart"},
    "transport_hub": {"color": "darkblue", "icon": "train"},
    "event_venue": {"color": "darkblue", "icon": "ticket"},
    "exit_gate": {"color": "green", "icon": "sign-out"},
    "assembly_area": {"color": "lightgreen", "icon": "flag"},
    "fire_station": {"color": "red", "icon": "fire-extinguisher"},
    "police_station": {"color": "blue", "icon": "shield"},
    "ambulance_station": {"color": "pink", "icon": "ambulance"},
    "fuel_station": {"color": "red", "icon": "fire"},
    "school": {"color": "blue", "icon": "graduation-cap"},
    "hospital": {"color": "darkred", "icon": "plus-square"},
    "factory": {"color": "gray", "icon": "industry"},
    "industrial_site": {"color": "darkpurple", "icon": "industry"},
    "river": {"color": "cadetblue", "icon": "tint"},
    "road": {"color": "black", "icon": "road"},
    "flood_zone": {"color": "lightblue", "icon": "tint"},
    "substation": {"color": "orange", "icon": "bolt"},
    "bottleneck": {"color": "black", "icon": "exclamation-triangle"},
    "crossing_point": {"color": "black", "icon": "random"},
    "road_access_point": {"color": "cadetblue", "icon": "road"},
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
    capacity = _safe_value(row, "capacity", "")
    priority = _safe_value(row, "priority", "")
    notes = _safe_value(row, "notes", "")

    lines = [f"<strong>{name}</strong>", f"Type: {asset_type}"]
    if asset_id:
        lines.append(f"ID: {asset_id}")
    lines.append(f"Capacity: {capacity or 'n/a'}")
    lines.append(f"Risk category: {risk_category or 'n/a'}")
    lines.append(f"Priority: {priority or 'n/a'}")
    lines.append(f"Notes: {notes or 'n/a'}")
    return "<br>".join(lines)


def _style_function(feature: dict[str, Any]) -> dict[str, Any]:
    layer_type = feature.get("properties", {}).get("infrarisk_type", "unknown")
    color = TYPE_STYLES.get(layer_type, TYPE_STYLES["unknown"])["color"]
    fill_opacity = 0.2 if layer_type == "flood_zone" else 0.1
    return {"color": color, "weight": 3, "fillColor": color, "fillOpacity": fill_opacity}


def _buffer_style(feature: dict[str, Any]) -> dict[str, Any]:
    buffer_type = feature.get("properties", {}).get("buffer_type") or feature.get("properties", {}).get("hazard_type", "")
    color = "#ff7800"
    if "venue" in str(buffer_type):
        color = "#1f77b4"
    elif "hazard" in str(buffer_type):
        color = "#d62728"
    elif "assembly" in str(buffer_type):
        color = "#2ca02c"
    return {"color": color, "weight": 2, "fillColor": color, "fillOpacity": 0.12, "dashArray": "5,5"}


def _path_style(feature: dict[str, Any]) -> dict[str, Any]:
    risk_level = feature.get("properties", {}).get("route_risk_level", "Lower Risk")
    colors = {"High Risk": "#d62728", "Medium Risk": "#ffbf00", "Lower Risk": "#2ca02c"}
    return {"color": colors.get(risk_level, "#2ca02c"), "weight": 5, "opacity": 0.85}


def _centre_from_bounds(gdf: gpd.GeoDataFrame) -> tuple[float, float]:
    if gdf is None or gdf.empty:
        return 51.6565, -0.3903  # Watford, UK default.
    minx, miny, maxx, maxy = gdf.total_bounds
    return (miny + maxy) / 2, (minx + maxx) / 2


def create_map(
    gdf: gpd.GeoDataFrame | None,
    buffers: gpd.GeoDataFrame | None = None,
    critical_paths: gpd.GeoDataFrame | None = None,
) -> folium.Map:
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
        buffer_group = folium.FeatureGroup(name="Risk and planning buffers", show=True)
        tooltip_fields = [field for field in ["buffer_type", "hazard_type", "source_name", "threshold_m"] if field in buffers.columns]
        folium.GeoJson(
            data=json.loads(buffers.to_crs("EPSG:4326").to_json()),
            name="Risk and planning buffers",
            style_function=_buffer_style,
            tooltip=folium.GeoJsonTooltip(fields=tooltip_fields) if tooltip_fields else None,
        ).add_to(buffer_group)
        buffer_group.add_to(fmap)

    if critical_paths is not None and not critical_paths.empty:
        path_group = folium.FeatureGroup(name="Critical evacuation paths", show=True)
        tooltip_fields = [field for field in ["exit_name", "assembly_name", "route_risk_level"] if field in critical_paths.columns]
        folium.GeoJson(
            data=json.loads(critical_paths.to_crs("EPSG:4326").to_json()),
            name="Critical evacuation paths",
            style_function=_path_style,
            tooltip=folium.GeoJsonTooltip(fields=tooltip_fields) if tooltip_fields else None,
        ).add_to(path_group)
        path_group.add_to(fmap)

    try:
        minx, miny, maxx, maxy = display_gdf.total_bounds
        fmap.fit_bounds([[miny, minx], [maxy, maxx]])
    except Exception:
        pass

    folium.LayerControl(collapsed=False).add_to(fmap)
    return fmap
