"""An INTERIOR surface with the same space on both sides (a party wall or an adiabatic
partition, as the HULC importer writes them): both sides are surfaces of the space,
so the wall exchanges heat only with it. Before, only side 0 was solved and side 1
stayed at 0 °C, a cold sink for the space."""

import numpy as np

from test_radiators import office, simulate, values


def with_partition(data):
    data["components"].append(
        {"type": "Building_surface", "name": "partition", "construction": "wall",
         "surface_type": "INTERIOR", "spaces": ["office", "office"], "h_cv": [2, 2],
         "ref_point": [4, 0, 0], "width": 4, "height": 2.7, "azimuth": 90, "altitude": 0})
    return data


def test_partition_with_the_same_space_on_both_sides():
    pro = simulate(with_partition(office(days=5, cooling=True)))
    T = values(pro, "office", "temperature")[24:]
    T_s0 = values(pro, "partition", "T_s0")[24:]
    T_s1 = values(pro, "partition", "T_s1")[24:]
    # both sides are solved (before, side 1 stayed at 0 °C) and, with the same
    # space and h_cv on both sides, they are almost equal
    assert np.all(T_s1 > T.min() - 1)
    assert np.allclose(T_s0, T_s1, atol=1.5)
    # the space is as without it (only some more mass)
    alone = simulate(office(days=5, cooling=True))
    assert np.allclose(T, values(alone, "office", "temperature")[24:], atol=1.0)
    for system, variable in (("radiators", "Q"), ("office", "u_system_sensible_heat")):
        assert np.isclose(values(pro, system, variable).sum(), values(alone, system, variable).sum(), rtol=0.05)
