"""Small data views over Nubia Care API responses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, TypedDict

_FEATURE_PREFIX = "support_"
_LOCATION_MODEL_NAMES = {
    "省电模式": "power_saving",
    "普通模式": "standard",
    "精准模式": "precise",
}


@dataclass(frozen=True, slots=True)
class NubiaSession:
    """JSON-serializable account tokens returned by the login endpoint."""

    openid: str
    accesstoken: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NubiaSession:
        """Create a session from a previously persisted dictionary."""
        try:
            openid = data["openid"]
            accesstoken = data["accesstoken"]
        except KeyError as err:
            raise ValueError(f"missing Nubia session field: {err.args[0]}") from err
        if not isinstance(openid, str) or not openid:
            raise ValueError("Nubia session openid must be a non-empty string")
        if not isinstance(accesstoken, str) or not accesstoken:
            raise ValueError("Nubia session accesstoken must be a non-empty string")
        return cls(openid=openid, accesstoken=accesstoken)

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-serializable representation of these tokens."""
        return {"openid": self.openid, "accesstoken": self.accesstoken}


@dataclass(frozen=True, slots=True)
class NubiaLocation:
    """A watch's latest location, retaining the API's field names and values."""

    raw_data: Mapping[str, Any]

    @property
    def latitude(self) -> str | None:
        """Return the API's latitude value."""
        return self.raw_data.get("lat")

    @property
    def longitude(self) -> str | None:
        """Return the API's longitude value."""
        return self.raw_data.get("lon")

    @property
    def timestamp(self) -> int | None:
        """Return the API's location timestamp."""
        return self.raw_data.get("timestamp")

    @property
    def radius(self) -> float | None:
        """Return the API's reported location radius."""
        return self.raw_data.get("radius")

    @property
    def location_query_type(self) -> str:
        """Return the API's location source."""
        return self.raw_data.get("loc_type", "")


@dataclass(frozen=True, slots=True)
class DeviceFeatures:
    """Feature support flags reported for a Nubia device."""

    raw_data: Mapping[str, Any]

    def supports(self, feature: str) -> bool:
        """Return whether a named feature is supported by the device.

        Feature names may be passed with or without the API's ``support_``
        prefix. Raises ``KeyError`` when the API did not report that feature.
        """
        candidate = feature.removeprefix(_FEATURE_PREFIX)
        lookup = (
            feature
            if feature.startswith(_FEATURE_PREFIX)
            else f"{_FEATURE_PREFIX}{candidate}"
        )
        if lookup not in self.raw_data and candidate not in self.raw_data:
            raise KeyError(f"unknown device feature: {feature}")
        value = self.raw_data.get(lookup)
        if value is None:
            value = self.raw_data.get(candidate)
        return value is True or value == 1 or value == "1"

    def available_features(self) -> tuple[str, ...]:
        """Return the names of all features supported by this device."""
        return tuple(
            name.removeprefix(_FEATURE_PREFIX)
            for name in self.raw_data
            if self.supports(name)
        )


class DeviceImei:
    """Expose the device identifier in a device response."""

    __slots__ = ()

    raw_data: Mapping[str, Any]

    @property
    def imei(self) -> str | None:
        """Return the device's IMEI."""
        return self.raw_data.get("imei")


class DeviceModel:
    """Expose the device model in a device response."""

    __slots__ = ()

    raw_data: Mapping[str, Any]

    @property
    def model(self) -> str | None:
        """Return the device model code."""
        return self.raw_data.get("model")


class DeviceBattery:
    """Expose the battery status in a device response."""

    __slots__ = ()

    raw_data: Mapping[str, Any]

    @property
    def battery_level(self) -> int | None:
        """Return the current battery percentage, if reported."""
        battery = self.raw_data.get("battery")
        if not isinstance(battery, Mapping):
            return None
        percent = battery.get("percent")
        if isinstance(percent, bool) or not isinstance(percent, int):
            return None
        return percent


class DeviceLocation:
    """Expose the latest location in a device response."""

    __slots__ = ()

    raw_data: Mapping[str, Any]

    @property
    def location(self) -> NubiaLocation | None:
        """Return the most recent location, if one has been reported."""
        location = self.raw_data.get("lastLocation")
        if not isinstance(location, Mapping):
            return None
        return NubiaLocation(location)


