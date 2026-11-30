"""Economizer of HVAC_MZW_system: the outdoor air that brings the mixed air to the
cooling supply setpoint (regression: it used T_cool_sp instead of the return air
temperature, and took too much outdoor air: the heating coil then had to heat)."""

import json
import pathlib

import numpy as np

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"
MZW = pathlib.Path(__file__).parent / "mzw_four_pipe.json"


def simulate(economizer):
    data = json.loads(MZW.read_text(encoding="utf-8"))
    data["initial_time"], data["n_time_steps"] = "01/03/2001 00:00:00", 24 * 14
    for c in data["components"]:
        if c["type"] in ("File_met", "File_data"):
            c["file_name"] = str(EX / pathlib.Path(c["file_name"]).name)
        if c["type"] == "HVAC_MZW_system":
            c.update({"economizer": economizer, "supply_heating_setpoint": "10", "supply_cooling_setpoint": "14"})
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(data)
    pro.simulate(progress=lambda i, n: None)
    return pro


def v(pro, key):
    return np.asarray(pro.component("ahu").variable(key).values, dtype=float)


def test_economizer_brings_the_mixed_air_to_the_setpoint():
    pro = simulate("TEMPERATURE")
    no = simulate("NO")
    on = v(pro, "state") != 0
    f = v(pro, "outdoor_air_fraction")
    f_min = v(no, "outdoor_air_fraction")
    # free cooling with part of the outdoor air: the supply air at the cooling setpoint
    # and no coil
    partial = on & (f > f_min + 0.01) & (f < 0.999)
    assert partial.sum() > 20
    assert np.allclose(v(pro, "T_SA")[partial], 14, atol=0.05)
    assert np.all(v(pro, "Q_sensible")[partial] == 0)
    # never heating because of the economizer
    heating = np.isin(v(pro, "state"), [1, 2])
    assert not np.any(heating & (v(no, "state") < 0))
    # less cooling than without it
    assert -v(pro, "Q_sensible").clip(None, 0).sum() < 0.5 * -v(no, "Q_sensible").clip(None, 0).sum()
