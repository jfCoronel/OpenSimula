"""Importer of HULC projects (.ctehexml), opensimula.importers.hulc, with the test
building of the TFG (an office building of ATECYR, climate zone D3, Madrid).

The HULC catalogue (BDCatalogo.bdc) is not redistributed and the CTE weather files are
downloaded from codigotecnico.org: the tests that need them look for them in the local
folder test/data/hulc/local (ignored by git), or the catalogue in the HULC_CATALOGUE
environment variable, and are skipped when they are not there."""

import glob
import os
import pathlib

import numpy as np
import pytest

import opensimula as osm
from opensimula.gui import main
from opensimula.importers.hulc import read_ctehexml
from opensimula.importers.hulc.importer import cte_weather_file, find_catalogue

DATA = pathlib.Path(__file__).parent / "data" / "hulc"
BUILDING = DATA / "edificio_pmt_atecyr_sis3.ctehexml"
LOCAL = DATA / "local"
CATALOGUES = glob.glob(str(LOCAL / "BDCatalogo.bdc*"))
CATALOGUE = os.environ.get("HULC_CATALOGUE") or (CATALOGUES[0] if CATALOGUES else None)
WEATHER = LOCAL / "CTEdatosMET_20140418"
needs_catalogue = pytest.mark.skipif(CATALOGUE is None, reason="no HULC catalogue (BDCatalogo.bdc)")
needs_weather = pytest.mark.skipif(not WEATHER.is_dir(), reason="no CTE weather files")


def test_the_catalogue_is_needed(monkeypatch):
    """The building refers to materials of the HULC catalogue only by name."""
    monkeypatch.delenv("HULC_CATALOGUE", raising=False)
    monkeypatch.setattr("sys.platform", "darwin")
    with pytest.raises(ValueError, match="HULC catalogue"):
        read_ctehexml(str(BUILDING))
    with pytest.raises(FileNotFoundError):
        read_ctehexml(str(BUILDING), catalogue="/no/such/BDCatalogo.bdc")


def test_find_catalogue(tmp_path, monkeypatch):
    monkeypatch.delenv("HULC_CATALOGUE", raising=False)
    monkeypatch.setattr("sys.platform", "linux")
    assert find_catalogue() is None
    (tmp_path / "BDCatalogo.bdc").write_text("x")
    assert find_catalogue(str(tmp_path)) == str(tmp_path / "BDCatalogo.bdc")  # its folder
    monkeypatch.setenv("HULC_CATALOGUE", str(tmp_path / "BDCatalogo.bdc"))
    assert find_catalogue() == str(tmp_path / "BDCatalogo.bdc")


def test_cte_weather_file(tmp_path):
    for name in ("zonaD3.met", "zonaA3c.met", "zonaAlfa1c.met"):
        (tmp_path / name).write_text("")
    assert cte_weather_file(str(tmp_path), "D3", "Madrid").endswith("zonaD3.met")
    assert cte_weather_file(str(tmp_path), "A3", "Las Palmas").endswith("zonaA3c.met")
    assert cte_weather_file(str(tmp_path), "α1", "Santa Cruz de Tenerife").endswith("zonaAlfa1c.met")
    with pytest.raises(FileNotFoundError, match="zonaE1.met"):
        cte_weather_file(str(tmp_path), "E1", "Burgos")


@needs_catalogue
def test_materials_and_constructions():
    project, report = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, include_geometry=False,
                                    include_hvac=False)
    assert report["climate_zone"] == "D3" and report["province"] == "Madrid"
    assert report["unresolved"] == []
    types = {c["type"] for c in project["components"]}
    assert {"Material", "Construction", "Glazing", "Frame", "Opening_type"} <= types
    names = {c["name"] for c in project["components"]}
    for c in project["components"]:
        if c["type"] == "Construction":
            assert set(c["materials"]) <= names and len(c["materials"]) == len(c["thicknesses"])


