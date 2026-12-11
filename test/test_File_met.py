import pytest
import opensimula as osim

project = {
    "name": "Project test meteo",
    "time_step": 3600,
    "n_time_steps": 8760,
    "components": [
        {
            "type": "File_met",
            "name": "sevilla",
            "file_name": "mets/sevilla.met"
        },
        {
            "type": "File_met",
            "name": "denver",
            "file_type": "TMY3",
            "file_name": "mets/WD100.tmy3"
        },
        {
            "type": "File_met",
            "name": "ASHRAE_124_TMY2",
            "file_type": "TMY2",
            "file_name": "mets/CE100A.TM2"
        }
    ]
}


def test_File_met_1h():
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    p1.simulate()
    hs = p1.component("sevilla").variable("sol_hour").values
    t = p1.component("sevilla").variable("temperature").values

    assert len(hs) == 8760
    assert hs[10] == pytest.approx(9.042, 0.001)
    # MET records centred at solar hour label - 0.5: 9.042 - 0.5 between labels 9 (13.5) and 10 (15.2)
    assert t[10] == pytest.approx(14.4214, 0.001)
    assert hs[-1] == pytest.approx(22.06089, 0.001)


def test_File_met_15m():
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    p1.parameter("time_step").value = 15*60
    p1.parameter("n_time_steps").value = 8760*4
    p1.simulate()
    hs = p1.component("sevilla").variable("sol_hour").values
    t = p1.component("sevilla").variable("temperature").values

    assert len(hs) == 8760*4
    assert hs[40] == pytest.approx(8.667, 0.001)
    assert t[40] == pytest.approx(13.7839, 0.001)
    assert hs[-4] == pytest.approx(21.68589, 0.001)


def test_File_tmy3_1h():
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    p1.simulate()
    t = p1.component("denver").variable("temperature").values
    t_wb = p1.component("denver").variable("wet_bulb_temp").values
    t_sky = p1.component("denver").variable("sky_temperature").values
    r_dir = p1.component("denver").variable("sol_direct").values
    r_dif = p1.component("denver").variable("sol_diffuse").values

    assert len(t) == 8760
    assert t[12] == pytest.approx(4.4, 0.001)
    assert t_wb[12] == pytest.approx(-1.277, 0.001)
    assert t_sky[12] == pytest.approx(-10.07, 0.001)
    assert r_dir[12] == pytest.approx(173, 0.1)
    assert r_dif[12] == pytest.approx(189, 0.1)

    # Radiación inclinada sur
    assert p1.component("denver").solar_direct_rad(
        12, 0, 0) == pytest.approx(337.97, 0.01)
    assert p1.component("denver").solar_diffuse_rad(
        12, 0, 0) == pytest.approx(186.04, 0.01)


def test_File_tmy2_1h():
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    p1.simulate()
    t = p1.component("ASHRAE_124_TMY2").variable("temperature").values
    hr = p1.component("ASHRAE_124_TMY2").variable("rel_humidity").values
    r_dir = p1.component("ASHRAE_124_TMY2").variable("sol_direct").values
    r_dif = p1.component("ASHRAE_124_TMY2").variable("sol_diffuse").values

    assert len(t) == 8760
    assert t[12] == pytest.approx(46.1, 0.001)
    assert hr[12] == pytest.approx(16, 0.001)
    assert r_dir[12] == pytest.approx(8, 0.1)
    assert r_dif[12] == pytest.approx(137, 0.1)


def test_ground_temperature_kasuda():
    """Test ground temperature calculation using Kasuda (1965) model."""
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    p1.simulate()

    # Get File_met component
    met = p1.component("sevilla")

    # Test at different depths with typical soil diffusivity
    # 0.04 m²/day = 0.04 / 86400 m²/s ≈ 4.63e-7 m²/s (typical for moist soil)
    alpha = 4.63e-7  # m²/s

    # Surface (z=0): should follow air temperature pattern
    var_z0 = met.ground_temperature(0.0, alpha)
    assert len(var_z0.values) == 8760

    # Deep (z=3m): should be close to annual average with small variation
    var_z3 = met.ground_temperature(3.0, alpha)
    assert len(var_z3.values) == 8760

    # At depth, temperature should be more stable (smaller range)
    range_z0 = max(var_z0.values) - min(var_z0.values)
    range_z3 = max(var_z3.values) - min(var_z3.values)
    assert range_z3 < range_z0  # Deeper = more stable

    # At great depth, temperature approaches annual mean
    var_z10 = met.ground_temperature(10.0, alpha)
    T_mean = met.T_average
    # At 10m, temperature should be very close to annual mean
    assert abs(var_z10.values[0] - T_mean) < 2.0  # Within 2°C of mean


def test_perez_surface_facing_away_from_sun():
    # A surface that does not see the sun gets no circumsolar diffuse, but the rest of the
    # sky radiation keeps the Perez (1 - F1) weighting, so it is below the isotropic value
    # (the fallback to the isotropic model overestimated north walls by ~20 %)
    sim = osim.Simulation()
    pro = sim.new_project("pro")
    pro.read_dict({**project, "simulation_file_met": "denver"})
    pro.simulate()
    met = pro.component("denver")
    perez, isotropic = 0, 0
    for i in range(8760):
        cos_theta = met._cos_incidence(i, 180, 0)  # north vertical wall
        if met.variable("sol_direct").values[i] > 0 and cos_theta < 0:
            perez += met.solar_diffuse_rad(i, 180, 0)
            isotropic += met.variable("sol_diffuse").values[i] / 2
    assert isotropic > 0
    assert perez < 0.95 * isotropic


def test_File_met_records_are_hour_ending():
    """A MET record labelled h is centred at solar time h - 0.5 (hour ending h): at
    solar 12:30 the first day it gives exactly the record labelled 13 (index 12), and
    the year wraps around before 00:30 of January 1st."""
    sim = osim.Simulation()
    p1 = sim.new_project("p1")
    p1.read_dict(project)
    met = p1.component("sevilla")
    import datetime as dt
    date = dt.datetime(2001, 1, 1, 12, 0)
    assert met._get_solar_interpolation_tuple_(date, 12.5) == (12, 13, 0)
    i, j, f = met._get_solar_interpolation_tuple_(dt.datetime(2001, 1, 1, 0, 30), 0.2)
    assert (i, j) == (8759, 0)
    assert f == pytest.approx(0.7)
