# Canonical reproducible environment (CLAUDE.md §5). Built from the same pixi.toml + pixi.lock
# as local dev, so Docker and pixi share one dependency definition.
#
# Stage "pipeline": GDAL/geo stack for building artefacts. Run with the repo mounted at /app:
#   docker build --target pipeline -t geomine-pipeline .
#   docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/smoke_test_gdal.py
# (The api stage is added in Phase 4.)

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