@needs_catalogue
@needs_weather
def test_building_simulates():
    """The whole building: geometry, spaces, schedules and ideal loads in the
    conditioned spaces; the weather of its climate zone from the CTE folder."""
    project, report = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, weather_file=str(WEATHER))
    met = [c for c in project["components"] if c["type"] == "File_met"]
    assert len(met) == 1 and met[0]["file_name"].endswith("zonaD3.met")
    count = report["geometry_components"]
    assert count["Space"] == 8 and count["HVAC_perfect_system"] == 4
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project)
    assert not [m.text for m in sim.message_list() if m.level == "ERROR"]
    assert not [m.text for m in pro.check() if m.level == "ERROR"]
    pro.parameter("n_time_steps").value = 24 * 7
    pro.simulate(progress=lambda i, n: None)
    for space in pro.component_list(comp_type="Space"):
        assert np.allclose(space.ff_matrix.sum(axis=1), 1)  # view factors close
        T = np.asarray(space.variable("temperature").values)
        assert np.all(np.isfinite(T)) and -10 < T.min() and T.max() < 40
    heated = pro.component("P02_E01")
    assert np.asarray(heated.variable("system_sensible_heat").values).sum() > 0  # January: heating


@needs_catalogue
def test_command_line(tmp_path, capsys):
    out = tmp_path / "building.json"
    assert main(["import-hulc", str(BUILDING), "-o", str(out), "-c", CATALOGUE]) == 0
    assert out.is_file() and "components written" in capsys.readouterr().out
    assert main(["import-hulc", str(tmp_path / "missing.ctehexml"), "-c", CATALOGUE]) == 1


def test_shadow_difference_with_invalid_geometry():
    """Regression: a projection that is an invalid geometry (a self-intersecting
    'bowtie', from a polygon seen almost edge-on) made GEOS fail in the shadows
    (example III of the Guía DB-HE); it is repaired instead."""
    from shapely.geometry import Polygon
    from opensimula.visual_3D.Polygon_3D import _difference
    square = Polygon([(0, 0), (4, 0), (4, 4), (0, 4)])
    bowtie = Polygon([(1, 1), (3, 3), (3, 1), (1, 3)])
    assert not bowtie.is_valid
    result = _difference(square, bowtie)
    assert result.is_valid and 0 < result.area < square.area


def test_indicators_of_the_rating():
    """The indicators of the rating of HULC: area of the habitable spaces, hours outside
    setpoint of the conditioned ones (1 K), limits of the climate zone and use."""
    from opensimula.importers.hulc.importer import indicator_components

    types = {"A": "CONDITIONED", "B": "UNCONDITIONED", "C": "UNHABITED"}
    energy, comfort, cte = indicator_components(
        types, {"zonaClimatica": "α3", "provincia": "Santa Cruz de Tenerife", "tipoUso": "Residencial"})
    assert energy["zones"] == ["A", "B"] and energy["conversion_factors"] == "CANARIAS"
    assert comfort["zones"] == ["A"] and comfort["tolerance"] == 1
    assert cte["climate_zone"] == "alpha3" and cte["building_use"] == "RESIDENTIAL_PRIVATE"
    assert cte["energy_indicators"] == "energy" and cte["comfort_indicators"] == "comfort"
    _, _, cte = indicator_components(types, {"zonaClimatica": "D3", "provincia": "Madrid",
                                             "tipoUso": "I_Media-8h-Acondicionado"})
    assert cte["building_use"] == "OTHER"
    _, _, cte = indicator_components(types, {"zonaClimatica": "alfa3"})  # as HULC writes it
    assert cte["climate_zone"] == "alpha3"


@needs_catalogue
@needs_weather
def test_indicators_of_the_test_building():
    project, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, weather_file=str(WEATHER), systems="HULC")
    types = {c["type"]: c for c in project["components"]}
    assert types["Energy_indicators"]["zones"] == ["P02_E01", "P02_E02", "P02_E03", "P02_E04", "P02_E05"]
    assert types["CTE_compliance"]["climate_zone"] == "D3" and types["CTE_compliance"]["building_use"] == "OTHER"
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project)
    assert not [m.text for m in sim.message_list() if m.level in ("ERROR", "WARNING")]
    pro.parameter("initial_time").value = "15/01/2001 00:00:00"
    pro.parameter("n_time_steps").value = 48
    pro.simulate(progress=lambda i, n: None)
    checks = pro.component("cte").report().checks
    assert checks.loc["C_ep,nren (HE0 3.1)", "value"] > 0
    project, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, indicators=False)
    assert not [c for c in project["components"] if c["type"] == "CTE_compliance"]


GUIDE_IV = (LOCAL / "guia_dbhe2019" / "Guia_Ejemplos_DBHE2019_IV_Local_comercial"
            / "Guia_Ejemplos_DBHE2019_IV_Local_comercial.ctehexml")
