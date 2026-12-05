# Shapefile Area Calculator — DoWR Odisha

A public web application for computing feature-wise polygon area from a zipped ESRI Shapefile.

**Developer credit:** Er. Priyabrata Nayak, Department of Water Resources, Government of Odisha.

## Features

- Upload one polygon shapefile as a ZIP archive.
- Choose an area calculation CRS.
- Compute per-feature area in square metres, hectares and square kilometres.
- Download the output Shapefile (with attributes) and Excel workbook in one ZIP.
- Temporary server-side processing; uploaded and generated files are not intentionally persisted.

## Input requirements

Create a ZIP containing all components of one shapefile, at minimum:

- `name.shp`
- `name.shx`
- `name.dbf`
- `name.prj`

The `.prj` file is required so the source CRS is known. Only Polygon and MultiPolygon data are supported. Maximum upload size is 100 MB.

## Run locally (Windows)

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## Deploy publicly with GitHub + Render

GitHub Pages cannot run the GeoPandas/Python processing backend. Use GitHub to store the source code and Render (or another Python web host) to run the application.

1. Create a new **public** repository on GitHub.
2. Upload all files and folders from this project.
3. In Render, choose **New → Web Service** and connect the GitHub repository.
4. Render should detect `render.yaml`. If asked, use:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn --workers 1 --threads 4 --timeout 180 app:app`
5. Deploy. Render will provide a public HTTPS URL.

The free hosting plan may sleep when idle and may have resource limits. Large shapefiles can exceed available memory or request time limits. For regular departmental use, select a suitable paid instance and configure upload limits, monitoring and access controls.

## Important GIS notes

- Area is calculated after reprojecting the source geometries to the EPSG selected by the user.
- Choose a suitable projected CRS for the full study area. UTM zones are appropriate only when the study area fits the relevant zone. EPSG:6933 is an equal-area projection for broader extents.
- EPSG:3857 is included for convenience but is not recommended for accurate area calculations.
- The output feature areas are summed directly. If input polygons overlap, overlapping areas are counted more than once.
- Invalid geometries may need repair in a GIS application before upload.

## Privacy and operational note

The app processes uploads in a temporary directory and does not intentionally save them to persistent storage. The hosting provider may retain infrastructure logs. Do not upload confidential or sensitive departmental data to a public service without the department's approval. For public deployment, review hosting terms, privacy requirements, and operational security.
