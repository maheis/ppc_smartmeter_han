"""Tests for the PPC Smartmeter HAN configuration flow."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.translation import async_get_translations
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from requests.exceptions import ConnectionError

from custom_components.ppc_smartmeter_han.const import (
    CONF_SCAN_INTERVAL,
    CONF_VERIFY_SSL,
    DOMAIN,
)
from custom_components.ppc_smartmeter_han.coordinator import SmartmeterData

USER_INPUT = {
    CONF_HOST: "192.0.2.1",
    CONF_USERNAME: "test-user",
    CONF_PASSWORD: "test-password",
    CONF_VERIFY_SSL: False,
}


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
    assert config[f"component.{DOMAIN}.config.abort.already_configured"]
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