GUIDE_II = LOCAL / "guia_dbhe2019" / "f1_unifamilar_adosada_simulado" / "f1_unifamilar_adosada.ctehexml"


def test_layer_thickness_of_air_chambers():
    """HULC counts the air chambers with the thickness of their name for the net
    height (the layer brings a nominal one)."""
    from opensimula.importers.hulc.importer import _layer_thickness
    assert _layer_thickness("Cámara de aire ligeramente ventilada horizontal 2 cm", 0.05) == 0.02
    assert _layer_thickness("Camara de aire sin ventilar vertical 10 cm", 0.05) == 0.1
    assert _layer_thickness("MW Lana mineral [0.031 W/[mK]]", 0.06) == 0.06


def test_ceiling_thickness():
    """Own ceilings first (slabs before roofs), then the floors of the space above."""
    from opensimula.importers.hulc.geometry import _ceiling_thickness
    t = {"slab": 0.47, "roof": 0.545, "upper": 0.49}
    slab = {"tipo_hulc": "INTERIOR-WALL", "construccion": "slab", "location": "TOP"}
    roof = {"tipo_hulc": "ROOF", "construccion": "roof", "localizacion": "explicita", "tilt": 0}
    a = {"nombre": "a", "superficies": [slab, roof]}
    b = {"nombre": "b", "superficies": [roof]}
    c = {"nombre": "c", "superficies": []}
    d = {"nombre": "d", "superficies": [{"tipo_hulc": "INTERIOR-WALL", "construccion": "upper",
                                         "location": "BOTTOM", "vecino": "c"}]}
    floors = [{"espacios": [a, b, c, d]}]
    assert _ceiling_thickness(a, floors, t) == 0.47
    assert _ceiling_thickness(b, floors, t) == 0.545
    assert _ceiling_thickness(c, floors, t) == 0.49
    assert _ceiling_thickness(d, floors, t) == 0.0


@needs_catalogue
@pytest.mark.skipif(not GUIDE_IV.is_file(), reason="no example IV of the DB-HE guide")
def test_operation_of_a_tertiary_building():
    """Example IV of the DB-HE guide (shop and gym, HULC): the ventilation per m² of
    floor (INF-FLOW/AREA × floor area, the flow of the hourly results of HULC), with the
    INF-SCHEDULE and only when occupied; lighting with the power of each space;
    setpoints all the year; partitions with the interior convective coefficient."""
    p, _ = read_ctehexml(str(GUIDE_IV), catalogue=CATALOGUE, systems="IDEAL")
    types = {c["name"]: c for c in p["components"] if c["type"] == "Space_type"}
    comps = {c["name"]: c for c in p["components"] if c["type"] == "Space"}
    spaces = {n: types[c["spaces_type"]] for n, c in comps.items()}
    flow_area = {"P01_E01": 10.53, "P01_E03": 13.92, "P01_E04": 10.53, "P01_E05": 7.2,
                 "P01_E06": 10.53, "P01_E07": 10.53, "P02_E02": 13.92, "P02_E03": 10.53,
                 "P02_E04": 13.92, "P02_E05": 7.2}
    for name, q in flow_area.items():
        vent = spaces[name]["infiltration"].split(" + ")[1]
        ach = float(vent.split("*")[0])
        assert ach * comps[name]["volume"] / comps[name]["floor_area"] == pytest.approx(q, rel=1e-4), name
        assert vent.endswith("*i*(o>0)")
    assert " + " not in spaces["P01_E02"]["infiltration"]  # AIR-CHANGE: not ventilation
    assert spaces["P01_E04"]["light_density"] == "3.2*l"
    assert spaces["P01_E02"]["light_density"] == "0.0*o"  # unhabitable: no lighting
    systems = [c for c in p["components"] if c["type"] == "HVAC_perfect_system"]
    assert systems and all(s["heating_setpoint"] == "tc" and s["cooling_setpoint"] == "tr" for s in systems)
    interior = [c for c in p["components"]
                if c["type"] == "Building_surface" and c["surface_type"] == "INTERIOR"]
    assert interior and all(c["h_cv"] == [2, 2] for c in interior)


