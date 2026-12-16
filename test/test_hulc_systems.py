"""Systems of HULC projects (opensimula.importers.hulc.systems): curves of CALENER,
multisplit (SIS_Autonomo2 of the test building), single zone air-to-air units, ducted
units (SIS_Conductos, SIS_Conductos2), water systems and the spaces without systems."""

import glob
import pathlib

import numpy as np
import pytest

import opensimula as osm
from opensimula.cte import mains_temperatures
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
<SIS_Conductos nombre="SIS"><zonaControl>"Z2"</zonaControl></SIS_Conductos>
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
    # Z2 has a ducted unit that cannot be converted (no equipment) and a split: the
    # split waits
    assert result["served"] == {"Z1": "SIS5"} and result["pending"] == ["Z2"]
    reasons = {name: reason for name, _, reason in result["skipped"]}
    assert "no air-to-air equipment" in reasons["SIS"] and "Z2" in reasons["SIS1"]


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


WATER = """<Sistemas>
<SIS_Mixto nombre="SIS"><porcentajeES>50</porcentajeES><multiplicador>1</multiplicador>
<tImpulsionACS>55</tImpulsionACS><tImpulsionCal>50</tImpulsionCal><equipos>
<EQ_Caldera nombre="SIS_EQ1"><capNom>24</capNom><renNom>0.95</renNom><tipoEnergia>"Gas Natural"</tipoEnergia>
</EQ_Caldera>
<EQ_Acumulador_AC nombre="SIS_EQ2"><Volumen>150</Volumen><UA>0.9</UA><tConsignaBaja>60</tConsignaBaja>
<tConsignaAlta>70</tConsignaAlta><temperaturaEntrada>14</temperaturaEntrada><temperaturaAmbiente>22</temperaturaAmbiente>
</EQ_Acumulador_AC></equipos><unidades_terminales>
<UT_AguaCaliente nombre="SIS_UT1"><zona>"Z1"</zona><capNom>1.5</capNom><multiplicador>2</multiplicador></UT_AguaCaliente>
<UT_AguaCaliente nombre="SIS_UT2"><zona>"Z2"</zona><capNom>2</capNom><multiplicador>1</multiplicador></UT_AguaCaliente>
</unidades_terminales><demandas><DemandaACS nombre="SIS_ACS1"><conACSDiario>112</conACSDiario><TUso>45</TUso>
<TRed>13.5</TRed></DemandaACS></demandas>
""" + "".join(f"<porcentajeES_{m:02d}>{10 * m}</porcentajeES_{m:02d}>" for m in range(1, 13)) + """
</SIS_Mixto>
<SIS_Acs nombre="SIS"><multiplicador>2</multiplicador><tImpulsion>60</tImpulsion><equipos>
<EQ_ED_AireAgua_BDC nombre="EQ5"><capNom>10</capNom><conNom>4</conNom><tipoEnergia>"Electricidad"</tipoEnergia>
</EQ_ED_AireAgua_BDC></equipos><demandas><DemandaACS nombre="ACS2"><conACSDiario>300</conACSDiario><TUso>60</TUso>
<TRed>13.5</TRed></DemandaACS></demandas></SIS_Acs>
<SIS_Acs nombre="SIS9"><equipos><EQ_Caldera nombre="EQ6"><capNom>10</capNom><tipoEnergia>"Carbon"</tipoEnergia>
</EQ_Caldera></equipos></SIS_Acs>
</Sistemas>"""


