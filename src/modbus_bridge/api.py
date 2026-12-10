"""The REST API (design D7, D9, D12): versioned paths, API tokens, snapshot and events.

Writes to devices (Q6a, P2W) go through one command endpoint, only for points on
the write list, only while "Allow writes" is on for the device; each is logged
and read back. Any holding or input registers can be read on request, exactly as
the device gives them (design 2b, S5). The user's own quirks (design 2b) are
created, checked, previewed, removed and switched off here. Each change is added
to the device's audit log with the token that made it (U5, U8).

A page is served at ``/ui`` (P2U). It holds no data and reads everything
through the token-protected API.
"""

from __future__ import annotations

import asyncio
import hmac
import html
import json
import logging
import re
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timedelta
from importlib.resources import files
from typing import Annotated, Any, Literal

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from modbus_connection import ModbusError, ModbusExceptionError

from . import __version__, logbuffer
from .control_log import MAX_ROWS as CONTROL_LOG_ROWS
from .control_log import SCHEMA_VERSION as CONTROL_LOG_SCHEMA
from .control_log import export as export_control_log
from .quirks import QuirkError
from .raw import MAX_BLOCK
from .security import ALWAYS_PATHS, Security, is_trusted
from .service import (
    AuditError,
    CommandChanged,
    DeviceChanged,
    DeviceService,
    NotReadable,
    UserQuirksOff,
    identity_json,
    point_json,
    utcnow,
)
from .sunspec_models import definition
from .user_quirks import check_kind
from .writes import WriteRefused

#: Chart.js, as shipped by franklinwh-modbus-bridge (THIRD_PARTY_NOTICES.md section 7).
CHART_JS = "chart-4.4.7.umd.min.js"

PREFIX = "/api/v1"
#: Seconds between keep-alive comments on an idle event stream.
KEEPALIVE = 15.0


def sse(event: str, sequence: int, data: Any) -> str:
    """One server-sent event."""
    return f"event: {event}\nid: {sequence}\ndata: {json.dumps(data)}\n\n"


def snapshot_json(service: DeviceService) -> dict[str, Any]:
    poller = service.poller
    points = {} if poller is None else poller.snapshot
    return {
        "device": service.device_id,
        "sequence": service.sequence,
        "points": {key: point_json(state) for key, state in sorted(points.items())},
        # Home Assistant's Last Command (#51 part C): only with a control log.
        "commands": service.commands,
        "last_command": service.last_command(),
    }


async def event_stream(service: DeviceService, keepalive: float = KEEPALIVE) -> AsyncIterator[str]:
    """A snapshot first, then a ``change`` event per changed point and a ``removed``
    event per point a quirk took away (D9). A ``device`` event gives the new identity
    when the same device is found with other firmware or options after a reconnect."""
    queue = service.subscribe()
    try:
        yield sse("snapshot", service.sequence, snapshot_json(service))
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=keepalive)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                return
            if isinstance(item, DeviceChanged):
                yield sse("device", service.sequence, {"identity": item.identity})
                continue
            if isinstance(item, CommandChanged):
                yield sse("command", service.sequence, item.payload)
                continue
            sequence, changes, removed = item
            for state in changes:
                yield sse("change", sequence, point_json(state))
            for key in removed:
                yield sse("removed", sequence, {"key": key})
    finally:
        service.unsubscribe(queue)


#: An ingress prefix: path characters only, never ``//`` (another host).
_INGRESS_PATH = re.compile(r"/[A-Za-z0-9_\-][A-Za-z0-9_/\-]*")


def base_path(request: Request) -> str:
    """The prefix the browser sees the page under, for ``<base href>`` (#60): Home
    Assistant serves an add-on's panel under ``/api/hassio_ingress/<token>/`` and says so
    in ``X-Ingress-Path``, as franklinwh-direct-connect-bridge c78271b ``_base_path`` reads
    it (MIT). Read per request: the token changes. Anything else is ignored."""
    path = (request.headers.get("X-Ingress-Path") or "").strip().rstrip("/")
    return path if _INGRESS_PATH.fullmatch(path) else ""


