import copy
import opensimula as osim
import pytest

process_water_system_dict = {
    "name": "Process water system",
    "time_step": 3600,
    "n_time_steps": 8760,
    "initial_time": "01/01/2001 00:00:00",
    "simulation_file_met": "Sevilla",
    "components": [
        {
            "type": "File_met",
            "name": "Sevilla",
            "file_type": "MET",
            "file_name": "mets/sevilla.met"
        },
        {
            "type": "File_data",
            "name": "process_load",
            "file_type": "CSV",
            "file_name": "jupyter_test/process_load.csv",
            "file_step": "SIMULATION"
        },
        {
            "type": "Day_schedule",
            "name": "working_day",
            "time_steps": [8*3600, 9*3600],
            "values": [0, 1, 0],
            "interpolation": "STEP",
        },
        {
            "type": "Day_schedule",
            "name": "off_day",
            "time_steps": [],
            "values": [0],
            "interpolation": "STEP",
        },
        {
            "type": "Day_schedule",
            "name": "heating_day",
            "time_steps": [],
            "values": [1],
            "interpolation": "STEP",
        },
        {
            "type": "Day_schedule",
            "name": "cooling_day",
            "time_steps": [],
            "values": [-1],
            "interpolation": "STEP",
        },
        {
            "type": "Week_schedule",
            "name": "working_week",
            "days_schedules": [
                "working_day"
            ],
        },
        {
            "type": "Week_schedule",
            "name": "off_week",
            "days_schedules": [
                "off_day"
            ],
        },
        {
            "type": "Week_schedule",
            "name": "heating_week",
            "days_schedules": [
                "heating_day"
            ],
        },
        {
            "type": "Week_schedule",
            "name": "cooling_week",
            "days_schedules": [
                "cooling_day"
            ],
        },
        {
            "type": "Year_schedule",
            "name": "on_schedule",
            "periods": [],
            "weeks_schedules": ["working_week"],
        },
        {
            "type": "Year_schedule",
            "name": "mode_schedule",
            "periods": ["01/03", "01/11"],
            "weeks_schedules": ["heating_week", "cooling_week", "heating_week"],
        },
        {
            "type": "Pump",
            "name": "pump",
            "nominal_water_flow": 0.4137,
            "nominal_pressure": 100000,
            "nominal_power": 70,
        },
        {
            "type": "Chiller_heat_pump",
            "name": "heat_pump",
            "chiller_type": "CHILLER_HEAT_PUMP",
            "nominal_cooling_capacity": 8000,
            "nominal_cooling_power": 4000,
            "nominal_heating_capacity": 9000,
            "nominal_heating_power": 4500,
            "nominal_water_flow": 0.4137
        },
        {
            "type": "HVAC_water_generator",
            "name": "generator",
            "equipment": "heat_pump",
            "pump": "pump",
        },
        {
            "type": "HVAC_water_system",
            "name": "water_system",
            "generators": ["generator"],
            "heating_water_setpoint": "50",
            "cooling_water_setpoint": "7",
            "total_water_volume": 100,
            "system_on_off": "g",
            "pump_operation": "ON_LOAD",
            "system_control": "SCHEDULE_CONTROL",
            "system_mode": "f",
            "input_variables": ["Q = process_load.Q", "f = mode_schedule.values", "g = on_schedule.values"],
            "Q_process": "Q",
        }
    ]
}

# High load: generator undersized (Q_process = 2.5*Q)
high_load_water_system_dict = copy.deepcopy(process_water_system_dict)
for _c in high_load_water_system_dict["components"]:
    if _c["name"] == "water_system":
        _c["Q_process"] = "2.5*Q"

# Losses: Q_loss = 20*(22-T_w) if m_w > 0 else 0.2*(22-T_w)
losses_water_system_dict = copy.deepcopy(process_water_system_dict)
for _c in losses_water_system_dict["components"]:
    if _c["name"] == "water_system":
        _c["Q_loss"] = " 20*(22-T_w) if m_w > 0 else 0.2*(22-T_w)"


def _simulate_water_system(project_dict):
    sim = osim.Simulation()
    pro = sim.new_project("pro")
    pro.read_dict(project_dict)
    pro.simulate()
    return pro.component("water_system")


def test_HVAC_water_system_process_load():
    system = _simulate_water_system(process_water_system_dict)

    yearly_df = system.variable_dataframe(
        frequency="yearly", value="sum", pos_neg_columns=["Q_generators", "Q_process", "delta_U"]
    )

    cooling_load = yearly_df["Q_process_pos"].values[0] / 1e6
    heating_load = yearly_df["Q_process_neg"].values[0] / 1e6
    pump_heat = yearly_df["Q_pump"].values[0] / 1e6
    losses = yearly_df["Q_loss"].values[0] / 1e6
    delta_U_pos = yearly_df["delta_U_pos"].values[0] / 1e6
    delta_U_neg = yearly_df["delta_U_neg"].values[0] / 1e6
    cooling_generation = yearly_df["Q_generators_neg"].values[0] / 1e6
    heating_generation = yearly_df["Q_generators_pos"].values[0] / 1e6

    assert cooling_load == pytest.approx(2.347613)
    assert heating_load == pytest.approx(-0.120633)
    assert pump_heat == pytest.approx(0.12026)
    assert losses == pytest.approx(0.0)
    assert delta_U_pos == pytest.approx(0.008737083, rel=1e-5)
    assert delta_U_neg == pytest.approx(-0.005335112, rel=1e-5)
    assert cooling_generation == pytest.approx(-2.460499, rel=1e-5)
    assert heating_generation == pytest.approx(0.116661008, rel=1e-5)

    T_WGO = system.variable("T_generators_out").values
    T_WGI = system.variable("T_generators_in").values

    assert T_WGO.max() == pytest.approx(50.54919761)
    assert T_WGO.min() == pytest.approx(7.0)
    assert T_WGI.max() == pytest.approx(50.58607334)
    assert T_WGI.min() == pytest.approx(7.044322697)


