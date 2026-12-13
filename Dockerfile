FROM python:3.12-slim
WORKDIR /app
COPY dairy/ dairy/
COPY models/ models/
COPY dbt_tests/ dbt_tests/
RUN useradd --create-home app && mkdir -p /app/data && chown -R app:app /app
USER app
ENTRYPOINT ["python", "-m", "dairy"]
CMD ["--help"]
