"""Multizone direct expansion (HVAC_MDX_system with MDX_outdoor_unit and
MDX_indoor_unit): the multisplit 4x1 of the HULC test building, with its curves."""

import pathlib

import numpy as np
import pytest

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"


def poly2(c, x, y):
    """A curve of two variables of the CALENER-GT catalogue (exponents 00 10 20 01 02 11)."""
    return (f"({c[0]} + {c[1]}*{x} + {c[2]}*{x}**2 + {c[3]}*{y} + {c[4]}*{y}**2 "
            f"+ {c[5]}*{x}*{y})")


def poly1(c, x):
    return "(" + " + ".join(f"{a}*{x}**{i}" for i, a in enumerate(c)) + ")"


# "Defecto" curves of EQ_ED_UnidadExterior (HULC)
OUTDOOR = {
    "type": "MDX_outdoor_unit", "name": "outdoor",
    "nominal_cooling_capacity": 11000, "nominal_cooling_power": 4400,
    "cooling_capacity_expression": poly2([0.880785, 0.0142476, 0.000554364, -0.00755806, 3.29832e-05,
                                          -0.000191711], "T_iwb", "T_odb"),
    "cooling_power_expression": poly2([0.11178, 0.0284933, -0.000411156, 0.0214143, 0.000161125,
                                       -0.000679104], "T_iwb", "T_odb"),
    "cooling_part_load_expression": poly1([0.20123, -0.0312175, 1.9505, -1.12051], "F_load"),
    "nominal_heating_capacity": 11600, "nominal_heating_power": 4300,
    "heating_capacity_expression": poly2([0.814741, 0, 0, 0.0306826, 3.23028e-05, 0], "T_idb", "T_owb"),
    "heating_power_expression": poly2([1.20122, 0, 0, -0.0400633, 0.0010877, 0], "T_idb", "T_owb"),
    "heating_part_load_expression": poly1([0.0856522, 0.938814, -0.183436, 0.15897], "F_load"),
}
# capSenRef_T of HULC (T_iwb, T_idb, T_odb): the sensible capacity grows as the air dries
SENSIBLE = ("(0.500602 - 0.0464383*T_iwb - 0.00032472*T_iwb**2 + 0.0699578*T_idb "
            "- 3.42756e-05*T_idb**2 - 0.0132021*T_odb + 7.93065e-05*T_odb**2)")
INDOOR = [  # (name, total cooling, sensible cooling, heating, air flow m³/h)
    ("ui_1", 3000, 2400, 3200, 900), ("ui_2", 2000, 1600, 2100, 600),
    ("ui_3", 2000, 1600, 2100, 600), ("ui_4", 4000, 3200, 4200, 1200),
]


def project(loads, mode="LOAD_PRIORITY", days=7, outdoor_air=None, start="01/01/2001 00:00:00",
            fan_power=30):
    """Four zones defined by their loads (W at 24 °C, positive heating) served by the
    multisplit."""
    components = [
        {"type": "File_met", "name": "sevilla", "file_type": "MET", "file_name": str(EX / "sevilla.met")},
        dict(OUTDOOR),
    ]
    for (name, total, sensible, heating, flow), load in zip(INDOOR, loads):
        components.append({"type": "MDX_indoor_unit", "name": name, "nominal_air_flow": flow / 3600,
                           "nominal_total_cooling_capacity": total,
                           "nominal_sensible_cooling_capacity": sensible,
                           "nominal_heating_capacity": heating, "fan_power": fan_power,
                           "sensible_cooling_capacity_expression": SENSIBLE})
        components.append({"type": "Load_space", "name": f"zone_{name[-1]}", "sensible_load": str(load),
                           "floor_area": 30, "infiltration": "0", "load_infiltration": "0"})
    system = {"type": "HVAC_MDX_system", "name": "multisplit", "outdoor_unit": "outdoor",
              "spaces": [f"zone_{n[-1]}" for n, *_ in INDOOR], "indoor_units": [n for n, *_ in INDOOR],
              "heating_setpoints": ["21"], "cooling_setpoints": ["25"], "mode": mode}
    if outdoor_air is not None:
        system["outdoor_air_flows"] = outdoor_air
    components.append(system)
    return {"name": "mdx", "time_step": 3600, "n_time_steps": 24 * days, "initial_time": start,
            "simulation_file_met": "sevilla", "components": components}


def simulate(data):
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(data)
    errors = [m.text for m in sim.message_list() if m.level == "ERROR"]
    assert not errors, errors
    pro.simulate(progress=lambda i, n: None)
    return pro


def v(pro, component, variable):
    return np.asarray(pro.component(component).variable(variable).values, dtype=float)


LOADS = [1500, -2500, 800, -1000]  # zones 1 and 3 need heat, 2 and 4 cold


