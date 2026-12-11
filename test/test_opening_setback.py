"""Shadow of the setback (reveal) of an opening: a fraction of the direct radiation
between 0 and 1 for any orientation of the facade."""

import json
import math
import pathlib

import numpy as np

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"


def office(building_azimuth, setback, start="01/06/2001 00:00:00", days=10):
    """The office of example 04 (two windows on the south wall) turned by
    `building_azimuth` (180: the windows look north), windows with a setback."""
    d = json.loads((EX / "04_windows_and_gains.json").read_text(encoding="utf-8"))
    d["initial_time"], d["n_time_steps"] = start, 24 * days
    d["shadow_calculation"] = "NO"  # only the setback shades the windows
    for c in d["components"]:
        if c["type"] in ("File_met", "File_data"):
            c["file_name"] = str(EX / pathlib.Path(c["file_name"]).name)
        if c["type"] == "Building":
            c["azimuth"] = building_azimuth
        if c["type"] == "Opening":
            c["setback"] = setback
    return d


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


def test_setback_of_a_north_window():
    """In summer the sun reaches a north facade early and late, from the north-east and
    the north-west. The setback can only reduce the direct radiation: with the sun at
    the north-west (azimuth -120, facade 180) the angle is 60°, not 300° (whose negative
    tangent made the window get up to 8 times its unshaded radiation)."""
    pro = simulate(office(180, 0.3))
    w = "south_window_1"
    E_dir, E_sunny = v(pro, w, "E_dir"), v(pro, w, "E_dir_sunny")
    assert (E_sunny > 0).sum() > 10  # the sun does reach the north facade
    assert np.all(E_dir <= E_sunny + 1e-9)
    assert np.all(E_dir >= 0)
    # Evening (sun at the north-west) and morning (north-east) are shaded alike
    azi = v(pro, "sevilla", "sol_azimuth")
    alt = v(pro, "sevilla", "sol_altitude")
    evening = morning = 0
    for i in np.where(E_sunny > 0)[0]:
        theta_h = 180 - abs(azi[i])  # angle to the north normal
        f_h = min(0.3 * math.tan(math.radians(theta_h)) / 3, 1)  # width 3 m
        f_v = min(0.3 * math.tan(math.radians(alt[i])) / 2, 1)  # height 2 m
        assert math.isclose(E_dir[i], E_sunny[i] * (1 - f_h) * (1 - f_v), rel_tol=1e-9, abs_tol=1e-9)
        evening += azi[i] < 0
        morning += azi[i] > 0
    assert evening > 0 and morning > 0


def test_setback_of_a_south_window():
    """South facade: the setback shades part of the window, never adds radiation, and
    without setback the direct radiation is the unshaded one."""
    flush = simulate(office(0, 0.0))
    deep = simulate(office(0, 0.3))
    w = "south_window_1"
    assert np.allclose(v(flush, w, "E_dir"), v(flush, w, "E_dir_sunny"))
    E_dir, E_sunny = v(deep, w, "E_dir"), v(deep, w, "E_dir_sunny")
    assert np.all(E_dir <= E_sunny + 1e-9)
    assert E_dir.sum() < 0.9 * E_sunny.sum()
