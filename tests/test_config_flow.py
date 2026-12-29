"""Tests for the PPC Smartmeter HAN configuration flow."""

from unittest.mock import patch

import pytest

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.translation import async_get_translations
from pytest_homeassistant.common import MockConfigEntry
from requests.exceptions import ConnectionError

from custom_components.ppc_smartmeter_han.const import CONF_VERIFY_SSL, DOMAIN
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
