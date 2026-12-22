"""API wrapper used by the Home Assistant MyTurboSelf integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import aiohttp

from homeassistant.util import dt as dt_util

from .const import DEFAULT_BASE_URL


class MyTurboSelfApiError(Exception):
    """Base exception for MyTurboSelf API failures."""


class MyTurboSelfAuthError(MyTurboSelfApiError):
    """Raised when TurboSelf rejects the provided credentials."""


@dataclass(slots=True, frozen=True)
class AccountEvent:
    """A single account event."""

    name: str
    date: datetime
    value: float
    is_consumption: bool = False


@dataclass(slots=True, frozen=True)
class AccountSnapshot:
    """Normalized TurboSelf account data."""

    source: str
    balance: float
    meal_price: float | None
    remote_meals_left: int | None
    user_data: dict[str, str]
    latest_event: AccountEvent | None
    consumptions_today: int = 0


TIMEOUT = 20
SELF_APPLICATION_ID = 1
MEAL_WORDS = ("repas", "consommation", "passage")


class TurboSelfPortalClient:
    """Client for the REST API used by myturboself.fr."""

    def __init__(
        self,
        username: str,
        password: str,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        """Store credentials."""

        self._username = username.strip()
        self._password = password
        self._base_url = base_url.rstrip("/") + "/"

    async def async_fetch_snapshot(self) -> AccountSnapshot:
        """Fetch the current TurboSelf account state."""

        if not self._username or not self._password:
            raise MyTurboSelfAuthError("TurboSelf credentials are not configured")

        timeout = aiohttp.ClientTimeout(total=TIMEOUT)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                login = await self._login(session)
                headers = {"Authorization": f"Bearer {login['accessToken']}"}
                host_id = login["hoteId"]
                host = await self._get(session, f"hotes/{host_id}", headers)
                accounts = await self._get(
                    session, f"comptes/hotes/{host_id}", headers
                )
                history = await self._get(
                    session, f"historiques/hotes/{host_id}?start=0&end=15", headers
                )
            return _build_snapshot(host, accounts, history)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MyTurboSelfApiError("TurboSelf is unreachable") from err
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise MyTurboSelfApiError(
                f"Unexpected TurboSelf response: {err!r}"
            ) from err

    async def _login(self, session: aiohttp.ClientSession) -> dict[str, Any]:
        """Log in to TurboSelf."""

        async with session.post(
            self._base_url + "auth/login",
            json={"username": self._username, "password": self._password},
        ) as response:
            # Only a 401 here means bad credentials; elsewhere it is an API failure.
            if response.status == 401:
                raise MyTurboSelfAuthError("TurboSelf rejected the credentials")
            response.raise_for_status()
            return await response.json()

    async def _get(
        self,
        session: aiohttp.ClientSession,
        path: str,
        headers: dict[str, str],
    ) -> Any:
        """Fetch an authenticated resource."""

        async with session.get(self._base_url + path, headers=headers) as response:
            response.raise_for_status()
            return await response.json()


def _build_snapshot(
    host: dict[str, Any],
    accounts: list[dict[str, Any]],
    history: list[dict[str, Any]],
) -> AccountSnapshot:
    """Normalize API payloads, whose amounts are in cents."""

    account = next(
        (
            item
            for item in accounts
            if (item.get("appli") or {}).get("idOrig") == SELF_APPLICATION_ID
        ),
        None,
    )
    if account is None:
        raise MyTurboSelfApiError("No canteen account found")

    balance = account["montant"]
    price = host.get("prixDej") or 0
    events = _parse_events(history)
    today = dt_util.now().date()

    return AccountSnapshot(
        source="turboself_direct",
        balance=balance / 100,
        meal_price=price / 100 if price > 0 else None,
        remote_meals_left=int(balance // price) if price > 0 and balance >= 0 else None,
        # Explicit fields only: the payload also holds the secret card code.
        user_data={
            key: str(host[key]) for key in ("nom", "prenom", "mode") if host.get(key)
        },
        latest_event=max(events, key=lambda event: event.date, default=None),
        consumptions_today=sum(
            event.is_consumption and event.date.date() == today for event in events
        ),
    )


def _parse_events(history: list[dict[str, Any]]) -> list[AccountEvent]:
    """Read dated events and identify explicitly labelled meal debits."""

    events = []
    for row in history:
        try:
            # The API labels local times with "Z", which the official app strips too.
            date = datetime.fromisoformat(row["date"].removesuffix("Z"))
            value = ((row.get("credit") or 0) - (row.get("debit") or 0)) / 100
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        name = str(row.get("detail") or "")
        is_consumption = value < 0 and any(
            word in name.casefold() for word in MEAL_WORDS
        )
        events.append(
            AccountEvent(name, date.replace(tzinfo=None), value, is_consumption)
        )
    return events
