# The nightly job in a box: the same tools and the same models in dev and in production
FROM python:3.13-slim
LABEL org.opencontainers.image.description="The nightly job"
WORKDIR /app
COPY dbt/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dbt /app/dbt
ENV MABEGA_LANDING=/landing MABEGA_OUT=/out MABEGA_DB=/tmp/mabega.duckdb DBT_SEND_ANONYMOUS_USAGE_STATS=0
ENTRYPOINT ["dbt", "--no-use-colors", "build", "--project-dir", "/app/dbt", "--profiles-dir", "/app/dbt", "--target-path", "/tmp/target", "--log-path", "/tmp/logs"]
