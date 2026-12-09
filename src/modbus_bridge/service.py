"""One device kept up to date in the background, with change subscribers (design D9).

The service owns the poller for one unit. The caller owns the Modbus connection
(rule 7: one connection per device), so tests can pass a mock unit.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum, Flag
from typing import Any

from modbus_connection import ModbusError, ModbusUnit
from modbus_connection.model.sunspec import SunSpecError

from . import commands
from .implemented import ImplementedPoints, discover_implemented
from .mqtt_publisher import enabled_by_default
from .pics import PicsProfile, apply_pics, pics_details, pics_status
from .poller import PointState, Poller
from .quirks import FORMAT as SET_FORMAT
from .quirks import VERSION as SET_VERSION
from .quirks import ActiveQuirks, QuirkError, QuirkSet, check_off, check_unique
from .raw import MAX_BLOCK, TABLES, read_raw
from .sunspec import DeviceIdentity, SunSpecDevice, discover
from .sunspec_models import definition
from .user_quirks import KINDS, SOURCE, AuditLog, UserQuirks, UserQuirkStore, check_kind
from .writes import Writable, WriteAccess, WriteFailed, WriteRefused, reply_of, write_point

_LOGGER = logging.getLogger(__name__)

#: What a subscriber receives per poll: sequence, changed points, removed keys.
Update = tuple[int, list[PointState], list[str]]


@dataclass(frozen=True)
class DeviceChanged:
    """Sent to subscribers when a check after a reconnect finds the same device with
    other firmware or options: its new identity, as in the API's device answer."""

    identity: dict[str, Any]


@dataclass(frozen=True)
class CommandChanged:
    """Sent to subscribers when the device's Last Command changes (#51 part C)."""

    payload: dict[str, Any]


#: What a subscriber's queue carries; ``None`` ends the stream.
Event = Update | DeviceChanged | CommandChanged


def identity_json(identity: DeviceIdentity) -> dict[str, Any]:
    """A Model 1 identity as JSON, as the API's device answer shows it."""
    return {
        "manufacturer": identity.manufacturer,
        "model": identity.model,
        "options": identity.options,
        "version": identity.version,
        "serial": identity.serial,
        "device_address": identity.device_address,
    }


#: Changes a slow subscriber may fall behind by before it is dropped. A dropped
#: subscriber reconnects and starts again from a snapshot.
QUEUE_SIZE = 2000
PROPOSAL_FORMAT = "modbus-bridge/quirk-proposal"
PROPOSAL_VERSION = 1
#: The audit fields a proposal keeps; who made a change and the device id stay out.
_HISTORY_FIELDS = ("time", "action", "version", "before", "after", "reason")


def json_value(value: Any) -> Any:
    """A point value as JSON: enums and flags keep their number and their names."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, Flag):
        names = [m.name for m in type(value) if m.value and m in value]
        return {"value": int(value), "names": names}
    if isinstance(value, Enum):
        return {"value": int(value.value), "name": value.name}
    if isinstance(value, (int, float)):
        return value
    return str(value)


def point_json(state: PointState) -> dict[str, Any]:
    return {
        "key": state.key,
        "name": state.name,
        "label": state.label,
        "units": state.units,
        "writable": state.writable,
        "type": state.sunspec_type,
        "value": json_value(state.value),
        "available": state.available,
        "quirks": list(state.quirks),
        **({"options": list(state.options)} if state.options is not None else {}),
        **({"total": True} if state.total else {}),
        **({"trace": state.trace} if state.trace is not None else {}),
    }


class UserQuirksOff(RuntimeError):
    """The bridge was started without ``--user-quirks``."""


class AuditError(RuntimeError):
    """A change could not be added to the audit log, so it was not made."""


def _view(state: PointState | None) -> dict[str, Any] | None:
    if state is None:
        return None
    return {"value": json_value(state.value), "units": state.units, "label": state.label}


def _diff(
    before: Mapping[str, PointState], after: Mapping[str, PointState]
) -> list[dict[str, Any]]:
    """The points that differ, with their state before and after (design U3)."""
    changes = []
    for key in sorted(before.keys() | after.keys()):
        old, new = _view(before.get(key)), _view(after.get(key))
        if old == new:
            continue
        error = None
        state = after.get(key)
        if state is not None and state.trace is not None:
            error = state.trace.get("error")
        changes.append({"key": key, "before": old, "after": new, "error": error})
    return changes


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _warnings(changes: Sequence[Mapping[str, Any]]) -> list[str]:
    """What HA users should know first: a point that stays but changes unit or scale (Q4).

    The before and after states come from the same poll's data, so a number that
    differs under the same unit was rescaled or recalculated by the change.
    """
    warnings = []
    for change in changes:
        old, new = change["before"], change["after"]
        if old is None or new is None:
            continue
        if old["units"] != new["units"]:
            what = f"unit {old['units']} → {new['units']}"
        elif _number(old["value"]) and _number(new["value"]) and old["value"] != new["value"]:
            what = f"value {old['value']} → {new['value']} with the same unit {old['units']}"
        else:
            continue
        warnings.append(
            f"{change['key']}: {what}. Home Assistant's history and long-term statistics "
            "for this entity will mix old and new values; HA may raise a repair notice."
        )
    return warnings


def _who(identity: DeviceIdentity) -> tuple[str | None, ...]:
    """What makes a device the same device: model and serial, or with no serial also
    the maker. The aGate's maker name differs by firmware, so it is not compared when
    there is a serial to go by."""
    if identity.serial:
        return identity.model, identity.serial
    return identity.manufacturer, identity.model, identity.serial


def _describe(identity: DeviceIdentity) -> str:
    who = (identity.manufacturer, identity.model, identity.serial)
    return " ".join(str(x) for x in who if x) or "no Model 1 identity"


def _layout(device: SunSpecDevice) -> tuple[Any, ...]:
    return device.base_address, tuple((m.model_id, m.address, m.length) for m in device.chain)


def _symbol_names(key: str) -> list[str]:
    """An enum point's option names from its SunSpec definition; none for a number."""
    model_id, _, name = key.partition(".")
    found = definition(int(model_id)) if model_id.isdigit() else None
    for point in (found or {}).get("group", {}).get("points", []):
        if point["name"] == name:
            return [symbol["name"] for symbol in point.get("symbols", [])]
    return []


