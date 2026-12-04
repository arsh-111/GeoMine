# Canonical reproducible environment (CLAUDE.md §5). Built from the same pixi.toml + pixi.lock
# as local dev, so Docker and pixi share one dependency definition.
#
# Stage "pipeline": GDAL/geo stack for building artefacts. Run with the repo mounted at /app:
#   docker build --target pipeline -t geomine-pipeline .
#   docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/smoke_test_gdal.py
#
# Stage "api": FastAPI service (step 2 of the two-step run; see docker-compose.yml). Code and configs are
# baked in; data/ (built by step 1) is mounted read-only at /app/data.

FROM ghcr.io/prefix-dev/pixi:0.85.0 AS pipeline

# Environment lives outside /app so a bind-mounted repo (with a host .pixi/) does not shadow it.
WORKDIR /env
COPY pixi.toml pixi.lock pyproject.toml ./
RUN pixi install --locked \
 && pixi shell-hook > /shell-hook.sh \
 && echo 'exec "$@"' >> /shell-hook.sh

WORKDIR /app
ENV PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/bin/bash", "/shell-hook.sh"]
CMD ["python", "scripts/smoke_test_gdal.py"]

FROM pipeline AS api
COPY src /app/src
COPY configs /app/configs
ENV GEOMINE_STRICT_STARTUP=true     LLM_PROVIDER=deterministic
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5   CMD ["/bin/bash", "/shell-hook.sh", "python", "-c",        "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status == 200 else 1)"]
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
