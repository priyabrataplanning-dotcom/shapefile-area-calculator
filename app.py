import io
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
from flask import Flask, render_template, request, send_file, jsonify
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB upload limit

ALLOWED_EPSG = {32643, 32644, 32645, 32646, 6933, 3857}
AREA_FIELDS = ["AREA_SQM", "AREA_HA", "AREA_SQKM"]


@app.get("/")
def index():
    return render_template("index.html")


def safe_extract_zip(zip_path: Path, destination: Path):
    """Extract only ordinary files and reject path traversal / nested archives."""
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            target = (destination / name).resolve()
            if not str(target).startswith(str(destination.resolve()) + os.sep):
                raise ValueError("The ZIP contains an unsafe file path.")
            if info.is_dir():
                continue
            suffix = Path(name).suffix.lower()
            if suffix not in {".shp", ".shx", ".dbf", ".prj", ".cpg", ".qix", ".sbn", ".sbx"}:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def find_shapefile(folder: Path) -> Path:
    shp_files = list(folder.rglob("*.shp")) + list(folder.rglob("*.SHP"))
    # De-duplicate case-insensitive paths
    unique = {str(p.resolve()).lower(): p for p in shp_files}
    if len(unique) == 0:
        raise ValueError("No .shp file was found. Upload a ZIP containing the shapefile components.")
    if len(unique) > 1:
        raise ValueError("The ZIP contains more than one .shp file. Please upload one shapefile per ZIP.")
    return next(iter(unique.values()))


@app.post("/calculate")
def calculate():
    if "file" not in request.files:
        return jsonify(error="Please select a ZIP file containing your shapefile."), 400

    uploaded = request.files["file"]
    if not uploaded.filename:
        return jsonify(error="No file was selected."), 400

    if Path(uploaded.filename).suffix.lower() != ".zip":
        return jsonify(error="Please upload the shapefile as a ZIP containing .shp, .shx, .dbf and .prj files."), 400

    try:
        epsg = int(request.form.get("epsg", "32645"))
        if epsg not in ALLOWED_EPSG:
            return jsonify(error="Please select one of the supported EPSG codes."), 400

        with tempfile.TemporaryDirectory(prefix="area_calc_") as temp_dir:
            work = Path(temp_dir)
            zip_path = work / secure_filename(uploaded.filename or "input.zip")
            uploaded.save(zip_path)

            extract_dir = work / "input"
            extract_dir.mkdir()
            safe_extract_zip(zip_path, extract_dir)
            shp_path = find_shapefile(extract_dir)

            gdf = gpd.read_file(shp_path)
            if gdf.empty:
                raise ValueError("The shapefile contains no features.")
            if gdf.crs is None:
                raise ValueError("The shapefile has no coordinate reference system (.prj). Please include the correct .prj file.")
            if not all(gdf.geom_type.isin(["Polygon", "MultiPolygon"])):
                raise ValueError("This tool accepts polygon or multipolygon shapefiles only.")
            if gdf.geometry.is_empty.any():
                raise ValueError("The shapefile contains empty geometries.")
            if gdf.geometry.isna().any():
                raise ValueError("The shapefile contains missing geometries.")

            projected = gdf.to_crs(epsg=epsg)
            areas = projected.geometry.area
            if not areas.map(lambda x: pd.notna(x) and x >= 0).all():
                raise ValueError("Area calculation returned invalid values. Check the source geometry and CRS.")

            # Add/replace fields while preserving source geometry and attributes.
            result = gdf.copy()
            for field in AREA_FIELDS:
                if field in result.columns:
                    result = result.drop(columns=[field])
            result["AREA_SQM"] = areas
            result["AREA_HA"] = areas / 10000.0
            result["AREA_SQKM"] = areas / 1000000.0

            total_sqm = float(areas.sum())
            total_ha = total_sqm / 10000.0
            total_sqkm = total_sqm / 1000000.0

            out_dir = work / "output"
            out_dir.mkdir()
            out_shp = out_dir / "Area_Result.shp"
            result.to_file(out_shp, driver="ESRI Shapefile", encoding="UTF-8")

            # Package all shapefile sidecar files.
            shp_zip = work / "Area_Result_Shapefile.zip"
            with zipfile.ZipFile(shp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                for p in out_dir.iterdir():
                    if p.is_file():
                        zf.write(p, arcname=p.name)

            # Excel output: omit geometry, retain attributes and area fields.
            excel_path = work / "Area_Result.xlsx"
            pd.DataFrame(result.drop(columns="geometry")).to_excel(excel_path, index=False)

            # Return both files in a single ZIP for a single download.
            bundle_path = work / "Area_Calculation_Results.zip"
            with zipfile.ZipFile(bundle_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(shp_zip, arcname=shp_zip.name)
                zf.write(excel_path, arcname=excel_path.name)

            # Read the bundle into memory before TemporaryDirectory is removed.
            bundle_bytes = bundle_path.read_bytes()
            response = send_file(
                io.BytesIO(bundle_bytes),
                mimetype="application/zip",
                as_attachment=True,
                download_name="Area_Calculation_Results.zip"
            )
            response.headers["X-Feature-Count"] = str(len(result))
            response.headers["X-Total-Area-Ha"] = f"{total_ha:.6f}"
            response.headers["X-Total-Area-SqKm"] = f"{total_sqkm:.9f}"
            return response

    except zipfile.BadZipFile:
        return jsonify(error="The uploaded file is not a valid ZIP archive."), 400
    except Exception as exc:
        return jsonify(error=str(exc)), 400


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Upload exceeds the 100 MB limit. Please use a smaller ZIP file."), 413


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
