"""Primary air to the inlet of the terminal units (HVAC_MZW_system ``supply_to``
"TERMINAL"): the air of a primary air unit with heat recovery is the outdoor air of
the indoor units of a multisplit (VRF), of a fan coil or of a split unit."""

import json
import pathlib

import numpy as np
import pytest

import opensimula as osm
import test_MDX_system as mdx

EX = pathlib.Path(osm.__file__).parent / "examples"
PRIMARY = [
    {"type": "Fan", "name": "primary_supply_fan", "nominal_air_flow": 0.12, "nominal_pressure": 300, "nominal_power": 60},
    {"type": "Fan", "name": "primary_return_fan", "nominal_air_flow": 0.12, "nominal_pressure": 200, "nominal_power": 40},
    {"type": "Heat_recovery", "name": "recovery", "sensible_effectiveness": 0.7},
]


def primary_air(spaces, supply_to, flow=0.12, **extra):
    n = len(spaces)
    return PRIMARY + [dict({
        "type": "HVAC_MZW_system", "name": "primary_air", "spaces": spaces,
        "air_flow_fractions": [1 / n] * n, "return_air_flow_fractions": [1 / n] * n,
        "air_flow": flow, "return_air_flow": flow, "outdoor_air_fraction": "1",
        "supply_fan": "primary_supply_fan", "return_fan": "primary_return_fan", "heat_recovery": "recovery",
        "supply_heating_setpoint": "18", "supply_cooling_setpoint": "22", "supply_to": supply_to}, **extra)]


def vrf(supply_to, days=7, units_on_off=None):
    data = mdx.project(mdx.LOADS, mode="HEAT_RECOVERY", days=days)
    spaces = [f"zone_{i}" for i in range(1, 5)]
    data["components"] += primary_air(spaces, supply_to)
    if units_on_off:
        for c in data["components"]:
            if c["type"] == "HVAC_MDX_system":
                c["units_on_off"] = units_on_off
    return data


def v(pro, component, variable):
    return np.asarray(pro.component(component).variable(variable).values, dtype=float)


def test_primary_air_to_the_indoor_units():
    space = mdx.simulate(vrf("SPACE"))
    terminal = mdx.simulate(vrf("TERMINAL"))
    for i in range(4):
        zone = f"zone_{i + 1}"
        # to the terminal: no air directly to the zone, it enters by the indoor unit
        assert np.all(v(terminal, zone, "u_system_sensible_heat") == 0)
        assert np.any(v(space, zone, "u_system_sensible_heat") != 0)
    # the zones held at their setpoints in both cases (from the 7th hour): the heat they
    # get, from the primary air and the indoor units, is the same
    for i in (0, 2, 3):  # (zone 2 is short of cold)
        zone = f"zone_{i + 1}"
        held = (np.abs(v(space, "multisplit", f"state_{i}")) == 1) & \
               (np.abs(v(terminal, "multisplit", f"state_{i}")) == 1)
        held[:6] = False
        assert held.sum() > 50
        assert np.allclose(v(space, zone, "temperature")[held], v(terminal, zone, "temperature")[held], atol=1e-3)
        total = lambda p: (v(p, zone, "system_sensible_heat") + v(p, zone, "u_system_sensible_heat"))[held]
        assert np.allclose(total(space), total(terminal), rtol=1e-3, atol=1)
        # with the zone at its setpoint the coil gives the same sensible heat (the
        # balance is linear), but its inlet air is the mix with the primary air: the
        # supply air of the unit changes, and its capacity and the power with it
        assert np.allclose(v(space, "multisplit", f"Q_sensible_{i}")[held],
                           v(terminal, "multisplit", f"Q_sensible_{i}")[held], rtol=1e-3, atol=1)
        assert np.abs(v(space, "multisplit", f"T_SA_{i}") - v(terminal, "multisplit", f"T_SA_{i}"))[held].max() > 0.2
    assert not np.allclose(v(space, "multisplit", "compressor_power"), v(terminal, "multisplit", "compressor_power"))


