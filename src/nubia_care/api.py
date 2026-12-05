"""Nubia Care API resources and endpoint methods."""

from __future__ import annotations

from collections.abc import Mapping

from .auth import NubiaAuth
from .exceptions import (
    NubiaApiError,
    NubiaDeviceNotFoundError,
    NubiaMessageTooLongError,
    NubiaProtocolError,
)
from .models import (
    NubiaDevice,
    NubiaDeviceConfiguration,
    NubiaDeviceEW2301,
    NubiaDeviceEW2406,
    NubiaDeviceState,
    NubiaFirmware,
    NubiaFocusScheduleRule,
    NubiaSportDaily,
    NubiaSentMessage,
    NubiaSession,
)

_MAX_MESSAGE_LENGTH = 64


class NubiaAPI:
    """Access Nubia Care resources using the authenticated request layer."""

    def __init__(self, auth: NubiaAuth) -> None:
        """Initialize the API resource facade with a NubiaAuth instance."""
        self._auth = auth

    async def async_get_devices(self, session: NubiaSession) -> list[NubiaDevice]:
        """Return the account's related devices."""
        payload = await self._auth.async_request(
            "GET",
            f"getway/accounts/{session.openid}/related-device",
            session=session,
        )
        data = payload.get("data", payload)
        if not isinstance(data, Mapping):
            raise NubiaProtocolError("related-device response is not an object")
        devices: list[NubiaDevice] = []
        entries = data.get("chatGroupDevices") or []
        if not isinstance(entries, list):
            raise NubiaProtocolError(
                "related-device field chatGroupDevices is not a list"
            )
        for entry in entries:
            if not isinstance(entry, Mapping):
                raise NubiaProtocolError(
                    "related-device field chatGroupDevices contains invalid data"
                )
            if not isinstance(entry.get("imei"), str):
                raise NubiaProtocolError(
                    "related-device entry in chatGroupDevices is missing imei"
                )
            if (entry.get("model") == "EW2301"):
                devices.append(NubiaDeviceEW2301(entry))
            elif (entry.get("model") == "EW2406"):
                devices.append(NubiaDeviceEW2406(entry))
            else:
                devices.append(NubiaDevice(entry))
        return devices

    async def async_get_device(
        self, session: NubiaSession, device_id: str
    ) -> NubiaDeviceState:
        """Return current details for one device by its API device ID."""
        try:
            payload = await self._auth.async_request(
                "GET",
                f"getway/devices/{device_id}",
                session=session,
            )
        except NubiaApiError as err:
            if err.status != 404:
                raise
            raise NubiaDeviceNotFoundError(
                f"Nubia Care account has no device with ID {device_id!r}",
                status=err.status,
            ) from err
        data = payload.get("data", payload)
        if not isinstance(data, Mapping):
            raise NubiaProtocolError("device detail response is not an object")
        if not isinstance(data.get("imei"), str):
            raise NubiaProtocolError("device detail response is missing imei")
        return NubiaDeviceState(data)

    async def async_get_device_configuration(
        self, session: NubiaSession, device_id: str
    ) -> NubiaDeviceConfiguration:
        """Return the current configuration for a device."""
        payload = await self._auth.async_request(
            "POST",
            "api/device/query/systemconfig",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "token": session.accesstoken,
            },
        )
        data = payload.get("data")
        if not isinstance(data, Mapping):
            raise NubiaProtocolError(
                "device configuration response is missing its data object"
            )
        return NubiaDeviceConfiguration(data)

    async def async_get_device_sport_daily(
        self,
        session: NubiaSession,
        device_id: str,
        *,
        time_zone: int = 0,
        timezone_str: str = "GMT",
    ) -> list[NubiaSportDaily]:
        """Return hourly sport totals for the device's current day."""
        payload = await self._auth.async_request(
            "POST",
            "api/sport/query/daily",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "timeZone": time_zone,
                "timezoneStr": timezone_str,
                "token": session.accesstoken,
            },
        )
        data = payload.get("data")
        if not isinstance(data, list):
            raise NubiaProtocolError("daily sport response data is not a list")

        entries: list[NubiaSportDaily] = []
        for entry in data:
            if not isinstance(entry, Mapping):
                raise NubiaProtocolError(
                    "daily sport response contains an invalid entry"
                )
            entries.append(NubiaSportDaily(entry))
        return entries

    async def async_request_last_location(
        self, session: NubiaSession, device_id: str
    ) -> None:
        """Ask a device to report its latest location."""
        await self._auth.async_request(
            "POST",
            f"getway/devices/{device_id}/location/last",
            session=session,
            form_body={
                "openid": session.openid,
                "accesstoken": session.accesstoken,
                "token": session.accesstoken,
            },
        )

    async def async_send_text_message(
        self, session: NubiaSession, device_id: str, content: str
    ) -> NubiaSentMessage:
        """Send a text message to a device and return the created message."""
        if _utf16_code_unit_length(content) > _MAX_MESSAGE_LENGTH:
            raise NubiaMessageTooLongError(_MAX_MESSAGE_LENGTH)
        payload = await self._auth.async_request(
            "POST",
            f"getway/single/{device_id}/message",
            auth_token=session.accesstoken,
            json_body={
                "accesstoken": session.accesstoken,
                "content": content,
                "duration": 0.0,
                "openid": session.openid,
                "type": 1,
                "token": session.accesstoken,
            },
        )
        return NubiaSentMessage(payload)

    async def async_get_device_firmware(
        self, session: NubiaSession, device_id: str
    ) -> NubiaFirmware:
        """Return available and installed firmware versions for a device."""
        payload = await self._auth.async_request(
            "POST",
            "api/device/upgrade",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "token": session.accesstoken,
            },
        )
        data = payload.get("data")
        if not isinstance(data, Mapping):
            raise NubiaProtocolError("firmware response is missing its data object")
        return NubiaFirmware(data)

    async def async_install_device_firmware(
        self, session: NubiaSession, device_id: str
    ) -> None:
        """Ask a device to install its available firmware update."""
        await self._auth.async_request(
            "POST",
            "api/device/save/systemconfig",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "type": 11,
                "token": session.accesstoken,
            },
        )

    async def async_save_device_location_refresh_mode(
        self,
        session: NubiaSession,
        device_id: str,
        mode: int,
    ) -> None:
        """Save the device's positioning mode."""
        if isinstance(mode, bool) or not isinstance(mode, int):
            raise ValueError("location mode must be an integer")
        if mode not in (1, 2, 3):
            raise ValueError("location mode must be 1, 2, or 3")

        await self._auth.async_request(
            "POST",
            "api/device/save/systemconfig",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "mode": mode,
                "type": 1,
                "token": session.accesstoken,
            },
        )

    async def async_save_device_focus_schedule(
        self,
        session: NubiaSession,
        device_id: str,
        rule: NubiaFocusScheduleRule,
    ) -> None:
        """Save a focus-mode schedule rule for a device."""
        await self._auth.async_request(
            "POST",
            "api/device/save/systemconfig",
            auth_token=session.accesstoken,
            json_body={
                "deviceId": device_id,
                "rule": rule.to_dict(),
                "type": 6,
                "token": session.accesstoken,
            },
        )


def _utf16_code_unit_length(value: str) -> int:
    """Return a string's length in UTF-16 code units."""
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2