class LocationRefreshMode(TypedDict):
    """Location refresh mode interval and model name."""

    interval: int
    model_name: str


@dataclass(frozen=True, slots=True)
class NubiaDevice(DeviceImei, DeviceModel, DeviceBattery, DeviceLocation):
    """A watch or other device returned by the related-device endpoint."""

    raw_data: Mapping[str, Any]

    @property
    def id(self) -> str | None:
        """Return the API device ID."""
        return self.imei

    @property
    def name(self) -> str | None:
        """Return the API-provided device name."""
        return self.raw_data.get("name")

    @property
    def features(self) -> DeviceFeatures:
        """Return the device's supported-feature view."""
        feature_data: dict[str, Any] = {}
        for key, value in self.raw_data.items():
            if not key.startswith(_FEATURE_PREFIX):
                continue
            feature_data[key.removeprefix(_FEATURE_PREFIX)] = value
        return DeviceFeatures(feature_data)

    @property
    def device_type(self) -> str | None:
        """Return the API's device type value."""
        return self.raw_data.get("deviceType")

    @property
    def permissions(self) -> tuple[str, ...]:
        """Return the account permissions listed by the API."""
        value = self.raw_data.get("permissions")
        if not isinstance(value, str) or not value:
            return ()
        return tuple(
            permission.strip() for permission in value.split(",") if permission.strip()
        )

    @property
    def location_refresh_modes(self) -> dict[int, LocationRefreshMode]:
        """Return update interval in minutes and model name by location mode."""
        configs: dict[int, LocationRefreshMode] = {}
        for mode in range(1, 4):
            interval = self.raw_data.get(f"location_interval{mode}")
            model_name = self.raw_data.get(f"location_model{mode}")
            if (
                isinstance(interval, bool)
                or not isinstance(interval, int)
                or not isinstance(model_name, str)
                or not model_name
            ):
                continue
            configs[mode] = {
                "interval": interval,
                "model_name": _LOCATION_MODEL_NAMES.get(model_name, model_name),
            }
        return configs


def _StaticDeviceFeatures(*feature_names: str) -> type[Any]:
    """Return a parametrized base with a static device feature view."""
    feature_data: dict[str, bool] = {}
    for name in feature_names:
        if not isinstance(name, str):
            raise TypeError("static device feature names must be strings")
        feature_data[name.removeprefix(_FEATURE_PREFIX)] = True
    features = DeviceFeatures(feature_data)

    class StaticDeviceFeatures:
        __slots__ = ()

        @property
        def features(self) -> DeviceFeatures:
            return features

    return StaticDeviceFeatures


class _ReversedLocationRefreshModes:
    """Overlay for models whose API mode enum reverses profile order."""

    __slots__ = ()

    @property
    def location_refresh_modes(self) -> dict[int, LocationRefreshMode]:
        configs = super().location_refresh_modes  # type: ignore[attr-defined]
        return {4 - mode: config for mode, config in configs.items()}


class NubiaDeviceEW2301(
    _ReversedLocationRefreshModes,
    _StaticDeviceFeatures(
        "disturb",  # This device supports a "do not disturb" / "focus mode" feature.
        "sos",  # This device supports an SOS / emergency alert feature.
        "chat",  # This device supports a chat / messaging feature.
        "find",  # This device supports a "find my device" feature.
        "sms",  # This device supports an SMS / text message feature.
        "video",  # This device supports a video call feature.
        "step",  # This device supports a step / pedometer feature.
        "callPhone",  # This device supports a phone call feature.
        "whiteList",  # This device supports a whitelist / contact restriction feature.
        "safeArea",  # This device supports a safe area / geofencing feature.
        "appControl",  # This device supports an app control / management feature.
        "ppFriend",  # This device supports a "pairing" / "friend" feature.
        "hht",  # This device supports a voice chat feature.
    ),
    NubiaDevice,
):
    """EW2301 device with API-aligned location refresh modes."""