def test_water_systems():
    result = convert_systems(WATER, {"Z1": control("Z1"), "Z2": control("Z2")})
    c = {x["name"]: x for x in result["components"]}
    # SIS_Mixto: the plant with the tank (thermostat from the low to the high setpoint)
    plant, tank = c["SIS"], c["SIS_EQ2"]
    assert plant["type"] == "HVAC_water_system" and plant["tank"] == "SIS_EQ2"
    assert plant["heating_water_setpoint"] == "70" and tank["dead_band"] == 10
    assert tank["volume"] == 150 and tank["ambient_temperature"] == "22"
    boiler = c["SIS_EQ1"]
    assert boiler["fuel"] == "NATURAL_GAS" and boiler["nominal_heating_capacity"] == pytest.approx(24000)
    assert boiler["efficiency_expression"] == "1" and plant["generators"] == ["SIS_EQ1_generator"]
    # the radiators, on a circuit with a mixing valve at the heating supply temperature
    circuit = c["SIS_heating"]
    assert circuit["water_system"] == "SIS" and circuit["heating_supply_setpoint"] == "50"
    assert c["SIS_heating_pump"]["nominal_power"] == 0
    radiator = c["SIS_UT1"]
    assert radiator["nominal_heat_output"] == pytest.approx(3000)  # multiplier of the unit
    assert radiator["nominal_conditions"] == [50, 40, 20]
    system = c["SIS_UT1_system"]
    assert system["space"] == "Z1" and system["water_system"] == "SIS_heating"
    assert system["heating_setpoint"] == "20*f" and system["system_on_off"] == "f"
    # DHW: daily volume with the profile of the DB-HE, monthly solar fraction
    dhw = c["SIS_ACS1"]
    assert dhw["volume_flow"] == "112 * f" and dhw["use_temperature"] == "45"
    assert dhw["mains_temperature"] == "13.5"
    assert evaluate(dhw["solar_fraction"], month=3) == pytest.approx(0.3)
    assert "dhw_profile_residential" in c
    # SIS_Acs, a heat pump without tank, two equal systems: the second "SIS" is renamed
    hp, plant2 = c["SIS_2_EQ5"], c["SIS_2"]
    assert hp["type"] == "Chiller_heat_pump" and hp["chiller_type"] == "HEAT_PUMP"
    assert hp["nominal_heating_power"] == pytest.approx(4000)
    assert c["SIS_2_EQ5_generator"]["number_of_units"] == 2
    assert plant2["heating_water_setpoint"] == "60" and plant2["dhw_priority"]
    assert c["SIS_2_ACS2"]["volume_flow"] == "600 * f" and c["SIS_2_ACS2"]["solar_fraction"] == "0"
    # unknown fuel: not converted
    reasons = {name: reason for name, _, reason in result["skipped"]}
    assert "Carbon" in reasons["SIS9"]
    assert result["services"] == {"Z1": ["HEATING"], "Z2": ["HEATING"]}