def test_outdoor_unit_curves():
    """The CALENER-GT curves are 1 at the nominal conditions."""
    sim = osm.Simulation()
    pro = sim.new_project("p")
    unit = pro.new_component("MDX_outdoor_unit", "outdoor")
    unit.set_parameters({k: v for k, v in OUTDOOR.items() if k not in ("type", "name")})
    var = unit.variables(27, 19, 35, 24)
    assert unit.capacity("cooling", var) == pytest.approx(11000, rel=1e-3)
    assert unit.power("cooling", 11000, var)[0] == pytest.approx(4400, rel=2e-3)
    var = unit.variables(20, 15, 7, 6)
    assert unit.capacity("heating", var) == pytest.approx(11600, rel=1e-3)
    assert unit.power("heating", 11600, var)[0] == pytest.approx(4300, rel=1e-3)
    # at part load: the part load curve of the power
    P, F = unit.power("cooling", 5500, unit.variables(27, 19, 35, 24))
    assert F == pytest.approx(0.5, rel=1e-3)
    assert P == pytest.approx(4400 * (0.20123 - 0.0312175 * F + 1.9505 * F**2 - 1.12051 * F**3), rel=2e-3)


def test_one_mode_at_a_time():
    pro = simulate(project(LOADS, mode="LOAD_PRIORITY"))
    mode = v(pro, "multisplit", "mode")
    Q_h, Q_c = v(pro, "multisplit", "Q_heating"), v(pro, "multisplit", "Q_cooling")
    assert np.all((Q_h == 0) | (Q_c == 0))
    assert np.any(mode == 1) and np.any(mode == -1)
    states = np.array([v(pro, "multisplit", f"state_{i}") for i in range(4)])
    # the zones that need the other mode are not served (venting)
    heating = mode == 1
    assert np.all(states[1][heating] == 3) and np.all(states[3][heating] == 3)
    for priority, served in (("COOLING_PRIORITY", -1), ("HEATING_PRIORITY", 1)):
        pro = simulate(project(LOADS, mode=priority, days=2))
        # (the zones start warm: the first hours only need cold)
        assert np.all(v(pro, "multisplit", "mode")[6:] == served)


def test_heat_recovery():
    pro = simulate(project(LOADS, mode="HEAT_RECOVERY"))
    Q_h, Q_c = v(pro, "multisplit", "Q_heating"), v(pro, "multisplit", "Q_cooling")
    P = v(pro, "multisplit", "compressor_power")
    both = (Q_h > 0) & (Q_c > 0)
    assert both.mean() > 0.9
    both[:6] = False  # (the zones start warm)
    # balance of the refrigerant: the outdoor unit gives the rest to the outdoor air
    assert np.allclose(v(pro, "multisplit", "Q_outdoor"), Q_c + P - Q_h)
    # the zones with enough capacity are held at their setpoints, heating and cooling
    for zone, T in (("zone_1", 21), ("zone_3", 21), ("zone_4", 25)):
        assert np.allclose(v(pro, zone, "temperature")[both], T, atol=0.05)
    # zone 2 needs more cold than its unit gives
    assert np.all(v(pro, "multisplit", "state_1")[both] == -2)
    assert np.all(v(pro, "zone_2", "temperature")[both] > 25)
    # the cold dominates: the compressor uses what it uses for cooling only, and the
    # heat of the zones that need it comes free from the condenser
    assert np.all(Q_c[both] > Q_h[both])
    cooling = simulate(project(LOADS, mode="COOLING_PRIORITY"))
    assert np.allclose(P[both], v(cooling, "multisplit", "compressor_power")[both], rtol=1e-3)
    assert Q_h.sum() > 0 and v(cooling, "multisplit", "Q_heating")[both].sum() == 0
    # the cooling coils dry the air until they are dry (sensible capacity curve)
    for zone in ("zone_2", "zone_4"):
        w = v(pro, zone, "abs_humidity")
        assert 4 < w[-1] < 8 and abs(w[-1] - w[-24]) < 0.01


def test_heat_recovery_with_more_heat():
    """The heat dominates: the compressor works in heating and the outdoor unit takes
    from the outdoor air what the cooled zones do not give."""
    pro = simulate(project([2500, -500, 2000, -300], mode="HEAT_RECOVERY", days=2))
    Q_h, Q_c = v(pro, "multisplit", "Q_heating"), v(pro, "multisplit", "Q_cooling")
    P, Q_o = v(pro, "multisplit", "compressor_power"), v(pro, "multisplit", "Q_outdoor")
    on = (Q_h > 0) & (Q_c > 0)
    on[:6] = False
    assert on.sum() > 30
    assert np.all(v(pro, "multisplit", "mode")[on] == 1)
    assert np.all(Q_o[on] < 0) and np.allclose(Q_o, Q_c + P - Q_h)
    assert np.allclose(v(pro, "multisplit", "COP")[on], Q_h[on] / P[on])


