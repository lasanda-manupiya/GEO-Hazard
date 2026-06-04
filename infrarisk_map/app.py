"""Streamlit entry point for the InfraRisk Map MVP."""

from __future__ import annotations

import streamlit as st
from streamlit_folium import st_folium

from utils.file_loader import combine_layers, load_uploaded_file
from utils.hazard_engine import build_risk_buffers, run_hazard_detection
from utils.map_builder import create_map

st.set_page_config(page_title="InfraRisk Map", page_icon="🗺️", layout="wide")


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


st.title("InfraRisk Map")
st.caption("Upload infrastructure data, map assets, and detect nearby hazards.")

with st.sidebar:
    st.header("Upload data")
    st.write("Supported files: CSV, GeoJSON/JSON, and zipped Shapefiles.")
    uploaded_files = st.file_uploader(
        "Choose mapping files",
        type=["csv", "geojson", "json", "zip"],
        accept_multiple_files=True,
    )
    st.divider()
    st.subheader("CSV columns")
    st.code("id,name,type,latitude,longitude", language="text")
    st.info("Tip: try the files in sample_data/ for a quick Watford demo.")

layers, load_errors = _load_layers(uploaded_files or [])
for error in load_errors:
    st.error(error)

combined = combine_layers(layers)
hazards = run_hazard_detection(combined)
buffers = build_risk_buffers(combined)

metric_cols = st.columns(5)
metric_cols[0].metric("Uploaded layers", len(layers))
metric_cols[1].metric("Total features", len(combined))
metric_cols[2].metric("Hazards detected", len(hazards))
metric_cols[3].metric("High risks", int((hazards["risk_level"] == "High").sum()) if not hazards.empty else 0)
metric_cols[4].metric("Medium risks", int((hazards["risk_level"] == "Medium").sum()) if not hazards.empty else 0)

st.subheader("Interactive map")
if combined.empty:
    st.info("Upload one or more files to display infrastructure and hazard layers.")

fmap = create_map(combined, buffers)
st_folium(fmap, width=None, height=620)

st.subheader("Hazard results")
if hazards.empty:
    st.success("No MVP hazards detected for the uploaded data.")
else:
    st.dataframe(hazards, use_container_width=True, hide_index=True)

csv_bytes = hazards.to_csv(index=False).encode("utf-8")
st.download_button(
    "Download hazard results CSV",
    data=csv_bytes,
    file_name="infrarisk_hazard_results.csv",
    mime="text/csv",
    disabled=hazards.empty,
)