class NubiaDeviceEW2406(
    _ReversedLocationRefreshModes,
    _StaticDeviceFeatures(
        "disturb",  # This device supports a "do not disturb" / "focus mode" feature.
        "sos",  # This device supports an SOS / emergency alert feature.
        "chat",  # This device supports a chat / messaging feature.
        "schedul",  # This device supports a schedule remainder feature.
        "photo",  # This device supports a photo / camera feature.
        "find",  # This device supports a "find my device" feature.
        "sms",  # This device supports an SMS / text message feature.
        "video",  # This device supports a video call feature.
        "step",  # This device supports a step / pedometer feature.
        "callPhone",  # This device supports a phone call feature.
        "whiteList",  # This device supports a whitelist / contact restriction feature.
        "safeArea",  # This device supports a safe area / geofencing feature.
        "appControl",  # This device supports an app control / management feature.
        "ppFriend",  # This device supports a "pairing" / "friend" feature.
        "hht",  # This device supports a voice chat feature.
    ),
    NubiaDevice,
):
    """EW2406 device with API-aligned location refresh modes."""


@dataclass(frozen=True, slots=True)
class NubiaDeviceState(DeviceImei, DeviceModel, DeviceBattery, DeviceLocation):
    """Current state reported for a device."""

    raw_data: Mapping[str, Any]

    @property
    def id(self) -> str | None:
        """Return the API device ID."""
        return self.imei

    @property
    def model_name(self) -> str | None:
        """Return the human-readable device model name."""
        return self.raw_data.get("modeType")


@dataclass(frozen=True, slots=True)
class NubiaDeviceConfiguration:
    """Current configuration reported for a device."""

    raw_data: Mapping[str, Any]

    @property
    def call_whitelist(self) -> bool | None:
        """Return whether calls are restricted to contacts."""
        return _configuration_flag(self.raw_data, "callWhitelist")

    @property
    def auto_answer(self) -> bool | None:
        """Return whether calls are answered automatically."""
        return _configuration_flag(self.raw_data, "autoAnswer")

    @property
    def loc_mode(self) -> int | None:
        """Return the device's positioning mode."""
        value = self.raw_data.get("locMode")
        if isinstance(value, bool) or not isinstance(value, int):
            return None
        return value

    @property
    def long_life_mode(self) -> bool | None:
        """Return whether long-life mode is enabled."""
        return _configuration_flag(self.raw_data, "longLifeMode")

    @property
    def focus_schedule(self) -> tuple[Mapping[str, Any], ...]:
        """Return the configured focus-mode schedule."""
        schedule = self.raw_data.get("disBan")
        if not isinstance(schedule, list):
            return ()
        return tuple(entry for entry in schedule if isinstance(entry, Mapping))

    @property
    def boot_off_start_time(self) -> str | None:
        """Return the automatic shutdown time."""
        value = self.raw_data.get("bootOffStartTime")
        return value if isinstance(value, str) else None

    @property
    def boot_off_end_time(self) -> str | None:
        """Return the automatic boot time."""
        value = self.raw_data.get("bootOffEndTime")
        return value if isinstance(value, str) else None

    @property
    def sms_switch(self) -> bool | None:
        """Return whether the app can read SMS messages."""
        return _configuration_flag(self.raw_data, "smsSwitch")

    @property
    def sms_receive_only_member(self) -> bool | None:
        """Return whether SMS messages are restricted to contacts."""
        return _configuration_flag(self.raw_data, "smsReceiveOnlyMember")

    @property
    def position_switch(self) -> bool | None:
        """Return whether the app can access device location."""
        return _configuration_flag(self.raw_data, "positionSwitch")

    @property
    def battery_switch(self) -> bool | None:
        """Return whether the app can read the battery level."""
        return _configuration_flag(self.raw_data, "batterySwitch")

    @property
    def sports_switch(self) -> bool | None:
        """Return whether the app can access sports activity information."""
        return _configuration_flag(self.raw_data, "sportsSwitch")

    @property
    def app_switch(self) -> bool | None:
        """Return whether the app can read and manage installed apps."""
        return _configuration_flag(self.raw_data, "appSwitch")


