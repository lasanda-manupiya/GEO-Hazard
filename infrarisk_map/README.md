# SafeRoute Twin

SafeRoute Twin is a Python Streamlit MVP for venue safety, emergency route planning, critical point identification, and transport resilience screening around high occupancy public places.

It builds on the original InfraRisk Map prototype by keeping CSV, GeoJSON, JSON, and zipped Shapefile upload support while adding venue-focused emergency planning rules for places such as stadiums, concert halls, shopping malls, transport hubs, and event venues.

## What SafeRoute Twin does

SafeRoute Twin helps users upload point and geospatial datasets, view them on an interactive Folium/Leaflet map, and generate early-stage emergency planning tables for:

- high occupancy venue risk summaries
- exit-gate to assembly-area critical path checks
- nearby hazards, sensitive receptors, and crowd movement constraints
- supporting emergency service coverage around venues

The app automatically classifies uploaded features into planning groups:

| Group | Types |
| --- | --- |
| High occupancy venues | `stadium`, `concert_hall`, `shopping_mall`, `transport_hub`, `event_venue` |
| Evacuation start points | `exit_gate` |
| Safe destinations | `assembly_area` |
| Emergency support | `fire_station`, `police_station`, `ambulance_station`, `hospital` |
| Hazard sources | `fuel_station`, `factory`, `industrial_site`, `substation` |
| Sensitive receptors | `school`, `residential`, `hospital` |
| Route constraints | `bottleneck`, `crossing_point`, `road_access_point` |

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
        saferoute_engine.py
