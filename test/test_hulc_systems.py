"""Systems of HULC projects (opensimula.importers.hulc.systems): curves of CALENER,
multisplit (SIS_Autonomo2 of the test building), single zone air-to-air units and the
spaces without systems."""

import glob
import pathlib

import numpy as np
import pytest

import opensimula as osm
from opensimula.importers.hulc import read_ctehexml
from opensimula.importers.hulc.ctehexml import read_file
from opensimula.importers.hulc.systems import convert_systems, curve_expression, parse_curves

DATA = pathlib.Path(__file__).parent / "data" / "hulc"
BUILDING = DATA / "edificio_pmt_atecyr_sis3.ctehexml"
CATALOGUES = glob.glob(str(DATA / "local" / "BDCatalogo.bdc*"))
needs_catalogue = pytest.mark.skipif(not CATALOGUES, reason="no HULC catalogue (BDCatalogo.bdc)")
WEATHER = DATA / "local" / "CTEdatosMET_20140418"
needs_weather = pytest.mark.skipif(not WEATHER.is_dir(), reason="no CTE weather files")


def evaluate(expression, **variables):
    return eval(expression, {}, variables)


def test_curves_of_calener():
    curves = parse_curves(read_file(str(BUILDING)))
    cap = curves["capTotRef_T-EQ_ED_UnidadExterior-Defecto"]
    assert cap["variables"] == ["Temperatura humeda interior", "Temperatura seca exterior"]
    expression = curve_expression(cap)
    # 1 at the nominal conditions (19 °C wet bulb inside, 35 °C outside)
    assert evaluate(expression, T_iwb=19, T_odb=35) == pytest.approx(1, abs=1e-3)
    # the variables are clipped to the limits of the curve (T_odb 5-50 °C... here -5-50)
    assert evaluate(expression, T_iwb=19, T_odb=80) == pytest.approx(evaluate(expression, T_iwb=19, T_odb=50))
    part = curve_expression(curves["conRef_FCP-EQ_ED_UnidadExterior-Defecto"])
    assert evaluate(part, F_load=1) == pytest.approx(1, abs=1e-3)
    assert evaluate(part, F_load=0) == pytest.approx(0.20123)


def control(zone):
    return {"type": "HVAC_perfect_system", "spaces": zone, "input_variables": ["f = sch.values"],
            "heating_setpoint": "20*f", "cooling_setpoint": "25", "system_on_off": "f"}


UNIZONA = """<Sistemas>
<SIS_ClimatizacionUnizona nombre="SIS5"><zona>Z1</zona><equipos>
<EQ_ED_AireAire_BDC nombre="EQ4"><capTotRefNom>2.2</capTotRefNom><capSenRefNom>1.76</capSenRefNom>
<conRefNom>0.44</conRefNom><capCalNom>2.5</capCalNom><conCalNom>0.48</conCalNom><vImpulsionNom>360</vImpulsionNom>
</EQ_ED_AireAire_BDC></equipos><vVentilacion>90</vVentilacion></SIS_ClimatizacionUnizona>
<SIS_Mixto nombre="SIS"><unidades_terminales><UT_AguaCaliente nombre="UT1"><zona>"Z2"</zona>
<capNom>2</capNom></UT_AguaCaliente></unidades_terminales></SIS_Mixto>
<SIS_Autonomo nombre="SIS1"><equipos><EQ_ED_UnidadExterior nombre="EQ1"><capTotRefNom>3</capTotRefNom>
</EQ_ED_UnidadExterior></equipos><unidades_terminales><UT_ED_UnidadInterior nombre="UT2"><zona>"Z2"</zona>
<capTotRefNom>3</capTotRefNom></UT_ED_UnidadInterior></unidades_terminales></SIS_Autonomo>
</Sistemas>"""