def require_token(request: Request) -> str:
    """Who is calling: ``token N``, N being the token's place in the list from 1, or
    ``no sign-in (address)`` with Security off (the network was checked already)."""
    security: Security = request.app.state.security
    if not security.on:
        return f"no sign-in ({request.client.host if request.client else 'unknown'})"
    tokens: Sequence[str] = security.tokens
    header = request.headers.get("authorization", "")
    scheme, _, given = header.partition(" ")
    matches = [hmac.compare_digest(given.encode(), token.encode()) for token in tokens]
    if scheme.lower() != "bearer" or not any(matches):
        raise HTTPException(
            status_code=401,
            detail="A valid API token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return f"token {matches.index(True) + 1}"


#: The caller of an endpoint, as logged in the audit log.
Who = Annotated[str, Depends(require_token)]


def create_app(
    services: Mapping[str, DeviceService],
    tokens: Sequence[str],
    lifespan: Any = None,
    security: Security | None = None,
) -> FastAPI:
    """Build the API for ``services``. ``tokens`` are the accepted API tokens; without
    ``security``, Security is on with them."""
    if any(not token for token in tokens):
        raise ValueError("an API token is empty")
    if security is None:
        if not tokens:
            raise ValueError("at least one non-empty API token is required")
        security = Security(True, "given", list(tokens))

    def get_service(device_id: str) -> DeviceService:
        service = services.get(device_id)
        if service is None:
            raise HTTPException(status_code=404, detail=f"No device {device_id!r}")
        return service

    app = FastAPI(title="Modbus Connection Bridge", version="1", lifespan=lifespan)
    app.state.security = security
    auth = [Depends(require_token)]

    @app.middleware("http")
    async def trusted_networks(request: Request, call_next: Any) -> Any:
        """With Security off, only the trusted networks may connect (Direct Connect's list).

        Unlike Direct Connect, they are not checked when Security is on (#46)."""
        host = request.client.host if request.client else None
        path = request.url.path
        if security.on or path in ALWAYS_PATHS or is_trusted(host):
            return await call_next(request)
        security.log_refused(host or "unknown", path)
        return JSONResponse(
            status_code=403, content={"detail": "Not a trusted network (Security is off)"}
        )

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        """The bare address opens the web page. Relative, so Home Assistant's ingress
        keeps its prefix (#60)."""
        return RedirectResponse("ui")

    @app.get("/ui", include_in_schema=False)
    async def ui(request: Request) -> HTMLResponse:
        page = files("modbus_bridge").joinpath("ui/index.html").read_text(encoding="utf-8")
        page = page.replace(
            '<base href="/">', f'<base href="{html.escape(base_path(request))}/">', 1
        )
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    @app.get("/ui/chart.js", include_in_schema=False)
    async def chart_js() -> Response:
        """Chart.js 4.4.7 (MIT), shipped with the bridge so the page loads nothing from outside."""
        body = files("modbus_bridge").joinpath(f"ui/{CHART_JS}").read_bytes()
        return Response(
            body, media_type="text/javascript", headers={"Cache-Control": "max-age=86400"}
        )

    @app.get(f"{PREFIX}/health")
    async def health() -> dict[str, str]:
        """The bridge is up, and its version. No device I/O; never needs a token."""
        # The version too, as both siblings' health checks report it (#48).
        return {"status": "ok", "version": __version__}

    @app.get(f"{PREFIX}/devices", dependencies=auth)
    async def devices() -> list[dict[str, Any]]:
        """Every device: id, where it is, identity, ready, last error, refused, paused."""
        return [_summary(service) for service in services.values()]

    @app.get(f"{PREFIX}/devices/{{device_id}}", dependencies=auth)
    async def device(device_id: str) -> dict[str, Any]:
        """One device, with its chain of SunSpec models."""
        service = get_service(device_id)
        detail = _summary(service)
        if service.device is not None:
            detail["chain"] = [
                {
                    "model_id": m.model_id,
                    "name": model_name(m.model_id),
                    "address": m.address,
                    "length": m.length,
                }
                for m in service.device.chain
            ]
        if service.poller is not None:
            found = service.implemented
            detail["not_implemented"] = sorted(found.not_implemented)
            detail["unreadable_models"] = list(found.unreadable_models)
        return detail

    @app.get(f"{PREFIX}/devices/{{device_id}}/points", dependencies=auth)
    async def points(device_id: str) -> dict[str, Any]:
        """Every point now (value, units, availability, quirks applied) and the Last Command."""
        return snapshot_json(get_service(device_id))

    @app.get(f"{PREFIX}/devices/{{device_id}}/point-info", dependencies=auth)
    async def point_info(device_id: str) -> dict[str, Any]:
        """Where each point is read, and what the PICS says. 503 until the device is ready."""
        service = get_service(device_id)
        if service.poller is None:
            raise HTTPException(status_code=503, detail=f"Device {device_id!r} is not ready")
        return service.point_info()

    @app.get(f"{PREFIX}/devices/{{device_id}}/registers", dependencies=auth)
    async def registers(
        device_id: str,
        address: Annotated[int, Query(ge=0, le=65535)],
        count: Annotated[int, Query(ge=1, le=MAX_BLOCK)] = 1,
        table: Literal["holding", "input"] = "holding",
    ) -> dict[str, Any]:
        """Registers as the device gives them, with no quirk (``table``: holding or input)."""
        service = get_service(device_id)
        if address + count > 65536:
            raise HTTPException(status_code=422, detail="the registers run past 65535")
        try:
            words = await service.read_registers(table, address, count)
        except NotReadable as err:
            raise HTTPException(status_code=503, detail=str(err)) from err
        except ModbusExceptionError as err:
            detail = f"the device refused the read: {type(err).__name__}: {err}"
            raise HTTPException(status_code=502, detail=detail) from err
        except ModbusError as err:
            detail = f"the device could not be read: {type(err).__name__}: {err}"
            raise HTTPException(status_code=503, detail=detail) from err
        return {"device": service.device_id, "table": table, "address": address,
                "count": count, "registers": words}  # fmt: skip

    @app.get(f"{PREFIX}/devices/{{device_id}}/quirks", dependencies=auth)
    async def quirks(device_id: str) -> dict[str, Any]:
        """The quirk sets matched and not matched, each quirk with its reason, source and state."""
        service = get_service(device_id)
        if service.quirks is None:
            raise HTTPException(status_code=503, detail=f"Device {device_id!r} is not ready")
        return {"device": service.device_id, **service.quirks.report()}

    def ready(device_id: str) -> DeviceService:
        service = get_service(device_id)
        if service.quirks is None:
            raise HTTPException(status_code=503, detail=f"Device {device_id!r} is not ready")
        return service

    async def edit(call: Any) -> Any:
        """Run a user-quirk change, turning its refusals into HTTP answers."""
        try:
            return await call
        except UserQuirksOff as err:
            raise HTTPException(status_code=409, detail=str(err)) from err
        except NotReadable as err:  # paused, refused or not checked: no test read (#13)
            raise HTTPException(status_code=503, detail=str(err)) from err
        except AuditError as err:
            raise HTTPException(status_code=500, detail=str(err)) from err
        except QuirkError as err:
            raise HTTPException(status_code=422, detail=str(err)) from err

    user_path = f"{PREFIX}/devices/{{device_id}}/user-quirks"

    @app.get(user_path, dependencies=auth)
    async def user_quirks(device_id: str) -> dict[str, Any]:
        """Your own quirks for this device (needs ``--user-quirks``)."""
        return ready(device_id).user_json()

    @app.post(f"{user_path}/check", dependencies=auth)
    async def check_user_quirk(device_id: str, body: Annotated[Any, Body()]) -> dict[str, Any]:
        """Check a user quirk ``{kind, item}`` and preview it, without saving."""
        if not isinstance(body, dict) or set(body) != {"kind", "item"}:
            raise HTTPException(status_code=422, detail="body must be {kind, item}")
        service = ready(device_id)
        _, _, preview = await edit(service.check_user_item(body["kind"], body["item"]))
        return preview

    def read(call: Any) -> Any:
        """Read the user quirks' log, turning its errors into HTTP answers."""
        try:
            return call()
        except UserQuirksOff as err:
            raise HTTPException(status_code=409, detail=str(err)) from err
        except QuirkError as err:
            raise HTTPException(status_code=500, detail=str(err)) from err

    @app.get(f"{user_path}/audit", dependencies=auth)
    async def audit(device_id: str, id: str | None = None) -> dict[str, Any]:
        """The audit log of your own quirks; ``id`` for one item."""
        service = ready(device_id)
        return read(lambda: service.audit_json(id))

    @app.get(f"{user_path}/{{kind}}/{{item_id}}/versions", dependencies=auth)
    async def versions(device_id: str, kind: str, item_id: str) -> dict[str, Any]:
        """Every saved version of one user quirk."""
        service = ready(device_id)
        try:
            check_kind(kind)
        except QuirkError as err:
            raise HTTPException(status_code=422, detail=str(err)) from err
        return read(lambda: service.versions_json(kind, item_id))

    @app.get(f"{user_path}/{{kind}}/{{item_id}}/export", dependencies=auth)
    async def export(device_id: str, kind: str, item_id: str) -> dict[str, Any]:
        """One user quirk as a file, to share or keep."""
        service = ready(device_id)
        try:
            return service.export_json(kind, item_id)
        except UserQuirksOff as err:
            raise HTTPException(status_code=409, detail=str(err)) from err
        except AuditError as err:
            raise HTTPException(status_code=500, detail=str(err)) from err
        except KeyError as err:
            raise HTTPException(status_code=404, detail=f"No user {kind} {item_id!r}") from err
        except QuirkError as err:
            raise HTTPException(status_code=422, detail=str(err)) from err

    @app.put(f"{user_path}/{{kind}}/{{item_id}}")
    async def save_user_quirk(
        device_id: str, kind: str, item_id: str, item: Annotated[Any, Body()], who: Who
    ) -> dict[str, Any]:
        """Save one of your own quirks; the item's ``id`` must match the path."""
        if not isinstance(item, dict) or item.get("id") != item_id:
            raise HTTPException(status_code=422, detail="the item's id must match the path")
        return await edit(ready(device_id).save_user_item(kind, item, who))

    @app.delete(f"{user_path}/{{kind}}/{{item_id}}")
    async def remove_user_quirk(
        device_id: str, kind: str, item_id: str, who: Who, reason: str | None = None
    ) -> dict[str, Any]:
        """Remove one of your own quirks."""
        try:
            warnings = await edit(ready(device_id).remove_user_item(kind, item_id, who, reason))
        except KeyError as err:
            raise HTTPException(status_code=404, detail=f"No user {kind} {item_id!r}") from err
        return {"removed": item_id, "warnings": warnings}

    @app.put(f"{PREFIX}/devices/{{device_id}}/quirks/{{item_id}}/off")
    async def switch_off(
        device_id: str, item_id: str, who: Who, reason: str | None = None
    ) -> dict[str, Any]:
        """Switch a quirk off for this device, with a reason."""
        warnings = await edit(ready(device_id).switch_off(item_id, True, who, reason))
        return {"id": item_id, "off": True, "warnings": warnings}

    @app.delete(f"{PREFIX}/devices/{{device_id}}/quirks/{{item_id}}/off")
    async def switch_on(
        device_id: str, item_id: str, who: Who, reason: str | None = None
    ) -> dict[str, Any]:
        """Switch a quirk back on."""
        warnings = await edit(ready(device_id).switch_off(item_id, False, who, reason))
        return {"id": item_id, "off": False, "warnings": warnings}

    def refused(err: WriteRefused) -> HTTPException:
        return HTTPException(status_code=err.status, detail=str(err))

    def log_buffer() -> logbuffer.LogBuffer:
        buffer = getattr(app.state, "log_buffer", None)
        return buffer if buffer is not None else logbuffer.install(logging.INFO)

    def known_identifiers() -> dict[str, str]:
        """Every device's serials and host, for masking an export."""
        return logbuffer.known_identifiers(
            {"serial": s.device.identity.serial if s.device else None,
             "refused_serial": s.refused_serial, "host": (s.where or {}).get("host")}
            for s in services.values()
        )  # fmt: skip

    @app.get(f"{PREFIX}/logs", dependencies=auth)
    async def logs(
        limit: Annotated[int, Query(ge=1, le=logbuffer.SIZE)] = logbuffer.SIZE,
    ) -> dict[str, Any]:
        """The bridge's recent log lines, oldest first.

        As FranklinWH Modbus Bridge's ``GET /api/logs``."""
        buffer = log_buffer()
        store = buffer.store
        # #56: with --settings the lines are also in the database, up to its cap
        saved = None if store is None else {"cap": store.cap, "error": store.error}
        return {"logs": buffer.lines(limit), "total": buffer.total, "kept": logbuffer.SIZE,
                "saved": saved}  # fmt: skip

    @app.get(f"{PREFIX}/logs/export", dependencies=auth)
    async def logs_export(
        format: Literal["text", "json"] = "text",  # noqa: A002
        level: str | None = None,
        source: str | None = None,
        device: str | None = None,
        search: str | None = None,
    ) -> Response:
        """The Logs tab's filter as a file, over every line kept (the database's with
        ``--settings``, #56); serials and IP addresses masked (log_export.py)."""
        filters = {"level": level, "source": source, "device": device, "search": search}
        saved = await asyncio.to_thread(log_buffer().saved)  # waits for the writer
        lines = logbuffer.select(saved, **filters)
        known = known_identifiers()
        body = logbuffer.export(lines, known, filters, __version__, format)
        name = f"modbus_bridge_log.{'json' if format == 'json' else 'txt'}"
        media = "application/json" if format == "json" else "text/plain; charset=utf-8"
        disposition = {"Content-Disposition": f"attachment; filename={name}"}
        return Response(body, media_type=media, headers=disposition)

    @app.get(f"{PREFIX}/devices/{{device_id}}/ha-entities", dependencies=auth)
    async def ha_entities(device_id: str) -> dict[str, Any]:
        """What Home Assistant is sent for each point: built by the publisher's own code,
        so the page shows exactly the entities, ids, topics and classes HA gets."""
        from .mqtt_publisher import DiscoveryPublisher, IdentityError

        service = get_service(device_id)
        config = getattr(app.state, "mqtt", None) or {"enabled": False}
        prefix = config.get("prefix") or "modbus_bridge"
        detail = _summary(service)
        try:
            publisher = DiscoveryPublisher(detail, prefix=prefix)
        except IdentityError as err:
            return {"publishing": bool(config.get("enabled")), "error": str(err), "entities": []}
        points = snapshot_json(service)["points"]
        return {
            "publishing": bool(config.get("enabled")),
            "prefix": prefix,
            "device": publisher.device,
            "availability_topic": publisher.availability_topic,
            "entities": [publisher.entity(p) for p in points.values()]
            + (publisher.command_entities(service.last_command()) if service.commands else []),
        }

    @app.get(f"{PREFIX}/mqtt", dependencies=auth)
    async def mqtt_status() -> dict[str, Any]:
        """The MQTT publisher run in this process (``--mqtt``): broker, state and counts.

        No password is ever returned (FranklinWH Modbus Bridge mqtt_api.py redacts it too)."""
        from .mqtt import STATUS

        config = getattr(app.state, "mqtt", None) or {"enabled": False}
        on = config.get("enabled")
        devices = [STATUS[d].as_json() for d in services if d in STATUS] if on else []
        return {**config, "devices": devices}

    @app.get(f"{PREFIX}/devices/{{device_id}}/control-log", dependencies=auth)
    async def control_log(device_id: str) -> dict[str, Any]:
        """Every write, refusal and change of the write setting, as kept on disk."""
        access = get_service(device_id).write_access
        if access.log is None:
            return {"off": True, "why": access.source, "entries": []}
        return {"off": False, "entries": access.log.entries()}

    @app.get(f"{PREFIX}/devices/{{device_id}}/control-log/export", dependencies=auth)
    async def control_log_export(
        device_id: str,
        since: Annotated[float | None, Query(description="Unix time, inclusive")] = None,
        until: Annotated[float | None, Query(description="Unix time, inclusive")] = None,
        limit: Annotated[int, Query(ge=1, le=CONTROL_LOG_ROWS)] = CONTROL_LOG_ROWS,
        format: Literal["csv", "json"] = "csv",  # noqa: A002
    ) -> Response:
        """The control log as a file, as FranklinWH Modbus Bridge's ``/modbus-writes``:
        the newest ``limit`` rows between ``since`` and ``until``, oldest first; serials
        and IP addresses masked, as the Logs export (#51)."""
        service = get_service(device_id)
        access = service.write_access
        if access.log is None:
            raise HTTPException(
                status_code=404, detail=f"No control log: writes are {access.source}"
            )
        try:
            entries = access.log.entries(since=since, until=until, limit=limit)
        except OSError as err:
            raise HTTPException(
                status_code=500, detail=f"control log {access.log.path}: {err}"
            ) from err
        known = known_identifiers()
        filters = {"since": since, "until": until, "limit": limit}
        body = export_control_log(entries, known, filters, device_id, __version__, format)
        name = f"modbus_bridge_control_log_{device_id}.{format}"
        media = "application/json" if format == "json" else "text/csv; charset=utf-8"
        headers = {"Content-Disposition": f"attachment; filename={name}",
                   "X-Schema-Version": str(CONTROL_LOG_SCHEMA)}  # fmt: skip
        return Response(body, media_type=media, headers=headers)

    @app.get(f"{PREFIX}/devices/{{device_id}}/settings", dependencies=auth)
    async def settings(device_id: str) -> dict[str, Any]:
        """Allow writes (value, its source, whether it can change) and the writable points."""
        return get_service(device_id).settings_json()

    @app.put(f"{PREFIX}/devices/{{device_id}}/settings/allow_writes")
    async def allow_writes(
        device_id: str, who: Who, body: Annotated[Any, Body()]
    ) -> dict[str, Any]:
        """Set Allow writes: ``{value: true|false, reason?}``. Needs ``--settings``."""
        service = get_service(device_id)
        if (
            not isinstance(body, dict)
            or not set(body) <= {"value", "reason"}
            or not isinstance(body.get("value"), bool)
            or not isinstance(body.get("reason"), str | None)
        ):
            raise HTTPException(status_code=422, detail="body must be {value: true|false, reason?}")
        try:
            return service.set_allow_writes(body["value"], who, body.get("reason"))
        except WriteRefused as err:
            raise refused(err) from err

    @app.post(f"{PREFIX}/devices/{{device_id}}/command")
    async def command(
        device_id: str, who: Who, body: Annotated[Any, Body()], dry: bool = False
    ) -> dict[str, Any]:
        """Write one point, ``{slug, value}``; ``dry`` only checks. Logged before it is sent."""
        service = get_service(device_id)
        if not isinstance(body, dict) or set(body) != {"slug", "value"}:
            raise HTTPException(status_code=422, detail="body must be {slug, value}")
        try:
            return await service.command(body["slug"], body["value"], who, dry=dry)
        except WriteRefused as err:
            raise refused(err) from err

    # Pause, resume and restart the Modbus client (Q7a), in #1024's shape: per device,
    # and for every device at once.

    def one_or_all(device_id: str | None) -> list[DeviceService]:
        """The services to act on; a pause covers a connection, so each once."""
        chosen = [get_service(device_id)] if device_id else list(services.values())
        seen: set[str] = set()
        out = []
        for service in chosen:
            if service.device_id not in seen:
                out.append(service)
                seen.update(peer.device_id for peer in service.peers)
        return out

    async def act(device_id: str | None, call: Any) -> dict[str, Any]:
        try:
            done = [await call(service) for service in one_or_all(device_id)]
        except WriteRefused as err:
            raise refused(err) from err
        if device_id:
            return done[0]
        return {"devices": [s.client_json() for s in services.values()]}

    def client_paths(base: str, device: bool) -> None:
        def which(device_id: str | None) -> str | None:
            return device_id if device else None

        @app.get(base, dependencies=auth)
        async def client_state(device_id: str | None = None) -> dict[str, Any]:
            """The Modbus client's state: this device's, or, bridge-wide, each device's."""
            if device:
                return get_service(device_id or "").client_json()
            return {"devices": [s.client_json() for s in services.values()]}

        @app.post(f"{base}/pause")
        async def pause(
            who: Who, body: Annotated[Any, Body()], device_id: str | None = None
        ) -> dict[str, Any]:
            """Pause the Modbus client: ``{minutes}`` or ``{until}``, and a ``reason``."""
            until, reason = pause_body(body)
            return await act(which(device_id), lambda s: s.pause_client(until, reason, who))

        @app.post(f"{base}/resume")
        async def resume(
            who: Who, body: Annotated[Any, Body()] = None, device_id: str | None = None
        ) -> dict[str, Any]:
            """Resume the Modbus client now."""
            reason = reason_of(body)
            return await act(which(device_id), lambda s: s.resume_client(who, reason))

        @app.post(f"{base}/restart")
        async def restart(
            who: Who, body: Annotated[Any, Body()] = None, device_id: str | None = None
        ) -> dict[str, Any]:
            """Close the connection and check the device again; refused (409) while paused."""
            reason = reason_of(body)
            paused = [s for s in one_or_all(which(device_id)) if s.client_json()["state"] != "on"]
            if paused and not device:  # all or none, so none is half done
                raise HTTPException(
                    status_code=409, detail=f"{paused[0].device_id!r} is {paused[0].paused_text()}"
                )
            return await act(which(device_id), lambda s: s.restart_client(who, reason))

    client_paths(f"{PREFIX}/devices/{{device_id}}/modbus-client", device=True)
    client_paths(f"{PREFIX}/modbus-client", device=False)

    @app.get(f"{PREFIX}/devices/{{device_id}}/events", dependencies=auth)
    async def events(device_id: str) -> StreamingResponse:
        """Server-sent events: snapshot, then change, removed, device and command."""
        service = get_service(device_id)
        return StreamingResponse(
            event_stream(service),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    return app


#: The longest pause given in minutes: a week.
MAX_PAUSE_MINUTES = 10080


def reason_of(body: Any) -> str | None:
    if body is None:
        return None
    if (
        not isinstance(body, dict)
        or not set(body) <= {"reason"}
        or not isinstance(body.get("reason"), str | None)
    ):
        raise HTTPException(status_code=422, detail="body must be {reason?}")
    return body.get("reason")


def pause_body(body: Any) -> tuple[str | None, str | None]:
    """``until`` as an ISO time with its zone (``None``: until resumed), and the reason."""
    if (
        not isinstance(body, dict)
        or not set(body) <= {"minutes", "until", "reason"}
        or ("minutes" in body) == ("until" in body)
        or not isinstance(body.get("reason"), str | None)
    ):
        raise HTTPException(
            status_code=422,
            detail='body must be {"minutes": N, "reason"?} or {"until": time | null, "reason"?}',
        )
    now = utcnow()
    if "minutes" in body:
        minutes = body["minutes"]
        if (
            isinstance(minutes, bool)
            or not isinstance(minutes, int | float)
            or not 1 <= minutes <= MAX_PAUSE_MINUTES
        ):
            raise HTTPException(
                status_code=422, detail=f"minutes must be from 1 to {MAX_PAUSE_MINUTES}"
            )
        return (now + timedelta(minutes=minutes)).isoformat(timespec="seconds"), body.get("reason")
    until = body["until"]
    if until is None:
        return None, body.get("reason")
    try:
        when = datetime.fromisoformat(until) if isinstance(until, str) else None
    except ValueError:
        when = None
    if when is None or when.tzinfo is None:
        raise HTTPException(status_code=422, detail="until must be a time with its zone, or null")
    if when <= now:
        raise HTTPException(status_code=422, detail="until must be in the future")
    return when.isoformat(timespec="seconds"), body.get("reason")


def model_name(model_id: int) -> str | None:
    """The model's label from the official SunSpec definition, or ``None`` if we have none."""
    found = definition(model_id)
    group = found.get("group") if found else None
    label = group.get("label") if isinstance(group, dict) else None
    return label if isinstance(label, str) and label else None


def _summary(service: DeviceService) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "id": service.device_id,
        "ready": service.ready,
        "interval": service.interval,
    }
    if service.where is not None:
        summary["where"] = service.where
    if service.poller is None:
        summary["last_error"] = service.setup_error
    if service.device is not None:
        summary["identity"] = identity_json(service.device.identity)
    if service.poller is not None:
        summary["implemented_points"] = len(service.implemented.implemented)
        summary["implemented_source"] = service.implemented.source
        summary["last_error"] = service.poller.last_error
    summary["refused"] = service.refused
    summary["paused"] = service.pause
    return summary