```

## Supported input file types

The upload panel accepts multiple files with these extensions:

- `.csv`
- `.geojson`
- `.json`
- `.zip` containing a Shapefile

Uploaded files are handled by Streamlit's file uploader and read in memory where possible. Zipped Shapefiles are temporarily written to a temporary directory, extracted, read, and then cleaned up.

CSV files are converted to Shapely point geometries using latitude and longitude columns. GeoJSON, JSON, and Shapefile layers are normalised to `EPSG:4326` for display.

## SafeRoute Twin CSV format

The recommended venue emergency planning CSV structure is:

```csv
id,name,type,latitude,longitude,capacity,status,risk_category,priority,notes
```

Required coordinate columns:

```text
latitude,longitude
```

Recommended planning columns:

| Column | Description |
| --- | --- |
| `id` | Unique asset, venue, exit, hazard, or route constraint identifier. |
| `name` | Human-readable name shown in map popups and result tables. |
| `type` | Feature type used for automatic SafeRoute classification. |
| `latitude` | WGS84 latitude. |
| `longitude` | WGS84 longitude. |
| `capacity` | Venue or asset capacity where known. |
| `status` | Operational status, such as open, closed, planned, or temporary. |
| `risk_category` | Local risk grouping or category label. |
| `priority` | Local planning priority. |
| `notes` | Free-text operational notes shown in marker popups. |

Allowed `type` values are:

```text
stadium
concert_hall
shopping_mall
transport_hub
event_venue
exit_gate
assembly_area
fire_station
police_station
ambulance_station
hospital
fuel_station
factory
industrial_site
substation
school
residential
bottleneck
crossing_point
road_access_point
unknown
```

The app also preserves existing InfraRisk aliases and legacy infrastructure types such as `river`, `road`, `flood_zone`, and `building` for the supplementary hazard checks.

## Venue emergency planning rules included

Distances are calculated in metres after projecting uploaded `EPSG:4326` data to `EPSG:27700`. If that projection fails, the app falls back to `EPSG:3857`.

| Rule | Logic | Risk or rating |
| --- | --- | --- |
| Venue near hazard | For each high occupancy venue, check fuel stations, factories, industrial sites, or substations within 500 m. | 0-150 m = High; 150-500 m = Medium. |
| Venue has nearby assembly area | For each high occupancy venue, find the nearest assembly area. | Within 800 m = Suitable; 800-1500 m = Limited; greater than 1500 m or missing = Weak. |
| Venue has emergency support nearby | For each high occupancy venue, find the nearest fire station, police station, ambulance station, or hospital. | Within 1500 m = Good; 1500-3000 m = Moderate; greater than 3000 m or missing = Weak. |
| Exit to assembly area path risk | For each exit gate, draw a straight line to the nearest assembly area and measure how close hazard sources are to that line. | Within 100 m = High Risk; within 250 m = Medium Risk; otherwise Lower Risk. |
| Bottleneck near venue | For each venue, check bottlenecks or crossing points within 300 m. | 0-150 m = High; 150-300 m = Medium. |
| Sensitive receptor near hazard | For each hazard source, check schools, residential features, or hospitals within 300 m. | 0-150 m = High; 150-300 m = Medium. |

Overall venue risk is scored as:

- **High** if any high nearby hazard exists, no assembly area is within 1500 m, no emergency support is within 3000 m, or a bottleneck is within 150 m.
- **Medium** if any medium nearby hazard exists, the nearest assembly area is 800-1500 m away, emergency support is 1500-3000 m away, or a bottleneck is 150-300 m away.
- **Low** if no major hazards are nearby, an assembly area is within 800 m, emergency support is within 1500 m, and no bottleneck is within 300 m.

## Output tables and downloads

The main dashboard section, **Venue Emergency Planning Analysis**, creates three downloadable CSV result tables:

### Venue Risk Summary

```text
venue_id, venue_name, venue_type, capacity, nearby_hazard_count,
nearest_assembly_area, assembly_distance_m, assembly_suitability,
nearest_emergency_support, emergency_support_distance_m,
emergency_support_rating, overall_risk_level
```

### Critical Path Analysis

```text
exit_id, exit_name, nearest_assembly_area, distance_to_assembly_m,
nearest_path_hazard, hazard_distance_to_path_m, route_risk_level,
reason, recommendation
```

### Critical Points and Hazards

```text
item_id, item_name, item_type, related_item, related_item_type,
distance_m, risk_level, reason, recommendation
```

The app also retains the existing InfraRisk supplementary hazard table and download.

## Map visualisation

The Folium map displays all uploaded features. Point markers use different colours/icons for:

- high occupancy venues
- exits
- assembly areas
- emergency services
- hazards
- sensitive receptors
- bottlenecks and route constraints

Marker popups show:

```text
name, type, capacity, risk_category, priority, notes
```

The map also shows transparent planning buffers and route overlays:

- 500 m around venues
- 500 m around hazards
- 800 m around assembly areas
- straight-line critical paths from each `exit_gate` to the nearest `assembly_area`

Critical path lines are coloured by route risk level:

- High Risk = red
- Medium Risk = amber
- Lower Risk = green

## Existing InfraRisk checks retained

The supplementary legacy checks remain available where possible:

| Rule | Source | Target | Condition | Risk levels |
| --- | --- | --- | --- | --- |
| Fuel station near school | `fuel_station` | `school` | within 250 m | 0-100 m High; 100-250 m Medium |
| Fuel station near residential area | `fuel_station` | `residential` or `building` | within 100 m | 0-50 m High; 50-100 m Medium |
| Factory near river | `factory` or `industrial_site` | `river` | within 500 m | 0-250 m High; 250-500 m Medium |
| Hospital in flood zone | `hospital` | `flood_zone` | intersects | High |
| Substation in flood zone | `substation` | `flood_zone` | intersects | High |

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

## How to run the app

From the `infrarisk_map/` folder:

```bash
streamlit run app.py
```

Then open the local Streamlit URL shown in the terminal.

## Known MVP limitations

- This is an MVP prototype and should not be used as the only basis for operational safety decisions.
- The straight-line path is only an early indication and is not a real road network route.
- Future versions should use road and footpath network data from OpenStreetMap or Ordnance Survey.
- The app does not yet use a database, live feeds, agent simulation, or 3D models.
- It does not validate official planning regulations, emergency service standards, or statutory consultation zones.
- Distance-based rules are indicative only and should not be treated as legal or regulatory advice.
- Uploaded data quality, geometry validity, and coordinate accuracy directly affect results.
- The `EPSG:27700` distance workflow is best suited to UK data; non-UK datasets may need local projected coordinate systems in a future version.
