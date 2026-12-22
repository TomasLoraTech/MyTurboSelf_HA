"""Regression tests using Home Assistant's real helpers and synthetic API data."""
from datetime import datetime, date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import voluptuous as vol
from aiohttp import web
from homeassistant.util import dt as dt_util
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.data_entry_flow import _BaseFlowManagerView
from homeassistant.components.homeassistant.triggers import numeric_state
from homeassistant.components.template import trigger as template
from homeassistant.util import yaml as loader

from custom_components.myturboself.api import (
    AccountSnapshot, MyTurboSelfAuthError, MyTurboSelfApiError, TurboSelfPortalClient,
)
from custom_components.myturboself import sensor
from custom_components.myturboself.config_flow import (
    MEAL_PRICE, MyTurboSelfConfigFlow, MyTurboSelfOptionsFlow, _meal_selection,
)


def snapshot(balance=10, price=1.67, meals=6, consumed=0):
    return AccountSnapshot('test', balance, price, meals, {}, None, consumed)


def entry(**options):
    return SimpleNamespace(options={'skip_holidays': False, 'skip_vacation': False, **options})


def test_portal_meals_are_authoritative():
    assert sensor._computed_meals_left(snapshot(), entry()) == 6


def test_manual_price_uses_decimal_arithmetic():
    assert sensor._computed_meals_left(snapshot(balance=0.3), entry(manual_meal_price=0.1)) == 3
    assert sensor._computed_meals_left(snapshot(balance=-0.3), entry(manual_meal_price=0.1)) == -3


def test_consumed_meal_not_counted_twice(monkeypatch):
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2026, 9, 14, 18))
    assert sensor._coverage(snapshot(meals=1, consumed=1), entry()) == (1, date(2026, 9, 16))
    assert sensor._coverage(snapshot(meals=1, consumed=0), entry()) == (1, date(2026, 9, 15))


def test_zero_balance_has_next_service_date(monkeypatch):
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2026, 9, 12, 18))
    assert sensor._coverage(snapshot(meals=0), entry()) == (0, date(2026, 9, 14))
    assert sensor._coverage(snapshot(meals=None, price=None), entry()) == (None, None)


def test_vacation_skipped(monkeypatch):
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2026, 10, 26, 8))
    assert sensor._coverage(snapshot(meals=0), entry(skip_vacation=True))[1] == date(2026, 11, 2)


@pytest.mark.asyncio
async def test_timeout_is_connection_error():
    client = TurboSelfPortalClient('test', 'test')
    client._login = AsyncMock(side_effect=TimeoutError)
    with pytest.raises(MyTurboSelfApiError):
        await client.async_fetch_snapshot()


@pytest.mark.parametrize('value', [float('nan'), float('inf'), -float('inf')])
def test_nonfinite_price_rejected(value):
    with pytest.raises(vol.Invalid):
        vol.Schema(MEAL_PRICE)(value)


@pytest.mark.asyncio
async def test_forms_can_be_sent_to_the_frontend():
    options_flow = MyTurboSelfOptionsFlow(entry())
    view = _BaseFlowManagerView(None)
    for form in (
        await MyTurboSelfConfigFlow().async_step_user(),
        await MyTurboSelfConfigFlow().async_step_setup_schedule(),
        await options_flow.async_step_init(),
    ):
        fields = view._prepare_result_json(form)['data_schema']
        # Older Home Assistant versions silently accept custom functions here.
        assert all('type' in field or 'selector' in field for field in fields)
        assert not any(field.get('type') == 'custom' for field in fields)


def test_legacy_schedule():
    assert _meal_selection(1) == ['lunch']
    assert len(_meal_selection(3)) == 3


@pytest.mark.parametrize('balance', ['', None, 'sensor.balance'])
def test_blueprint_optional_balance(balance):
    config = loader.load_yaml('blueprints/automation/myturboself_low_balance.yaml')
    config = loader.substitute(config, {'meals_sensor': 'sensor.meals', 'balance_sensor': balance, 'threshold': 3, 'notify_service': 'notify.notify', 'actions': []})
    numeric_state._TRIGGER_SCHEMA(config['trigger'][0])
    template.TRIGGER_SCHEMA(config['trigger'][1])
    cv.SCRIPT_SCHEMA(config['action'])


def test_unknown_vacation_year_does_not_crash(monkeypatch):
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2028, 1, 3, 8))
    assert sensor._coverage(snapshot(), entry(skip_vacation=True)) == (None, None)


