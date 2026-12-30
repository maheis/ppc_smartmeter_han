from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
import re

from bs4 import BeautifulSoup
import requests
from requests.auth import HTTPDigestAuth

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_VERIFY_SSL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SmartmeterData:
    """Parsed HAN meter profile data."""

    kwh: float
    timestamp: str
    meter_id: str
    status: str
    obis: str


class PpcSmartmeterHanCoordinator(DataUpdateCoordinator[SmartmeterData]):
    """Coordinator polling the HAN service at the configured interval."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.entry = entry
        self.host: str = entry.data[CONF_HOST].strip()
        self.username: str = entry.data[CONF_USERNAME]
        self.password: str = entry.data[CONF_PASSWORD]
        self.verify_ssl: bool = entry.data.get(CONF_VERIFY_SSL, False)

    async def _async_update_data(self) -> SmartmeterData:
        try:
            return await self.hass.async_add_executor_job(self._fetch_sync)
        except requests.exceptions.HTTPError as err:
            if err.response is not None and err.response.status_code == 401:
                raise ConfigEntryAuthFailed("HAN authentication failed") from err
            raise UpdateFailed(f"HAN poll failed: {err}") from err
        except (requests.exceptions.RequestException, ValueError) as err:
            raise UpdateFailed(f"HAN poll failed: {err}") from err

    def _fetch_sync(self) -> SmartmeterData:
        url = f"https://{self.host}/cgi-bin/hanservice.cgi"
        auth = HTTPDigestAuth(self.username, self.password)

        with requests.Session() as session:
            session.verify = self.verify_ssl

            resp = session.get(url, auth=auth, timeout=DEFAULT_TIMEOUT)
            resp.raise_for_status()
            token = self._extract_token(resp.text)

            resp = session.post(
                url,
                data={"tkn": token, "action": "meterform"},
                auth=auth,
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            meter_id = self._extract_meter_id(resp.text)

            resp = session.post(
                url,
                data={"tkn": token, "action": "showMeterProfile", "mid": meter_id},
                auth=auth,
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()

            timestamp = self._extract_by_id(resp.text, "table_metervalues_col_timestamp")
            raw_value = self._extract_by_id(resp.text, "table_metervalues_col_wert")
            status = self._extract_optional_by_id(
                resp.text, "table_metervalues_col_status"
            )
            obis = self._extract_optional_by_id(resp.text, "table_metervalues_col_obis")

        normalized = raw_value.replace(" ", "").replace(",", ".")
        match = re.search(r"-?\d+(?:\.\d+)?", normalized)
        if not match:
            raise ValueError(f"Could not parse kWh value from {raw_value!r}")

        return SmartmeterData(
            kwh=float(match.group(0)),
            timestamp=timestamp,
            meter_id=meter_id,
            status=status,
            obis=obis,
        )

    @staticmethod
    def _extract_token(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        inp = soup.find("input", attrs={"name": "tkn", "value": True}) or soup.find(
            "input", attrs={"value": True}
        )
        token = (inp.get("value") or "").strip() if inp else ""
        if not token:
            raise ValueError("Token input not found")
        return token

    @staticmethod
    def _extract_meter_id(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        select = soup.find("select", id="meterform_select_meter")
        option = select.find("option") if select else None
        meter_id = (option.get("value") or "").strip() if option else ""
        if not meter_id:
            raise ValueError("Meter ID not found")
        return meter_id

    @staticmethod
    def _extract_by_id(html: str, element_id: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        el = soup.find(id=element_id)
        if el is None:
            raise ValueError(f"Element #{element_id} not found")
        return el.get_text(" ", strip=True)

    @staticmethod
    def _extract_optional_by_id(html: str, element_id: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        el = soup.find(id=element_id)
        return el.get_text(" ", strip=True) if el else ""