@needs_catalogue
@pytest.mark.skipif(not GUIDE_IV.is_file(), reason="no example IV of the DB-HE guide")
def test_movable_shading_of_the_windows():
    """Windows with automatic control of the movable shading (HayConAutDisSomMov, 300 W/m²
    when the file has not got it, as example IV): a variant of their opening type that
    lets transmisividadJulio through in the shading period with more irradiance."""
    p, _ = read_ctehexml(str(GUIDE_IV), catalogue=CATALOGUE, systems="IDEAL")
    types = {c["name"]: c for c in p["components"] if c["type"] == "Opening_type"}
    windows = {c["name"]: c for c in p["components"] if c["type"] == "Opening"}
    south = types[windows["P02_E02_PE003_V"]["opening_type"]]
    assert south["name"] == "VENTANA TIPO SUR (shading 0.08 above 300)"
    assert south["shading_factor"] == "0.08 if 6 <= month <= 9 and E_sol > 300 else 1"
    assert south["glazing"] == types["VENTANA TIPO SUR"]["glazing"]
    assert windows["P02_E05_PE005_V"]["opening_type"] == "VENTANA NORTE (shading 0.49 above 300)"


def test_movable_shading_control_and_period():
    """Without automatic control (HayConAutDisSomMov = 0) transmisividadJulio is only the
    solar factor of the check of q_sol;jul (HE1): no shading. The period comes from the
    general data (MesIniPerSom, MesFinPerSom)."""
    from opensimula.importers.hulc.importer import _month_number, _shading_variants
    assert _month_number("Junio", 1) == 6 and _month_number(" septiembre", 1) == 9
    assert _month_number(None, 6) == 6
    base = [{"name": "W", "glazing": "g"}]
    openings = [{"type": "Opening", "name": "a", "opening_type": "W"},
                {"type": "Opening", "name": "b", "opening_type": "W"}]
    variants = _shading_variants(openings, base, {"a": (0.3, 200)}, (5, 10))
    assert [v["shading_factor"] for v in variants] == ["0.3 if 5 <= month <= 10 and E_sol > 200 else 1"]
    assert openings[0]["opening_type"] == "W (shading 0.3 above 200)"
    assert openings[1]["opening_type"] == "W"
    winter = _shading_variants([dict(openings[1])], base, {"b": (0.5, 300)}, (11, 2))
    assert winter[0]["shading_factor"] == "0.5 if (month >= 11 or month <= 2) and E_sol > 300 else 1"


def _polygon_3D(shade):
    from opensimula.visual_3D.Polygon_3D import Polygon_3D
    return np.array(Polygon_3D("s", shade["ref_point"], shade["azimuth"], shade["altitude"],
                               list(zip(shade["x_polygon"], shade["y_polygon"]))).polygon3D)


def test_building_shade_as_solar_surface():
    """A BUILDING-SHADE given by its vertices (V1, V2...) or as a rectangle (X, Y, Z,
    WIDTH, HEIGHT, TILT, AZIMUTH) becomes a Solar_surface with the same vertices."""
    from opensimula.importers.hulc.geometry import shade_to_component
    from opensimula.importers.hulc.importer import shade_vertices
    porch = {"V1": [0, -4.78, 3.9], "V2": [2.16, -4.78, 3.9], "V3": [2.16, -3.78, 3.9],
             "V4": [0, -3.78, 3.9]}
    vertices = shade_vertices(porch)
    shade = shade_to_component("porch", vertices, "building")
    assert shade["type"] == "Solar_surface" and shade["building"] == "building"
    assert shade["altitude"] == pytest.approx(90)  # horizontal, facing up
    assert np.allclose(_polygon_3D(shade), vertices, atol=1e-3)
    wall = {"V1": [0, 0, 0], "V2": [0, 3.05, 0], "V3": [0, 3.05, 3.14], "V4": [0, 0, 3.14]}
    shade = shade_to_component("party_wall", shade_vertices(wall), "building")
    assert shade["altitude"] == pytest.approx(0) and abs(shade["azimuth"]) == pytest.approx(90)
    assert np.allclose(_polygon_3D(shade), shade_vertices(wall), atol=1e-3)
    # rectangle facing east (HULC AZIMUTH 90), 2 x 3 m from (1, 2, 0)
    rect = {"X": 1, "Y": 2, "Z": 0, "WIDTH": 2, "HEIGHT": 3, "TILT": 90, "AZIMUTH": 90}
    vertices = np.array(shade_vertices(rect))
    assert np.allclose(vertices[:, 0], 1)  # a vertical plane x = 1
    assert np.ptp(vertices[:, 1]) == pytest.approx(2) and np.ptp(vertices[:, 2]) == pytest.approx(3)
    shade = shade_to_component("rect", vertices, "building")
    assert shade["azimuth"] == pytest.approx(90) and shade["altitude"] == pytest.approx(0)
    assert shade_to_component("line", [[0, 0, 0], [1, 0, 0], [2, 0, 0]], "b") is None
    assert shade_vertices({}) == []


