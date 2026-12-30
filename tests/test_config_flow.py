"""Tests for the PPC Smartmeter HAN configuration flow."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from requests import Response
from requests.exceptions import ConnectionError, HTTPError

from custom_components.ppc_smartmeter_han.const import (
    CONF_SCAN_INTERVAL,
    CONF_VERIFY_SSL,
    DOMAIN,
)
from custom_components.ppc_smartmeter_han.coordinator import (
    PpcSmartmeterHanCoordinator,
    SmartmeterData,
)

USER_INPUT = {
    CONF_HOST: "192.0.2.1",
    CONF_USERNAME: "test-user",
    CONF_PASSWORD: "test-password",
    CONF_VERIFY_SSL: False,
}


def http_error(status: int) -> HTTPError:
    """Create an HTTP error with a response."""
    response = Response()
    response.status_code = status
    return HTTPError(f"HTTP {status}", response=response)


def assert_password_selector(form):
    """Verify password fields are rendered as passwords."""
    password = next(
        value
        for key, value in form["data_schema"].schema.items()
        if key == CONF_PASSWORD
    )
    assert isinstance(password, TextSelector)
    assert password.config["type"] == TextSelectorType.PASSWORD


async def test_setup_creates_meter_sensor(hass):
    """A successful flow loads the renamed integration and its meter sensor."""
    data = SmartmeterData(
        kwh=1234.5,
        timestamp="2026-01-01",
        meter_id="meter-1",
        status="OK",
        obis="1.8.0",
    )
    with (
        patch(
            "custom_components.ppc_smartmeter_han.config_flow."
            "PpcSmartmeterHanConfigFlow._test_connection"
        ) as connection,
        patch(
            "custom_components.ppc_smartmeter_han.coordinator."
            "PpcSmartmeterHanCoordinator._fetch_sync",
            return_value=data,
        ),
    ):
        form = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert form["type"] is FlowResultType.FORM
        assert_password_selector(form)
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], USER_INPUT
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    connection.assert_called_once_with(USER_INPUT)
    sensors = hass.states.async_all("sensor")
    assert len(sensors) == 1
    assert sensors[0].state == "1234.5"
    assert sensors[0].attributes["meter_id"] == "meter-1"
    assert sensors[0].attributes["obis"] == "1.8.0"


async def test_duplicate_host_aborts_before_connection(hass):
    """A host that is already configured is not contacted again."""
    MockConfigEntry(domain=DOMAIN, unique_id=USER_INPUT[CONF_HOST]).add_to_hass(hass)

    with patch(
        "custom_components.ppc_smartmeter_han.config_flow."
        "PpcSmartmeterHanConfigFlow._test_connection"
    ) as connection:
        form = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    connection.assert_not_called()


async def test_connection_error_shows_form(hass):
    """Connection failures remain visible in the setup form."""
    with patch(
        "custom_components.ppc_smartmeter_han.config_flow."
        "PpcSmartmeterHanConfigFlow._test_connection",
        side_effect=ConnectionError("Connection failed"),
    ):
        form = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.parametrize(
    ("language", "host_label", "meter_label"),
    [("en", "Host", "Meter reading"), ("de", "Host", "Zählerstand")],
)
async def test_translations_are_loaded(hass, language, host_label, meter_label):
    """Home Assistant loads setup and sensor texts for the new domain."""
    config = await async_get_translations(hass, language, "config", {DOMAIN})
    entities = await async_get_translations(hass, language, "entity", {DOMAIN})

    assert config[f"component.{DOMAIN}.config.step.user.data.host"] == host_label
    assert config[f"component.{DOMAIN}.config.error.cannot_connect"]
    assert config[f"component.{DOMAIN}.config.error.invalid_auth"]
    assert config[f"component.{DOMAIN}.config.step.reauth_confirm.data.password"]
    assert config[f"component.{DOMAIN}.config.abort.already_configured"]
    assert config[f"component.{DOMAIN}.config.abort.reauth_successful"]
    assert (
        entities[f"component.{DOMAIN}.entity.sensor.meter_reading.name"] == meter_label
    )

    options = await async_get_translations(hass, language, "options", {DOMAIN})
    assert options[f"component.{DOMAIN}.options.step.init.data.scan_interval"]


async def test_interval_options_reload_and_persist(hass):
    """Existing entries use five minutes and reload with the selected interval."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    data = SmartmeterData(
        kwh=1234.5, timestamp="2026-01-01", meter_id="meter-1", status="", obis=""
    )
    with patch(
        "custom_components.ppc_smartmeter_han.coordinator."
        "PpcSmartmeterHanCoordinator._fetch_sync",
        return_value=data,
    ) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        assert hass.data[DOMAIN][entry.entry_id].update_interval == timedelta(minutes=5)

        now = datetime.now(UTC)
        async_fire_time_changed(hass, now + timedelta(minutes=4, seconds=58))
        await hass.async_block_till_done()
        assert fetch.call_count == 1
        async_fire_time_changed(hass, now + timedelta(minutes=5, seconds=1))
        await hass.async_block_till_done()
        assert fetch.call_count == 2

        form = await hass.config_entries.options.async_init(entry.entry_id)
        assert form["type"] is FlowResultType.FORM
        assert form["data_schema"]({}) == {CONF_SCAN_INTERVAL: 5}
        result = await hass.config_entries.options.async_configure(
            form["flow_id"], {CONF_SCAN_INTERVAL: 10}
        )
        await hass.async_block_till_done()

        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert entry.options[CONF_SCAN_INTERVAL] == 10
        assert hass.data[DOMAIN][entry.entry_id].update_interval == timedelta(minutes=10)
        assert fetch.call_count == 3
        form = await hass.config_entries.options.async_init(entry.entry_id)
        assert form["data_schema"]({}) == {CONF_SCAN_INTERVAL: 10}
        now = datetime.now(UTC)
        async_fire_time_changed(hass, now + timedelta(minutes=9, seconds=58))
        await hass.async_block_till_done()
        assert fetch.call_count == 3
        async_fire_time_changed(hass, now + timedelta(minutes=10, seconds=1))
        await hass.async_block_till_done()
        assert fetch.call_count == 4