def test_default_schedule_polling(monkeypatch):
    from custom_components.myturboself.coordinator import MyTurboSelfDataUpdateCoordinator
    from datetime import timedelta
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2026, 9, 14, 12))
    coordinator = object.__new__(MyTurboSelfDataUpdateCoordinator)
    coordinator.config_entry = entry()
    assert coordinator._calculate_next_interval() == timedelta(minutes=15)


HOST = {'nom': 'DUPONT', 'prenom': 'Zoé', 'mode': 'Argent', 'prixDej': 460, 'carteCodee': 'secret'}
ACCOUNTS = [
    {'montant': 99999, 'appli': {'idOrig': 2}},
    {'montant': 1000, 'appli': {'idOrig': 1}},
]
HISTORY = [
    {'date': '2026-09-13T12:15:00.000Z', 'detail': 'Repas midi', 'credit': None, 'debit': 460},
    {'date': '2026-09-14T23:30:00.000Z', 'detail': 'Repas soir', 'credit': None, 'debit': 460},
    {'date': '2026-09-14T09:00:00.000Z', 'detail': 'Rechargement', 'credit': 2000, 'debit': None},
    {'date': None, 'detail': 'Repas illisible', 'debit': 460},
]


async def fetch(*, login_status=200, data_status=200, host=HOST, accounts=ACCOUNTS):
    """Run the real client against a local HTTP server."""
    async def login(request):
        assert await request.json() == {'username': 'user', 'password': 'pass'}
        return web.json_response({'accessToken': 'token', 'hoteId': 7}, status=login_status)

    def resource(payload):
        async def handler(request):
            assert request.headers['Authorization'] == 'Bearer token'
            return web.json_response(payload, status=data_status)
        return handler

    app = web.Application()
    app.router.add_post('/auth/login', login)
    app.router.add_get('/hotes/7', resource(host))
    app.router.add_get('/comptes/hotes/7', resource(accounts))
    app.router.add_get('/historiques/hotes/7', resource(HISTORY))
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        port = runner.addresses[0][1]
        return await TurboSelfPortalClient(' user ', 'pass', f'http://127.0.0.1:{port}').async_fetch_snapshot()
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_snapshot(monkeypatch):
    monkeypatch.setattr(dt_util, 'now', lambda: datetime(2026, 9, 14, 23, 45))
    data = await fetch()
    assert (data.balance, data.meal_price, data.remote_meals_left) == (10, 4.6, 2)
    assert data.consumptions_today == 1
    assert (data.latest_event.name, data.latest_event.value) == ('Repas soir', -4.6)
    assert data.user_data == {'nom': 'DUPONT', 'prenom': 'Zoé', 'mode': 'Argent'}


@pytest.mark.asyncio
async def test_negative_balance_and_missing_price():
    debt = await fetch(accounts=[{'montant': -500, 'appli': {'idOrig': 1}}])
    assert debt.balance == -5
    assert sensor._computed_meals_left(debt, entry()) == -2
    unpriced = await fetch(host={**HOST, 'prixDej': None})
    assert (unpriced.meal_price, unpriced.remote_meals_left) == (None, None)


@pytest.mark.asyncio
async def test_only_rejected_login_is_an_auth_error():
    with pytest.raises(MyTurboSelfAuthError):
        await fetch(login_status=401)
    for failure in ({'login_status': 500}, {'data_status': 401}, {'accounts': []}, {'accounts': {'error': 1}}, {'host': []}):
        with pytest.raises(MyTurboSelfApiError) as err:
            await fetch(**failure)
        assert not isinstance(err.value, MyTurboSelfAuthError)


@pytest.mark.asyncio
@pytest.mark.parametrize('other_entry', [False, True])
async def test_reauth_accepts_new_username(monkeypatch, other_entry):
    from custom_components.myturboself import config_flow
    monkeypatch.setattr(config_flow, 'validate_input', AsyncMock(return_value={'unique_id': 'new@example.com'}))
    flow = config_flow.MyTurboSelfConfigFlow()
    flow.hass = MagicMock()
    flow.hass.config_entries.async_reload = AsyncMock()
    flow._reauth_entry = SimpleNamespace(entry_id='1', data={'username': 'old', 'password': 'old'})
    flow.async_set_unique_id = AsyncMock(return_value=SimpleNamespace(entry_id='2') if other_entry else None)
    result = await flow.async_step_reauth_confirm({'username': ' New@example.com ', 'password': 'new'})
    update = flow.hass.config_entries.async_update_entry
    if other_entry:
        assert result['reason'] == 'already_configured'
        update.assert_not_called()
    else:
        assert result['reason'] == 'reauth_successful'
        assert update.call_args.kwargs == {
            'data': {'username': 'New@example.com', 'password': 'new'}, 'unique_id': 'new@example.com',
        }
