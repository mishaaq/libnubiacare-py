# libnubiacare-py

An asynchronous Python client for the Nubia Care API used by ZTE Kids watches.
The library handles request signing, password encryption, and the API's JSON
responses. It leaves the `aiohttp.ClientSession` and authenticated session data
under the caller's control, which makes it suitable for Home Assistant
integrations.

## Installation

```console
python -m pip install libnubiacare-py
```

## Usage

```python
import asyncio

import aiohttp

from nubia_care import NubiaAPI, NubiaAuth


async def main() -> None:
    async with aiohttp.ClientSession() as http_session:
        auth = NubiaAuth(http_session)
        credentials = await auth.async_login("account@example.com", "password")

        api = NubiaAPI(auth)
        devices = await api.async_get_devices(credentials)
        for device in devices:
            details = await api.async_get_device(credentials, device.id)
            print(details.id, details.name)
            if details.location is not None:
                print(details.location.latitude, details.location.longitude)

            firmware = await api.async_get_device_firmware(credentials, device.id)
            print(firmware.device_firmware, firmware.firmware)

            config = await api.async_get_device_configuration(credentials, device.id)
            print(config.call_whitelist, config.focus_schedule)

            sport_hours = await api.async_get_device_sport_daily(
                credentials, device.id
            )
            for hour in sport_hours:
                print(hour.day, hour.hour, hour.step, hour.distance)

            await api.async_save_device_location_mode(credentials, device.id, 3)

        # Store credentials.to_dict() in the application's own config entry
        # or credential store. The library does not retain login credentials.


asyncio.run(main())
```

## API

`NubiaAuth` owns request signing and HTTP handling. The caller provides the
shared `aiohttp.ClientSession` and persists the returned `NubiaSession` in its
own storage. `NubiaAPI` methods take that session and return typed views where
the endpoint provides data. These views retain the original response in
`raw_data`.

### Authentication and setup

- `NubiaAuth.async_login(login_name, password, *, mobile_type=...)` authenticates
  an account and returns serializable `NubiaSession` tokens. Persist them with
  `session.to_dict()` and restore them with `NubiaSession.from_dict()`.
- `NubiaAuth.async_request(...)` sends a signed request. It is the lower-level
  request method used by `NubiaAPI`; most callers should use the resource
  methods below.

The API host, mobile client description, and protocol keys can be supplied to
`NubiaAuth` for compatible service variants. See its constructor signature for
the supported options.

### Devices

- `NubiaAPI.async_get_devices(session)` returns the account's related devices
  as `NubiaDevice` objects. Use each device's `id` (the API device ID) with the
  methods that accept `device_id`.
- `NubiaAPI.async_get_device(session, device_id)` returns a
  `NubiaDeviceState` with current device details, battery level, and latest
  location. A missing device raises `NubiaDeviceNotFoundError`.
- `NubiaAPI.async_request_last_location(session, device_id)` asks the watch to
  report its latest location. It returns no data; retrieve the updated state
  with `async_get_device()`.
- `NubiaAPI.async_get_device_configuration(session, device_id)` returns a
  `NubiaDeviceConfiguration` containing settings such as call restrictions,
  positioning mode, focus schedule, automatic power times, and SMS/location/
  battery/sports/app permissions. API values `1` and `2` become `True` and
  `False`; unavailable or unrecognized values are `None`.
- `NubiaAPI.async_save_device_location_refresh_mode(session, device_id, mode)`
  changes positioning mode. `mode` must be integer `1`, `2`, or `3`; invalid
  values, including booleans, raise `ValueError`.
- `NubiaAPI.async_save_device_focus_schedule(session, device_id, rule)` saves a
  `NubiaFocusScheduleRule`. Build it from `NubiaFocusScheduleInterval` entries
  and a Monday-first `NubiaWeekMask` (for example,
  `NubiaWeekMask("1111100")`). Set `rule_id` to update an existing rule,
  `status=2` to disable it, or `delete=1` to remove it. An interval's own
  status can disable that interval independently.

`NubiaDevice` exposes capabilities through `device.features.supports(name)`
and `device.features.available_features()`. It also provides `battery_level`,
`device_type`, `permissions`, `model`, `model_name`, and `location_refresh_modes`;
`battery_level` is read from the nested API `battery.percent` value. The
original response is available as `device.raw_data`.

### Firmware and activity

- `NubiaAPI.async_get_device_firmware(session, device_id)` returns a
  `NubiaFirmware` with installed and available firmware versions.
- `NubiaAPI.async_install_device_firmware(session, device_id)` asks the device
  to install its available update. The API does not expose installation
  progress.
- `NubiaAPI.async_get_device_sport_daily(session, device_id, *, time_zone=0,
  timezone_str="GMT")` returns hourly `NubiaSportDaily` rows for the current
  day. Rows expose `day`, `hour`, `step`, `distance`, `calorie`, and cumulative
  `total_step`, `total_distance`, and `total_calorie` values. Override the
  timezone arguments as needed.

### Messaging

- `NubiaAPI.async_send_text_message(session, device_id, content)` sends a text
  and returns `NubiaSentMessage` with `id` and `content` properties. Content is
  limited to 64 UTF-16 code units, so most emoji count as two; longer content
  raises `NubiaMessageTooLongError`.

JSON decimal numbers are decoded as `Decimal`, preserving reported precision.
Coordinate values returned as strings remain strings.

## CLI

The repository includes a simple verification script for checking access to the
Nubia Care API from a source checkout:

```console
PYTHONPATH=src .venv/bin/python scripts/nubia_care_cli.py
```

The script prompts for a Nubia Care login and password, then prints a JSON
summary for each related device, including the latest device metadata,
location, sport query, and current configuration. It is intended for local validation and
troubleshooting, and it is not part of the installed library API.

## Development

Create and activate a virtual environment, then install the project and its
development tools in editable mode from the repository root:

```console
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . -r requirements_dev.txt
```

Run the test suite:

```console
python -m unittest discover -s tests
```

Run Ruff formatting and lint checks:

```console
./scripts/lint
```

Releases are published to PyPI from GitHub Releases.