def test_overhang_and_fins_of_a_window():
    """DOE-2 overhang and fins (DOE-2.2 dictionary, WINDOW, Figure 26) of a window of a
    south wall: the overhang at the top of the window (B above it), tilted down below
    90°; the fins at both sides, their top B below the top of the window (above if
    negative), all of them from the outer face of the wall."""
    from opensimula.importers.hulc.geometry import window_shade_vertices
    wall = {"ref_point": [0, 0, 0], "azimuth": 0, "altitude": 0}  # south: x east, out -y
    window = {"x": 1, "y": 0.5, "ancho": 2, "alto": 1.5, "shades": {
        "OVERHANG-A": 0.2, "OVERHANG-B": 0.1, "OVERHANG-W": 2.4, "OVERHANG-D": 0.8,
        "OVERHANG-ANGLE": 90, "LEFT-FIN-A": 0.1, "LEFT-FIN-B": -0.3, "LEFT-FIN-H": 2.0,
        "LEFT-FIN-D": 0.5, "RIGHT-FIN-A": 0, "RIGHT-FIN-B": 0, "RIGHT-FIN-H": 1.5,
        "RIGHT-FIN-D": 0.5}}
    overhang, left, right = (np.array(s) for s in window_shade_vertices(wall, window))
    assert np.allclose(overhang[:, 2], 0.5 + 1.5 + 0.1)  # horizontal, 0.1 above the top
    assert overhang[:, 0].min() == pytest.approx(0.8) and overhang[:, 0].max() == pytest.approx(3.2)
    assert overhang[:, 1].min() == pytest.approx(-0.8) and overhang[:, 1].max() == pytest.approx(0)
    assert np.allclose(left[:, 0], 0.9)  # 0.1 to the left of the window
    assert left[:, 2].max() == pytest.approx(2.0 + 0.3) and np.ptp(left[:, 2]) == pytest.approx(2.0)
    assert np.allclose(right[:, 0], 3.0) and right[:, 2].min() == pytest.approx(0.5)
    assert left[:, 1].min() == pytest.approx(-0.5)
    window["shades"]["OVERHANG-ANGLE"] = 60  # tilted down
    overhang = np.array(window_shade_vertices(wall, window)[0])
    assert overhang[:, 2].min() == pytest.approx(2.1 - 0.8 * 0.5)
    assert window_shade_vertices(wall, {"x": 0, "y": 0, "ancho": 1, "alto": 1}) == []


@needs_catalogue
@pytest.mark.skipif(not GUIDE_IV.is_file(), reason="no example IV of the DB-HE guide")
def test_shades_and_official_time_of_example_IV():
    """The porch over the entrance of example IV (BUILDING-SHADE Sombra002) is a
    Solar_surface; the project uses official time (daylight saving) as HULC."""
    p, _ = read_ctehexml(str(GUIDE_IV), catalogue=CATALOGUE, systems="IDEAL")
    shades = [c for c in p["components"] if c["type"] == "Solar_surface"]
    assert [s["name"] for s in shades] == ["Sombra002"]
    assert np.allclose(_polygon_3D(shades[0]), [[0, -4.78, 3.9], [2.162471, -4.78, 3.9],
                                                [2.162471, -3.77922, 3.9], [0, -3.779212, 3.9]],
                       atol=1e-3)
    assert p["daylight_saving"] is True
    assert p["daylight_saving_start_time"] == "25/03/2001 02:00:00"


