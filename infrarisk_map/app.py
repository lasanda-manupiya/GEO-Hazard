"""Streamlit entry point for the SafeRoute Twin MVP."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from utils.file_loader import combine_layers, load_uploaded_file
from utils.hazard_engine import build_risk_buffers, run_hazard_detection
from utils.map_builder import create_map
from utils.saferoute_engine import (
    EMERGENCY_SUPPORT,
    EVACUATION_START_POINTS,
    HAZARD_SOURCES,
    HIGH_OCCUPANCY_VENUES,
    SAFE_DESTINATIONS,
    run_saferoute_analysis,
)

st.set_page_config(page_title="SafeRoute Twin", page_icon="🛡️", layout="wide")

SAFE_ROUTE_CSV_COLUMNS = [
    "id",
    "name",
    "type",
    "latitude",
    "longitude",
    "capacity",
    "status",
    "risk_category",
    "priority",
    "notes",
]


@st.cache_data(show_spinner=False)
def _to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _load_layers(uploaded_files):
    layers = []
    errors = []
    for uploaded_file in uploaded_files:
        try:
            layer = load_uploaded_file(uploaded_file)
            layer["source_file"] = uploaded_file.name
            layers.append(layer)
        except Exception as exc:  # Streamlit should show clear user-facing errors.
            errors.append(f"{uploaded_file.name}: {exc}")
    return layers, errors


def _metric_count(gdf, accepted_types: set[str]) -> int:
    if gdf is None or gdf.empty or "infrarisk_type" not in gdf.columns:
        return 0
    return int(gdf["infrarisk_type"].isin(accepted_types).sum())


st.title("SafeRoute Twin")
st.caption("A digital twin prototype for venue risk, emergency route planning and transport resilience.")

st.warning(
    "This is an MVP prototype. The straight-line path is only an early indication and is not a real road network route. "
    "Future versions should use road and footpath network data from OpenStreetMap or Ordnance Survey."
)

with st.sidebar:
    st.header("Upload data")
    st.write("Supported files: CSV, GeoJSON/JSON, and zipped Shapefiles.")
    uploaded_files = st.file_uploader(
        "Choose mapping files",
        type=["csv", "geojson", "json", "zip"],
        accept_multiple_files=True,
    )
    st.divider()
    st.subheader("SafeRoute Twin CSV columns")
    st.code(",".join(SAFE_ROUTE_CSV_COLUMNS), language="text")
    st.write("Allowed venue and emergency planning point types include:")
    st.code(
        "stadium, concert_hall, shopping_mall, transport_hub, event_venue, exit_gate, "
        "assembly_area, fire_station, police_station, ambulance_station, hospital, fuel_station, "
        "factory, industrial_site, substation, school, residential, bottleneck, crossing_point, "
        "road_access_point, unknown",
        language="text",
    )
    st.info("Existing InfraRisk CSV, GeoJSON and zipped Shapefile uploads are still supported.")

layers, load_errors = _load_layers(uploaded_files or [])
for error in load_errors:
    st.error(error)

combined = combine_layers(layers)
hazards = run_hazard_detection(combined)
legacy_buffers = build_risk_buffers(combined)
saferoute_analysis = run_saferoute_analysis(combined)
if not legacy_buffers.empty and not saferoute_analysis.buffers.empty:
    map_buffers = gpd.GeoDataFrame(
        pd.concat([legacy_buffers, saferoute_analysis.buffers], ignore_index=True),
        geometry="geometry",
        crs="EPSG:4326",
    )
elif not legacy_buffers.empty:
    map_buffers = legacy_buffers
else:
    map_buffers = saferoute_analysis.buffers

st.subheader("Venue Emergency Planning Analysis")

kpi_cols = st.columns(7)
kpi_cols[0].metric("Venues", _metric_count(combined, HIGH_OCCUPANCY_VENUES))
kpi_cols[1].metric("Exits", _metric_count(combined, EVACUATION_START_POINTS))
kpi_cols[2].metric("Assembly areas", _metric_count(combined, SAFE_DESTINATIONS))
kpi_cols[3].metric("Hazards", _metric_count(combined, HAZARD_SOURCES))
kpi_cols[4].metric("Emergency support", _metric_count(combined, EMERGENCY_SUPPORT))
kpi_cols[5].metric(
    "High risk routes",
    int((saferoute_analysis.critical_path_analysis["route_risk_level"] == "High Risk").sum())
    if not saferoute_analysis.critical_path_analysis.empty
    else 0,
)
kpi_cols[6].metric(
    "High risk venues",
    int((saferoute_analysis.venue_summary["overall_risk_level"] == "High").sum())
    if not saferoute_analysis.venue_summary.empty
    else 0,
)

st.subheader("Interactive map")
if combined.empty:
    st.info("Upload one or more files to display venue, emergency planning and hazard layers.")

fmap = create_map(combined, map_buffers, saferoute_analysis.paths)
st_folium(fmap, width=None, height=620)

venue_tab, path_tab, critical_tab, legacy_tab = st.tabs(
    ["Venue Risk Summary", "Critical Path Analysis", "Critical Points and Hazards", "Existing hazard checks"]
)

with venue_tab:
    if saferoute_analysis.venue_summary.empty:
        st.info("No high occupancy venues were found in the uploaded data.")
    else:
        st.dataframe(saferoute_analysis.venue_summary, use_container_width=True, hide_index=True)
    st.download_button(
        "Download venue risk summary CSV",
        data=_to_csv_bytes(saferoute_analysis.venue_summary),
        file_name="saferoute_venue_risk_summary.csv",
        mime="text/csv",
        disabled=saferoute_analysis.venue_summary.empty,
    )

with path_tab:
    if saferoute_analysis.critical_path_analysis.empty:
        st.info("No exit gates with assembly-area route analysis were found in the uploaded data.")
    else:
        st.dataframe(saferoute_analysis.critical_path_analysis, use_container_width=True, hide_index=True)
    st.download_button(
        "Download critical path analysis CSV",
        data=_to_csv_bytes(saferoute_analysis.critical_path_analysis),
        file_name="saferoute_critical_path_analysis.csv",
        mime="text/csv",
        disabled=saferoute_analysis.critical_path_analysis.empty,
    )

with critical_tab:
    if saferoute_analysis.critical_points.empty:
        st.success("No SafeRoute critical point or hazard issues were detected for the uploaded data.")
    else:
        st.dataframe(saferoute_analysis.critical_points, use_container_width=True, hide_index=True)
    st.download_button(
        "Download critical points and hazards CSV",
        data=_to_csv_bytes(saferoute_analysis.critical_points),
        file_name="saferoute_critical_points_and_hazards.csv",
        mime="text/csv",
        disabled=saferoute_analysis.critical_points.empty,
    )

with legacy_tab:
    st.write("Existing InfraRisk checks are retained as supplementary screening rules.")
    metric_cols = st.columns(5)
    metric_cols[0].metric("Uploaded layers", len(layers))
    metric_cols[1].metric("Total features", len(combined))
    metric_cols[2].metric("Hazards detected", len(hazards))
    metric_cols[3].metric("High risks", int((hazards["risk_level"] == "High").sum()) if not hazards.empty else 0)
    metric_cols[4].metric("Medium risks", int((hazards["risk_level"] == "Medium").sum()) if not hazards.empty else 0)

    if hazards.empty:
        st.success("No legacy MVP hazards detected for the uploaded data.")
    else:
        st.dataframe(hazards, use_container_width=True, hide_index=True)

    st.download_button(
        "Download hazard results CSV",
        data=_to_csv_bytes(hazards),
        file_name="infrarisk_hazard_results.csv",
        mime="text/csv",
        disabled=hazards.empty,
    )
