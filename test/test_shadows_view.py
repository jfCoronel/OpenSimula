"""Shadows in the 3D view of the project editor: Project.geometry_dict(shadow_date) and
the shadow_date of the editor widget (case 610 of ASHRAE 140, with an overhang over the
south window)."""

import datetime as dt
import os
import pathlib

import pytest

import opensimula as osm

TEST = pathlib.Path(__file__).resolve().parents[1] / "ASHRAE_140" / "LOAD_TEST"


@pytest.fixture
def case_610(monkeypatch):
    monkeypatch.chdir(TEST)
    sim = osm.Simulation()
    sim.console_print = False
    project = sim.new_project("p")
    project.read_json("cases/case_610.json")
    return project


def test_shadows_at_noon(case_610):
    plain = case_610.geometry_dict()
    assert "sun" not in plain
    shaded = case_610.geometry_dict(shadow_date=dt.datetime(2001, 6, 21, 12))
    assert shaded["sun"] == "day"
    gray = [m for m in shaded["meshes"] if m["name"].endswith("_shadow")]
    assert gray, "the overhang shades the south wall and window at noon"
    # the parts keep the component they come from (selection and filters)
    assert all(m["component"] for m in gray)
    assert {m["component"] for m in gray} <= {m["component"] for m in plain["meshes"]}
    assert shaded["spaces"] == plain["spaces"]


def test_night_and_no_weather(case_610):
    night = case_610.geometry_dict(shadow_date=dt.datetime(2001, 1, 15, 2))
    assert night["sun"] == "night" and night["meshes"]
    case_610.parameter("simulation_file_met").value = "not_defined"
    assert case_610.geometry_dict(shadow_date=dt.datetime(2001, 6, 21, 12))["sun"] == "no weather"


def test_editor_widget_shadow_date(case_610):
    widget = case_610.editor()
    assert "sun" not in widget.geometry
    widget.shadow_date = "2001-06-21T12:00"
    assert widget.geometry["sun"] == "day"
    widget.shadow_date = ""
    assert "sun" not in widget.geometry
    widget.shadow_date = "not a date"  # ignored: no shadows
    assert "sun" not in widget.geometry


def test_progress_of_the_shadows(case_610):
    """simulate() tells the progress of the shadows calculated before the time steps."""
    calls = []
    case_610.parameter("n_time_steps").value = 2
    case_610.simulate(progress=lambda i, n: None, shadow_progress=lambda done, total: calls.append((done, total)))
    assert len(calls) == 36 * 18 and calls[-1] == (648, 648)
    assert [done for done, _ in calls] == list(range(1, 649))