@dataclass(frozen=True, slots=True)
class NubiaFocusScheduleInterval:
    """One morning or afternoon interval in a focus-mode schedule rule."""

    interval_name: Literal["am", "pm"]
    status: Literal[1, 2]
    begin_time: str | None = None
    end_time: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Return the interval using the API's field names."""
        interval: dict[str, object] = {
            "intervalName": self.interval_name,
            "status": self.status,
        }
        if self.begin_time is not None:
            interval["beginTime"] = self.begin_time
        if self.end_time is not None:
            interval["endTime"] = self.end_time
        return interval


class NubiaWeekMask(str):
    """A seven-day schedule mask containing only ``0`` and ``1``."""

    __slots__ = ()

    def __new__(cls, value: str) -> NubiaWeekMask:
        if len(value) != 7 or any(day not in "01" for day in value):
            raise ValueError("Nubia week mask must contain exactly seven 0 or 1 digits")
        return super().__new__(cls, value)


@dataclass(frozen=True, slots=True)
class NubiaFocusScheduleRule:
    """A focus-mode schedule rule that can be saved for a device."""

    name: str
    week: NubiaWeekMask
    status: Literal[1, 2]
    intervals: tuple[NubiaFocusScheduleInterval, ...]
    rule_id: str | None = None
    delete: Literal[0, 1] = 0

    def to_dict(self) -> dict[str, object]:
        """Return the rule using the API's field names."""
        rule: dict[str, object] = {
            "del": self.delete,
            "interval": [interval.to_dict() for interval in self.intervals],
            "name": self.name,
            "status": self.status,
            "week": self.week,
        }
        if self.rule_id is not None:
            rule["ruleId"] = self.rule_id
        return rule


@dataclass(frozen=True, slots=True)
class NubiaFirmware:
    """Firmware update information returned for a device."""

    raw_data: Mapping[str, Any]

    @property
    def firmware(self) -> str | None:
        """Return the available firmware version, if an update exists."""
        return self.raw_data.get("firmware")

    @property
    def file_size(self) -> str | None:
        """Return the firmware package size as reported by the API."""
        return self.raw_data.get("fileSize")

    @property
    def release_note(self) -> str | None:
        """Return the API-provided firmware release notes."""
        return self.raw_data.get("releaseNote")

    @property
    def device_firmware(self) -> str | None:
        """Return the firmware version currently installed on the device."""
        return self.raw_data.get("deviceFirmware")


@dataclass(frozen=True, slots=True)
class NubiaSportDaily:
    """Hourly activity totals reported for a device's daily sport query."""

    raw_data: Mapping[str, Any]

    @property
    def day(self) -> str | None:
        """Return the date for this hourly record."""
        value = self.raw_data.get("day")
        return value if isinstance(value, str) else None

    @property
    def hour(self) -> int | None:
        """Return the hour represented by this record."""
        return _optional_int(self.raw_data.get("hour"))

    @property
    def step(self) -> int | None:
        """Return steps recorded during this hour."""
        return _optional_int(self.raw_data.get("step"))

    @property
    def distance(self) -> int | Decimal | None:
        """Return distance recorded during this hour."""
        return _optional_number(self.raw_data.get("distance"))

    @property
    def calorie(self) -> int | Decimal | None:
        """Return calories recorded during this hour."""
        return _optional_number(self.raw_data.get("calorie"))

    @property
    def total_step(self) -> int | None:
        """Return the cumulative daily step count at this hour."""
        return _optional_int(self.raw_data.get("totalStep"))

    @property
    def total_distance(self) -> int | Decimal | None:
        """Return the cumulative daily distance at this hour."""
        return _optional_number(self.raw_data.get("totalDistance"))

    @property
    def total_calorie(self) -> int | Decimal | None:
        """Return the cumulative daily calories at this hour."""
        return _optional_number(self.raw_data.get("totalCalorie"))


@dataclass(frozen=True, slots=True)
class NubiaSentMessage:
    """A message created for a Nubia Care device."""

    raw_data: Mapping[str, Any]

    @property
    def id(self) -> str | None:
        """Return the API message ID."""
        return self.raw_data.get("id")

    @property
    def content(self) -> str | None:
        """Return the API message content."""
        return self.raw_data.get("content")


def _configuration_flag(data: Mapping[str, Any], key: str) -> bool | None:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value == 1:
        return True
    if value == 2:
        return False
    return None


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _optional_number(value: Any) -> int | Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        return None
    return value