def utcnow() -> datetime:
    """Now, with its time zone; one place, so tests can move the clock."""
    return datetime.now(UTC)


class NotReadable(RuntimeError):
    """The device cannot be read on request now; nothing was read."""


class DeviceService:
    """Discover one unit, then poll it on a timer and tell subscribers what changed."""

    def __init__(
        self,
        device_id: str,
        unit: ModbusUnit,
        *,
        interval: float,
        profile: PicsProfile | None = None,
        reads: int = 3,
        read_interval: float = 1.0,
        quirk_sets: Sequence[QuirkSet] = (),
        quirks_off: Sequence[str] = (),
        user_store: UserQuirkStore | None = None,
        poll_lock: asyncio.Lock | None = None,
        write_set: Mapping[str, Writable] | None = None,
        write_access: WriteAccess | None = None,
    ) -> None:
        self.device_id = device_id
        self.write_set = dict(write_set or {})
        """The points that may be written (Q6a)."""
        self.write_access = write_access or WriteAccess(False, "off (default)")
        self._unit = unit
        self._interval = interval
        self._profile = profile
        self._reads = reads
        self._read_interval = read_interval
        self._quirk_sets = list(quirk_sets)
        self._quirks_off = list(quirks_off)
        self.quirks: ActiveQuirks | None = None
        self.user_store = user_store
        self.user = UserQuirks()
        self._poll_lock = asyncio.Lock() if poll_lock is None else poll_lock
        """Taken by each poll and test read, so two never use the connection at once.

        Devices that share a connection (several units at one address) share it too."""
        self._edit_lock = asyncio.Lock()
        self.device: SunSpecDevice | None = None
        self.poller: Poller | None = None
        self.sequence = 0
        self._subscribers: set[asyncio.Queue[Event | None]] = set()
        self._last_command: dict[str, Any] | None = None
        self._command_seeded = False
        self._task: asyncio.Task[None] | None = None
        self._recheck = False
        """Set when the link may have been rebuilt: check the device before the next poll."""
        self._check_failing = False
        """The last check could not read the device (its warning was logged)."""
        self._poll_failing = False
        """The last poll failed unexpectedly (its traceback was logged once)."""
        self.refused: str | None = None
        """Why another device at this address is not read, once one was found."""
        self.refused_serial: str | None = None
        """The serial that other device reported, so the log export can mask it (#16)."""
        self.ready = False
        """Set up, checked and polling (``start`` was called)."""
        self.setup_error: str | None = None
        """Why the last set-up failed, while the device is not ready."""
        self._unsubscribe_lost: Callable[[], None] | None = None
        self.pause: dict[str, Any] | None = None
        """The Modbus client's pause (Q7a): ``until`` (ISO time or ``None``), ``reason``,
        ``by``, ``since``. While set, nothing is read from or written to the device."""
        self.peers: list[DeviceService] = [self]
        """The devices that share this one's Modbus connection, itself included."""
        self.where: dict[str, Any] | None = None
        """Where the device is: ``host``, ``port`` and ``unit``, for the web page."""
        self._wake = asyncio.Event()
        """Set by a resume or restart, so a waiting set-up is tried at once."""

    @property
    def interval(self) -> float:
        """Seconds between polls."""
        return self._interval

    def point_info(self) -> dict[str, Any]:
        """Where each point is read and what the PICS says about it (design P2U)."""
        if self.poller is None:
            raise RuntimeError("service not started")
        profile = self._profile
        points = {
            key: {
                "address": state.address,
                "size": state.size,
                "table": state.table,
                "pics": pics_status(profile, key),
                **pics_details(profile, key),
                "ha_default": enabled_by_default(key),
            }
            for key, state in sorted(self.poller.snapshot.items())
        }
        pics = None
        if profile is not None:
            pics = {"certificate": profile.certificate,
                    "source_url": profile.info.get("source_url")}  # fmt: skip
        return {"device": self.device_id, "pics": pics, "points": points}

    async def read_registers(self, table: str, address: int, count: int) -> list[int]:
        """Registers exactly as the device gives them, with no quirk applied (design S5).

        Takes the poll lock, so it never shares the connection with a poll or a
        test read (rule 7). Refused while the device is not ready, refused, or not
        checked since the link was lost: the words must come from this device.
        Modbus errors are raised to the caller, never turned into a value (rule 8).
        """
        if table not in TABLES:
            raise ValueError(f"table must be one of {', '.join(TABLES)}")
        if not 1 <= count <= MAX_BLOCK or not 0 <= address or address + count > 65536:
            raise ValueError("address and count must stay within 0 to 65535, count 1 to 125")
        async with self._poll_lock:
            self._check_readable()
            if table == "input":
                return list(await self._unit.read_input_registers(address, count))
            return list(await self._unit.read_holding_registers(address, count))

    def _check_readable(self) -> None:
        """Raise ``NotReadable`` unless an on-demand read may use the link now (rule 7).

        Taken with the poll lock held, by every read that is not a poll."""
        if self.pause is not None:
            raise NotReadable(f"Device {self.device_id!r} is {self.paused_text()}")
        if self.poller is None:
            raise NotReadable(f"Device {self.device_id!r} is not ready")
        if self.refused is not None:
            raise NotReadable(f"Device {self.device_id!r} is refused: {self.refused}")
        if self._recheck:
            raise NotReadable(
                f"Device {self.device_id!r} has not been checked since the link was lost; "
                "try again after the next poll"
            )

    @property
    def implemented(self) -> ImplementedPoints:
        if self.poller is None:
            raise RuntimeError("service not started")
        return self.poller.implemented

    async def setup(self) -> None:
        """Discover the device and its implemented points, then poll once.

        Discovery holds the poll lock, so it never overlaps a poll of another
        device that shares the connection."""
        try:
            async with self._poll_lock:
                self.device = await discover(self._unit)
            await self._setup_found()
        except BaseException:
            if self.poller is None:
                self.device = None  # nothing half set up is shown as this device
            raise

    async def _setup_found(self) -> None:
        assert self.device is not None
        if not self.device.identity.serial:
            _LOGGER.warning(
                "Device %s has no Model 1 serial: after a reconnect, another device of the "
                "same model at this address cannot be told apart", self.device_id,
            )  # fmt: skip
        if self.user_store is not None:
            self.user = self.user_store.load()
            self.user_store.audit.load()
        self.quirks = self._build(self.user)
        identity = self.device.identity
        _LOGGER.info(
            "Device %s: %s, firmware %s; %s. Details: the web page's Quirks tab, "
            "/api/v1/devices/%s/quirks, or --log-level debug",
            self.device_id, _describe(identity), identity.version or "unknown",
            self.quirks.summary(), self.device_id,
        )  # fmt: skip
        async with self._poll_lock:
            implemented = await self._implemented(self.device)
        self.poller = Poller(self._unit, self.device.chain, implemented, self.quirks)
        self._unsubscribe_lost = self._unit.on_connection_lost(self._connection_lost)
        await self.poll_once()

    async def _implemented(self, device: SunSpecDevice) -> ImplementedPoints:
        implemented, _ = await discover_implemented(
            self._unit, device.chain, self._reads, self._read_interval
        )
        if self._profile is not None:
            implemented, _ = apply_pics(implemented, self._profile)
        return implemented

    def _connection_lost(self) -> None:
        self._recheck = True

    async def poll_once(self) -> list[PointState]:
        if self.poller is None:
            raise RuntimeError("service not started")
        self.end_pause_if_due()
        if self.pause is not None:
            # No I/O at all: the points are unavailable, with the reason (rule 8).
            async with self._poll_lock:
                changes = self.poller.fail(self.paused_text())
                removed = list(self.poller.removed)
            if changes or removed:
                self.sequence += 1
                self._publish(self.sequence, changes, removed)
            return changes
        try:
            problem = None
            if self._recheck and self.refused is None:
                # Edit lock first, as an edit takes it before the poll lock.
                async with self._edit_lock, self._poll_lock:
                    problem = await self._recheck_device()
            async with self._poll_lock:
                if self.refused is not None:
                    changes = self.poller.fail(self.refused)
                elif problem is not None:
                    changes = self.poller.fail(problem)
                else:
                    changes = await self.poller.poll()
                    if self.poller.last_error is not None:
                        self._recheck = True  # the link may have gone; check before trusting it
                removed = list(self.poller.removed)
            self._poll_failing = False
        except Exception as err:  # never leave old values published as current (rule 8, #15)
            reason = f"poll failed unexpectedly: {type(err).__name__}: {err}"
            if self._poll_failing:  # once per run of failures with the traceback, then DEBUG
                _LOGGER.debug("Device %s %s", self.device_id, reason)
            else:
                _LOGGER.exception("Device %s %s; all points unavailable", self.device_id, reason)
            self._poll_failing = True
            async with self._poll_lock:
                changes = self.poller.fail(reason)
                removed = list(self.poller.removed)
        if changes or removed:
            self.sequence += 1
            self._publish(self.sequence, changes, removed)
        return changes

    async def _recheck_device(self) -> str | None:
        """Read SunSpec and Model 1 again after a reconnect (design Q3, rule 8).

        Returns why the device could not be checked, or ``None``. Refuses another
        device; sets the same device up again if its firmware, options or chain changed.
        """
        assert self.device is not None and self.poller is not None
        try:
            found = await discover(self._unit)
            chain_changed = _layout(found) != _layout(self.device)
            same_device = _who(self.device.identity) == _who(found.identity)
            # Read the new chain's points before changing anything, so a failure here
            # leaves the old state and the check still due (#14).
            implemented = await self._implemented(found) if same_device and chain_changed else None
        except (ModbusError, SunSpecError) as err:
            problem = f"not checked after a reconnect: {type(err).__name__}: {err}"
            # Once per outage at WARNING; the retries at every poll only at DEBUG.
            level = logging.DEBUG if self._check_failing else logging.WARNING
            _LOGGER.log(level, "Device %s %s; all points unavailable", self.device_id, problem)
            self._check_failing = True
            return problem
        self._recheck = False
        self._check_failing = False
        old, new = self.device.identity, found.identity
        if not same_device:
            self.refused_serial = new.serial
            self.refused = (
                f"another device answers at this address: it reports {_describe(new)}, "
                f"but this bridge was started for {_describe(old)}. "
                "It is not read again until the bridge is restarted"
            )
            _LOGGER.error("Device %s refused: %s", self.device_id, self.refused)
            return None
        if old == new and not chain_changed:
            _LOGGER.info("Device %s checked after a reconnect: unchanged", self.device_id)
            return None
        maker = (
            f", maker {old.manufacturer} -> {new.manufacturer}"
            if old.manufacturer != new.manufacturer
            else ""
        )
        _LOGGER.warning(
            "Device %s changed after a reconnect: firmware %s -> %s, options %s -> %s%s%s; "
            "quirks rebuilt", self.device_id, old.version, new.version, old.options,
            new.options, maker, ", model chain changed" if chain_changed else "",
        )  # fmt: skip
        self.device = found
        self.quirks = self._build(self.user)
        self.poller.quirks = self.quirks
        if chain_changed:
            assert implemented is not None
            self.poller.rebind(found.chain, implemented)
        if old != new:
            self._send(DeviceChanged(identity_json(new)))
        return None

    def _build(self, user: UserQuirks) -> ActiveQuirks:
        """The device's quirks: shipped sets, then the user's, with both off lists."""
        if self.device is None:
            raise RuntimeError("service not started")
        identity = self.device.identity
        sets = list(self._quirk_sets)
        if any(user.items.values()):
            if not identity.manufacturer:
                raise QuirkError("the device has no Model 1 manufacturer to match user quirks to")
            user_set = user.quirk_set(self.device_id, identity.manufacturer)
            if user_set is not None:
                sets.append(user_set)
        check_unique(sets)
        known = {item.id for s in sets for item in s.items}
        for item_id in user.off:
            if item_id not in known:
                _LOGGER.warning("User switched off %s, but no quirk has that id now", item_id)
        off = [*self._quirks_off, *(i for i in user.off if i in known)]
        built = ActiveQuirks(sets, identity, off)
        if self.quirks is not None:
            # Keep each rule's remembered flag across a rebuild.
            built.engine.latched.update(self.quirks.engine.latched)
        return built

    def _need_store(self) -> UserQuirkStore:
        if self.user_store is None:
            raise UserQuirksOff("user quirks are off: the bridge was started without --user-quirks")
        if self.poller is None:
            raise RuntimeError("service not started")
        return self.user_store

    async def check_user_item(
        self, kind: str, item: Any
    ) -> tuple[UserQuirks, ActiveQuirks, dict[str, Any]]:
        """Check one user item (U2) and preview it (U3), without saving anything."""
        self._need_store()
        check_kind(kind)
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise QuirkError(f"a {kind} must be an object with an id")
        user = self.user.with_item(kind, item)
        trial = self._build(user)
        extra = {}
        if kind == "reading":
            [reading] = [r for r in trial.all_readings if r.id == item["id"]]
            async with self._poll_lock:
                self._check_readable()  # never reopen a paused or unchecked link (#13)
                extra = await read_raw(self._unit, [reading])
            if extra[reading.id].error is not None:
                raise QuirkError(f"test read of {reading.id} failed: {extra[reading.id].error}")
        assert self.poller is not None
        after = self.poller.preview(trial, extra)
        if item["id"] in trial.failing:
            raise QuirkError(f"{kind} {item['id']}: {trial.failing[item['id']]}")
        # Both sides from the same poll's data: the snapshot may predate the last edit.
        assert self.quirks is not None
        changes = _diff(self.poller.preview(self.quirks, extra), after)
        preview = {
            "kind": kind,
            "id": item["id"],
            "changes": changes,
            "warnings": _warnings(changes),
        }
        if kind == "reading":
            preview["test_read"] = json_value(extra[item["id"]].value)
        return user, trial, preview

    def _item(self, kind: str, item_id: str) -> dict[str, Any] | None:
        index = self.user.find(kind, item_id)
        return None if index is None else self.user.items[KINDS[kind]][index]

    async def save_user_item(self, kind: str, item: Any, who: str) -> dict[str, Any]:
        """Check, save and activate a user item (U1–U5); it is used from the next poll."""
        async with self._edit_lock:
            user, trial, preview = await self.check_user_item(kind, item)
            before = self._item(kind, item["id"])
            entry = self._activate(user, trial, lambda log: log.add(
                who, "save", item["id"], kind=kind, before=before, after=item,
                reason=item.get("reason"),
            ))  # fmt: skip
            _LOGGER.info("User %s %s saved as version %s by %s: %s",
                         kind, item["id"], entry["version"], who, item.get("reason"))  # fmt: skip
            return {**preview, "version": entry["version"]}

    async def remove_user_item(
        self, kind: str, item_id: str, who: str, reason: str | None = None
    ) -> list[str]:
        """Remove a user item (U7); its points fall back to the layer below.

        Returns the warnings for points that change unit or scale (Q4)."""
        async with self._edit_lock:
            self._need_store()
            check_kind(kind)
            before = self._item(kind, item_id)
            if before is None:
                raise KeyError(item_id)
            user = self.user.without_item(kind, item_id)
            quirks = self._build(user)
            warnings = self._warnings_for(quirks)
            self._activate(user, quirks, lambda log: log.add(
                who, "remove", item_id, kind=kind, before=before, reason=reason,
            ))  # fmt: skip
            _LOGGER.info("User %s %s removed by %s: %s", kind, item_id, who, reason)
            return warnings

    async def switch_off(
        self, item_id: str, off: bool, who: str, reason: str | None = None
    ) -> list[str]:
        """Switch any item, shipped or the user's, off or back on (U6).

        Returns the warnings for points that change unit or scale (Q4)."""
        async with self._edit_lock:
            self._need_store()
            assert self.quirks is not None
            if not off and item_id in self._quirks_off:
                raise QuirkError(f"{item_id} is switched off on the command line (--quirk-off)")
            check_off(self.quirks.sets + self.quirks.not_matched, [item_id])
            before = item_id in self.user.off
            user = self.user.with_off(item_id, off)
            action = "off" if off else "on"
            quirks = self._build(user)
            warnings = self._warnings_for(quirks)
            self._activate(user, quirks, lambda log: log.add(
                who, action, item_id, before=before, after=off, reason=reason,
            ))  # fmt: skip
            _LOGGER.info("User switched %s %s by %s: %s", item_id, action, who, reason)
            return warnings

    def _warnings_for(self, quirks: ActiveQuirks) -> list[str]:
        assert self.poller is not None
        assert self.quirks is not None
        before = self.poller.preview(self.quirks)
        return _warnings(_diff(before, self.poller.preview(quirks)))

    def _activate(
        self, user: UserQuirks, quirks: ActiveQuirks, record: Callable[[AuditLog], Any]
    ) -> Any:
        """Save, log, then use. If either write fails, nothing changes."""
        store = self._need_store()
        store.save(user)
        try:
            entry = record(store.audit)
        except OSError as err:
            store.save(self.user)  # put the old file back
            message = f"the change was not made: audit log {store.audit.path}: {err}"
            raise AuditError(message) from err
        self.user = user
        self.quirks = quirks
        assert self.poller is not None
        self.poller.quirks = quirks
        return entry

    def audit_json(self, item_id: str | None = None) -> dict[str, Any]:
        """The audit log (U8), oldest first; only ``item_id``'s entries if given."""
        entries = self._need_store().audit.entries(item_id)
        return {"device": self.device_id, "entries": entries}

    def versions_json(self, kind: str, item_id: str) -> dict[str, Any]:
        """Each saved version of one user item (U5), oldest first."""
        entries = self._need_store().audit.entries(item_id)
        versions = [
            {k: e[k] for k in ("version", "time", "who", "reason")} | {"item": e["after"]}
            for e in entries
            if e["action"] == "save" and e["kind"] == kind
        ]
        return {"device": self.device_id, "kind": kind, "id": item_id, "versions": versions}

    def export_json(self, kind: str, item_id: str) -> dict[str, Any]:
        """One user item as a proposal for a shipped quirk (U11), to be shared.

        It holds no serial, device id, host or token. Nothing is saved or logged.
        """
        self._need_store()
        check_kind(kind)
        item = self._item(kind, item_id)
        if item is None:
            raise KeyError(item_id)
        assert self.device is not None and self.poller is not None and self.quirks is not None
        identity = self.device.identity
        if not identity.manufacturer or not identity.model:
            raise QuirkError("the device has no Model 1 manufacturer and model to propose for")
        without = self._build(self.user.without_item(kind, item_id))
        effect = _diff(self.poller.preview(without), self.poller.preview(self.quirks))
        firmware = identity.version or "unknown"
        source = item.get("source") or (
            f"{SOURCE}: own measurement on {identity.manufacturer} {identity.model}, "
            f"firmware {firmware}"
        )
        quirk_set = {
            "format": SET_FORMAT,
            "version": SET_VERSION,
            "id": f"proposal-{item_id}",
            "layer": "model",
            "match": {"manufacturer": identity.manufacturer, "model": [identity.model]},
            "source": source,
            KINDS[kind]: [item],
        }
        QuirkSet.from_json(quirk_set, path=f"proposal for {kind} {item_id}")
        try:
            entries = self._need_store().audit.entries(item_id)
        except QuirkError as err:
            raise AuditError(f"the history cannot be read: {err}") from err
        history = [{k: e[k] for k in _HISTORY_FIELDS} for e in entries if e["kind"] in (kind, None)]
        return {
            "format": PROPOSAL_FORMAT,
            "version": PROPOSAL_VERSION,
            "exported": datetime.now(UTC).isoformat(timespec="seconds"),
            "kind": kind,
            "id": item_id,
            "reason": item.get("reason"),
            "source": item.get("source"),
            "device": {
                "manufacturer": identity.manufacturer,
                "model": identity.model,
                "options": identity.options,
                "firmware": identity.version,
            },
            "switched_off": item_id in self.user.off,
            "effect": effect,
            "history": history,
            "quirk_set": quirk_set,
        }

    def user_json(self) -> dict[str, Any]:
        return {
            "device": self.device_id,
            "enabled": self.user_store is not None,
            "kinds": list(KINDS),
            "items": self.user.items,
            "off": self.user.off,
        }

    def settings_json(self) -> dict[str, Any]:
        """The device's write setting and the points that may be written (Q6a)."""
        access = self.write_access
        snapshot = self.poller.snapshot if self.poller is not None else {}
        writable = []
        for key, item in sorted(self.write_set.items()):
            state = snapshot.get(key)
            writable.append({
                "key": key, "min": item.min, "max": item.max, "source": item.source,
                "on_device": state is not None and state.writable,
                **({"label": state.label, "units": state.units,
                    "value": json_value(state.value)} if state is not None else {}),
                **({"options": options} if (options := _symbol_names(key)) else {}),
            })  # fmt: skip
        return {
            "device": self.device_id,
            "allow_writes": access.allowed,
            "source": access.source,
            "can_change": access.store is not None,
            "writable": writable,
        }

    def set_allow_writes(self, value: bool, who: str, reason: str | None) -> dict[str, Any]:
        """Change "Allow writes" from the web page or API; logged, then saved."""
        access = self.write_access
        if access.store is None or access.log is None:
            raise WriteRefused(
                403, "the bridge was started without --settings DIR, so this cannot be changed"
            )
        try:
            access.log.add(
                who, "allow_writes", source="api", before=access.allowed, after=value, reason=reason
            )
        except OSError as err:
            raise WriteRefused(500, f"not changed: control log {access.log.path}: {err}") from err
        try:
            saved = access.store.save_allow_writes(self.device_id, value, who, reason)
        except OSError as err:
            with contextlib.suppress(OSError):
                access.log.add(who, "allow_writes not saved", source="api", error=str(err))
            raise WriteRefused(500, f"not changed: {access.store.path}: {err}") from err
        state = "on" if value else "off"
        access.allowed = value
        access.source = f"{state} (settings file, set by {saved['by']} at {saved['time']})"
        _LOGGER.warning("Writes for %s switched %s by %s: %s", self.device_id, state, who, reason)
        return self.settings_json()

    async def command(
        self, slug: Any, value: Any, who: str, *, dry: bool = False
    ) -> dict[str, Any]:
        """Write one point on the write list, under the poll lock, and read it back (Q6a).

        Every write and refusal is logged; a write that cannot be logged is not made."""
        access = self.write_access
        logged = False
        self.last_command()  # seeded from the log before this command adds rows to it

        reply: dict[str, Any] = {}

        def log(action: str, **fields: Any) -> None:
            nonlocal logged
            assert access.log is not None
            entry = access.log.add(who, action, source="api", slug=slug, **fields)
            logged = True
            self._note_command(entry)

        try:
            if access.log is None:
                raise WriteRefused(403, "writes need the bridge started with --settings DIR")
            if not access.allowed:
                raise WriteRefused(403, f"writes are off for device {self.device_id!r}: "
                                        f"{access.source}")  # fmt: skip
            writable = self.write_set.get(slug) if isinstance(slug, str) else None
            if writable is None:
                raise WriteRefused(400, f"{slug!r} is not on the list of points to write")
            if self.poller is None or self.device is None or not self.ready:
                raise WriteRefused(503, f"Device {self.device_id!r} is not ready")
            if self.refused is not None:
                raise WriteRefused(503, f"Device {self.device_id!r} is refused: {self.refused}")
            if self.pause is not None:
                raise WriteRefused(503, f"Device {self.device_id!r} is {self.paused_text()}")
            if slug not in self.implemented.implemented:
                raise WriteRefused(400, f"{slug} is not implemented on this device")
            async with self._edit_lock, self._poll_lock:
                if self._recheck:
                    message = (f"Device {self.device_id!r} has not been checked since the "
                               "link was lost; try again after the next poll")  # fmt: skip
                    raise WriteRefused(503, message)

                def before_write(before: Any, asked: Any, address: int, values: list) -> None:
                    try:
                        log("write", address=address, values=values, before=before, asked=asked)
                    except OSError as err:
                        assert access.log is not None
                        raise WriteRefused(500, f"not written: control log {access.log.path}: "
                                                f"{err}") from err  # fmt: skip

                try:
                    assert self.quirks is not None
                    write_quirk = self.quirks.write_base
                    result = await write_point(self._unit, self.device.chain, writable, value,
                                               dry=dry, before_write=before_write,
                                               base_address=self.device.base_address,
                                               write_quirk=write_quirk)  # fmt: skip
                    if write_quirk is not None and write_quirk.base != self.device.base_address:
                        verb = "would be written" if dry else "written"
                        where = f" ({verb} at base {write_quirk.base}: {write_quirk.id})"
                        result["detail"] += where
                except WriteFailed as err:
                    reply = reply_of(err.error)
                    now = (
                        f"it now reads {err.after} (it was {err.before})"
                        if err.read_back
                        else "it could not be read back, so whether it changed is not known"
                    )
                    raise WriteRefused(502, f"the device gave an error for the write: "
                                            f"{type(err.error).__name__}: {err.error}; "
                                            f"{now}") from err  # fmt: skip
                except ModbusError as err:
                    raise WriteRefused(502, f"nothing was written: the device gave an error "
                                            f"before the write: {type(err).__name__}: "
                                            f"{err}") from err  # fmt: skip
        except WriteRefused as err:
            if access.log is not None and not dry and err.status != 500:
                try:
                    log("refused" if not logged else "failed", asked=value, status=err.status,
                        error=str(err), **reply)  # fmt: skip
                except OSError as log_err:
                    _LOGGER.error("Control log %s: %s", access.log.path, log_err)
            _LOGGER.warning("Write %s=%r for %s by %s not made: %s",
                            slug, value, self.device_id, who, err)  # fmt: skip
            raise
        if not dry:
            try:
                log("result", **reply_of(None), before=result["before"], after=result["after"],
                    confirmed=result["confirmed"], detail=result["detail"])  # fmt: skip
            except OSError as err:
                assert access.log is not None
                _LOGGER.error("Control log %s: the write was made but its result is not "
                              "logged: %s", access.log.path, err)  # fmt: skip
            _LOGGER.warning("Write by %s on %s: %s", who, self.device_id, result["detail"])
        return result

    # -- pause, resume and restart the Modbus client (Q7a) --------------------

    def paused_text(self) -> str:
        pause = self.pause or {}
        until = f"until {pause.get('until')}" if pause.get("until") else "until resumed"
        reason = f" ({pause['reason']})" if pause.get("reason") else ""
        return f"paused {until}{reason}"

    def client_json(self) -> dict[str, Any]:
        """The state of the device's Modbus client, as #1024's shape."""
        pause = self.pause or {}
        return {
            "device": self.device_id,
            "state": "paused" if self.pause else "on",
            "until": pause.get("until"),
            "reason": pause.get("reason"),
            "by": pause.get("by"),
            "since": pause.get("since"),
            "devices": [peer.device_id for peer in self.peers],
        }

    @property
    def commands(self) -> bool:
        """Whether this device has a control log, so Last Command can be shown."""
        return self.write_access.log is not None

    def last_command(self) -> dict[str, Any] | None:
        """Home Assistant's Last Command payload; at first use, from the control log, so
        a restart shows the last command again (Direct Connect's ``seed``)."""
        log = self.write_access.log
        if not self._command_seeded and log is not None:
            self._command_seeded = True
            try:
                self._last_command = commands.last_command(log.entries(limit=200))
            except OSError as err:
                _LOGGER.warning("Last Command of %s not read from %s: %s",
                                self.device_id, log.path, err)  # fmt: skip
        return None if self._last_command is None else dict(self._last_command)

    def _note_command(self, entry: Mapping[str, Any]) -> None:
        before = self.last_command()
        after = commands.fold(before, entry)
        if after is not None and after != before:
            self._last_command = after
            self._send(CommandChanged(dict(after)))

    def _client_log(self) -> tuple[Any, Any]:
        access = self.write_access
        if access.store is None or access.log is None:
            raise WriteRefused(
                403, "pause, resume and restart need the bridge started with --settings DIR"
            )
        return access.store, access.log

    def _record(self, action: str, who: str, **fields: Any) -> None:
        """Log first: an action that cannot be logged is not taken."""
        _, log = self._client_log()
        try:
            log.add(who, action, source="api", **fields)
        except OSError as err:
            raise WriteRefused(500, f"not done: control log {log.path}: {err}") from err

    def _save_pause(self, pause: dict[str, Any] | None) -> None:
        store, _ = self._client_log()
        try:
            store.save_pause(self.device_id, pause)
        except OSError as err:
            raise WriteRefused(500, f"not saved: {store.path}: {err}") from err

    def load_pause(self) -> None:
        """Take the saved pause at start. One that ended while the bridge was stopped
        is logged as ended."""
        store = self.write_access.store
        saved = store.pause(self.device_id) if store is not None else None
        if saved is None:
            return
        self.pause = saved
        if not self.end_pause_if_due("the pause ended while the bridge was stopped"):
            _LOGGER.warning("Modbus client of %s is %s, set by %s at %s", self.device_id,
                            self.paused_text(), saved["by"], saved["since"])  # fmt: skip

    def end_pause_if_due(self, why: str = "the pause ended at its time") -> bool:
        """End the pause if its time has come; ``True`` if it did."""
        until = (self.pause or {}).get("until")
        if until is None or utcnow() < datetime.fromisoformat(until):
            return False
        try:
            self._end_pause(why, "bridge")
        except WriteRefused as err:
            _LOGGER.error("Modbus client of %s stays paused: %s", self.device_id, err)
            return False
        return True

    def _end_pause(self, why: str, who: str, reason: str | None = None) -> None:
        self._record("resume", who, why=why, reason=reason, pause=self.pause)
        self._save_pause(None)
        self.pause = None
        self._recheck = self.poller is not None  # check it again before trusting it
        self._wake.set()
        _LOGGER.warning("Modbus client of %s resumed by %s: %s", self.device_id, who, why)

    async def _drop_link(self) -> None:
        async with self._poll_lock:
            try:
                await self._unit.disconnect()
            except ModbusError as err:  # the link is dropped anyway
                _LOGGER.warning("Closing the link of %s: %s", self.device_id, err)

    async def pause_client(self, until: str | None, reason: str | None, who: str) -> dict[str, Any]:
        """Pause this connection's devices until ``until`` (``None``: until resumed)."""
        self._client_log()
        since = utcnow().isoformat(timespec="seconds")
        for peer in self.peers:
            peer._record("pause", who, until=until, reason=reason)
            pause = {"until": until, "reason": reason, "by": who, "since": since}
            peer._save_pause(pause)
            peer.pause = pause
            _LOGGER.warning("Modbus client of %s %s, by %s", peer.device_id,
                            peer.paused_text(), who)  # fmt: skip
        await self._drop_link()
        for peer in self.peers:
            if peer.poller is not None:
                peer._recheck = True
                await peer.poll_once()  # its points are unavailable now
        return self.client_json()

    async def resume_client(self, who: str, reason: str | None = None) -> dict[str, Any]:
        self._client_log()
        for peer in self.peers:
            if peer.pause is not None:
                peer._end_pause("resumed on request", who, reason)
        for peer in self.peers:
            if peer.poller is not None:
                await peer.poll_once()  # reconnects and checks the device again
        return self.client_json()

    async def restart_client(self, who: str, reason: str | None = None) -> dict[str, Any]:
        """Close the connection and check the device again at once (set it up if not ready).

        Refused while paused: a pause made to free the device must not end by accident."""
        self._client_log()
        paused = [peer for peer in self.peers if peer.pause is not None]
        if paused:
            raise WriteRefused(409, f"Device {paused[0].device_id!r} is "
                                    f"{paused[0].paused_text()}; resume it first")  # fmt: skip
        for peer in self.peers:
            peer._record("restart", who, reason=reason)
        _LOGGER.warning("Modbus client of %s restarted by %s", self.device_id, who)
        await self._drop_link()
        for peer in self.peers:
            if peer.poller is not None:
                peer._recheck = True
                await peer.poll_once()
            else:
                peer._wake.set()
        return self.client_json()

    async def wait_retry(self, seconds: float) -> None:
        """Wait before the next set-up try: ``seconds``, less if a pause ends sooner,
        or until a resume or restart."""
        until = (self.pause or {}).get("until")
        if until is not None:
            left = (datetime.fromisoformat(until) - utcnow()).total_seconds()
            seconds = max(0.0, min(seconds, left))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._wake.wait(), seconds)
        self._wake.clear()

    def start(self) -> None:
        """Poll in the background every ``interval`` seconds."""
        self._task = asyncio.create_task(self._run(), name=f"poll {self.device_id}")
        self.ready = True
        self.setup_error = None

    async def stop(self) -> None:
        if self._unsubscribe_lost is not None:
            self._unsubscribe_lost()
            self._unsubscribe_lost = None
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        for queue in list(self._subscribers):
            self._close(queue)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            try:
                await self.poll_once()
            except Exception:
                _LOGGER.exception("Poll of %s failed unexpectedly", self.device_id)

    def subscribe(self) -> asyncio.Queue[Event | None]:
        queue: asyncio.Queue[Event | None] = asyncio.Queue(QUEUE_SIZE)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Any]) -> None:
        self._subscribers.discard(queue)

    def _publish(
        self, sequence: int, changes: Sequence[PointState], removed: Sequence[str] = ()
    ) -> None:
        self._send((sequence, list(changes), list(removed)))

    def _send(self, item: Event) -> None:
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(item)
            except asyncio.QueueFull:
                _LOGGER.warning("Dropping a slow subscriber of %s", self.device_id)
                self._close(queue)

    def _close(self, queue: asyncio.Queue[Any]) -> None:
        """End a subscriber's stream; ``None`` tells it to stop."""
        self._subscribers.discard(queue)
        with contextlib.suppress(asyncio.QueueFull):
            queue.put_nowait(None)
