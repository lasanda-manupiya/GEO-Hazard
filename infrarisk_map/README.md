# InfraRisk Map

InfraRisk Map is a free Python Streamlit MVP for uploading infrastructure and hazard mapping files, viewing them on an interactive Leaflet map, and running simple rule-based proximity/intersection checks.

The prototype is designed for quick screening workflows such as:

- fuel station near school
- fuel station near residential or building asset
- factory near river
- hospital in flood zone
- substation in flood zone

It uses only open source/free Python libraries: Streamlit, Pandas, GeoPandas, Shapely, Folium, streamlit-folium, PyProj, Fiona, and Pyogrio.

## Project structure

```text
infrarisk_map/
    app.py
    requirements.txt
    README.md
    sample_data/
        schools.csv
        fuel_stations.csv
        factories.csv
        rivers.geojson
    utils/
        __init__.py
        file_loader.py
        hazard_engine.py
        map_builder.py
```

## Install dependencies

From this folder, create and activate a virtual environment, then install requirements:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

## Run the app

```bash
streamlit run app.py
```

Then open the local Streamlit URL shown in the terminal.

## Supported file types

The upload panel accepts multiple files with these extensions:

- `.csv`
- `.geojson`
- `.json`
- `.zip` containing a Shapefile

Uploaded files are handled by Streamlit's file uploader and read in memory where possible. Zipped Shapefiles are temporarily written to a temporary directory, extracted, read, and then cleaned up.

## CSV format

CSV files must include these columns:

```csv
id,name,type,latitude,longitude
```

Optional columns are preserved and can include:

```text
status,owner,capacity,condition,last_inspection,risk_category
```

Example:

```csv
id,name,type,latitude,longitude,status,owner,risk_category
SCH-001,Cassiobury Primary School,school,51.65955,-0.41615,open,Watford Borough Council,community
FUEL-001,Watford Junction Petrol Station,petrol,51.66345,-0.39810,open,Example Fuels Ltd,hazardous_material
```

CSV latitude and longitude are converted to Shapely point geometries and assigned CRS `EPSG:4326`.

## Layer classification

Each layer/entity is classified from the `type` column when available, or from the uploaded filename when a `type` column is not present.

Recognised types are:

- `fuel_station`
- `school`
- `hospital`
- `factory`
- `industrial_site`
- `river`
- `road`
- `flood_zone`
- `substation`
- `residential`
- `building`
- `unknown`

Common aliases are normalised. For example:

- `fuel`, `petrol`, `gas_station` → `fuel_station`
- `school`, `primary_school`, `secondary_school` → `school`
- `factory`, `industrial`, `industrial_site` → `factory` or `industrial_site`
- `river`, `watercourse`, `stream` → `river`
- `hospital`, `healthcare` → `hospital`

## Hazard rules included

Distances are calculated in metres after projecting from `EPSG:4326` to `EPSG:27700`. If that projection fails, the app falls back to `EPSG:3857`.

| Rule | Source | Target | Condition | Risk levels |
| --- | --- | --- | --- | --- |
| Fuel station near school | `fuel_station` | `school` | within 250 m | 0-100 m High; 100-250 m Medium |
| Fuel station near residential area | `fuel_station` | `residential` or `building` | within 100 m | 0-50 m High; 50-100 m Medium |
| Factory near river | `factory` or `industrial_site` | `river` | within 500 m | 0-250 m High; 250-500 m Medium |
| Hospital in flood zone | `hospital` | `flood_zone` | intersects | High |
| Substation in flood zone | `substation` | `flood_zone` | intersects | High |

The results table includes:

```text
hazard_type,source_name,source_type,target_name,target_type,distance_m,risk_level,reason,recommendation
```

A CSV download button exports the current hazard results.

## Map visualisation

The app uses Folium and streamlit-folium to display an interactive Leaflet map in Streamlit.

- The map automatically centres and fits to uploaded data bounds.
- Point assets are displayed as coloured markers with popups.
- Polygon and line assets are displayed as GeoJSON overlays.
- Distance-rule buffers are generated in a projected CRS and converted back to `EPSG:4326` for display.
- A layer control lets users toggle uploaded asset types and risk buffers.

## Sample data

The `sample_data/` folder contains fake but realistic coordinates around Watford, UK:

- schools, a hospital, a substation, and residential/building points in `schools.csv`
- fuel stations in `fuel_stations.csv`
- a factory in `factories.csv`
- a simple river LineString in `rivers.geojson`

Use these files to test the MVP quickly.

## Known MVP limitations

- This is a prototype.
- It does not yet use a database.
- It does not yet support 3D models.
- It does not validate official planning regulations.
- Distance-based rules are indicative only and should not be treated as legal or regulatory advice.
- Uploaded data quality, geometry validity, and coordinate accuracy directly affect results.
- The `EPSG:27700` distance workflow is best suited to UK data; non-UK datasets may need local projected coordinate systems in a future version.