def test_HVAC_water_system_high_load():
    system = _simulate_water_system(high_load_water_system_dict)

    yearly_df = system.variable_dataframe(
        frequency="yearly", value="sum", pos_neg_columns=["Q_generators", "Q_process", "delta_U"]
    )

    cooling_load = yearly_df["Q_process_pos"].values[0] / 1e6
    heating_load = yearly_df["Q_process_neg"].values[0] / 1e6
    pump_heat = yearly_df["Q_pump"].values[0] / 1e6
    losses = yearly_df["Q_loss"].values[0] / 1e6
    delta_U_pos = yearly_df["delta_U_pos"].values[0] / 1e6
    delta_U_neg = yearly_df["delta_U_neg"].values[0] / 1e6
    cooling_generation = yearly_df["Q_generators_neg"].values[0] / 1e6
    heating_generation = yearly_df["Q_generators_pos"].values[0] / 1e6

    assert cooling_load == pytest.approx(5.8690325)
    assert heating_load == pytest.approx(-0.3015825)
    assert pump_heat == pytest.approx(0.12026)
    assert losses == pytest.approx(0.0)
    # 0.10: at full load the capacity of the chiller is the one at the actual water
    # temperature, larger when the water is warmer: the water warms up much less
    # 0.13.3: the MET records are centred half an hour earlier (hour ending), the
    # weather of each hour changes
    assert delta_U_pos == pytest.approx(0.0137411208090778, rel=1e-5)
    assert delta_U_neg == pytest.approx(-0.010386815881238177, rel=1e-5)
    assert cooling_generation == pytest.approx(-5.981924739703692, rel=1e-5)
    assert heating_generation == pytest.approx(0.297568968, rel=1e-5)

    T_WGO = system.variable("T_generators_out").values
    T_WGI = system.variable("T_generators_in").values

    # Generator undersized: outlet temperature cannot reach the setpoints
    assert T_WGO.max() == pytest.approx(50.45764802874351)
    assert T_WGO.min() == pytest.approx(7.0)
    assert T_WGI.max() == pytest.approx(50.48837668536154)
    assert T_WGI.min() == pytest.approx(7.050376000)


def test_HVAC_water_system_losses():
    system = _simulate_water_system(losses_water_system_dict)

    yearly_df = system.variable_dataframe(
        frequency="yearly", value="sum", pos_neg_columns=["Q_generators", "Q_process", "delta_U"]
    )

    cooling_load = yearly_df["Q_process_pos"].values[0] / 1e6
    heating_load = yearly_df["Q_process_neg"].values[0] / 1e6
    pump_heat = yearly_df["Q_pump"].values[0] / 1e6
    losses = yearly_df["Q_loss"].values[0] / 1e6
    delta_U_pos = yearly_df["delta_U_pos"].values[0] / 1e6
    delta_U_neg = yearly_df["delta_U_neg"].values[0] / 1e6
    cooling_generation = yearly_df["Q_generators_neg"].values[0] / 1e6
    heating_generation = yearly_df["Q_generators_pos"].values[0] / 1e6

    assert cooling_load == pytest.approx(2.347613)
    assert heating_load == pytest.approx(-0.120633)
    assert pump_heat == pytest.approx(0.12026)
    assert losses == pytest.approx(0.347507630, rel=1e-5)
    assert delta_U_pos == pytest.approx(0.034996512, rel=1e-5)
    assert delta_U_neg == pytest.approx(-0.031717101, rel=1e-5)
    assert cooling_generation == pytest.approx(-2.920090772, rel=1e-5)
    assert heating_generation == pytest.approx(0.228622552, rel=1e-5)

    T_WGO = system.variable("T_generators_out").values
    T_WGI = system.variable("T_generators_in").values

    assert T_WGO.max() == pytest.approx(50.0)
    assert T_WGO.min() == pytest.approx(7.0)
    assert T_WGI.max() == pytest.approx(49.711445727)
    assert T_WGI.min() == pytest.approx(7.215906440)


def test_water_system_stores_the_load_of_the_coils(monkeypatch):
    """Q_coils (now Q_loads) was reset to 0 at the end of every iteration, before it was
    stored, so the variable was always 0 (the balance of the loop used it)."""
    import json
    import pathlib

    import numpy as np

    import opensimula

    folder = pathlib.Path(opensimula.__file__).parent / "examples"
    data = json.loads((folder / "07_fan_coil.json").read_text(encoding="utf-8"))
    data["n_time_steps"] = 24 * 14  # two weeks of January: heating and cooling
    monkeypatch.chdir(folder)
    sim = opensimula.Simulation()
    sim.console_print = False
    pro = sim.new_project("fan coil")
    pro.read_dict(data)
    pro.simulate()
    Q_coils = pro.component("water_system").variable("Q_loads").values
    state = pro.component("fan_coil").variable("state").values
    cooling = np.isin(state, [-1, -2])
    heating = np.isin(state, [1, 2])
    assert cooling.sum() > 0 and heating.sum() > 0
    # the coils heat the water when they cool the air, and cool it when they heat
    assert np.all(Q_coils[cooling] > 0)
    assert np.all(Q_coils[heating] < 0)