@needs_catalogue
@pytest.mark.skipif(not GUIDE_II.is_file(), reason="no example II of the DB-HE guide")
def test_shades_of_a_rotated_building():
    """Example II of the DB-HE guide (terraced house, BUILD-PARAMETERS AZIMUTH 180): the
    shades (neighbouring houses) turn with the building, and the loggias get their
    overhangs and fins."""
    p, _ = read_ctehexml(str(GUIDE_II), catalogue=CATALOGUE, systems="IDEAL")
    comps = {c["name"]: c for c in p["components"]}
    shades = [c for c in p["components"] if c["type"] == "Solar_surface"]
    assert sum(not s["name"].endswith(("_shade1", "_shade2", "_shade3")) for s in shades) == 13
    loggia = [s for s in shades if s["name"].startswith("P04_E01_PE009_V_shade")]
    assert len(loggia) == 3  # overhang and two fins
    # Sombra002: V1 (0, 0, 0) ... rotated 180° about the origin
    assert np.allclose(_polygon_3D(comps["Sombra002"]),
                       [[0, 0, 0], [0, -3.05002, 0], [0, -3.05002, 3.14], [0, 0, 3.14]], atol=1e-3)
    # the overhang of the loggia is at the top of its window, in front of its wall
    wall = comps[comps["P04_E01_PE009_V"]["surface"]]
    overhang = _polygon_3D(loggia[0])
    assert np.allclose(overhang[:, 2], wall["ref_point"][2] + 2.5)


def test_cte_infiltration_model():
    """Building infiltration as HULC computes it (CTE crack model, constant wind 2.8
    m/s), against the flows of HULC runs of small test boxes (10x10x3 m, C=16; flows
    in m³/h from the hourly balances): tertiary in Madrid (740 m) and residential
    with extract ventilation in Toledo (575 m)."""
    from opensimula.importers.hulc.infiltration import building_flow
    walls, roof = 16 * 120, 16 * 100
    assert building_flow(walls, roof, 740) == pytest.approx(87.0, rel=0.02)  # T1
    assert building_flow(16 * 90, roof, 740) == pytest.approx(67.8, rel=0.02)  # T5, a wall adiabatic
    assert building_flow(16 * 116 + 50 * 4, roof, 740) == pytest.approx(92.2, rel=0.02)  # T3, window
    assert building_flow(walls, 0, 740) == pytest.approx(63.0, rel=0.05)  # T7, adiabatic roof
    for ventilation, hulc in ((64.8, 118.6), (129.6, 164.5), (259.2, 266.7)):  # R4, R1, R5
        assert building_flow(walls, roof, 575, ventilation) == pytest.approx(hulc, rel=0.02)
    assert building_flow(0, 0, 0, 50.0) == pytest.approx(50.0)  # only the openings


def test_permeability_of_the_envelope():
    from opensimula.importers.hulc.infiltration import permeability
    assert permeability({"PERMEABILIDAD": "29.0"}, {}) == 29.0
    assert permeability({"TYPE-CASE": "Nuevo"}, {"datoGeneralNuevo": "0"}) == 16.0
    assert permeability({"TYPE-CASE": "Nuevo"}, {"datoGeneralNuevo": "NO;29;10;1960"}) == 29.0
    assert permeability({"TYPE-CASE": "Existente"}, {}) == 29.0


@needs_catalogue
def test_infiltration_of_the_test_building():
    """The habitable spaces get the infiltration of the building (CTE, one constant
    flow spread by net volume) only while empty; the forced value replaces it."""
    p, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE)
    types = {c["name"]: c for c in p["components"] if c["type"] == "Space_type"}
    habitable = [c for c in p["components"] if c["type"] == "Space" and "_inf" in c["spaces_type"]]
    assert len(habitable) >= 5
    flow = 0.0
    for space in habitable:
        expression = types[space["spaces_type"]]["infiltration"]
        ach, condition = expression.split("*", 1)
        assert condition == "(o==0)"
        flow += float(ach) * space["volume"]
    assert flow == pytest.approx(102.0, rel=0.01)
    p, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, infiltration=0.5)
    assert not any("_inf" in c["name"] for c in p["components"] if c["type"] == "Space_type")