def test_single_zone_unit_and_zones_with_systems_not_converted():
    result = convert_systems(UNIZONA, {"Z1": control("Z1"), "Z2": control("Z2")})
    components = {c["name"]: c for c in result["components"]}
    unit, system = components["SIS5_EQ4"], components["SIS5"]
    assert unit["type"] == "DX_unit" and system["type"] == "HVAC_DX_system"
    assert unit["nominal_total_cooling_capacity"] == pytest.approx(2200)
    assert unit["nominal_air_flow"] == pytest.approx(0.1)
    assert system["outdoor_air_fraction"] == "0.25"
    # the control of the zone, from its ideal system
    assert system["heating_setpoint"] == "20*f" and system["system_on_off"] == "f"
    assert system["input_variables"] == ["f = sch.values"]
    # Z2 has radiators (SIS_Mixto, not converted yet) and a split: the split waits
    assert result["served"] == {"Z1": "SIS5"} and result["pending"] == ["Z2"]
    reasons = {name: reason for name, _, reason in result["skipped"]}
    assert "not converted yet" in reasons["SIS"] and "Z2" in reasons["SIS1"]


@needs_catalogue
@needs_weather
def test_multisplit_of_the_test_building():
    project, report = read_ctehexml(str(BUILDING), catalogue=CATALOGUES[0], weather_file=str(WEATHER),
                                    systems="HULC")
    systems = report["systems"]
    assert set(systems["served"]) == {"P02_E01", "P02_E02", "P02_E03", "P02_E04"}
    assert systems["pending"] == [] and systems["without_system"] == []
    by_type = {}
    for c in project["components"]:
        by_type.setdefault(c["type"], []).append(c)
    assert "HVAC_perfect_system" not in by_type
    outdoor = by_type["MDX_outdoor_unit"][0]
    assert outdoor["nominal_cooling_capacity"] == pytest.approx(11000)
    assert outdoor["nominal_heating_power"] == pytest.approx(4300, rel=1e-6)
    mdx = by_type["HVAC_MDX_system"][0]
    assert len(mdx["spaces"]) == 4 and len(by_type["MDX_indoor_unit"]) == 4
    # it simulates, holding the heating setpoints in winter
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project)
    pro.parameter("initial_time").value = "15/01/2001 00:00:00"
    pro.parameter("n_time_steps").value = 48
    pro.simulate(progress=lambda i, n: None)
    system = pro.component(mdx["name"])
    assert np.asarray(system.variable("Q_heating").values).sum() > 0
    assert np.asarray(system.variable("compressor_power").values).sum() > 0


@needs_catalogue
def test_spaces_without_system(tmp_path):
    """Without the multisplit: free floating in a tertiary building, the substitution
    system (ideal) in a residential one."""
    text = BUILDING.read_text(encoding="utf-8")
    start, end = text.index("<SIS_Autonomo2"), text.index("</SIS_Autonomo2>") + len("</SIS_Autonomo2>")
    tertiary = tmp_path / "tertiary.ctehexml"
    tertiary.write_text(text[:start] + text[end:], encoding="utf-8")
    project, report = read_ctehexml(str(tertiary), catalogue=CATALOGUES[0], systems="HULC")
    assert not report["systems"]["residential"] and len(report["systems"]["without_system"]) == 4
    assert not [c for c in project["components"] if c["type"] == "HVAC_perfect_system"]
    residential = tmp_path / "residential.ctehexml"
    residential.write_text(tertiary.read_text(encoding="utf-8").replace(
        "<tipoUso>I_Media-8h-Acondicionado</tipoUso>", "<tipoUso>Residencial</tipoUso>"), encoding="utf-8")
    project, report = read_ctehexml(str(residential), catalogue=CATALOGUES[0], systems="HULC")
    assert report["systems"]["residential"]
    assert len([c for c in project["components"] if c["type"] == "HVAC_perfect_system"]) == 4
    with pytest.raises(ValueError, match="systems must be"):
        read_ctehexml(str(BUILDING), catalogue=CATALOGUES[0], systems="OTHER")
