# Generate only a disposable demonstration at build time. No private file is copied.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/home/atlas
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && apt-get clean
RUN useradd --create-home --uid 1000 atlas
WORKDIR /app
COPY requirements.txt /app/
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY atlas/*.py /app/atlas/
COPY run.py /app/
COPY templates/index.html /app/templates/
COPY static/*.css static/*.js static/*.svg /app/static/
COPY static/vendor/leaflet.js static/vendor/leaflet.css static/vendor/leaflet-LICENSE.txt static/vendor/Manrope.ttf static/vendor/Manrope-OFL.txt static/vendor/Newsreader.ttf static/vendor/Newsreader-OFL.txt /app/static/vendor/
COPY data/layers/access.gpkg data/layers/boundary.geojson data/layers/context.geojson data/layers/towns.geojson data/layers/locator.geojson data/layers/dem_valid.tif data/layers/features.tif data/layers/grid_features.npz data/layers/sentinel_rgb.tif data/layers/sources.json /app/data/layers/
COPY tools/make_demo.py tools/course_analysis.py tools/transfer_check.py /app/tools/
COPY data/display/context.gpkg data/display/footprints.gpkg data/display/rgb.tif data/display/surface.tif data/display/rgb.json data/display/surface.json data/display/vector_info.json data/display/NOTICE.md data/display/CDLA-Permissive-2.0.txt /app/data/display/
RUN python -m tools.make_demo && python -m atlas.pipeline --simulation && python -m tools.course_analysis --run outputs/simulation && python -m tools.transfer_check --run outputs/simulation
USER atlas
EXPOSE 7860
HEALTHCHECK --interval=45s --timeout=6s --start-period=70s --retries=3 CMD ["python","-c","import http.client,json; c=http.client.HTTPConnection('127.0.0.1',7860,timeout=4); c.request('GET','/health'); r=json.load(c.getresponse()); assert r['ok'] and r['mode']=='simulation'"]
CMD ["python","run.py","--container","--hosted","--port","7860"]
