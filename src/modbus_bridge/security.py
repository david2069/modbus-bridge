"""The Security switch, named after franklinwh-direct-connect-bridge's (``security.py``, 69cc898).

Only the trusted-network list and the 403 logging are the same as there. Direct Connect's "on"
is sign-in with accounts and roles, and it checks the trusted networks with Security on too;
this bridge's "on" is one API token (#46).

Off (the default here; owner, 2026-12-05): no sign-in, and only the trusted networks
may connect: the private ranges and loopback, Direct Connect's list for a new install.
Any other address gets 403, logged once per address per 10 minutes. On: the API token
(``--token-file``) for every path except health and the page itself.

Set with ``SECURITY=on|off`` in the environment, or ``--security on|off``, which wins.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import time
from dataclasses import dataclass, field

_LOGGER = logging.getLogger(__name__)

#: Direct Connect's trusted networks for a new install: the private ranges and loopback.
PRIVATE = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
           "fc00::/7", "fe80::/10", "::1/128"]  # fmt: skip
#: Always open, whatever the switch: the health check, and the page (it holds no data).
ALWAYS_PATHS = ("/api/v1/health", "/", "/ui", "/ui/chart.js")
CHOICES = ("on", "off")
_LOG_EVERY_S = 600.0


class SecurityError(ValueError):
    """The Security setting cannot be used as given."""


@dataclass
class Security:
    on: bool
    source: str
    tokens: list[str] = field(default_factory=list)
    _logged: dict[str, float] = field(default_factory=dict)

    def describe(self) -> str:
        if self.on:
            return f"Security: on ({self.source}): the API token is needed"
        return (
            f"Security: off ({self.source}): no sign-in; only the trusted networks may "
            f"connect ({', '.join(PRIVATE)}). Turn it on with SECURITY=on or --security on"
        )

    def log_refused(self, host: str, path: str, now: float | None = None) -> None:
        """One WARNING per address per 10 minutes, so a scan can't flood the log."""
        now = time.time() if now is None else now
        if now - self._logged.get(host, -_LOG_EVERY_S) >= _LOG_EVERY_S:
            self._logged[host] = now
            _LOGGER.warning(
                "Security: refused %s from %s: not a trusted network. Further refusals "
                "from it are not logged for 10 minutes", path, host,
            )  # fmt: skip


def is_trusted(host: str | None) -> bool:
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(net) for net in PRIVATE)


def resolve(option: str | None, tokens: list[str]) -> Security:
    """``--security`` wins over ``SECURITY``; off when neither is given."""
    if option is not None:
        value, source = option, "--security"
    elif os.environ.get("SECURITY"):
        value, source = os.environ["SECURITY"].strip().lower(), "SECURITY"
    else:
        value, source = "off", "default"
    if value not in CHOICES:
        raise SecurityError(f"SECURITY must be on or off, not {value!r}")
    on = value == "on"
    if on and not tokens:
        raise SecurityError(f"Security is on ({source}), so --token-file is needed")
    return Security(on, source, list(tokens))
