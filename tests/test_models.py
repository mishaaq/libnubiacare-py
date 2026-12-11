"""Tests for Nubia API data models."""

from __future__ import annotations

import unittest

from nubia_care import (
    DeviceBattery,
    DeviceFeatures,
    DeviceImei,
    DeviceLocation,
    DeviceModel,
    NubiaDevice,
    NubiaDeviceState,
    NubiaWeekMask,
)
from nubia_care.models import _StaticDeviceFeatures


class NubiaDeviceTests(unittest.TestCase):
    def test_static_features_overlay_ignores_api_feature_flags(self) -> None:
        class StaticFeatureDevice(
            _StaticDeviceFeatures("step", "sos"),
            NubiaDevice,
        ):
            pass

        device = StaticFeatureDevice(
            {
                "imei": "device-1",
                "support_step": 0,
                "support_sos": False,
                "support_wifi": 1,
            }
        )

        self.assertIsInstance(device.features, DeviceFeatures)
        self.assertEqual(device.features.available_features(), ("step", "sos"))
        self.assertTrue(device.features.supports("step"))
        self.assertTrue(device.features.supports("support_sos"))

        self.assertIsNone(device.features.supports("wifi"))

    def test_device_models_inherit_battery_and_location_properties(self) -> None:
        raw_data = {
            "imei": "device-1",
            "model": "EW2301",
            "battery": {"percent": 76},
            "lastLocation": {"lat": "51.5", "lon": "-0.1"},
        }

        for device in (NubiaDevice(raw_data), NubiaDeviceState(raw_data)):
            with self.subTest(device=device):
                self.assertIsInstance(device, DeviceImei)
                self.assertIsInstance(device, DeviceModel)
                self.assertIsInstance(device, DeviceBattery)
                self.assertIsInstance(device, DeviceLocation)
                self.assertEqual(device.id, "device-1")
                self.assertEqual(device.imei, "device-1")
                self.assertEqual(device.model, "EW2301")
                self.assertEqual(device.battery_level, 76)
                self.assertIsNotNone(device.location)

    def test_battery_level_reads_nested_battery_percent(self) -> None:
        device = NubiaDevice(
            {
                "imei": "device-1",
                "model": "EW2301",
                "battery": {"updateTime": 1793651007907, "percent": 76},
            }
        )

        self.assertEqual(device.battery_level, 76)

    def test_battery_level_is_none_when_missing_or_invalid(self) -> None:
        for raw_data in (
            {"imei": "device-1"},
            {"imei": "device-1", "battery": None},
            {"imei": "device-1", "battery": {"percent": "76"}},
            {"imei": "device-1", "battery": {"percent": True}},
        ):
            with self.subTest(raw_data=raw_data):
                self.assertIsNone(NubiaDevice(raw_data).battery_level)

    def test_parses_device_properties(self) -> None:
        raw_data = {
            "imei": "device-1",
            "deviceType": 0,
            "permissions": "basic,positioning,management,location_y",
            "model": "EW2301",
            "modeType": "ZTE Watch K1 Pro",
        }
        device = NubiaDevice(raw_data)
        device_state = NubiaDeviceState(raw_data)

        self.assertEqual(device.device_type, 0)
        self.assertEqual(
            device.permissions,
            ("basic", "positioning", "management", "location_y"),
        )
        self.assertEqual(device.model, "EW2301")
        self.assertFalse(hasattr(device, "model_name"))
        self.assertEqual(device_state.model_name, "ZTE Watch K1 Pro")

    def test_features_query_one_or_all_supported_features(self) -> None:
        device = NubiaDevice(
            {
                "imei": "device-1",
                "support_reset": 0,
                "support_step": 1,
                "support_sos": True,
                "support_wifi": "0",
            }
        )

        self.assertIsInstance(device.features, DeviceFeatures)
        self.assertTrue(device.features.supports("step"))
        self.assertTrue(device.features.supports("support_sos"))
        self.assertFalse(device.features.supports("reset"))
        self.assertFalse(device.features.supports("wifi"))
        self.assertEqual(device.features.available_features(), ("step", "sos"))

    def test_unknown_feature_is_not_silently_normalized(self) -> None:
        device = NubiaDevice({"imei": "device-1", "support_sos": 1})

        with self.assertRaisesRegex(KeyError, "unknown device feature"):
            device.features.supports("missing")

    def test_missing_permissions_are_empty(self) -> None:
        device = NubiaDevice({"imei": "device-1"})

        self.assertEqual(device.permissions, ())

    def test_location_refresh_modes_maps_modes_to_intervals_and_models(self) -> None:
        device = NubiaDevice(
            {
                "imei": "device-1",
                "location_interval1": 60,
                "location_interval2": 10,
                "location_interval3": 5,
                "location_model1": "省电模式",
                "location_model2": "普通模式",
                "location_model3": "精准模式",
            }
        )

        self.assertEqual(
            device.location_refresh_modes,
            {
                1: {"interval": 60, "model_name": "power_saving"},
                2: {"interval": 10, "model_name": "standard"},
                3: {"interval": 5, "model_name": "precise"},
            },
        )

    def test_location_refresh_modes_ignores_missing_and_invalid_values(self) -> None:
        device = NubiaDevice(
            {
                "imei": "device-1",
                "location_interval1": None,
                "location_interval2": True,
                "location_interval3": "5",
                "location_model1": "省电模式",
                "location_model2": "普通模式",
                "location_model3": "精准模式",
            }
        )

        self.assertEqual(device.location_refresh_modes, {})

    def test_location_refresh_modes_requires_a_location_model_name(self) -> None:
        device = NubiaDevice(
            {
                "imei": "device-1",
                "location_interval1": 60,
                "location_model1": None,
            }
        )

        self.assertEqual(device.location_refresh_modes, {})


class NubiaWeekMaskTests(unittest.TestCase):
    def test_accepts_seven_binary_digits(self) -> None:
        self.assertEqual(NubiaWeekMask("1010101"), "1010101")

    def test_rejects_wrong_length_or_non_binary_digits(self) -> None:
        for value in ("", "101010", "10101010", "1010201"):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "exactly seven"),
            ):
                NubiaWeekMask(value)


if __name__ == "__main__":
    unittest.main()