@pytest.mark.parametrize(
    ("interval", "valid"),
    [(0, False), (1, True), (1.5, False), (1440, True), (1441, False)],
)
async def test_interval_bounds(hass, interval, valid):
    """Only whole-minute intervals within the configured bounds are accepted."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    if valid:
        assert form["data_schema"]({CONF_SCAN_INTERVAL: interval}) == {
            CONF_SCAN_INTERVAL: interval
        }
    else:
        with pytest.raises(vol.Invalid):
            form["data_schema"]({CONF_SCAN_INTERVAL: interval})


@pytest.mark.parametrize(
    ("error", "exception"),
    [
        (http_error(401), ConfigEntryAuthFailed),
        (http_error(403), UpdateFailed),
        (http_error(500), UpdateFailed),
        (HTTPError("without response"), UpdateFailed),
        (ConnectionError("offline"), UpdateFailed),
    ],
)
async def test_poll_errors(hass, error, exception):
    """Only HTTP 401 triggers authentication failure."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    coordinator = PpcSmartmeterHanCoordinator(hass, entry)
    with patch.object(coordinator, "_fetch_sync", side_effect=error):
        with pytest.raises(exception):
            await coordinator._async_update_data()


@pytest.mark.parametrize("failed_request", [0, 1, 2])
async def test_http_401_at_each_request(hass, failed_request):
    """A 401 in any stage of the gateway request starts authentication handling."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    coordinator = PpcSmartmeterHanCoordinator(hass, entry)
    responses = [MagicMock(), MagicMock(), MagicMock()]
    responses[0].text = "<input name='tkn' value='token'>"
    responses[1].text = "<select id='meterform_select_meter'><option value='1'>"
    responses[failed_request].raise_for_status.side_effect = http_error(401)
    with patch(
        "custom_components.ppc_smartmeter_han.coordinator.requests.Session"
    ) as session_class:
        session = session_class.return_value.__enter__.return_value
        session.get.return_value = responses[0]
        session.post.side_effect = responses[1:]
        with pytest.raises(ConfigEntryAuthFailed):
            await coordinator._async_update_data()


async def test_first_refresh_401_starts_reauth(hass):
    """Authentication failure during setup starts reauthentication."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    with patch(
        "custom_components.ppc_smartmeter_han.coordinator."
        "PpcSmartmeterHanCoordinator._fetch_sync",
        side_effect=http_error(401),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"


async def test_reauth_stops_polling_and_updates_password(hass):
    """A 401 stops scheduled polls until reauthentication succeeds."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        unique_id=USER_INPUT[CONF_HOST],
        options={CONF_SCAN_INTERVAL: 1},
    )
    entry.add_to_hass(hass)
    data = SmartmeterData(
        kwh=1234.5, timestamp="2026-01-01", meter_id="meter-1", status="", obis=""
    )
    with (
        patch(
            "custom_components.ppc_smartmeter_han.coordinator."
            "PpcSmartmeterHanCoordinator._fetch_sync",
            side_effect=[data, http_error(401), data],
        ) as fetch,
        patch(
            "custom_components.ppc_smartmeter_han.config_flow."
            "PpcSmartmeterHanConfigFlow._test_connection",
        ) as check,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        now = datetime.now(UTC)
        async_fire_time_changed(hass, now + timedelta(minutes=1, seconds=1))
        await hass.async_block_till_done()
        assert fetch.call_count == 2
        flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        assert len(flows) == 1
        assert flows[0]["step_id"] == "reauth_confirm"

        async_fire_time_changed(hass, now + timedelta(minutes=5))
        await hass.async_block_till_done()
        assert fetch.call_count == 2

        form = await hass.config_entries.flow.async_configure(flows[0]["flow_id"])
        assert_password_selector(form)
        check.side_effect = http_error(401)
        result = await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_PASSWORD: "incorrect"}
        )
        assert result["errors"] == {"base": "invalid_auth"}
        assert entry.data == USER_INPUT

        check.side_effect = ConnectionError("offline")
        result = await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_PASSWORD: "replacement"}
        )
        assert result["errors"] == {"base": "cannot_connect"}
        assert entry.data == USER_INPUT

        check.side_effect = http_error(500)
        result = await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_PASSWORD: "replacement"}
        )
        assert result["errors"] == {"base": "cannot_connect"}
        assert entry.data == USER_INPUT

        check.side_effect = None
        result = await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_PASSWORD: "replacement"}
        )
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "reauth_successful"
        assert dict(entry.data) == {**USER_INPUT, CONF_PASSWORD: "replacement"}
        check.assert_called_with({**USER_INPUT, CONF_PASSWORD: "replacement"})
        assert entry.options[CONF_SCAN_INTERVAL] == 1
        assert hass.config_entries.async_entries(DOMAIN) == [entry]
        assert fetch.call_count == 3