def _box(space, z=0.0, floor="UNDERGROUND", roof="EXTERIOR", window=False):
    """Surfaces of a 10x10x3 m space as the importer writes them (walls of HULC)."""
    def wall(name, ref, azimuth):
        return {"type": "Building_surface", "name": f"{space}_{name}", "surface_type": "EXTERIOR",
                "spaces": [space], "shape": "RECTANGLE", "width": 10, "height": 3,
                "ref_point": [ref[0], ref[1], z], "azimuth": azimuth, "altitude": 0}
    comps = [wall("W", (0, 10), -90), wall("S", (0, 0), 0), wall("E", (10, 0), 90),
             wall("N", (10, 10), 180)]
    for name, typ, ref, alt in (("floor", floor, [0, 10, z], -90), ("roof", roof, [0, 0, z + 3], 90)):
        if typ:
            comps.append({"type": "Building_surface", "name": f"{space}_{name}", "surface_type": typ,
                          "spaces": [space], "shape": "RECTANGLE", "width": 10, "height": 10,
                          "ref_point": ref, "azimuth": 0, "altitude": alt})
    if window:
        comps.append({"type": "Opening", "name": f"{space}_win", "surface": f"{space}_S",
                      "shape": "RECTANGLE", "width": 2, "height": 2, "ref_point": [4, 0.5]})
    return comps


PSI = {"roof": 0.4, "ground_floor": 0.3, "exterior_floor": 0.6, "slab_front": 0.5,
       "convex_corner": 0.1, "concave_corner": -0.1, "lintel": 0.7, "jamb": 0.2, "sill": 0.35}


def test_thermal_bridges_of_a_box():
    """Lengths of HULC (newbdl_o.inp of the TB cases): roof 40, ground 40, corners 12,
    window 2x2; half of the junctions for the walls, the openings complete."""
    from opensimula.importers.hulc.thermal_bridges import space_ua
    ua, lengths = space_ua(_box("S1", window=True), PSI, {"S1"})["S1"]
    assert lengths["roof"] == pytest.approx(40)
    assert lengths["ground_floor"] == pytest.approx(40)
    assert lengths["convex_corner"] == pytest.approx(12)
    assert lengths["slab_front"] == lengths["concave_corner"] == lengths["exterior_floor"] == 0
    assert (lengths["lintel"], lengths["sill"], lengths["jamb"]) == (2, 2, 4)
    expected = 0.5 * (0.4 * 40 + 0.3 * 40 + 0.1 * 12 * 2) + 0.7 * 2 + 0.35 * 2 + 0.2 * 4
    assert ua == pytest.approx(expected)
    # floor over the outdoor air; not habitable: nothing
    ua, lengths = space_ua(_box("S1", floor="EXTERIOR"), PSI, {"S1"})["S1"]
    assert lengths["exterior_floor"] == pytest.approx(40)
    assert space_ua(_box("S1"), PSI, set()) == {}


def test_thermal_bridges_of_two_floors():
    """Slab fronts between the walls of two stacked spaces: half for each one."""
    from opensimula.importers.hulc.thermal_bridges import space_ua
    comps = _box("S1", roof=None) + _box("S2", z=3, floor=None)
    result = space_ua(comps, PSI, {"S1", "S2"})
    for space, other in (("S1", "ground_floor"), ("S2", "roof")):
        ua, lengths = result[space]
        assert lengths["slab_front"] == pytest.approx(20)  # 40 m shared by the two
        assert lengths[other] == pytest.approx(40)
        assert ua == pytest.approx(0.5 * (PSI[other] * 40 + 0.5 * 40 + 0.1 * 12 * 2))


def test_psi_of_the_thermal_bridges():
    from opensimula.importers.hulc.thermal_bridges import bridge_psi
    objects = [{"type": "THERMAL-BRIDGE", "name": "UNION_CUBIERTA", "props": {"TTL": "0.45"}},
               {"type": "THERMAL-BRIDGE", "name": "ESQUINA_CONVEXA_CERRAMIENTO", "props": {"TTL": "0.08"}},
               {"type": "THERMAL-BRIDGE", "name": "PILAR", "props": {"TTL": "1.0"}}]
    psi = bridge_psi(objects)
    assert psi["roof"] == 0.45 and psi["convex_corner"] == 0.08 and psi["jamb"] == 0


@needs_catalogue
def test_thermal_bridges_of_the_test_building():
    p, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE)
    ua = {c["name"]: c.get("thermal_bridges", 0) for c in p["components"] if c["type"] == "Space"}
    assert sum(ua.values()) > 0
    p, _ = read_ctehexml(str(BUILDING), catalogue=CATALOGUE, thermal_bridges=False)
    assert not any("thermal_bridges" in c for c in p["components"] if c["type"] == "Space")


