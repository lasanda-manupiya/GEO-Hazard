"""Emergency planning analysis for the SafeRoute Twin MVP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

DISTANCE_CRS = "EPSG:27700"
FALLBACK_DISTANCE_CRS = "EPSG:3857"

HIGH_OCCUPANCY_VENUES = {
    "stadium",
    "concert_hall",
    "shopping_mall",
    "transport_hub",
    "event_venue",
}
EVACUATION_START_POINTS = {"exit_gate"}
SAFE_DESTINATIONS = {"assembly_area"}
EMERGENCY_SUPPORT = {"fire_station", "police_station", "ambulance_station", "hospital"}
HAZARD_SOURCES = {"fuel_station", "factory", "industrial_site", "substation"}
SENSITIVE_RECEPTORS = {"school", "residential", "hospital"}
ROUTE_CONSTRAINTS = {"bottleneck", "crossing_point", "road_access_point"}
BOTTLENECK_TYPES = {"bottleneck", "crossing_point"}

VENUE_SUMMARY_COLUMNS = [
    "venue_id",
    "venue_name",
    "venue_type",
    "capacity",
    "nearby_hazard_count",
    "nearest_assembly_area",
    "assembly_distance_m",
    "assembly_suitability",
    "nearest_emergency_support",
    "emergency_support_distance_m",
    "emergency_support_rating",
    "overall_risk_level",
]

PATH_ANALYSIS_COLUMNS = [
    "exit_id",
    "exit_name",
    "nearest_assembly_area",
    "distance_to_assembly_m",
    "nearest_path_hazard",
    "hazard_distance_to_path_m",
    "route_risk_level",
    "reason",
    "recommendation",
]

CRITICAL_POINTS_COLUMNS = [
    "item_id",
    "item_name",
    "item_type",
    "related_item",
    "related_item_type",
    "distance_m",
    "risk_level",
    "reason",
    "recommendation",
]

BUFFER_COLUMNS = ["buffer_type", "source_name", "threshold_m", "geometry"]
PATH_COLUMNS = ["exit_name", "assembly_name", "route_risk_level", "reason", "geometry"]


@dataclass(frozen=True)
class SafeRouteAnalysis:
    """Container for all SafeRoute Twin result tables and display geometries."""

    venue_summary: pd.DataFrame
    critical_path_analysis: pd.DataFrame
    critical_points: pd.DataFrame
    buffers: gpd.GeoDataFrame
    paths: gpd.GeoDataFrame


def empty_analysis() -> SafeRouteAnalysis:
    """Return an empty analysis object with stable schemas for Streamlit display."""
    return SafeRouteAnalysis(
        venue_summary=pd.DataFrame(columns=VENUE_SUMMARY_COLUMNS),
        critical_path_analysis=pd.DataFrame(columns=PATH_ANALYSIS_COLUMNS),
        critical_points=pd.DataFrame(columns=CRITICAL_POINTS_COLUMNS),
        buffers=gpd.GeoDataFrame(columns=BUFFER_COLUMNS, geometry="geometry", crs="EPSG:4326"),
        paths=gpd.GeoDataFrame(columns=PATH_COLUMNS, geometry="geometry", crs="EPSG:4326"),
    )


def _to_distance_crs(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, str]:
    """Project geometries for metre-based calculations, with a Web Mercator fallback."""
    if gdf.empty:
        return gdf.copy(), DISTANCE_CRS
    try:
        return gdf.to_crs(DISTANCE_CRS), DISTANCE_CRS
    except Exception:
        return gdf.to_crs(FALLBACK_DISTANCE_CRS), FALLBACK_DISTANCE_CRS


def _value(row: pd.Series, column: str, default: Any = "") -> Any:
    if column in row and pd.notna(row[column]):
        return row[column]
    return default


def _name(row: pd.Series, fallback: str = "Unnamed") -> str:
    for column in ("name", "Name", "NAME", "id", "ID"):
        if column in row and pd.notna(row[column]) and str(row[column]).strip():
            return str(row[column])
    return fallback


def _id(row: pd.Series, fallback: str) -> str:
    for column in ("id", "ID", "Id"):
        if column in row and pd.notna(row[column]) and str(row[column]).strip():
            return str(row[column])
    return fallback


def _nearest(source: pd.Series, candidates: gpd.GeoDataFrame) -> tuple[pd.Series | None, float | None]:
    if candidates.empty:
        return None, None
    distances = candidates.geometry.distance(source.geometry)
    nearest_idx = distances.idxmin()
    return candidates.loc[nearest_idx], float(distances.loc[nearest_idx])


def _round_distance(distance_m: float | None) -> float | None:
    if distance_m is None:
        return None
    return round(float(distance_m), 1)


def _risk_from_distance(distance_m: float, high_m: float, medium_m: float) -> str | None:
    if distance_m <= high_m:
        return "High"
    if distance_m <= medium_m:
        return "Medium"
    return None


def _assembly_rating(distance_m: float | None) -> str:
    if distance_m is None or distance_m > 1500:
        return "Weak"
    if distance_m <= 800:
        return "Suitable"
    return "Limited"


def _emergency_rating(distance_m: float | None) -> str:
    if distance_m is None or distance_m > 3000:
        return "Weak"
    if distance_m <= 1500:
        return "Good"
    return "Moderate"


def _route_recommendation(risk_level: str) -> str:
    if risk_level == "High Risk":
        return "Review or redesign this evacuation route before operational use."
    if risk_level == "Medium Risk":
        return "Assess route controls, signage, stewarding, and hazard mitigation."
    return "Keep route under review and validate with a real road or footpath network."


def _critical_recommendation(item_type: str, risk_level: str) -> str:
    if item_type in HAZARD_SOURCES:
        return "Review separation distances, emergency response plans, and exposure controls."
    if item_type in BOTTLENECK_TYPES:
        return "Assess crowd flow controls, stewarding, signage, and alternative exits."
    return "Review local mitigation and emergency planning controls."


def _prepare_points(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, str]:
    if gdf is None or gdf.empty or "infrarisk_type" not in gdf.columns:
        return gpd.GeoDataFrame(columns=["infrarisk_type", "geometry"], geometry="geometry", crs="EPSG:4326"), DISTANCE_CRS

    points = gdf[gdf.geometry.notna()].copy()
    if points.empty:
        return gpd.GeoDataFrame(columns=["infrarisk_type", "geometry"], geometry="geometry", crs="EPSG:4326"), DISTANCE_CRS
    if points.crs is None:
        points = points.set_crs("EPSG:4326")

    points = points.to_crs("EPSG:4326")
    points = points[points.geometry.geom_type.isin(["Point", "MultiPoint"])]
    if points.empty:
        return gpd.GeoDataFrame(columns=["infrarisk_type", "geometry"], geometry="geometry", crs="EPSG:4326"), DISTANCE_CRS

    exploded = points.explode(index_parts=False).reset_index(drop=True)
    projected, distance_crs = _to_distance_crs(exploded)
    return projected, distance_crs


def run_saferoute_analysis(gdf: gpd.GeoDataFrame) -> SafeRouteAnalysis:
    """Run venue risk, critical path, and critical point rules for SafeRoute Twin."""
    projected, distance_crs = _prepare_points(gdf)
    if projected.empty:
        return empty_analysis()

    venues = projected[projected["infrarisk_type"].isin(HIGH_OCCUPANCY_VENUES)]
    exits = projected[projected["infrarisk_type"].isin(EVACUATION_START_POINTS)]
    assembly_areas = projected[projected["infrarisk_type"].isin(SAFE_DESTINATIONS)]
    emergency_assets = projected[projected["infrarisk_type"].isin(EMERGENCY_SUPPORT)]
    hazards = projected[projected["infrarisk_type"].isin(HAZARD_SOURCES)]
    sensitive = projected[projected["infrarisk_type"].isin(SENSITIVE_RECEPTORS)]
    bottlenecks = projected[projected["infrarisk_type"].isin(BOTTLENECK_TYPES)]

    venue_summary_rows: list[dict[str, Any]] = []
    critical_rows: list[dict[str, Any]] = []
    path_rows: list[dict[str, Any]] = []

    for venue_idx, venue in venues.iterrows():
        hazard_distances = hazards.geometry.distance(venue.geometry) if not hazards.empty else pd.Series(dtype="float64")
        nearby_hazard_count = int((hazard_distances <= 500).sum()) if not hazard_distances.empty else 0
        high_hazard = bool((hazard_distances <= 150).any()) if not hazard_distances.empty else False
        medium_hazard = bool(((hazard_distances > 150) & (hazard_distances <= 500)).any()) if not hazard_distances.empty else False

        for hazard_idx, distance_m in hazard_distances[hazard_distances <= 500].items():
            hazard = hazards.loc[hazard_idx]
            risk_level = _risk_from_distance(float(distance_m), 150, 500) or "Medium"
            critical_rows.append(
                {
                    "item_id": _id(venue, f"venue-{venue_idx}"),
                    "item_name": _name(venue, f"venue-{venue_idx}"),
                    "item_type": str(venue["infrarisk_type"]),
                    "related_item": _name(hazard, f"hazard-{hazard_idx}"),
                    "related_item_type": str(hazard["infrarisk_type"]),
                    "distance_m": _round_distance(float(distance_m)),
                    "risk_level": risk_level,
                    "reason": f"Venue is within {round(float(distance_m))} m of {str(hazard['infrarisk_type']).replace('_', ' ')}.",
                    "recommendation": _critical_recommendation(str(hazard["infrarisk_type"]), risk_level),
                }
            )

        nearest_assembly, assembly_distance = _nearest(venue, assembly_areas)
        nearest_emergency, emergency_distance = _nearest(venue, emergency_assets)
        nearest_bottleneck, bottleneck_distance = _nearest(venue, bottlenecks)

        assembly_suitability = _assembly_rating(assembly_distance)
        emergency_rating = _emergency_rating(emergency_distance)
        bottleneck_high = bottleneck_distance is not None and bottleneck_distance <= 150
        bottleneck_medium = bottleneck_distance is not None and 150 < bottleneck_distance <= 300

        if nearest_bottleneck is not None and bottleneck_distance is not None and bottleneck_distance <= 300:
            risk_level = _risk_from_distance(bottleneck_distance, 150, 300) or "Medium"
            critical_rows.append(
                {
                    "item_id": _id(nearest_bottleneck, f"constraint-{nearest_bottleneck.name}"),
                    "item_name": _name(nearest_bottleneck, f"constraint-{nearest_bottleneck.name}"),
                    "item_type": str(nearest_bottleneck["infrarisk_type"]),
                    "related_item": _name(venue, f"venue-{venue_idx}"),
                    "related_item_type": str(venue["infrarisk_type"]),
                    "distance_m": _round_distance(bottleneck_distance),
                    "risk_level": risk_level,
                    "reason": f"Potential crowd movement constraint within {round(bottleneck_distance)} m of venue.",
                    "recommendation": _critical_recommendation(str(nearest_bottleneck["infrarisk_type"]), risk_level),
                }
            )

        if high_hazard or assembly_suitability == "Weak" or emergency_rating == "Weak" or bottleneck_high:
            overall_risk = "High"
        elif medium_hazard or assembly_suitability == "Limited" or emergency_rating == "Moderate" or bottleneck_medium:
            overall_risk = "Medium"
        else:
            overall_risk = "Low"

        venue_summary_rows.append(
            {
                "venue_id": _id(venue, f"venue-{venue_idx}"),
                "venue_name": _name(venue, f"venue-{venue_idx}"),
                "venue_type": str(venue["infrarisk_type"]),
                "capacity": _value(venue, "capacity", ""),
                "nearby_hazard_count": nearby_hazard_count,
                "nearest_assembly_area": _name(nearest_assembly, "") if nearest_assembly is not None else "",
                "assembly_distance_m": _round_distance(assembly_distance),
                "assembly_suitability": assembly_suitability,
                "nearest_emergency_support": _name(nearest_emergency, "") if nearest_emergency is not None else "",
                "emergency_support_distance_m": _round_distance(emergency_distance),
                "emergency_support_rating": emergency_rating,
                "overall_risk_level": overall_risk,
            }
        )

    path_analysis_rows: list[dict[str, Any]] = []
    for exit_idx, exit_point in exits.iterrows():
        nearest_assembly, assembly_distance = _nearest(exit_point, assembly_areas)
        if nearest_assembly is None or assembly_distance is None:
            path_analysis_rows.append(
                {
                    "exit_id": _id(exit_point, f"exit-{exit_idx}"),
                    "exit_name": _name(exit_point, f"exit-{exit_idx}"),
                    "nearest_assembly_area": "",
                    "distance_to_assembly_m": None,
                    "nearest_path_hazard": "",
                    "hazard_distance_to_path_m": None,
                    "route_risk_level": "High Risk",
                    "reason": "No assembly area is available for this exit.",
                    "recommendation": "Add or identify a safe assembly area before route planning.",
                }
            )
            continue

        line = LineString([exit_point.geometry, nearest_assembly.geometry])
        nearest_path_hazard, path_hazard_distance = _nearest(pd.Series({"geometry": line}), hazards)
        if path_hazard_distance is not None and path_hazard_distance <= 100:
            route_risk = "High Risk"
        elif path_hazard_distance is not None and path_hazard_distance <= 250:
            route_risk = "Medium Risk"
        else:
            route_risk = "Lower Risk"

        if nearest_path_hazard is not None and path_hazard_distance is not None:
            reason = (
                f"Evacuation path from {_name(exit_point, f'exit-{exit_idx}')} to "
                f"{_name(nearest_assembly, 'assembly area')} passes within {round(path_hazard_distance)} m of "
                f"{str(nearest_path_hazard['infrarisk_type']).replace('_', ' ')}."
            )
            nearest_hazard_name = _name(nearest_path_hazard, f"hazard-{nearest_path_hazard.name}")
        else:
            reason = (
                f"Evacuation path from {_name(exit_point, f'exit-{exit_idx}')} to "
                f"{_name(nearest_assembly, 'assembly area')} has no mapped hazard source nearby."
            )
            nearest_hazard_name = ""

        path_analysis_rows.append(
            {
                "exit_id": _id(exit_point, f"exit-{exit_idx}"),
                "exit_name": _name(exit_point, f"exit-{exit_idx}"),
                "nearest_assembly_area": _name(nearest_assembly, "assembly area"),
                "distance_to_assembly_m": _round_distance(assembly_distance),
                "nearest_path_hazard": nearest_hazard_name,
                "hazard_distance_to_path_m": _round_distance(path_hazard_distance),
                "route_risk_level": route_risk,
                "reason": reason,
                "recommendation": _route_recommendation(route_risk),
            }
        )
        path_rows.append(
            {
                "exit_name": _name(exit_point, f"exit-{exit_idx}"),
                "assembly_name": _name(nearest_assembly, "assembly area"),
                "route_risk_level": route_risk,
                "reason": reason,
                "geometry": line,
            }
        )

    for hazard_idx, hazard in hazards.iterrows():
        receptor_distances = sensitive.geometry.distance(hazard.geometry) if not sensitive.empty else pd.Series(dtype="float64")
        for receptor_idx, distance_m in receptor_distances[receptor_distances <= 300].items():
            receptor = sensitive.loc[receptor_idx]
            if hazard_idx == receptor_idx:
                continue
            risk_level = _risk_from_distance(float(distance_m), 150, 300) or "Medium"
            critical_rows.append(
                {
                    "item_id": _id(hazard, f"hazard-{hazard_idx}"),
                    "item_name": _name(hazard, f"hazard-{hazard_idx}"),
                    "item_type": str(hazard["infrarisk_type"]),
                    "related_item": _name(receptor, f"receptor-{receptor_idx}"),
                    "related_item_type": str(receptor["infrarisk_type"]),
                    "distance_m": _round_distance(float(distance_m)),
                    "risk_level": risk_level,
                    "reason": f"Hazard source is within {round(float(distance_m))} m of sensitive receptor.",
                    "recommendation": _critical_recommendation(str(hazard["infrarisk_type"]), risk_level),
                }
            )

    buffer_rows: list[dict[str, Any]] = []
    for _, venue in venues.iterrows():
        buffer_rows.append(
            {
                "buffer_type": "500 m venue buffer",
                "source_name": _name(venue, "venue"),
                "threshold_m": 500,
                "geometry": venue.geometry.buffer(500),
            }
        )
    for _, hazard in hazards.iterrows():
        buffer_rows.append(
            {
                "buffer_type": "500 m hazard buffer",
                "source_name": _name(hazard, "hazard"),
                "threshold_m": 500,
                "geometry": hazard.geometry.buffer(500),
            }
        )
    for _, assembly in assembly_areas.iterrows():
        buffer_rows.append(
            {
                "buffer_type": "800 m assembly area buffer",
                "source_name": _name(assembly, "assembly area"),
                "threshold_m": 800,
                "geometry": assembly.geometry.buffer(800),
            }
        )

    venue_summary = pd.DataFrame(venue_summary_rows, columns=VENUE_SUMMARY_COLUMNS)
    path_analysis = pd.DataFrame(path_analysis_rows, columns=PATH_ANALYSIS_COLUMNS)
    critical_points = pd.DataFrame(critical_rows, columns=CRITICAL_POINTS_COLUMNS)

    buffers = (
        gpd.GeoDataFrame(buffer_rows, geometry="geometry", crs=distance_crs).to_crs("EPSG:4326")
        if buffer_rows
        else gpd.GeoDataFrame(columns=BUFFER_COLUMNS, geometry="geometry", crs="EPSG:4326")
    )
    paths = (
        gpd.GeoDataFrame(path_rows, geometry="geometry", crs=distance_crs).to_crs("EPSG:4326")
        if path_rows
        else gpd.GeoDataFrame(columns=PATH_COLUMNS, geometry="geometry", crs="EPSG:4326")
    )

    return SafeRouteAnalysis(
        venue_summary=venue_summary,
        critical_path_analysis=path_analysis,
        critical_points=critical_points,
        buffers=buffers,
        paths=paths,
    )
