## Examples

A gallery of projects that build on each other: each one of the first seven is the previous one plus one new idea, from a schedule with no building at all to an office conditioned by a fan coil and a heat pump. The eighth goes back to the sixth and replaces the building by a record of its loads, the ninth uses those loads for a water plant with two generators and two circuits, and the tenth adds to it the indicators of its energy use and comfort. The eleventh is about something else, the domestic hot water of a dwelling with solar collectors. They all use the weather of Sevilla (Spain) and, from the third to the tenth, the same building (the last three, its loads): the 8 × 6 × 2.7 m box of the ASHRAE Standard 140 test cases, with lightweight walls and roof and a floor that loses almost no heat.

They come with opensimula. To get them, together with the weather and load files they read, run in a terminal:

<pre>
opensimula examples
cd opensimula_examples
opensimula gui 01_schedules.json
</pre>

`opensimula examples` copies them to the folder `opensimula_examples` (or to the folder given after it) and never overwrites a file already there, so edited examples are safe. `opensimula gui` opens one in the [OpenSimula app](user_guide.md#opensimula-app), which needs the `gui` extra (`pip install "opensimula[gui]"`): look at its components in the editor, press **Simulate** and pick its variables in the results viewer. Every component has a `description` that says what it is for. They can also be read in a notebook, from the same folder:

<pre><code class="python">
import opensimula as osm

sim = osm.Simulation()
pro = sim.new_project("example")
pro.read_json("05_ideal_system.json")
pro.simulate()
pro.results("office.temperature", "office.system_sensible_heat")
</code></pre>

| Example | What it adds | Components |
|---|---|---|
| [01 Schedules](#01-schedules) | Day, week and year schedules | 5 |
| [02 Weather](#02-weather) | A weather file and a calculator | 7 |
| [03 Walls](#03-walls) | Materials, constructions, a building and a space | 25 |
| [04 Windows and gains](#04-windows-and-gains) | Windows, and people, lights and equipment | 29 |
| [05 Ideal system](#05-ideal-system) | An ideal system: the heating and cooling loads | 31 |
| [06 DX system](#06-dx-system) | A real air-to-air heat pump | 32 |
| [07 Fan coil](#07-fan-coil) | A fan coil, a water loop and an air-to-water heat pump | 37 |
| [08 Load records](#08-load-records) | The system of 06 against a record of the loads, without the building | 12 |
| [09 Water plant](#09-water-plant) | A heat pump and a backup boiler, two circuits with their fan coils | 24 |
| [10 Energy and comfort](#10-energy-and-comfort) | Final and primary energy, CO₂ and hours outside the setpoints | 26 |
| [11 Domestic hot water and solar](#11-domestic-hot-water-and-solar) | The hot water of a dwelling: solar tank and a combi boiler in series | 13 |

### 01 Schedules

**New:** `Day_schedule`, `Week_schedule`, `Year_schedule`.

There is no building and no weather: a project is just a list of components that refer to each other by name. `working_day` is 1 from 8:00 to 18:00 and 0 the rest of the day, `closed_day` is always 0; `working_week` uses the first from Monday to Friday and the second at the weekend, and `office_hours` uses the working week all year except August. Simulating the project gives `office_hours` a value for every hour of the year, its variable `values`, which the next examples use to switch people, lights and systems on and off.

![office_hours.values in the first two weeks of January](img/examples/01_schedules.png)

*Try:* change the hours of `working_day`, or make Saturday morning a working day with a third day schedule.

### 02 Weather

**New:** `File_met`, `Calculator`, the project parameter `simulation_file_met`.

`sevilla` reads the hourly weather of Sevilla from `sevilla.met`: temperature, humidity, solar radiation, wind and sky temperature, all of them variables of the component. `degree_hours` is a calculator: it takes variables of other components (`T = sevilla.temperature`) and computes new ones with mathematical expressions, here the heating and cooling degree-hours. The file name is relative: the app reads it from the folder of the project, and a notebook from its working folder.

In the results viewer, pick both variables of `degree_hours` and set **Frequency** to Monthly and **Aggregation** to Sum: the bars are the degree-hours of each month.

![Monthly degree-hours of Sevilla](img/examples/02_weather.png)

*Try:* add an output with the outdoor temperature in °F, or degree-hours with another base temperature.

### 03 Walls

**New:** `Material`, `Construction`, `Building`, `Space_type`, `Space`, `Building_surface`.

A closed box with no windows, no internal gains and no system. Each construction lists its materials and thicknesses from outside to inside; the six surfaces are placed with their reference point, size, azimuth and altitude, and refer to the construction they are made of and to the space they enclose. The space type `empty` has no gains and 0.5 air changes per hour of infiltration. The **Show 3D** and **Show graph** buttons of the editor show the box and how its components refer to each other.

The temperature of the office (`office.temperature`) follows the outdoor one, a few degrees above it because of the sun on the walls and roof, with its swing reduced and delayed a couple of hours by the walls.

![Outdoor and office temperature, a week of July](img/examples/03_walls.png)

*Try:* make the insulation (`fiberglass_quilt`) thicker or thinner, or the walls heavier, and look at the swing and the delay.

### 04 Windows and gains

**New:** `Glazing`, `Opening_type`, `Opening`, and a `Space_type` driven by a schedule.

Two windows of 3 × 2 m on the south wall, 12 m² of glass for 48 m² of floor, and the office use: one person per 10 m², 10 W/m² of lights and 8 W/m² of computers. The space type `office_use` reads the schedule of the first example (`f = office_hours.values`) and multiplies its densities by it (`"0.1 * f"`), so the gains are only there while the office is open. With no system, the office overheats far above the outdoor temperature: this is why buildings need cooling, and why the size and orientation of windows matter.

![Office temperature with and without windows and gains](img/examples/04_windows_and_gains.png)

*Try:* make the windows smaller, or move one of them to the north wall.

### 05 Ideal system

**New:** `HVAC_perfect_system`, and a second `Calculator`.

An ideal system works while the office is open (`system_on_off` = `"f"`): it supplies exactly the heat needed to keep the office between 20 and 25 °C, and brings in the outdoor air of five people. As the system ventilates while the office is open, the office use now has infiltration only while it is closed, `"0.5 * (1 - f)"`. What it supplies is the load of the space: `office.system_sensible_heat` (positive heating, negative cooling) and `office.system_latent_heat`. The calculator `loads` splits the sensible one into `heating_load` and `cooling_load`, both positive and in kW: with hourly steps, their sum over a month (**Frequency** Monthly, **Aggregation** Sum) is the energy of that month in kWh, the bars below. The same split, for one variable at a time, is the aggregation "Sum of positives" or "Sum of negatives" of `office.system_sensible_heat`.

The large south glazing, the lightweight construction and the internal gains make this office need cooling all year: in winter the low sun enters the south windows. It is an extreme building on purpose, the same as in the ASHRAE 140 tests.

![Monthly heating and cooling loads](img/examples/05_ideal_system.png)

*Try:* compare the loads with smaller windows, or with the system working all day (`system_on_off` = `"1"`).

### 06 DX system

**New:** `DX_unit`, `HVAC_DX_system`.

The ideal system is replaced by a real piece of equipment: an air-to-air heat pump with a rated capacity and power, and curves that correct them with the indoor and outdoor conditions (the `*_expression` parameters of `heat_pump`). The system `dx_system` uses it to serve the office while it is open, at 20-25 °C and with 15 % of outdoor air. Its variables give what it supplies (`Q_sensible`, `Q_latent`), what it consumes (`power`) and its efficiency (`EER`, `COP`); `loads` still gives the loads of the office, to compare them with those of the ideal system. The ideal system has no limit; the heat pump has. In September and October, when the low sun enters the south windows and the cooling load is highest, it falls short for a few hours and the office rises above 25 °C (up to 28 °C on 10 October): a real system is not ideal. Part of its capacity does not even cool the air: its coil is below the dew point and condenses water, so about 1 kW of its 6.9 kW goes into dehumidifying (`Q_latent`), while the ideal system, with no humidity limit, spends all its power on the temperature (`Q_sensible`). At part load the heat pump cycles on and off, which lowers its efficiency a little: `EER_expression` and `COP_expression` are `"0.85 + 0.15 * F_load"`, 7.5 % less at half load. `EER` and `COP` are 0 in the hours the unit does not cool or heat, so their monthly **Mean** counts those hours too: **Mean without zeros** gives the mean while it runs, about 2.3-3.0 for the EER. The COP is lower, around 1.4, because in winter the unit works at about a fifth of its capacity and its indoor fan, which runs all the time the office is open to bring in the outdoor air, takes a large share of the power.

![Office temperature with the ideal and the DX system, 8-12 October](img/examples/06_dx_system.png)

*Try:* give the heat pump more or less capacity and look at the hours above 25 °C and the energy it uses.

### 07 Fan coil

**New:** `Fan`, `Water_coil`, `HVAC_SZW_system`, `Pump`, `Chiller_heat_pump`, `HVAC_water_generator`, `HVAC_water_system`.

The air system is now a fan coil: a fan and a water coil in the office, working while it is open at 20-25 °C and with 15 % of outdoor air, fed with hot or chilled water by a water loop. The loop `water_system` has one generator, `generator`: a reversible air-to-water heat pump with its pump. With `system_control` "LOAD_CONTROL" it heats the water to 50 °C or cools it to 7 °C depending on what the coil asks for. In spring, when the mornings are cold and the afternoons sunny, it changes mode within the same day. The heat pump has a nominal EER of 3.0 and COP of 3.2, and the same part-load degradation as the DX unit. Its efficiency is `generator.efficiency`, its EER or COP, 0 while it is off: as for the DX unit, **Mean without zeros** gives its monthly mean while it runs, about 2.5-3.2.

![Water temperature leaving the heat pump, a week of March](img/examples/07_fan_coil.png)

*Try:* set `system_control` to "SCHEDULE_CONTROL", with a year schedule of heating and cooling seasons in `system_mode`, as a two-pipe installation works: on sunny winter days the office overheats, because the loop can only heat.

### 08 Load records

**New:** `Load_space`, `File_data`.

The DX system of example 06 again, but the office is no longer made of walls, windows and gains: it is a `Load_space`, defined by a record of its hourly loads. This is how an HVAC installation is simulated when the loads come from another program or from measurements, or to try many systems quickly: without the walls and windows, the year simulates in half the time here, and in much less in a large building. `load_record` reads `office_loads.csv`, the loads of the box of the examples calculated with the ideal system of example 05 holding 24 °C and 50 % all year, with no outdoor air and 0.5 air changes per hour (`file_step` "ANNUAL": its rows are the hours of the year from 1 January, and each time step reads the row of its date, so the simulation may start any day); they are the `reference_temperature`, `reference_humidity` and `load_infiltration` of `office`. As in examples 05-07, the infiltration of the office is only there while it is closed, `"0.5 * (1 - f)"`: the `Load_space` takes the record's infiltration out of the loads and adds the one simulated, at the temperature and humidity the office actually has.

When the system does not supply the load, at night, at weekends, or when the DX unit falls short, the office departs from 24 °C following a model of two nodes, its air and the thermal mass of the building. Its mass is given by a construction class, `MEDIUM` by default; the box of the examples is the very light one of the ASHRAE 140 tests, lighter than any real building, so here it is `CUSTOM`, 20 kJ/(m²·K) of mass on 1 m² per m² of floor, with an envelope conductance of 1.8 W/(m²·K) of floor (a small box exposed on every side). With them the office behaves almost as the building of example 06: 5557 kWh of cooling load in the year against 5462, 2597 kWh used by the heat pump against 2544, and 16 hours above 25.5 °C while open, as many as with the building. The heating load is 325 kWh against 218: small, and where the model of two nodes is furthest from the building, cold nights and weekends with the sun of winter.

![Office temperature with the DX system, with the building and with the load record, 8-12 October](img/examples/08_load_records.png)

*Try:* change `construction` to `MEDIUM` or `HEAVY` and look at how the temperature swings while the office is closed; or make your own record: in example 05, set the ideal system to 24 °C and 50 % all day, simulate, pick `office.system_sensible_heat` and `office.system_latent_heat` in the results viewer and download them with **CSV**. Give the file to `load_record`: its columns become the variables `office_system_sensible_heat` and `office_system_latent_heat` (the dots of the names become `_`), to use in the `input_variables` of `office` (or rename the columns to `Q_sensible [W]` and `Q_latent [W]`).

### 09 Water plant

**New:** `HVAC_water_generator` with several generators and `sequencing`, `Boiler`, `HVAC_water_circuit`.

Two offices defined by their loads, as in example 08: `office_south` is the office of the examples and `office_north` the same box with half its loads. Each one has the fan coil of example 07, and each fan coil hangs from its own circuit of a water plant, `water_plant`, which has two generators: a reversible air-to-water heat pump and a condensing gas boiler. With `sequencing` "PRIORITY" the generators run in the order of the list: the heat pump heats the water to 50 °C and, only when it is at full load, the boiler helps; in cooling only the heat pump runs, as a boiler cannot cool. Each generator has its own pump, which moves water only while it is available.

The circuits take water from the plant with their own pumps. `north_circuit` gives its fan coil the water of the plant; `south_circuit` has a mixing valve, `heating_supply_setpoint` "45": it mixes the water of the plant with its own return so that its fan coil gets 45 °C, taking from the plant only 0.07 of its 0.45 dm³/s. For the plant each circuit is one more coil.

In the year the heat pump gives 814 kWh of heat and 8929 kWh of cold, with a mean COP of 2.6 and EER of 2.6 while it runs; the boiler gives 115 kWh in 62 hours, on the coldest mornings from November to April, with 128 kWh of gas (90 %: the return is above 55 °C, so it hardly condenses). The fan coils need only 578 kWh of heat: the rest is the cost of a two-pipe plant, which on many spring and autumn days cools the water to 7 °C in the afternoon and has to heat it again to 50 °C the next morning. The offices stay at 20-25 °C while open (3 hours above 25.5 °C in the year). Each generator has its own variables (`Q`, `power`, `fuel_power`, `efficiency`, `F_load`) and the plant their totals (`electric_power` of generators and pumps, `generators_fuel_power`).

![Monthly heat of the heat pump and the boiler](img/examples/09_water_plant.png)

*Try:* change `sequencing` to "EQUAL_LOAD": both generators share every load, and the boiler gives 582 kWh in 222 hours instead of 115 kWh in 62; give the heat pump more heating capacity, or the plant more water (`total_water_volume`), and look at the hours of the boiler; or add a secondary pump to the plant (`pumps`) to have a header between the generators and the circuits.

### 10 Energy and comfort

**New:** `Energy_indicators`, `Comfort_indicators`.

The water plant of example 09 with two more components that look at the whole project. `energy` adds up the energy every system uses, by carrier (electricity, natural gas...) and by service: heating and cooling (the heat pump and the boiler), water transport (the pumps of the generators and circuits) and air transport (the fans of the fan coils). It converts it to primary energy and CO₂ with the factors of the documento reconocido del RITE for the peninsula. `comfort` counts the hours each office is more than 0.5 K above or below the setpoints of its fan coil while it works. Neither changes the simulation: they read the variables of the others at its end and have their own variables, hourly, for the results viewer.

Their `report()` gives the tables of the year. In the [OpenSimula app](user_guide.md#opensimula-app) they appear after **Simulate**, below the message of the simulation; in a notebook:

<pre><code class="python">
pro.read_json("10_energy_and_comfort.json")
pro.simulate()
pro.component("energy").report()     # tables, shown as HTML in the notebook
pro.component("comfort").report()
</code></pre>

In the year the installation uses 4973 kWh of final energy, 52 kWh/m² of the 96 m² of the two offices: 4845 kWh of electricity and 128 kWh of gas. Cooling takes 3084 kWh, the fans 992 and the pumps 476, more than the 421 kWh of heating. The heat pump also takes 525 kWh from the outdoor air while it heats: ambient energy, renewable, which counts in the primary energy but not in the final energy. In primary energy that is 100 kWh/m² non-renewable and 127 kWh/m² in total (20.8 % renewable), with 17.0 kg/m² of CO₂. Fans and pumps are kept apart by default; `report(water_transport="BY_MODE", air_transport="BY_MODE")` assigns them to heating or cooling by the mode of each hour. The offices are outside their setpoints 3 hours of the 4760 that their fan coils work (0.1 %), all of them in `office_south` and above 25.5 °C. In August the offices are closed and nothing runs.

![Monthly final energy by service](img/examples/10_energy_and_comfort.png)

*Try:* change `conversion_factors` to "CANARIAS" and look at the primary energy and CO₂ of the same electricity; add a domestic hot water not simulated as an extra use (`extra_services` `["DHW"]`, `extra_carriers` `["ELECTRICITY"]`, `extra_expressions` `["400 * f"]` with `input_variables` `["f = office_hours.values"]`); or count only the hours the offices are open in `comfort` (`period` `"f"`, with the same input variable).

### 11 Domestic hot water and solar

**New:** `DHW_demand`, `Solar_collector`, `Water_tank`, generators in series (`connection` "SERIES").

The hot water of a dwelling of three bedrooms in Sevilla, without the building: 112 l/day at 60 °C (four persons of 28 l, DB-HE Anejo F), used with the hourly profile of dwellings of the DB-HE (Anejo D, the schedules `dhw_profile`, made by `opensimula.cte.dhw_profile_schedules()`), and heated from the mains water of Sevilla (Anejo G: 11 °C in winter, 21 °C in summer). It is the usual Spanish installation, solar collectors with a tank and a combi boiler after it, and it is one water plant, `dhw_plant`, with the tank `solar_tank` as its water and two generators:

- `solar_generator`: 2 m² of collectors facing south at 45°, with their pump, heating the 150 l tank (`connection` "PARALLEL", the default). It cannot be controlled: the plant takes all the heat the sun gives (the tank up to 90 °C).
- `boiler_generator`: a condensing combi boiler, `connection` "SERIES": it is at the outlet of the tank, and when the water drawn leaves the tank below 60 °C it heats it up to 60 °C; only the water drawn goes through it, and without pump (the mains pressure moves it). When the tank is hotter than 60 °C the user mixes its water with mains water and the boiler does nothing.
- `dhw`, the demand, hangs from the plant: its water leaves the plant and mains water enters the tank.

In the year the demand is 2078 kWh. The collectors receive 1941 kWh/m² and give 1761 kWh (a mean efficiency of 0.45), of which the tank loses 321: the **solar fraction is 74 %**, 56 % in December and 97 % in August. The boiler gives the other 541 kWh with 567 kWh of gas, at 0.95: it receives water already preheated (46 °C on average while it works), so it condenses less than with mains water. `energy` shows the solar heat as SOLAR_THERMAL, renewable energy produced on site, which is not counted in the final energy (660 kWh: 567 of gas and 93 of electricity of the solar pump) but is 68 % of the primary energy. Look in the results viewer at `solar_tank.temperature` (from 19 °C in winter mornings to 87 °C in summer), `dhw_plant.T_supply` (60 °C or more while water is drawn) and `boiler_generator.T_wi` and `Q`.

![Monthly heat for the hot water, solar and gas boiler](img/examples/11_dhw_and_solar.png)

*Try:* change `area` of `collector` (1 or 4 m²) or `volume` of `solar_tank`, and look at the solar fraction; move the boiler into the tank (`connection` "PARALLEL" and a stratified tank, `number_of_nodes` 6: the backup keeps the top of the tank at 60 °C); add a `CTE_compliance` (`"energy_indicators": "energy"`) to check HE4, the renewable contribution to the hot water (at least 60 % below 5000 l/day); or, for a block of flats with a central solar tank and a boiler in each flat, give every `DHW_demand` its own plant with its boiler as `water_system` and the solar plant as `preheat_system` (see the [user guide](user_guide.md#hvac-systems-and-water-plants)).