def test_blinds_of_residential_buildings():
    """Blinds of the Condiciones técnicas (Tablas 6 and 13): from 8 to 24 h in the
    shading period, from 0 to 8 h the rest of the year; g × 0.7 and U modified while
    actuated; combined with the movable shading of the window; not for doors."""
    from opensimula.importers.hulc.importer import _blind_variants, blinds_U_factor
    comps = [{"type": "Glazing", "name": "g", "U": 2.0},
             {"type": "Frame", "name": "f", "thermal_resistance": 0.33},
             {"type": "Opening_type", "name": "W", "glazing": "g", "frame": "f",
              "glazing_fraction": 0.8, "frame_fraction": 0.2},
             {"type": "Opening_type", "name": "W (shading 0.3 above 300)", "glazing": "g",
              "frame": "f", "glazing_fraction": 0.8, "frame_fraction": 0.2,
              "shading_factor": "0.3 if 6 <= month <= 9 and E_sol > 300 else 1"},
             {"type": "Opening_type", "name": "door", "glazing": "g", "frame": "f",
              "glazing_fraction": 0.0, "frame_fraction": 1.0}]
    openings = [{"type": "Opening", "name": n, "opening_type": t} for n, t in
                (("o1", "W"), ("o2", "W"), ("o3", "W (shading 0.3 above 300)"), ("o4", "door"))]
    variants = {v["name"]: v for v in _blind_variants(openings, comps, (6, 9))}
    assert [o["opening_type"] for o in openings] == [
        "W (blinds)", "W (blinds)", "W (shading 0.3 above 300) (blinds)", "door"]
    U = 0.8 * 2.0 + 0.2 / (0.33 + 0.17)
    assert blinds_U_factor(U) == pytest.approx(0.70 + 0.30 / (1 + 0.165 * U))

    def ev(expression, month, hour, E_sol=0.0):
        return eval(expression, {}, {"month": month, "hour": hour, "E_sol": E_sol})

    w = variants["W (blinds)"]
    for month, hour, on in ((7, 12, True), (7, 3, False), (1, 3, True), (1, 12, False), (9, 23.5, True)):
        assert ev(w["shading_factor"], month, hour) == (0.7 if on else 1)
        assert ev(w["U_factor"], month, hour) == (pytest.approx(blinds_U_factor(U), abs=1e-4) if on else 1)
    s = variants["W (shading 0.3 above 300) (blinds)"]
    assert ev(s["shading_factor"], 7, 12, 400) == pytest.approx(0.21)
    assert ev(s["shading_factor"], 7, 12, 100) == pytest.approx(0.7)


def test_declared_renewables():
    """The renewable energy declared in the general data (deducted by HULC in the
    primary energy, not simulated) is reported and not imported."""
    from opensimula.importers.hulc.importer import declared_renewables
    zeros = "Ninguno;Ninguno;" + "0;" * 12
    general = {"panelFotoVoltaicoAutoConsumido": "56966.00", "contribucionResACS": "0.00",
               "valoresMensualesELE": "Fotovoltaica insitu;Ninguno;" + "10.0;" * 12 + zeros * 2,
               "valoresMensualesACS": zeros * 3}
    r = declared_renewables(general)
    assert list(r) == ["ELECTRICITY"]
    assert r["ELECTRICITY"]["annual"] == 56966.0
    assert r["ELECTRICITY"]["monthly"] == {"Fotovoltaica insitu": [10.0] * 12}
    general = {"contribucionResACS": "", "valoresMensualesACS": "Solar Térmica ACS;Ninguno;"
               + "5;" * 12 + zeros}
    assert declared_renewables(general) == {
        "DHW": {"annual": 60.0, "monthly": {"Solar Térmica ACS": [5.0] * 12}}}
    assert declared_renewables({}) == {}


@needs_catalogue
def test_test_building_without_renewables(capsys):
    _, report = read_ctehexml(str(BUILDING), catalogue=CATALOGUE)
    assert report["declared_renewables"] == {}
    out = capsys.readouterr().out
    assert "renewable" not in out and "is a reference (test pressure)" not in out


def test_threshold_of_the_movable_shading():
    """HayConAutDisSomMov: 0, 200, 300, 500, NO (0) or SI (200) W/m²."""
    from opensimula.importers.hulc.importer import shading_threshold
    assert [shading_threshold(v) for v in (0, "200", 300.0, "500", "NO", "SI", '"SI"', "Sí", "no")] == \
        [0, 200, 300, 500, 0, 200, 200, 200, 0]
