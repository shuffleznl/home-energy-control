#!/usr/bin/env python3
"""Validate the standalone predictive dashboard namespace and controls."""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "dashboards" / "home-energy-control.yaml"
PACKAGED_DASHBOARD = (
    ROOT
    / "custom_components"
    / "home_energy_control"
    / "dashboards"
    / "home-energy-control.yaml"
)
INTEGRATION = ROOT / "custom_components" / "home_energy_control"
DEVICE_NAME = "Home Energy Control"


def _slugify(value: str) -> str:
    """Approximate Home Assistant's ASCII entity object-ID slugging."""
    normalized = unicodedata.normalize("NFKD", value).encode(
        "ascii", "ignore"
    ).decode()
    return re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")


def _literal_keyword(call: ast.Call, key: str) -> str | None:
    """Return a string literal keyword from an entity-description call."""
    for keyword in call.keywords:
        if keyword.arg != key:
            continue
        try:
            value = ast.literal_eval(keyword.value)
        except (ValueError, SyntaxError):
            return None
        return value if isinstance(value, str) else None
    return None


def _expected_optimizer_entities() -> set[str]:
    """Derive default entity IDs from descriptions and English translations."""
    strings = json.loads((INTEGRATION / "strings.json").read_text(encoding="utf-8"))
    translations = strings["entity"]
    const_tree = ast.parse((INTEGRATION / "const.py").read_text(encoding="utf-8"))
    stable_object_ids: dict[str, str] = {}
    for node in const_tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name)
            and target.id == "DASHBOARD_ENTITY_OBJECT_IDS"
            for target in node.targets
        ):
            continue
        stable_object_ids = ast.literal_eval(node.value)
        break
    expected: set[str] = set()
    for platform in ("sensor", "select", "number", "switch"):
        tree = ast.parse(
            (INTEGRATION / f"{platform}.py").read_text(encoding="utf-8")
        )
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            translation_key = _literal_keyword(node, "translation_key")
            fallback_name = _literal_keyword(node, "name")
            if translation_key is None or fallback_name is None:
                continue
            contract_key = f"{platform}.{_literal_keyword(node, 'key')}"
            object_id = stable_object_ids.get(contract_key)
            if object_id is None:
                translated = translations.get(platform, {}).get(
                    translation_key, {}
                ).get("name", fallback_name)
                object_id = _slugify(f"{DEVICE_NAME} {translated}")
            expected.add(f"{platform}.{object_id}")
    return expected


def _dashboard_entity_ids(value: object) -> set[str]:
    """Recursively collect entity IDs from parsed Lovelace YAML."""
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_dashboard_entity_ids(item))
        return result
    if not isinstance(value, dict):
        return set()

    result = set()
    entity_id = value.get("entity")
    if isinstance(entity_id, str):
        result.add(entity_id)
    for child in value.values():
        result.update(_dashboard_entity_ids(child))
    return result


def main() -> None:
    """Reject cross-domain entity collisions and missing predictive controls."""
    source = DASHBOARD.read_text(encoding="utf-8")
    dashboard = yaml.safe_load(source)
    if not isinstance(dashboard, dict) or not isinstance(
        dashboard.get("views"), list
    ):
        raise TypeError("dashboard YAML must contain a views list")
    if not PACKAGED_DASHBOARD.exists():
        raise AssertionError("HACS-packaged predictive dashboard is missing")
    if PACKAGED_DASHBOARD.read_text(encoding="utf-8") != source:
        raise AssertionError("repository and HACS-packaged dashboards differ")
    translator_entities = {
        "sensor.h3x_modbus_translator_profile",
        "sensor.h3x_modbus_translator_status",
        "sensor.h3x_modbus_translator_grid_power",
        "sensor.h3x_modbus_translator_data_age",
        "binary_sensor.h3x_modbus_translator_source_online",
        "binary_sensor.h3x_modbus_translator_server_listening",
        "binary_sensor.h3x_modbus_translator_client_active",
    }

    def validate_optional_translator(value: object, guarded: bool = False) -> None:
        """Keep optional entities hidden on installations without the translator."""
        if isinstance(value, list):
            for child in value:
                validate_optional_translator(child, guarded)
        if not isinstance(value, dict):
            return
        if value.get("type") == "conditional" and {
            "condition": "state",
            "entity": "sensor.h3x_modbus_translator_profile",
            "state": "SDM630",
        } in value.get("conditions", []):
            guarded = True
        entity = value.get("entity", "")
        if isinstance(entity, str) and ".h3x_modbus_translator_" in entity:
            if not guarded or entity not in translator_entities:
                raise AssertionError(f"unguarded or unknown translator entity: {entity}")
            if value.get("type") == "attribute" and (
                entity != "sensor.h3x_modbus_translator_profile"
                or value.get("attribute") != "physical_h3x_meter_connection"
            ):
                raise AssertionError("unknown translator attribute")
        for child in value.values():
            validate_optional_translator(child, guarded)

    validate_optional_translator(dashboard)
    assert [view["title"] for view in dashboard["views"]] == [
        "Overview", "Battery & prices", "EV charging", "Heat pump", "Settings",
    ]
    assert [view["path"] for view in dashboard["views"]] == [
        "overview", "forecast", "ev", "heat-pump", "controls",
    ]
    assert dashboard["title"] == "Home Energy Control"
    required = (
        "type: energy-distribution",
        "type: history-graph",
        "type: markdown",
        "dispatch_plan",
        "weather_forecast_hours",
        "scheduled_load_events",
        "phase_a_power_w",
        "phase_b_power_w",
        "phase_c_power_w",
        "sensor.home_energy_control_battery_soc",
        "sensor.home_energy_control_measured_battery_power",
        "sensor.home_energy_control_grid_charge_headroom",
        "switch.home_energy_control_automatic_control",
        "/config/integrations/integration/ocpp",
        "navigation_path: /home-energy-control/ev",
        "navigation_path: /home-energy-control/heat-pump",
    )
    for token in required:
        if token not in source:
            raise AssertionError(f"dashboard missing {token!r}")
    for token in ("pylontech_h3x_energy_arbitrage", "h3x_predictive_dispatch", "h3x-predictive-dispatch"):
        if token in source:
            raise AssertionError(f"dashboard still references a legacy namespace: {token}")

    dashboard_entities = {
        entity_id
        for entity_id in _dashboard_entity_ids(dashboard)
        if re.fullmatch(
            r"(?:sensor|select|number|switch)\."
            r"home_energy_control_[a-z0-9_]+",
            entity_id,
        )
    }
    unknown_entities = dashboard_entities - _expected_optimizer_entities()
    if unknown_entities:
        raise AssertionError(
            "dashboard references entities not created by the integration: "
            f"{sorted(unknown_entities)}"
        )
    if "custom:" in source:
        raise AssertionError("dashboard must render with native Home Assistant cards")
    for section in dashboard["views"][0]["sections"]:
        for card in section["cards"]:
            if card["type"] == "history-graph":
                assert all("forecast_" not in entity["entity"] for entity in card["entities"])


if __name__ == "__main__":
    main()
