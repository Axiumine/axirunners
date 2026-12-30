# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Giovanni Manzoni
"""Who is watched: every installation of a GitHub App, or the orgs named for a token."""

import base64
import json
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass

from .client import Client, Transport
from .model import parse_time

# A token is replaced when it has less than this left.
TOKEN_MARGIN = 300


@dataclass(frozen=True)
class Account:
    owner: str
    is_org: bool
    client: Client
    # Repositories come from the App installation, not from the org's repository list.
    installation: bool


def token_accounts(
    orgs: tuple[str, ...],
    token: str,
    base_url: str,
    transport: Transport,
    clock: Callable[[], float],
    max_per_hour: int = 0,
) -> Callable[[], list[Account]]:
    accounts = [
        Account(
            org, True, Client(base_url, lambda: token, transport, clock, max_per_hour=max_per_hour), installation=False
        )
        for org in orgs
    ]
    return lambda: accounts


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _app_token(claims: dict, key_file: str) -> str:
    """The App's RS256 token, signed by the openssl command.

    Signing is all the exporter needs, so no JWT or cryptography library is shipped.
    """
    header = {"alg": "RS256", "typ": "JWT"}
    signed = ".".join(_base64url(json.dumps(part, separators=(",", ":")).encode()) for part in (header, claims))
    # "pass:" makes an encrypted key fail instead of asking for its passphrase.
    done = subprocess.run(
        ["openssl", "dgst", "-sha256", "-binary", "-sign", key_file, "-passin", "pass:"],
        input=signed.encode("ascii"),
        capture_output=True,
        timeout=30,
        check=False,
    )
    if done.returncode:
        reason = done.stderr.decode(errors="replace").strip()
        raise RuntimeError(f"openssl cannot sign with {key_file}: {reason}")
    return f"{signed}.{_base64url(done.stdout)}"


class AppAccounts:
    def __init__(
        self,
        app_id: str,
        key_file: str,
        base_url: str,
        transport: Transport,
        clock: Callable[[], float],
        refresh_interval: float,
        max_per_hour: int = 0,
    ):
        self._app_id = app_id
        self._key_file = key_file
        self._base_url = base_url
        self._transport = transport
        self._clock = clock
        self._interval = refresh_interval
        self._max_per_hour = max_per_hour
        self._app = Client(base_url, self._jwt, transport, clock)
        # Kept between refreshes: each client holds its ETag cache.
        self._by_id: dict[int, Account] = {}
        self._listed_at = float("-inf")

    def __call__(self) -> list[Account]:
        now = self._clock()
        if now - self._listed_at >= self._interval:
            installations = self._app.get_all("/app/installations?per_page=100", _parse_installations)
            self._by_id = {
                number: self._by_id.get(number) or self._account(number, owner, is_org)
                for number, owner, is_org in installations
            }
            self._listed_at = now
        return list(self._by_id.values())

    def _jwt(self) -> str:
        now = int(self._clock())
        claims = {"iat": now - 60, "exp": now + 540, "iss": self._app_id}
        return _app_token(claims, self._key_file)

    def _account(self, number: int, owner: str, is_org: bool) -> Account:
        lock = threading.Lock()
        cached = {"token": "", "expires": 0.0}

        def token() -> str:
            with lock:
                if cached["expires"] - self._clock() < TOKEN_MARGIN:
                    body = self._app.post(f"/app/installations/{number}/access_tokens")
                    cached.update(token=body["token"], expires=parse_time(body["expires_at"]))
                return cached["token"]

        client = Client(self._base_url, token, self._transport, self._clock, max_per_hour=self._max_per_hour)
        return Account(owner, is_org, client, installation=True)


def _parse_installations(body: list) -> list[tuple[int, str, bool]]:
    return [
        (item["id"], item["account"]["login"], item["account"]["type"] == "Organization")
        for item in body
        if not item.get("suspended_at")
    ]