def test_primary_air_reaches_the_zone_with_the_unit_off():
    pro = mdx.simulate(vrf("TERMINAL", days=2, units_on_off=["1", "0", "1", "1"]))
    assert np.all(v(pro, "zone_2", "u_system_sensible_heat") != 0)  # directly, as before
    assert np.all(v(pro, "zone_1", "u_system_sensible_heat") == 0)
    # the mass of the primary air reaches the zone: zone 2 gets a quarter of the flow
    T_SA = v(pro, "primary_air", "T_SA")
    T = v(pro, "zone_2", "temperature")
    m = v(pro, "primary_air", "m_air_flow") / 4
    cp = pro._sim_.props["C_PA"]
    assert np.allclose(v(pro, "zone_2", "u_system_sensible_heat"), m * cp * (T_SA - T), rtol=0.02)


def example(name, system_type, days=7):
    data = json.loads((EX / name).read_text(encoding="utf-8"))
    data["initial_time"], data["n_time_steps"] = "07/01/2001 00:00:00", 24 * days
    for c in data["components"]:
        if c["type"] in ("File_met", "File_data"):
            c["file_name"] = str(EX / pathlib.Path(c["file_name"]).name)
        if c["type"] == system_type:
            c["outdoor_air_fraction"] = "0"
    return data


@pytest.mark.parametrize("name, system_type, system", [("06_dx_system.json", "HVAC_DX_system", "dx_system"),
                                                       ("07_fan_coil.json", "HVAC_SZW_system", "fan_coil")])
def test_split_and_fan_coil(name, system_type, system):
    """The office of the examples with its outdoor air given by a primary air unit,
    to the room or to the inlet of the unit."""
    results = {}
    for to in ("SPACE", "TERMINAL"):
        data = example(name, system_type)
        data["components"] += primary_air(["office"], [to], flow=0.0625,
                                          input_variables=["f = office_hours.values"], system_on_off="f")
        results[to] = mdx.simulate(data)
    space, terminal = results["SPACE"], results["TERMINAL"]
    on = v(terminal, system, "state") != 0
    assert on.sum() > 20
    assert np.all(v(terminal, "office", "u_system_sensible_heat")[on] == 0)
    # the unit mixes the primary air with the air of the room: its mixed air is that mix
    f = v(terminal, system, "outdoor_air_fraction" if system_type == "HVAC_SZW_system" else "outdoor_air_fraction")
    T_mix = f * v(terminal, "primary_air", "T_SA") + (1 - f) * v(terminal, "office", "temperature")
    if system_type == "HVAC_SZW_system":
        T_room_air = v(terminal, system, "T_RA")
        T_mix = f * v(terminal, "primary_air", "T_SA") + (1 - f) * T_room_air
    assert np.allclose(v(terminal, system, "T_MA")[on], T_mix[on], atol=0.02)
    assert np.all(f[on] > 0.1) and np.all(f[on] < 0.2)
    # the room at its setpoints in both cases where the unit holds them
    T_s, T_t = v(space, "office", "temperature"), v(terminal, "office", "temperature")
    held = on & (np.abs(v(terminal, system, "state")) == 1) & (np.abs(v(space, system, "state")) == 1)
    assert held.sum() > 10
    assert np.allclose(T_s[held], T_t[held], atol=0.01)


def test_checks():
    data = vrf("TERMINAL", days=1)
    for c in data["components"]:
        if c["type"] == "HVAC_MDX_system":
            c["outdoor_air_flows"] = [0.02]
        if c["type"] == "HVAC_MZW_system":
            c["vav"] = True
    sim = osm.Simulation()
    sim.console_print = False
    p = sim.new_project("p")
    p.read_dict(data)
    errors = [m.text for m in p.check() if m.level == "ERROR"]
    assert any("outdoor_air_flows must be 0" in e for e in errors)
    assert any("supply_to TERMINAL needs constant volume" in e for e in errors)