@needs_catalogue
@needs_weather
def test_radiators_and_dhw_in_the_test_building(tmp_path):
    """A boiler with radiators in one zone of the test building (instead of the
    multisplit) and its DHW boiler: in a residential building the substitution system
    cools that zone."""
    text = BUILDING.read_text(encoding="utf-8")
    start, end = text.index("<SIS_Autonomo2"), text.index("</SIS_Autonomo2>") + len("</SIS_Autonomo2>")
    mixto = WATER[len("<Sistemas>"):WATER.index("<SIS_Acs")].replace('"Z1"', '"P02_E01"').replace('"Z2"', '"P02_E02"')
    text = text[:start] + mixto + text[end:]
    text = text.replace("<tipoUso>I_Media-8h-Acondicionado</tipoUso>", "<tipoUso>Residencial</tipoUso>")
    path = tmp_path / "radiators.ctehexml"
    path.write_text(text, encoding="utf-8")
    project, report = read_ctehexml(str(path), catalogue=CATALOGUES[0], weather_file=str(WEATHER),
                                    systems="HULC")
    systems = report["systems"]
    assert systems["substitution"] == {"P02_E01": ["COOLING"], "P02_E02": ["COOLING"]}
    ideal = {c["spaces"]: c for c in project["components"] if c["type"] == "HVAC_perfect_system"}
    assert ideal["P02_E01"]["heating_setpoint"] == "-100"
    assert set(ideal) == {"P02_E01", "P02_E02", "P02_E03", "P02_E04"}
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project)
    pro.parameter("initial_time").value = "15/01/2001 00:00:00"
    pro.parameter("n_time_steps").value = 48
    pro.simulate(progress=lambda i, n: None)

    def total(component, variable):
        return np.asarray(pro.component(component).variable(variable).values).sum()

    # mains water: Anejo G of the province (Madrid) at the altitude of the project
    for d in [c for c in project["components"] if c["type"] == "DHW_demand"]:
        assert d["mains_temperature"] == "T_month"
        assert d["mains_monthly_temperatures"] == pytest.approx(mains_temperatures("Madrid", 677), abs=0.01)

    def named(kind):
        return [c["name"] for c in project["components"] if c["type"] == kind]

    radiators = sum(total(r, "Q") for r in named("HVAC_radiator_system"))
    assert radiators > 0
    # the plant of the radiators (the second "SIS" of the file): generators = loads +
    # losses + stored, loads = radiators + DHW
    p = [c["water_system"] for c in project["components"] if c["type"] == "HVAC_water_circuit"][0]
    balance = (total(p, "Q_generators") + total(p, "Q_loads") + total(p, "Q_loss")
               + total(p, "Q_pump") - total(p, "delta_U"))
    assert abs(balance) < 1e-3 * total(p, "Q_generators")
    dhw = [c["name"] for c in project["components"] if c["type"] == "DHW_demand" and c["water_system"] == p][0]
    assert total(dhw, "Q_solar") == pytest.approx(0.1 * total(dhw, "Q_demand"))  # January: 10 %
    assert -total(p, "Q_loads") == pytest.approx(
        radiators + total(dhw, "Q_supplied") - total(dhw, "Q_solar"), rel=0.02)
    for d in named("DHW_demand"):
        assert total(d, "Q_unmet") == pytest.approx(0, abs=1)


DUCTED = """<Sistemas>
<SIS_Conductos2 nombre="SIS3"><zonaControl>"Z2"</zonaControl><vVentilacion>180</vVentilacion>
<enfriamientoGratuito>"Control por temperatura"</enfriamientoGratuito><recuperacionCalor>"Sí tiene"</recuperacionCalor>
<eficienciaRecuperador>0.75</eficienciaRecuperador><equipos>
<EQ_ED_AireAire_BDC nombre="SIS3_EQ1"><capTotRefNom>9</capTotRefNom><capSenRefNom>7</capSenRefNom>
<conRefNom>3</conRefNom><capCalNom>10</capCalNom><conCalNom>3</conCalNom><vImpulsionNom>1800</vImpulsionNom>
</EQ_ED_AireAire_BDC></equipos><unidades_terminales>
<UT_ImpulsionAire nombre="SIS3_UT1"><zona>"Z1"</zona><vImpulsionNom>600</vImpulsionNom><multiplicador>2</multiplicador></UT_ImpulsionAire>
<UT_ImpulsionAire nombre="SIS3_UT2"><zona>"Z2"</zona><vImpulsionNom>600</vImpulsionNom></UT_ImpulsionAire>
</unidades_terminales></SIS_Conductos2>
<SIS_Conductos nombre="SIS4"><zonaControl>"Z9"</zonaControl><equipos>
<EQ_ED_AireAire_SF nombre="SIS4_EQ1"><capTotRefNom>5</capTotRefNom><capSenRefNom>4</capSenRefNom>
<conRefNom>1.6</conRefNom><vImpulsionNom>1000</vImpulsionNom></EQ_ED_AireAire_SF></equipos><unidades_terminales>
<UT_ImpulsionAire nombre="SIS4_UT1"><zona>"Z3"</zona><vImpulsionNom>300</vImpulsionNom></UT_ImpulsionAire>
<UT_ImpulsionAire nombre="SIS4_UT2"><zona>"Z4"</zona><vImpulsionNom>700</vImpulsionNom></UT_ImpulsionAire>
</unidades_terminales></SIS_Conductos>
<SIS_Conductos nombre="SIS5"><equipos><EQ_ED_AireAire_SF nombre="SIS5_EQ1"><capTotRefNom>5</capTotRefNom>
</EQ_ED_AireAire_SF></equipos><unidades_terminales><UT_AguaCaliente nombre="SIS5_UT1"><zona>"Z5"</zona>
</UT_AguaCaliente></unidades_terminales></SIS_Conductos>
</Sistemas>"""


