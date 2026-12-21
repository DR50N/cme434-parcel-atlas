# Generate only a disposable demonstration at build time. No private file is copied.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/home/atlas
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && apt-get clean
RUN useradd --create-home --uid 1000 atlas
WORKDIR /app
COPY requirements.txt /app/
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY atlas /app/atlas
COPY run.py /app/
COPY templates /app/templates
COPY static /app/static
COPY data/layers /app/data/layers
COPY tools /app/tools
COPY data/display /app/data/display
RUN python -m tools.make_demo && python -m atlas.pipeline --simulation && python -m tools.course_analysis --run outputs/simulation && python -m tools.transfer_check --run outputs/simulation
USER atlas
EXPOSE 7860
HEALTHCHECK --interval=45s --timeout=6s --start-period=70s --retries=3 CMD ["python","-c","import http.client,json; c=http.client.HTTPConnection('127.0.0.1',7860,timeout=4); c.request('GET','/health'); r=json.load(c.getresponse()); assert r['ok'] and r['mode']=='simulation'"]
CMD ["python","run.py","--container","--port","7860"]