def test_capacity_of_the_outdoor_unit():
    """Heating loads larger than the outdoor unit: all the indoor units reduced alike."""
    pro = simulate(project([4000, 3000, 3000, 6000], mode="LOAD_PRIORITY", days=3))
    F_cap = v(pro, "multisplit", "F_capacity_heating")
    short = F_cap < 1
    assert short.sum() > 0
    assert np.allclose(v(pro, "multisplit", "F_load")[short], 1)
    for i in range(4):
        assert np.all(v(pro, "multisplit", f"state_{i}")[short] == 2)
    # the heat given is the capacity of the outdoor unit at the conditions
    outdoor = pro.component("outdoor")
    met = pro.component("sevilla")
    for t in np.where(short)[0][:5]:
        loads = np.array([v(pro, "multisplit", f"Q_sensible_{i}")[t] for i in range(4)])
        T_in = np.array([v(pro, f"zone_{i + 1}", "temperature")[t] for i in range(4)])
        T_idb = float(np.dot(loads, T_in) / loads.sum())
        var = outdoor.variables(T_idb, 15, met.variable("temperature").values[t],
                                met.variable("wet_bulb_temp").values[t])
        assert loads.sum() == pytest.approx(outdoor.capacity("heating", var), rel=1e-3)


def test_heat_of_the_units_to_the_zones():
    """The zone gets the heat of the coil and the fan (no outdoor air)."""
    pro = simulate(project(LOADS, mode="HEAT_RECOVERY", days=2))
    for i in range(4):
        zone = f"zone_{i + 1}"
        assert np.allclose(v(pro, zone, "system_sensible_heat"),
                           v(pro, "multisplit", f"Q_sensible_{i}") + v(pro, "multisplit", f"fan_power_{i}"),
                           atol=1e-6)
    assert np.allclose(v(pro, "multisplit", "fan_power"), 4 * 30)
    assert np.allclose(v(pro, "multisplit", "power"),
                       v(pro, "multisplit", "compressor_power") + v(pro, "multisplit", "fan_power"))


def test_outdoor_air():
    """Outdoor air in winter: more heat for the same setpoints."""
    without = simulate(project([1500, 1500, 800, 1000], days=3))
    with_air = simulate(project([1500, 1500, 800, 1000], days=3, outdoor_air=[0.05]))
    assert v(with_air, "multisplit", "Q_heating").sum() > 1.2 * v(without, "multisplit", "Q_heating").sum()
    T = v(with_air, "zone_1", "temperature")
    assert np.allclose(T[v(with_air, "multisplit", "state_0") == 1], 21, atol=0.05)


def test_energy_use_and_comfort():
    pro = simulate(project(LOADS, mode="HEAT_RECOVERY", days=2))
    uses = pro.component("multisplit").get_energy_use()
    electricity = sum(u.values for u in uses if u.carrier == "ELECTRICITY" and u.service != "AIR_TRANSPORT")
    assert np.allclose(electricity, v(pro, "multisplit", "compressor_power"))
    ambient = sum(u.values for u in uses if u.carrier == "AMBIENT")
    assert np.allclose(ambient, np.clip(-v(pro, "multisplit", "Q_outdoor"), 0, None))
    controls = pro.component("multisplit").get_zone_setpoints()
    assert [c.zone.parameter("name").value for c in controls] == ["zone_1", "zone_2", "zone_3", "zone_4"]
    assert np.all(controls[0].heating_setpoint == 21) and np.all(controls[0].cooling_setpoint == 25)


def test_checks():
    data = project(LOADS, days=1)
    data["components"][-1]["indoor_units"] = ["ui_1", "ui_2"]
    data["components"][-1]["heating_setpoints"] = ["20", "21"]
    sim = osm.Simulation()
    sim.console_print = False
    p = sim.new_project("p")
    p.read_dict(data)
    errors = [m.text for m in p.check() if m.level == "ERROR"]
    assert any("indoor_units" in e for e in errors)
    assert any("heating_setpoints" in e for e in errors)


def test_indicators_of_the_project():
    """Energy_indicators and Comfort_indicators take the MDX system."""
    data = project(LOADS, mode="HEAT_RECOVERY", days=2)
    data["components"] += [{"type": "Energy_indicators", "name": "energy"},
                           {"type": "Comfort_indicators", "name": "comfort"}]
    pro = simulate(data)
    assert np.allclose(v(pro, "energy", "electricity"), v(pro, "multisplit", "power"))
    # zone 2 is short of cold: outside its setpoints; zone 1 held at 21 °C
    assert v(pro, "comfort", "outside_zone_2")[6:].all()
    assert not v(pro, "comfort", "outside_zone_1")[6:].any()
