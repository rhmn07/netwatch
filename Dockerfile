FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 netwatch
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.*
COPY netwatch ./netwatch
COPY simulator ./simulator
COPY devices.*.yaml ./
USER netwatch
CMD ["gunicorn", "-b", "0.0.0.0:8000", "netwatch.web:create_app()"]
