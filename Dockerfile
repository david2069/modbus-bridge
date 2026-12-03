# modbus-bridge (queue step Q3). Build: docker build -t modbus-bridge .
# Run: see docker-compose.yml and INSTALL.md section 9.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY src ./src

# Install, then keep only the installed package. The shipped quirk sets and
# PICS profiles get short paths for --quirks and --pics.
RUN pip install . \
 && rm -rf src \
 && pkg="$(python -c 'import modbus_bridge, os; print(os.path.dirname(modbus_bridge.__file__))')" \
 && ln -s "$pkg/quirk_sets" /app/quirk_sets \
 && ln -s "$pkg/pics_profiles" /app/pics_profiles \
 && groupadd --system --gid 10001 bridge \
 && useradd --system --uid 10001 --gid bridge --home-dir /data --no-create-home bridge \
 && mkdir /data && chown bridge:bridge /data

USER bridge
VOLUME ["/data"]
EXPOSE 8080

# Only the API's own health: no device I/O, so a slow device never restarts the bridge.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=4).status == 200 else 1)"]

ENTRYPOINT ["modbus-bridge"]
CMD ["run", "--help"]
