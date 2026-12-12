# Home Assistant add-on image (#60), built by the Supervisor on the user's machine; no
# image is published (owner, 2026-12-10). After franklinwh-modbus-bridge's addon/Dockerfile.
#
# The build context is addon/, so the bridge is installed from GitHub at BRIDGE_REF: the
# release tag matching config.yaml's version. A tag, not main: a moving ref lets Docker
# reuse a cached layer and keep old code (franklinwh-modbus-bridge, its #121).
ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.12-alpine3.20
FROM ${BUILD_FROM}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

ARG BRIDGE_REF=v0.3.0
ARG REPO=https://github.com/david2069/modbus-bridge
RUN apk add --no-cache --virtual .build-deps git build-base linux-headers \
    && pip install "modbus-bridge @ git+${REPO}.git@${BRIDGE_REF}" \
    && apk del .build-deps

# /data/options.json → the bridge's environment variables, then `modbus-bridge run`.
# with-contenv: the base image's s6 init starts CMD with the environment reset, which drops
# SUPERVISOR_TOKEN, so the bridge could not ask the Supervisor for the broker (#69). As
# franklinwh-modbus-bridge's run.sh (`#!/usr/bin/with-contenv bashio`).
CMD ["/usr/bin/with-contenv", "python3", "-m", "modbus_bridge.addon"]
