"""`U_factor` of Opening_type: factor of the thermal transmittance of the openings
(shutters, blinds...), an expression of month, hour, T_ext and E_sol. When it changes,
the building uses the matrices of the new U (one set for each combination)."""

import numpy as np

import opensimula as osm
from opensimula.components.Opening_type import Opening_type

from test_movable_shading import office, simulate, v


def with_U(expression, start="01/01/2001 00:00:00", days=5):
    d = office(start=start, days=days)
    for c in d["components"]:
        if c["type"] == "Opening_type":
            c["U_factor"] = expression
    return d


def test_U_factor_as_a_double_resistance(monkeypatch):
    """U_factor 0.5 is the same as an opening type with twice the thermal resistance."""
    half = simulate(with_U("0.5"))
    resistance = Opening_type.thermal_resistance
    monkeypatch.setattr(Opening_type, "thermal_resistance", lambda self: 2 * resistance(self))
    double = simulate(office(start="01/01/2001 00:00:00"))
    w = "south_window_1"
    assert np.allclose(v(half, w, "U_factor"), 0.5)
    for comp, variable in ((w, "T_s0"), (w, "T_s1"), (w, "q_cd"), ("office", "temperature")):
        assert np.allclose(v(half, comp, variable), v(double, comp, variable))


def test_variable_U_factor():
    """Shutters closed at night (U × 0.6): warmer nights in winter; an expression always
    equal to 1 gives the results without it."""
    free = simulate(office(start="01/01/2001 00:00:00"))
    same = simulate(with_U("1 + 0 * hour"))
    night = simulate(with_U("0.6 if hour < 8 else 1"))
    w = "south_window_1"
    T = "temperature"
    assert np.allclose(v(same, "office", T), v(free, "office", T))
    hours = np.arange(len(v(night, w, "U_factor"))) % 24
    assert np.allclose(v(night, w, "U_factor"), np.where(hours < 8, 0.6, 1))
    assert (v(night, "office", T)[hours < 8] > v(free, "office", T)[hours < 8] + 0.01).all()
    assert len(night.component_list(comp_type="Building")[0]._K_states_) == 2