def test_ducted_units():
    zones = {z: control(z) for z in ("Z1", "Z2", "Z3", "Z4", "Z5")}
    result = convert_systems(DUCTED, zones)
    c = {x["name"]: x for x in result["components"]}
    # SIS_Conductos2: air in proportion to the outlets (with their multipliers), the
    # thermostat of zonaControl, outdoor air, free cooling and heat recovery
    dx = c["SIS3"]
    assert dx["type"] == "HVAC_DX_system" and dx["equipment"] == "SIS3_EQ1"
    assert dx["spaces"] == ["Z1", "Z2"] and dx["air_flow_fractions"] == pytest.approx([2 / 3, 1 / 3])
    assert dx["control"] == "SPACE" and dx["control_space"] == "Z2"
    assert dx["air_flow"] == pytest.approx(0.5) and dx["outdoor_air_fraction"] == "0.1"
    assert dx["economizer"] == "TEMPERATURE" and dx["heating_setpoint"] == "20*f"
    recovery = c[dx["heat_recovery"]]
    assert recovery["type"] == "Heat_recovery" and recovery["sensible_effectiveness"] == 0.75
    assert recovery["control"] == "SUPPLY_SETPOINTS"
    assert c["SIS3_EQ1"]["nominal_heating_capacity"] == pytest.approx(10000)
    # SIS_Conductos, cooling only: control zone without outlet -> the return air
    dx = c["SIS4"]
    assert dx["control"] == "RETURN_AIR" and "control_space" not in dx and "heat_recovery" not in dx
    assert dx["air_flow_fractions"] == pytest.approx([0.3, 0.7])
    assert any("Z9" in w for w in result["warnings"])
    assert {z: result["served"][z] for z in ("Z1", "Z2", "Z3", "Z4")} == \
        {"Z1": "SIS3", "Z2": "SIS3", "Z3": "SIS4", "Z4": "SIS4"}
    # other terminal units: not converted
    reasons = {name: reason for name, _, reason in result["skipped"]}
    assert "UT_AguaCaliente" in reasons["SIS5"]


