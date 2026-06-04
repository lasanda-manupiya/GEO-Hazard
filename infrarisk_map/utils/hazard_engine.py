"""Rule-based hazard detection for InfraRisk Map."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import geopandas as gpd
import pandas as pd

DISTANCE_CRS = "EPSG:27700"
FALLBACK_DISTANCE_CRS = "EPSG:3857"


@dataclass(frozen=True)
class DistanceRule:
    hazard_type: str
    source_types: tuple[str, ...]
    target_types: tuple[str, ...]
    threshold_m: float
    high_threshold_m: float
    recommendation: str


@dataclass(frozen=True)
class IntersectsRule:
    hazard_type: str
    source_types: tuple[str, ...]
    target_types: tuple[str, ...]
    recommendation: str


DISTANCE_RULES = (
    DistanceRule(
        hazard_type="Fuel station near school",
        source_types=("fuel_station",),
        target_types=("school",),
        threshold_m=250,
        high_threshold_m=100,
        recommendation="Review emergency access, public safety controls, and planning separation distance.",
    ),
    DistanceRule(
        hazard_type="Fuel station near residential area",
        source_types=("fuel_station",),
        target_types=("residential", "building"),
        threshold_m=100,
        high_threshold_m=50,
        recommendation="Review fire safety controls, evacuation routes, and local exposure of residents.",
    ),
    DistanceRule(
        hazard_type="Factory near river",
        source_types=("factory", "industrial_site"),
        target_types=("river",),
        threshold_m=500,
        high_threshold_m=250,
        recommendation="Review pollution prevention controls, drainage pathways, and spill response plans.",
    ),
)

INTERSECTS_RULES = (
    IntersectsRule(
        hazard_type="Hospital in flood zone",
        source_types=("hospital",),
        target_types=("flood_zone",),
        recommendation="Review flood resilience, continuity planning, safe access, and emergency power arrangements.",
    ),
    IntersectsRule(
        hazard_type="Substation in flood zone",
        source_types=("substation",),
        target_types=("flood_zone",),
        recommendation="Review flood protection, electrical resilience, safe isolation, and service continuity plans.",
    ),
)


def _name(row: pd.Series, fallback: str) -> str:
    for column in ("name", "Name", "NAME", "id", "ID"):
        if column in row and pd.notna(row[column]) and str(row[column]).strip():
            return str(row[column])
    return fallback


def _to_distance_crs(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, str]:
    """Project data for metre-based distance calculations."""
    if gdf.empty:
        return gdf.copy(), DISTANCE_CRS
    try:
        return gdf.to_crs(DISTANCE_CRS), DISTANCE_CRS
    except Exception:
        return gdf.to_crs(FALLBACK_DISTANCE_CRS), FALLBACK_DISTANCE_CRS


def _risk_level(distance_m: float, high_threshold_m: float) -> str:
    return "High" if distance_m <= high_threshold_m else "Medium"


def _distance_reason(rule: DistanceRule, distance_m: float, target_type: str) -> str:
    rounded = round(distance_m)
    if rule.hazard_type == "Fuel station near school":
        return f"Fuel station is within {rounded} m of a school."
    if rule.hazard_type == "Fuel station near residential area":
        return f"Fuel station is within {rounded} m of a residential or building asset."
    if rule.hazard_type == "Factory near river":
        source_label = "Factory or industrial site"
        return f"{source_label} is within {rounded} m of a {target_type.replace('_', ' ')}."
    return f"Source asset is within {rounded} m of target asset."


def run_hazard_detection(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """Run all MVP hazard rules and return a tabular result set."""
    columns = [
        "hazard_type",
        "source_name",
        "source_type",
        "target_name",
        "target_type",
        "distance_m",
        "risk_level",
        "reason",
        "recommendation",
    ]
    if gdf is None or gdf.empty or "infrarisk_type" not in gdf.columns:
        return pd.DataFrame(columns=columns)

    gdf = gdf[gdf.geometry.notna()].copy()
    if gdf.empty:
        return pd.DataFrame(columns=columns)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")

    projected, _ = _to_distance_crs(gdf)
    results: list[dict[str, object]] = []

    for rule in DISTANCE_RULES:
        sources = projected[projected["infrarisk_type"].isin(rule.source_types)]
        targets = projected[projected["infrarisk_type"].isin(rule.target_types)]
        if sources.empty or targets.empty:
            continue
        for source_idx, source in sources.iterrows():
            for target_idx, target in targets.iterrows():
                if source_idx == target_idx:
                    continue
                distance_m = float(source.geometry.distance(target.geometry))
                if distance_m <= rule.threshold_m:
                    source_type = str(source["infrarisk_type"])
                    target_type = str(target["infrarisk_type"])
                    results.append(
                        {
                            "hazard_type": rule.hazard_type,
                            "source_name": _name(source, f"source-{source_idx}"),
                            "source_type": source_type,
                            "target_name": _name(target, f"target-{target_idx}"),
                            "target_type": target_type,
                            "distance_m": round(distance_m, 1),
                            "risk_level": _risk_level(distance_m, rule.high_threshold_m),
                            "reason": _distance_reason(rule, distance_m, target_type),
                            "recommendation": rule.recommendation,
                        }
                    )

    for rule in INTERSECTS_RULES:
        sources = projected[projected["infrarisk_type"].isin(rule.source_types)]
        targets = projected[projected["infrarisk_type"].isin(rule.target_types)]
        if sources.empty or targets.empty:
            continue
        for source_idx, source in sources.iterrows():
            for target_idx, target in targets.iterrows():
                if source.geometry.intersects(target.geometry):
                    source_type = str(source["infrarisk_type"])
                    target_type = str(target["infrarisk_type"])
                    results.append(
                        {
                            "hazard_type": rule.hazard_type,
                            "source_name": _name(source, f"source-{source_idx}"),
                            "source_type": source_type,
                            "target_name": _name(target, f"target-{target_idx}"),
                            "target_type": target_type,
                            "distance_m": 0.0,
                            "risk_level": "High",
                            "reason": f"{source_type.replace('_', ' ').title()} intersects a flood zone.",
                            "recommendation": rule.recommendation,
                        }
                    )

    return pd.DataFrame(results, columns=columns)


def build_risk_buffers(gdf: gpd.GeoDataFrame, rules: Iterable[DistanceRule] = DISTANCE_RULES) -> gpd.GeoDataFrame:
    """Build display-ready EPSG:4326 buffer polygons around distance-rule source assets."""
    if gdf is None or gdf.empty or "infrarisk_type" not in gdf.columns:
        return gpd.GeoDataFrame(columns=["hazard_type", "threshold_m", "geometry"], geometry="geometry", crs="EPSG:4326")
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")

    projected, distance_crs = _to_distance_crs(gdf[gdf.geometry.notna()].copy())
    buffers = []
    for rule in rules:
        sources = projected[projected["infrarisk_type"].isin(rule.source_types)]
        for _, source in sources.iterrows():
            buffers.append(
                {
                    "hazard_type": rule.hazard_type,
                    "source_name": _name(source, "source"),
                    "threshold_m": rule.threshold_m,
                    "risk_level": "Buffer",
                    "geometry": source.geometry.buffer(rule.threshold_m),
                }
            )

    if not buffers:
        return gpd.GeoDataFrame(columns=["hazard_type", "threshold_m", "geometry"], geometry="geometry", crs="EPSG:4326")
    return gpd.GeoDataFrame(buffers, geometry="geometry", crs=distance_crs).to_crs("EPSG:4326")
