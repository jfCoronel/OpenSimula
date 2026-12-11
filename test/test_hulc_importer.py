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
    floor gives the AIR-CHANGES/HR of the input HULC simulates, with the INF-SCHEDULE
    and only when occupied; lighting with the power of each space; setpoints all the
    year; partitions with the interior convective coefficient."""
    p, _ = read_ctehexml(str(GUIDE_IV), catalogue=CATALOGUE, systems="IDEAL")
    types = {c["name"]: c for c in p["components"] if c["type"] == "Space_type"}
    spaces = {c["name"]: types[c["spaces_type"]] for c in p["components"] if c["type"] == "Space"}
    hulc_ach = {"P01_E01": 3.563452, "P01_E03": 4.594059, "P01_E04": 3.475247, "P01_E05": 2.376238,
                "P01_E06": 3.475248, "P01_E07": 3.475247, "P02_E02": 4.082111, "P02_E03": 3.087976,
                "P02_E04": 4.082111, "P02_E05": 2.111437}
    for name, ach in hulc_ach.items():
        vent = spaces[name]["infiltration"].split(" + ")[1]
        assert float(vent.split("*")[0]) == pytest.approx(ach, rel=1e-5), name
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
    """transmisividadJulio of a window: a variant of its opening type with the movable
    shading of HULC (summer, more than 300 W/m² on the window)."""
    p, _ = read_ctehexml(str(GUIDE_IV), catalogue=CATALOGUE, systems="IDEAL")
    types = {c["name"]: c for c in p["components"] if c["type"] == "Opening_type"}
    windows = {c["name"]: c for c in p["components"] if c["type"] == "Opening"}
    south = types[windows["P02_E02_PE003_V"]["opening_type"]]
    assert south["name"] == "VENTANA TIPO SUR (shading 0.08)"
    assert south["shading_factor"] == "0.08 if 6 <= month <= 9 and E_sol > 300 else 1"
    assert south["glazing"] == types["VENTANA TIPO SUR"]["glazing"]
    assert windows["P02_E05_PE005_V"]["opening_type"] == "VENTANA NORTE (shading 0.49)"