@needs_catalogue
@needs_weather
def test_ducted_unit_in_the_test_building(tmp_path):
    """A ducted unit with heat recovery for the four zones of the test building (instead
    of the multisplit), the thermostat in one of them: it simulates and converges, holding
    the control zone at its heating setpoint."""
    text = BUILDING.read_text(encoding="utf-8")
    start, end = text.index("<SIS_Autonomo2"), text.index("</SIS_Autonomo2>") + len("</SIS_Autonomo2>")
    outlets = "".join(f'<UT_ImpulsionAire nombre="SIS3_UT{i}"><zona>"P02_E0{i}"</zona>'
                      f"<vImpulsionNom>{flow}</vImpulsionNom></UT_ImpulsionAire>"
                      for i, flow in zip(range(1, 5), (600, 600, 900, 900)))
    ducted = DUCTED[len("<Sistemas>"):DUCTED.index("<SIS_Conductos ")]
    ducted = ducted.replace('"Z2"', '"P02_E01"').replace("<vImpulsionNom>1800</vImpulsionNom>",
                                                         "<vImpulsionNom>3000</vImpulsionNom>").replace(
                                                         "<capCalNom>10</capCalNom>", "<capCalNom>30</capCalNom>")
    ducted = ducted[:ducted.index("<unidades_terminales>")] + "<unidades_terminales>" + outlets + \
        "</unidades_terminales></SIS_Conductos2>"
    path = tmp_path / "ducted.ctehexml"
    path.write_text(text[:start] + ducted + text[end:], encoding="utf-8")
    project, report = read_ctehexml(str(path), catalogue=CATALOGUES[0], weather_file=str(WEATHER),
                                    systems="HULC")
    systems = report["systems"]
    assert set(systems["served"]) == {"P02_E01", "P02_E02", "P02_E03", "P02_E04"}
    dx = [c for c in project["components"] if c["type"] == "HVAC_DX_system"][0]
    assert dx["control_space"] == "P02_E01" and dx["air_flow_fractions"] == pytest.approx([0.2, 0.2, 0.3, 0.3])
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project)
    pro.parameter("initial_time").value = "15/01/2001 00:00:00"
    pro.parameter("n_time_steps").value = 48
    pro.simulate(progress=lambda i, n: None)
    assert pro._sim_df["converged"].all()
    system = pro.component(dx["name"])
    heating = np.isin(np.asarray(system.variable("state").values), [1, 2])
    assert heating.sum() > 0
    assert np.asarray(system.variable("Q_heat_recovery").values).sum() > 0
    T = np.asarray(pro.component("P02_E01").variable("temperature").values)
    # the thermostat zone at the setpoint when the unit heats below its capacity
    partial = heating & (np.asarray(system.variable("state").values) == 1)
    heat_sp = np.asarray(system.variable("heating_setpoint").values)
    assert partial.sum() > 0 and np.allclose(T[partial], heat_sp[partial], atol=0.1)


def fcp_curve(name, coefficients, exponents):
    return (f'<CurvaComportamiento nombre="{name}"><tipoPropiedad>capTotRef_FCP</tipoPropiedad>'
            f"<numeroVariablesIndependientes>1</numeroVariablesIndependientes>"
            f"<nombreVI_1>Factor Carga Parcial</nombreVI_1><coeficientes>\"{coefficients}\"</coeficientes>"
            f"<exponentes>\"{exponents}\"</exponentes></CurvaComportamiento>")


def test_system_multiplier_and_part_load_curve():
    """A system with multiplier 2: one unit twice as big (capacities, powers, air) for
    zones with multipliers multiple of 2 (warning otherwise). capTotRef_FCP = FCP (the
    total load proportional to the part load, as DX_unit): no warning."""
    text = DUCTED.replace('<zonaControl>"Z2"</zonaControl>',
                          '<zonaControl>"Z2"</zonaControl><multiplicador>2</multiplicador>')
    text = text.replace("<vImpulsionNom>1800</vImpulsionNom>",
                        "<vImpulsionNom>1800</vImpulsionNom><capTotRef_FCP>proportional</capTotRef_FCP>")
    text = text.replace("<vImpulsionNom>1000</vImpulsionNom>",
                        "<vImpulsionNom>1000</vImpulsionNom><capTotRef_FCP>other</capTotRef_FCP>")
    text += fcp_curve("proportional", "0;1", "0;1") + fcp_curve("other", "0.2;0.8", "0;1")
    zones = {z: control(z) for z in ("Z1", "Z2", "Z3", "Z4", "Z5")}
    result = convert_systems(text, zones, zone_multipliers={"Z1": 4, "Z2": 3})
    c = {x["name"]: x for x in result["components"]}
    single = {x["name"]: x for x in convert_systems(DUCTED, zones)["components"]}
    unit, one = c["SIS3_EQ1"], single["SIS3_EQ1"]
    for key in ("nominal_total_cooling_capacity", "nominal_cooling_power", "nominal_heating_capacity",
                "nominal_air_flow"):
        assert unit[key] == pytest.approx(2 * one[key])
    assert c["SIS3"]["air_flow"] == pytest.approx(2 * single["SIS3"]["air_flow"])
    assert c["SIS3"]["outdoor_air_fraction"] == single["SIS3"]["outdoor_air_fraction"]
    assert c["SIS3"]["air_flow_fractions"] == single["SIS3"]["air_flow_fractions"]
    warnings = " ".join(result["warnings"])
    assert "zone Z2 has multiplier 3" in warnings and "Z1" not in warnings
    assert "SIS4_EQ1: curve capTotRef_FCP not applied" in warnings
    assert "SIS3_EQ1: curve capTotRef_FCP" not in warnings
    # water: the radiators too
    water = {x["name"]: x for x in convert_systems(
        WATER.replace('<SIS_Mixto nombre="SIS"><porcentajeES>50</porcentajeES><multiplicador>1</multiplicador>',
                      '<SIS_Mixto nombre="SIS"><porcentajeES>50</porcentajeES><multiplicador>2</multiplicador>'),
        {"Z1": control("Z1"), "Z2": control("Z2")})["components"]}
    assert water["SIS_UT1"]["nominal_heat_output"] == pytest.approx(2 * 3000)
    assert water["SIS_EQ1_generator"]["number_of_units"] == 2


