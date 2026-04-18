FROM python:3.13-alpine

RUN pip install --no-cache-dir geoipsets

COPY generate.py /app/generate.py
WORKDIR /app

ENTRYPOINT ["python", "generate.py"]
