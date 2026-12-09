"""Home Assistant's "Last Command" and "Last Command Result" for each device (#51 part C).

Modelled on franklinwh-direct-connect-bridge 0a1ccaa ``command_feedback.py`` (2026-12-05,
the newer of the siblings' two; franklinwh-modbus-bridge 88f000e has Last Command Result
only) (MIT): one JSON payload per device, ``command``, ``time``, ``source``, ``message``,
``result``, ``detail``, ``result_time``, behind two sensors. ``result`` is one of
:data:`RESULTS`; ``message`` is a short sentence.

The payload is folded from the control log's rows (:func:`fold`), so the control log stays
the one place writes are recorded, and a restart shows the last command again. A write is
a command; Allow writes and pause, resume and restart of the Modbus client are not, as
Direct Connect leaves setup changes out.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

#: The ``result`` attribute's values (Direct Connect's).
RESULTS = ("sent", "accepted", "confirmed", "refused", "failed")
#: Longest state, in characters (Direct Connect's MESSAGE_MAX).
MESSAGE_MAX = 64
#: Control log actions that are a command and its outcome.
ACTIONS = frozenset({"write", "result", "failed", "refused"})


def _short(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= MESSAGE_MAX else text[: MESSAGE_MAX - 1].rstrip() + "…"


def _result(entry: Mapping[str, Any]) -> str:
    action = entry["action"]
    if action == "result":
        return "confirmed" if entry.get("confirmed") is True else "accepted"
    return {"write": "sent", "failed": "failed", "refused": "refused"}[action]


def fold(last: Mapping[str, Any] | None, entry: Mapping[str, Any]) -> dict[str, Any] | None:
    """The Last Command payload after one control log row; ``last`` if the row is not a
    command. A ``result`` or ``failed`` row completes the command its ``write`` began."""
    if entry.get("action") not in ACTIONS:
        return None if last is None else dict(last)
    slug = entry.get("slug")
    same = last is not None and last.get("slug") == slug and last.get("result") == "sent"
    asked = entry.get("asked", last.get("asked") if same and last else None)
    target = f"{slug} → {asked}" if asked is not None else str(slug)
    result = _result(entry)
    time = entry.get("time")
    started = last.get("time") if same and last and entry["action"] != "write" else time
    message = f"Sent: {target}…" if result == "sent" else f"{result.capitalize()}: {target}"
    detail = entry.get("error") or entry.get("detail") or ""
    return {
        "command": _short(target),
        "time": started,
        "source": entry.get("source") or "",
        "message": _short(message),
        "result": result,
        "detail": str(detail)[:255],
        "result_time": time,
        "slug": slug,
        "asked": asked,
    }


def last_command(entries: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The payload after ``entries``, oldest first (a restart's start)."""
    payload: dict[str, Any] | None = None
    for entry in entries:
        payload = fold(payload, entry)
    return payload