@needs_catalogue
def test_floor_and_space_multipliers(tmp_path):
    """The multiplier of a space: that of its FLOOR times its own."""
    text = BUILDING.read_text(encoding="utf-8")
    text = text.replace('PREVIOUS      =  "P01"\n', 'PREVIOUS      =  "P01"\n      MULTIPLIER    = 2\n', 1)
    start = text.index('"P02_E01" = SPACE')
    i = text.index("MULTIPLIER        = 1", start)
    text = text[:i] + "MULTIPLIER        = 3" + text[i + len("MULTIPLIER        = 1"):]
    path = tmp_path / "multiplied.ctehexml"
    path.write_text(text, encoding="utf-8")
    project, report = read_ctehexml(str(path), catalogue=CATALOGUES[0], systems="HULC")
    spaces = {c["name"]: c.get("multiplier", 1) for c in project["components"] if c["type"] == "Space"}
    assert spaces["P02_E01"] == 6 and spaces["P02_E02"] == 2 and spaces["P01_E01"] == 1


def test_space_ventilation_replaced_by_the_system():
    """ESTO2 rule: the spaces served by real systems lose the INF-FLOW/AREA
    ventilation of the demand engine (their outdoor air is the one of the system);
    the infiltration while empty stays, and the other spaces keep the ventilation."""
    from opensimula.importers.hulc.importer import _without_space_ventilation
    vent = "1.47667*i*(o>0)"
    office = {"type": "Space_type", "name": "Office", "infiltration": f"0.29*(o==0) + {vent}",
              "_ventilation": vent, "people_density": "0.1"}
    store = {"type": "Space_type", "name": "Store", "infiltration": "0.33*i"}
    components = [office, store,
                  {"type": "Space", "name": "A", "spaces_type": "Office"},
                  {"type": "Space", "name": "B", "spaces_type": "Office"},
                  {"type": "Space", "name": "C", "spaces_type": "Office"},
                  {"type": "Space", "name": "D", "spaces_type": "Store"}]
    changed = _without_space_ventilation(components, ["A", "B", "D"])
    assert changed == ["A", "B"]
    spaces = {c["name"]: c for c in components if c["type"] == "Space"}
    assert spaces["A"]["spaces_type"] == spaces["B"]["spaces_type"] == "Office (system air)"
    assert spaces["C"]["spaces_type"] == "Office" and spaces["D"]["spaces_type"] == "Store"
    variant = next(c for c in components if c["name"] == "Office (system air)")
    assert variant["infiltration"] == "0.29*(o==0)"
    assert variant["people_density"] == "0.1" and "_ventilation" not in variant
    assert len([c for c in components if c["type"] == "Space_type"]) == 3


@needs_catalogue
def test_no_markers_in_the_imported_project():
    project, report = read_ctehexml(str(BUILDING), catalogue=CATALOGUES[0], systems="HULC")
    assert not [c for c in project["components"] if "_ventilation" in c]
    assert report["systems"]["without_space_ventilation"] == []
