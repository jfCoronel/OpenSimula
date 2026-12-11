## Component List for water side HVAC system definition
### Pump

Component to define pump equipment for water circuits.

This equipment can be used for one or more HVAC systems.

#### Parameters
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Nominal inlet water flow.
- **nominal_pressure** [_float_, unit = "Pa", default = 1, min = 0]: Nominal pressure rise produced by the pump.
- **nominal_power** [_float_, unit = "W", default = 1, min = 0]: Electrical power consumed by the pump at nominal conditions.
- **pressure_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the pressure rise of the pump in conditions different from the nominal ones.
- **power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electrical power consumed by the pump in conditions different from the nominal ones.
- **power_to_heat_fraction** [_float_, unit = "frac", default = 1, min = 0, max = 1]: Fraction of the electrical power of the pump that ends up as heat in the water.

All mathematical expressions can include the following independent variable.

- _F_water_ [frac]: Actual water flow divided by nominal water flow.


**Example:**
<pre><code class="python">
...

pump = osm.components.Pump("pump", project)
param = {
        "nominal_water_flow": 0.002,
        "nominal_pressure": 30000,
        "nominal_power": 100
}
pump.set_parameters(param)
</code></pre>


### Chiller_heat_pump

Component to define chiller and/or heat pump water equipment for cooling and/or heating.

This equipment can be used for one or more HVAC systems.

#### Parameters
- **chiller_type** [_option_, default = "CHILLER", options = ["CHILLER", "HEAT_PUMP", "CHILLER_HEAT_PUMP"]]: Type of equipment. "CHILLER" provides only cooling, "HEAT_PUMP" provides only heating, "CHILLER_HEAT_PUMP" provides both cooling and heating.
- **condensation_type** [_option_, default = "AIR_CONDENSED", options = ["AIR_CONDENSED", "WATER_CONDENSED"]]: Condensation type. "AIR_CONDENSED" for air-cooled equipment and "WATER_CONDENSED" for water-cooled equipment.
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Nominal chilled or hot water flow.
- **nominal_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Cooling capacity at nominal cooling conditions.
- **nominal_cooling_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the equipment at nominal cooling conditions.
- **nominal_cooling_conditions** [_float-list_, unit = "ºC", default = [35, 12, 7]]: Nominal cooling conditions, in order: condenser inlet dry bulb temperature, chilled water inlet (return) temperature, chilled water outlet (supply) temperature.
- **cooling_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the cooling capacity of the equipment in conditions different from the nominal ones.
- **cooling_power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electrical power consumption at full load cooling operation in conditions different from the nominal ones. If left at the default value "1", the `EER_expression` will be used instead.
- **EER_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the EER, defined as the cooling capacity divided by the electrical power consumption, in conditions different from the nominal ones. This expression should reflect the partial load behavior of the equipment. Used only when `cooling_power_expression` is "1".
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heating capacity at nominal heating conditions.
- **nominal_heating_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the equipment at nominal heating conditions.
- **nominal_heating_conditions** [_float-list_, unit = "ºC", default = [7, 6, 40, 45]]: Nominal heating conditions, in order: source inlet dry bulb temperature, source inlet wet bulb temperature, hot water inlet (return) temperature, hot water outlet (supply) temperature.
- **heating_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the heating capacity of the equipment in conditions different from the nominal ones.
- **heating_power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electrical power consumption at full load heating operation in conditions different from the nominal ones. If left at the default value "1", the `COP_expression` will be used instead.
- **COP_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the COP, defined as the heating capacity divided by the electrical power consumption, in conditions different from the nominal ones. This expression should reflect the partial load behavior of the equipment. Used only when `heating_power_expression` is "1".
- **expression_max_values** [_float-list_, unit = "-", default = [80, 50, 50, 1.5, 1]]: Maximum values allowed in the mathematical expressions. The order is [ _T_wo_ [ºC], _T_ci_ [ºC], _T_wbci_ [ºC], _F_water_ [frac], _F_load_ [frac] ]. If any variable exceeds these values, the maximum value is taken.
- **expression_min_values** [_float-list_, unit = "-", default = [0, -30, -30, 0, 0]]: Minimum values allowed in the mathematical expressions. The order is [ _T_wo_ [ºC], _T_ci_ [ºC], _T_wbci_ [ºC], _F_water_ [frac], _F_load_ [frac] ]. If any variable is lower than these values, the minimum value is taken.

All mathematical expressions can include the following independent variables.

- _T_wo_ [ºC]: Chilled (cooling) or hot (heating) water outlet temperature.
- _T_ci_ [ºC]: Condenser/source inlet dry bulb temperature (outdoor air for AIR_CONDENSED, condenser water inlet for WATER_CONDENSED).
- _T_wbci_ [ºC]: Condenser/source inlet wet bulb temperature (relevant for AIR_CONDENSED type).
- _F_water_ [frac]: Actual water flow divided by nominal water flow.

`cooling_power_expression`, `EER_expression`, `heating_power_exporession` and `COP_expression` may also include the variable _F_load_,
which represents the partial load state of the equipment, calculated as the thermal capacity
supplied at a given instant divided by the full load capacity at the current operation conditions.

**Example:**
<pre><code class="python">
...

chiller = osm.components.Chiller_heat_pump("chiller", project)
param = {
        "chiller_type": "CHILLER",
        "condensation_type": "AIR_CONDENSED",
        "nominal_water_flow": 0.003,
        "nominal_cooling_capacity": 63000,
        "nominal_cooling_power": 21000,
        "nominal_cooling_conditions": [35, 12, 7],
        "cooling_capacity_expression": "1",
        "EER_expression": "1 + 0.02 * (35 - T_ci) - 0.03 * (T_wo - 7) + 0.2 * F_load - 0.2 * F_load**2"
}
chiller.set_parameters(param)
</code></pre>

### Boiler

Component to define a boiler: hot water equipment for heating that burns a fuel (or uses electricity). Like Chiller_heat_pump it holds the manufacturer's data and is not simulated by itself: the water generator that uses it asks for the heat it can give and the fuel it uses.

Capacities, fuel power and efficiencies are on the lower heating value (LHV) of the fuel. The efficiency is the nominal one multiplied by `efficiency_expression`, which may depend on the part load and on the water temperatures: a condensing boiler condenses the water vapour of the flue gases, and is more efficient, when the return water is cold, below about 55 °C for natural gas.

This equipment can be used for one or more HVAC systems.

#### Parameters
- **fuel** [_option_, default = "NATURAL_GAS", options = ["NATURAL_GAS", "LPG", "DIESEL", "BIOMASS", "ELECTRICITY"]]: Fuel of the boiler. Informative for now; it will be used for primary energy and CO₂ emissions.
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heat given at full load. The boiler gives at most this heat, whatever the water temperatures.
- **nominal_efficiency** [_float_, unit = "frac", default = 0.9, min = 0.01]: Efficiency (heat given / fuel power, on the LHV) at nominal conditions.
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Nominal water flow, to calculate _F_water_.
- **max_supply_temperature** [_float_, unit = "°C", default = 80]: Maximum supply water temperature: above it the boiler gives no heat.
- **efficiency_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the efficiency in conditions different from the nominal ones; the efficiency is `nominal_efficiency` multiplied by it.
- **auxiliary_power** [_float_, unit = "W", default = 0, min = 0]: Electric power of the burner fan, pumps inside the boiler and controls, while the boiler gives heat.
- **expression_max_values** [_float-list_, unit = "-", default = [100, 100, 1.5, 1]]: Maximum values allowed in the mathematical expression. The order is [ _T_wi_ [ºC], _T_wo_ [ºC], _F_water_ [frac], _F_load_ [frac] ]. If any variable exceeds these values, the maximum value is taken.
- **expression_min_values** [_float-list_, unit = "-", default = [0, 0, 0, 0]]: Minimum values allowed in the mathematical expression, in the same order. If any variable is lower than these values, the minimum value is taken.

The efficiency expression can include the following independent variables.

- _T_wi_ [ºC]: Water inlet (return) temperature.
- _T_wo_ [ºC]: Water outlet (supply) temperature.
- _F_water_ [frac]: Actual water flow divided by nominal water flow.
- _F_load_ [frac]: Part load: heat given divided by the nominal heating capacity.

**Example:** a condensing boiler, 88 % efficient with a return at 55 °C or more, up to 96 % with a return at 30 °C.
<pre><code class="python">
...

boiler = osm.components.Boiler("boiler", project)
param = {
        "fuel": "NATURAL_GAS",
        "nominal_heating_capacity": 24000,
        "nominal_efficiency": 0.88,
        "nominal_water_flow": 0.3,
        "efficiency_expression": "1 + 0.0035 * max(55 - T_wi, 0)",
        "auxiliary_power": 50
}
boiler.set_parameters(param)
</code></pre>

### HVAC_water_generator

A generator of hot or chilled water of an HVAC_water_system: an equipment component, a "Chiller_heat_pump" (heating and/or cooling, electric), a "Boiler" (heating, fuel) or a "Solar_collector" (heating, solar thermal energy), with its own primary pump. A solar collector generator cannot be controlled: the plant (which must have a tank) always takes the heat the sun gives, up to the `max_temperature` of the collector, and its other generators give only what is missing up to the setpoint; its pump (the pump of the solar loop) runs while the collector gives heat. The water system decides the load it gives in each time step; the generator turns it into the load, part load, power and efficiency of its equipment, and stores them. The water flow through it is the nominal water flow of its equipment.

A Boiler only heats; a Chiller_heat_pump heats, cools or both according to its `chiller_type`.

A generator may have several identical units of its equipment in parallel (`number_of_units`): its capacity and water flow are those of one unit times the number of units, and the units share the load with the `sequencing` of the water system: with "PRIORITY" one after the other (the next one starts when the previous is at full load), with "EQUAL_LOAD" all at the same part load. The power of each unit is calculated with its own part load.

#### Parameters
- **equipment** [_component_, default = "not_defined", component type = Chiller_heat_pump, Boiler or Solar_collector]: Equipment that heats and/or cools the water.
- **number_of_units** [_int_, default = 1, min = 1]: Number of identical units of the equipment.
- **connection** [_option_, default = "PARALLEL", options = ["PARALLEL", "SERIES"]]: "PARALLEL": the generator heats or cools the water of the plant (or of its tank), sharing the load with the other generators in parallel. "SERIES" (only in a plant with a tank, heating): the generator is at the outlet of the plant, after the tank and the generators in parallel; the water that leaves to the loads goes through it, and it heats it up to the heating setpoint of the plant as far as its capacity allows, with the flow of the loads (an instantaneous boiler after a solar tank, a boiler after a buffer tank). Several generators in series heat the water one after the other, in the order of the `generators` of the plant.
- **pump** [_component_, default = "not_defined", component type = Pump]: Primary pump of the generator, sized for its water flow (all its units). It moves the water through the generator while the generator is available. If not defined, its heat to the water and its power are considered zero.
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: Availability of the generator: if 0 it gives no heat or cold. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.

**Example:**
<pre><code class="python">
...

generator = osm.components.HVAC_water_generator("generator", project)
param = {
        "equipment": "heat_pump",
        "pump": "pump"
}
generator.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __on_off__ [flag]: Availability of the generator (system_on_off).
- __state__ [flag]: Operation: off (0), heating (1), cooling (-1).
- __Q__ [W]: Heat given to the water, positive heating, negative cooling.
- __F_load__ [frac]: Part load of the generator: load given divided by the capacity of all its units.
- __units_on__ [-]: Number of units giving heat or cold.
- __power__ [W]: Electric power of the equipment (for a Boiler, its auxiliary power).
- __fuel_power__ [W]: Fuel power on the lower heating value (Boiler; 0 for a Chiller_heat_pump).
- __efficiency__ [frac]: EER (cooling) or COP (heating) of a Chiller_heat_pump, efficiency on the LHV of a Boiler; with several units, heat given divided by the power (fuel power for a boiler) of all of them.
- __water_flow__ [dm³/s]: Water flow through the generator.
- __T_wi__ [°C]: Inlet (return) water temperature.
- __T_wo__ [°C]: Outlet (supply) water temperature.
- __pump_power__ [W]: Electric power of its pump.

### HVAC_water_system

Component for the simulation of a water plant that supplies chilled and/or hot water to one or more coils (used by the air side HVAC systems, `HVAC_SZW_system` and `HVAC_MZW_system`) from its generators ("HVAC_water_generator").

The coils of the air systems connected to it (parameters `water_source`, `cooling_water_system`, `heating_water_system` and, for the reheat coils of `HVAC_MZW_system`, `reheat_water_source` and `reheat_water_system`) take from it their inlet water temperature and add their load and water flow to it in each iteration. They can also hang from an `HVAC_water_circuit` fed by the plant, which for the plant is one more coil.

The water of the plant (`total_water_volume`) is considered as one volume at one temperature: the heat of the generators, the coils, the process load, the losses and the pumps changes it. In heating only the generators able to heat run (boilers and heat pumps), in cooling only those able to cool, and they share the load with the `sequencing`: "PRIORITY" in the order of the `generators` list, the next one when the previous is at full load (e.g. a heat pump first and a boiler as backup), or "EQUAL_LOAD", all of them at the same part load.

**Without secondary pumps** (`pumps` empty, the default) the generators are in series with the coils, in parallel among them: the water flow is the sum of the water flows of the generators available (their `system_on_off`), each one moved by its own pump; a generator that is not available lets no water through.

**With secondary pumps** the plant has a header (a hydraulic decoupler, or a buffer tank) between the primary circuit of the generators and the secondary one of the coils:

- The secondary pumps move their nominal water flow to the coils (`secondary_flow`), and the pump of each generator its nominal water flow only while it runs (`primary_flow`): a backup boiler moves no water while it is not needed.
- Each generator tries to give the setpoint at its outlet.
- If the primary flow is larger than the secondary one, the rest goes back to the generators through the bypass (`bypass_flow` positive) and mixes with the return: the generators get warmer water in heating (colder in cooling), which lowers the efficiency of a condensing boiler.
- If it is smaller, part of the return goes to the supply (`bypass_flow` negative): the water to the coils is below the setpoint in heating (above it in cooling).

Changed in version 0.10: `generators` replaces `water_thermal_generator`; the pumps are those of the generators (`pump` of HVAC_water_generator) and, with a header, the secondary `pumps`; the water flow is the nominal one of the equipment (`design_water_flow` is gone). The variables have new names (`T_supply`, `T_return`, `T_generators_out`, `T_generators_in`, `Q_generators`...); the efficiency and part load of each generator are in its own variables.

#### Parameters
- **generators** [_component_list_, default = ["not_defined"], component type = HVAC_water_generator]: Generators of the loop, in order of priority.
- **sequencing** [_option_, default = "PRIORITY", options = ["PRIORITY", "EQUAL_LOAD"]]: How the generators, and the units of each generator, share the load.
- **pumps** [_component_list_, default = [], component type = Pump]: Secondary pumps, in parallel. With them the plant has a header (primary / secondary); without them (the default) the loop is moved by the pumps of the generators.
- **initial_water_temp** [_float_, unit = "°C", default = 20]: Water temperature used to initialize the loop at the first time step.
- **total_water_volume** [_float_, unit = "dm³", default = 1000, min = 0]: Total water volume of the loop, used to calculate its thermal inertia.
- **tank** [_component_, default = "not_defined", component type = Water_tank]: Storage tank (DHW tank, electric water heater, buffer tank). Its water is the water of the plant (its volume replaces `total_water_volume`, its losses are added to `Q_loss`) and the plant works as with a header: the generators heat the tank up to the heating setpoint, moving water only while they run, and the loads take the water of the tank (without secondary pumps, the flow they ask for: e.g. the mains pressure of a DHW demand). The thermostat starts the generators when the tank, without them, would be `dead_band` below the setpoint and keeps them on up to it.
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **heating_water_setpoint** [_math_exp_, unit = "°C", default = "45"]: Hot water outlet setpoint temperature at the generator when the system is heating. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **cooling_water_setpoint** [_math_exp_, unit = "°C", default = "7"]: Chilled water outlet setpoint temperature at the generator when the system is cooling. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If this value is 0, the system will be off, otherwise it will be on. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **pump_operation** [_option_, default = "ALLWAYS_ON", options = ["ALLWAYS_ON", "ON_LOAD"]]: If "ALLWAYS_ON" the pumps that move the water to the coils (those of the generators, or the secondary pumps with a header) run whenever the system is on. If "ON_LOAD" they only run when there is a heating or cooling load from the coils or the process load. Only with `flow_control` "CONSTANT".
- **flow_control** [_option_, default = "CONSTANT", options = ["CONSTANT", "VARIABLE"]]: "CONSTANT": the water moves at the design flow while the pumps run (three-way valves). "VARIABLE" (two-way valves): the flow is the one the coils, circuits and DHW demands ask for, between `minimum_flow` and the design flow; with no demand the water stands. Without a header the generators share that flow in proportion to their nominal flows and their pumps work at it (the `F_water` of their `power_expression`); with a header it is the secondary flow, the secondary pumps are staged (in the order of the list, as many as needed, sharing the flow in proportion to their nominal flows) and the primary is unchanged. An instantaneous boiler for DHW then sees only the water drawn, at the mains temperature.
- **minimum_flow** [_float_, unit = "frac", default = 0, min = 0, max = 1]: With `flow_control` "VARIABLE", lowest flow as a fraction of the design flow (of the generators, or of the secondary pumps with a header) while the system is on. A `Q_process` has no flow of its own: it needs a minimum flow above 0.
- **dhw_priority** [_boolean_, default = False]: DHW first: while the plant can heat, the DHW demands hanging from it and the DHW charging circuits (circuits with a tank and only DHW demands) get water at the heating setpoint, even if the water of the plant is colder, and take their heat first, up to the capacity of its generators in the time step; the other loads get the rest (their water is colder). It is the diverting valve of a combi boiler or of a boiler that charges a DHW tank. With enough capacity it changes nothing.
- **system_control** [_option_, default = "LOAD_CONTROL", options = ["LOAD_CONTROL", "SCHEDULE_CONTROL"]]: If "LOAD_CONTROL" the system switches automatically between heating and cooling depending on the sign of the load requested by the coils and the process load. If "SCHEDULE_CONTROL" the operating mode is set with the "system_mode" parameter, and any load of the opposite sign is not satisfied.
- **system_mode** [_math_exp_, unit = "-1/0/1", default = "1"]: Operating mode used only when "system_control" is "SCHEDULE_CONTROL": -1 for cooling, 0 for standby, 1 for heating. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **Q_loss** [_math_exp_, unit = "W", default = "0"]: Thermal losses (or gains, if negative) of the water loop to the environment.
- **convergence_DT** [_float_, unit = "°C", default = 0.01, min = 0.0]: Convergence tolerance for the water loop outlet temperature at the generator, used by the iterative solution process.
- **water_limits** [_float_list_, unit = "°C", default = [1, 99], min = 0, max = 100]: Minimum and maximum water temperatures allowed in the loop, used to limit the values of the reported temperature variables.
- **Q_process** [_math_exp_, unit = "W", default = "0"]: Additional heat load applied directly to the water loop (positive heats the water, negative cools it), independent of the coils connected to the system.

**Example:**
<pre><code class="python">
...

water_system = osm.components.HVAC_water_system("water_system", project)
param = {
        "generators": ["generator"],
        "heating_water_setpoint": "50",
        "cooling_water_setpoint": "7",
        "total_water_volume": 100,
        "pump_operation": "ON_LOAD",
        "system_control": "SCHEDULE_CONTROL",
        "input_variables": ["f = mode_schedule.values", "g = on_schedule.values"],
        "system_mode": "f",
        "system_on_off": "g"
}
water_system.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __on_off__ [flag]: Operation of the system: off (0), on (1).
- __mode__ [flag]: Operating mode of the system: cooling (-1), standby (0), heating (1).
- __T_supply__ [°C]: Water temperature to the coils (secondary supply).
- __T_return__ [°C]: Water temperature from the coils (secondary return).
- __T_generators_out__ [°C]: Water temperature at the outlet of the generators (mixed).
- __T_generators_in__ [°C]: Water temperature at the inlet of the generators.
- __T_mean__ [°C]: Mean water temperature of the plant (the variable `T_w` of the expression `Q_loss`).
- __primary_flow__ [dm³/s]: Water flow through the generators.
- __secondary_flow__ [dm³/s]: Water flow to the coils (the same as the primary one without a header).
- __bypass_flow__ [dm³/s]: Water flow through the header from the supply to the return (positive) or from the return to the supply (negative); 0 without a header.
- __coils_flow__ [dm³/s]: Sum of the water flows the coils report (design flow times their part load).
- __Q_generators__ [W]: Heat given to the water by the generators: positive heating, negative cooling.
- __Q_loads__ [W]: Load of everything connected to the system: coils of air systems, circuits and DHW demands; positive when they heat the water, negative when they cool it. Q_loads = Q_heating_coils + Q_cooling_coils + Q_dhw (except with SCHEDULE_CONTROL, which discards the loads of the other mode).
- __Q_heating_coils__ [W]: Load of the heating coils, of air systems directly or through circuits (negative).
- __Q_cooling_coils__ [W]: Load of the cooling coils (positive).
- __Q_dhw__ [W]: Load of the DHW demands (negative).
- __Q_process__ [W]: Additional process heat load applied to the water.
- __Q_loss__ [W]: Thermal losses of the water to the environment.
- __Q_pump__ [W]: Heat given to the water by all the pumps.
- __delta_U__ [W]: Rate of change of the internal energy of the water.
- __generators_power__ [W]: Electric power of the generators (heat pumps and chillers, auxiliary power of boilers).
- __generators_fuel_power__ [W]: Fuel power of the generators (boilers), on the lower heating value.
- __pumps_power__ [W]: Electric power of all the pumps (generators and secondary).
- __secondary_pumps_power__ [W]: Electric power of the secondary pumps.
- __electric_power__ [W]: Electric power of the plant: generators and pumps.
- __heating_water_setpoint__ [°C]: Heating water setpoint temperature.
- __cooling_water_setpoint__ [°C]: Cooling water setpoint temperature.

### HVAC_water_circuit

A secondary water circuit fed by an HVAC_water_system (the plant). The coils of the air systems (`HVAC_SZW_system`, `HVAC_MZW_system`) can hang from a circuit instead of from the plant: in their parameters `heating_water_system`, `cooling_water_system` and `reheat_water_system` they refer to the circuit. A plant can feed several circuits, each with its own pumps, its own availability and, with a mixing valve, its own supply temperature: e.g. the fan coils at 40 °C and the coils of an air handling unit at 60 °C from the same boiler.

Towards the coils the circuit offers what a plant offers: the inlet water temperature and the place to add their load. Towards the plant it is one more coil: it takes water from it and gives it back its load, that of its coils plus its losses, the heat of its pumps and, with a water volume, the change of the energy stored in its water. The mode, heating or cooling, is that of the plant.

The pumps of the circuit move their nominal water flow while it is on. The mixing valve mixes the water of the plant with the return of the circuit, so that the supply is never above `heating_supply_setpoint` nor below `cooling_supply_setpoint`; without them (the default, empty) the supply is the water of the plant. The water taken from the plant (`plant_flow`) is then the part of the flow of the circuit that the mixing needs.

#### Parameters
- **water_system** [_component_, default = "not_defined", component type = HVAC_water_system]: The plant that feeds the circuit.
- **pumps** [_component_list_, default = [], component type = Pump]: Pumps of the circuit, in parallel, at their nominal water flow.
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If 0 the circuit is off: its pumps stop and its coils get no heat or cold. It is also off while its plant is off.
- **pump_operation** [_option_, default = "ALLWAYS_ON", options = ["ALLWAYS_ON", "ON_LOAD"]]: If "ALLWAYS_ON" the pumps run whenever the circuit is on; if "ON_LOAD" only when its coils have a load. Only with `flow_control` "CONSTANT".
- **flow_control** [_option_, default = "CONSTANT", options = ["CONSTANT", "VARIABLE"]]: "CONSTANT": the design flow of its pumps while they run. "VARIABLE": the flow its coils ask for, between `minimum_flow` and the design flow, its pumps staged as the secondary pumps of a plant.
- **minimum_flow** [_float_, unit = "frac", default = 0, min = 0, max = 1]: With `flow_control` "VARIABLE", lowest flow as a fraction of the design flow while the circuit is on.
- **heating_supply_setpoint** [_math_exp_, unit = "°C", default = ""]: Maximum supply temperature (mixing valve). Empty: no limit.
- **cooling_supply_setpoint** [_math_exp_, unit = "°C", default = ""]: Minimum supply temperature (mixing valve). Empty: no limit.
- **Q_loss** [_math_exp_, unit = "W", default = "0"]: Heat losses (negative) or gains (positive) of the water of the circuit; may use `T_w`, its supply temperature, and `m_w`, its water flow.
- **water_volume** [_float_, unit = "dm³", default = 0, min = 0]: Water volume of the circuit: the plant also gives the heat to warm it up or cool it down.
- **tank** [_component_, default = "not_defined", component type = Water_tank]: With a tank the circuit is a charging circuit (e.g. the DHW tank of a boiler that also heats): its coils (DHW demands) take the water of the tank, at its temperature, even while the plant is off; its pumps charge the tank with water of the plant while the tank is below `tank_setpoint`, the plant can heat and its water is hotter, running the fraction of the time step the charge needs (the water goes back to the plant at the temperature of the tank). The mixing valve and `water_volume` do not apply. The thermostat starts the charge `dead_band` below the setpoint (see Water_tank); in a stratified tank the water of the plant charges the node of the coil (`backup_position`), where the thermostat is. If only DHW demands hang from the circuit, all its load to the plant (losses of the tank included) and its pumps count as DHW.
- **tank_setpoint** [_math_exp_, unit = "°C", default = "60"]: Charging setpoint of the tank.

**Example:**
<pre><code class="python">
...

floor_circuit = osm.components.HVAC_water_circuit("floor_circuit", project)
param = {
        "water_system": "hot_water",
        "pumps": ["floor_pump"],
        "heating_supply_setpoint": "35",
        "water_volume": 300
}
floor_circuit.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __on_off__ [flag]: Availability of the circuit (system_on_off).
- __T_plant__ [°C]: Temperature of the water from the plant.
- __T_supply__ [°C]: Supply water temperature of the circuit, to its coils.
- __T_return__ [°C]: Return water temperature of the circuit.
- __water_flow__ [dm³/s]: Water flow moved by its pumps.
- __plant_flow__ [dm³/s]: Water flow taken from the plant.
- __mixing_flow__ [dm³/s]: Water flow of the return mixed into the supply by the mixing valve.
- __coils_flow__ [dm³/s]: Sum of the water flows the coils report.
- __Q_loads__ [W]: Load of its coils and DHW demands, positive when they heat the water, negative when they cool it: Q_loads = Q_heating_coils + Q_cooling_coils + Q_dhw.
- __Q_heating_coils__, __Q_cooling_coils__ [W]: Load of its heating coils (negative) and of its cooling coils (positive).
- __Q_dhw__ [W]: Load of its DHW demands (negative).
- __Q_loss__ [W]: Heat losses (negative) or gains of the circuit.
- __Q_pump__ [W]: Heat given to the water by its pumps.
- __delta_U__ [W]: Rate of change of the energy stored in its water.
- __Q_plant__ [W]: Load given to the plant: Q_loads + Q_loss + Q_pump - delta_U.
- __pumps_power__ [W]: Electric power of its pumps.

### Solar_collector

Field of solar thermal collectors, with the data of its EN ISO 9806 test (on the aperture area). Equipment data, like a Boiler: an `HVAC_water_generator` uses it, in a plant with a tank (`Water_tank`). The useful heat follows the quasi-steady model of EN ISO 9806:

Q = A · [η0 · (K_b · G_b + K_d · G_d) − a1 · (T_m − T_a) − a2 · (T_m − T_a)²]

G_b and G_d are the beam and diffuse irradiance on the collector plane, from the weather file (the diffuse with the `tilted_diffuse_model` of the File_met, plus the radiation reflected by the ground with the `albedo` of the project); K_b = 1 − b0 · (1/cos θ − 1) is the incidence angle modifier of the beam (θ, angle of incidence) and K_d that of the diffuse; T_a is the outdoor air temperature and T_m the mean temperature of the fluid in the collector: with the water of the tank entering at T_in, the flow m of the loop and a heat exchanger of effectiveness ε between the loop and the tank, T_m = T_in + Q / (m·c) · (1/ε − 1/2). The collector gives heat (its pump runs) while Q > 0 and the tank is below `max_temperature`. Shadows on the collectors are not considered yet.

#### Parameters

- **area** [_float_, unit = "m²", default = 2]: Aperture area of the field.
- **eta_0** [_float_, unit = "frac", default = 0.75]: Peak efficiency η0 (zero loss efficiency).
- **a1** [_float_, unit = "W/(m²·K)", default = 3.5]: Heat loss coefficient.
- **a2** [_float_, unit = "W/(m²·K²)", default = 0.015]: Temperature dependence of the heat loss coefficient.
- **b0** [_float_, default = 0.15]: Incidence angle modifier constant of the beam irradiance.
- **K_diffuse** [_float_, unit = "frac", default = 0.9]: Incidence angle modifier of the diffuse irradiance.
- **tilt** [_float_, unit = "°", default = 45, min = 0, max = 90]: Tilt of the collectors from the horizontal.
- **azimuth** [_float_, unit = "°", default = 0, min = -180, max = 180]: Orientation of the collectors: 0 south, negative to the east, positive to the west (as the solar azimuth of the File_met).
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 0.04]: Flow of the solar loop (typically 0.02 dm³/s per m², "low flow" installations about half).
- **exchanger_effectiveness** [_float_, unit = "frac", default = 1, min = 0.01, max = 1]: Effectiveness of the heat exchanger between the collector loop and the tank (1: no exchanger).
- **max_temperature** [_float_, unit = "°C", default = 90]: Maximum temperature of the tank: the collectors do not heat it above it.

#### Variables

- **irradiance** (W/m²): Total irradiance on the collector plane.
- **effective_irradiance** (W/m²): With the incidence angle modifiers, K_b · G_b + K_d · G_d.

The heat given, its efficiency (Q / (A · G)) and the power of the pump are variables of the generator (`Q`, `efficiency`, `pump_power`).

The heat of the collectors is final energy of the carrier **SOLAR_THERMAL** (service DHW or HEATING, as the rest of the heat of the plant). It is renewable energy produced on site, with the factors of the energy taken by heat pumps from the environment (1 / 0 / 0), and not counted in the totals of final energy.

**Example** (2 m² of collectors and a 150 l solar tank that preheats the DHW; the backup, in series, is the `water_system` of the DHW demand):
<pre><code class="python">
...

pro.new_component("Solar_collector", "collector").set_parameters({
    "area": 2, "eta_0": 0.75, "a1": 3.5, "a2": 0.015, "tilt": 45, "azimuth": 0,
    "nominal_water_flow": 0.04})
pro.new_component("Pump", "solar_pump").set_parameters({"nominal_water_flow": 0.04, "nominal_power": 30})
pro.new_component("HVAC_water_generator", "solar_gen").set_parameters({
    "equipment": "collector", "pump": "solar_pump"})
pro.new_component("Water_tank", "solar_tank").set_parameters({"volume": 150, "UA": 1.2})
pro.new_component("HVAC_water_system", "solar_plant").set_parameters({
    "generators": ["solar_gen"], "tank": "solar_tank"})
pro.new_component("DHW_demand", "dhw").set_parameters({
    "water_system": "boiler_plant", "preheat_system": "solar_plant",
    "input_variables": ["f = profile.values"], "volume_flow": "120 * f"})
</code></pre>

### Water_tank

Water storage tank: a DHW tank, an electric water heater or a buffer tank. Equipment data, like a Boiler: it is used by the `HVAC_water_system` or the `HVAC_water_circuit` that refers to it in its `tank` parameter, whose water is then the water of the tank. Its heat losses are UA·(T − T_ambient).

By default the tank is fully mixed (one temperature). With `number_of_nodes` > 1 it is **stratified** (in a plant or in a charging circuit): N layers of the same volume, node 1 at the top and node N at the bottom. Each time step:

1. the water drawn by the loads leaves at the top and the same flow comes back at the bottom (mains water for a DHW demand), pushing the layers up;
2. each node loses UA/N·(T_node − T_ambient);
3. the solar collectors heat the bottom node, taking its water (the coldest: they work better);
4. the other generators heat the node of the backup heater (`backup_position`), where its thermostat is, up to the setpoint of the plant (with the `dead_band`), as much as their capacity gives; in a charging circuit, the water of the plant heats that node (the coil of the tank) up to `tank_setpoint`, the pump running the fraction of the step needed;
5. heated water rises: a layer warmer than the one above mixes with it.

The water to the loads is the mean temperature of the water leaving the top in the time step. With the backup in the middle of the tank, the bottom stays cold for the collectors, which is why a single tank with solar and backup needs the stratification (with one node the backup keeps the whole tank hot and the solar fraction falls: 0.56 instead of 0.75 in the example below).

#### Parameters

- **volume** [_float_, unit = "dm³", default = 150]: Water volume.
- **UA** [_float_, unit = "W/K", default = 1.5, min = 0]: Heat loss coefficient. From the standing loss of the ErP label, S in W (measured with 45 K between the water and the room): UA = S / 45; from a standing loss Q in kWh/24h at 45 K (EN 12897): UA = Q · 1000 / (24 · 45). E.g. S = 60 W → UA = 1.33 W/K; Q = 1.5 kWh/24h → UA = 1.39 W/K.
- **dead_band** [_float_, unit = "K", default = 0, min = 0]: Dead band of the thermostat: the heating starts when the water, without it, would be this much below the setpoint, and goes on up to the setpoint. With 0 the tank is held at the setpoint.
- **input_variables** [_variable_list_, default = []]: Variables of other components used in the expression.
- **ambient_temperature** [_math_exp_, unit = "°C", default = "20"]: Temperature of the room the tank is in, e.g. that of a space (`T = space.temperature`) or the outdoor air.
- **number_of_nodes** [_int_, default = 1, min = 1, max = 50]: Number of layers of a stratified tank (1: fully mixed), in a plant or in a charging circuit. 4 to 10 nodes are usual; the results change little above 6.
- **backup_position** [_float_, unit = "frac", default = 0.5]: Height of the backup heater and its thermostat in a stratified tank, as a fraction of the height from the bottom (0.5: in the middle): only the water above it is kept at the setpoint.

#### Variables

- **temperature** (°C): Temperature of the water (the mean one in a stratified tank).
- **T_node_1** ... **T_node_N** (°C): Temperature of each node of a stratified tank, from the top.
- **T_ambient** (°C): Temperature of the room.
- **Q_loss** (W): Heat lost by the tank (positive).

**Example** (electric water heater of 100 l):
<pre><code class="python">
...

pro.new_component("Boiler", "resistance").set_parameters({
    "fuel": "ELECTRICITY", "nominal_heating_capacity": 1500,
    "nominal_efficiency": 1, "nominal_water_flow": 0.05})
pro.new_component("HVAC_water_generator", "heater_gen").set_parameters({"equipment": "resistance"})
pro.new_component("Water_tank", "tank").set_parameters({"volume": 100, "UA": 1.2, "dead_band": 5})
pro.new_component("HVAC_water_system", "heater").set_parameters({
    "generators": ["heater_gen"], "tank": "tank", "heating_water_setpoint": "60"})
# and a DHW_demand with "water_system": "heater"
</code></pre>

**Example** (one 200 l stratified tank with solar collectors and an electric heater in the middle):
<pre><code class="python">
pro.new_component("Water_tank", "tank").set_parameters({
    "volume": 200, "UA": 1.5, "number_of_nodes": 6, "backup_position": 0.5, "dead_band": 5})
pro.new_component("HVAC_water_system", "plant").set_parameters({
    "generators": ["solar_gen", "heater_gen"], "tank": "tank", "heating_water_setpoint": "60"})
# Sevilla, 2 m² of collectors, 120 l/day: solar fraction 0.75 (0.56 with one node)
</code></pre>

### DHW_demand

Demand of domestic hot water (DHW) served by a water plant or circuit. The demand is the instantaneous use of hot water (l/h) at a use temperature (60 °C by default, as the DB-HE gives the volumes), both expressions: the volume follows a schedule (for dwellings, the hourly profile of the DB-HE), a data file (`File_data`, e.g. measured uses) or anything else. Each time step it takes from its plant or circuit the heat to warm that water from the mains temperature, plus the distribution losses: the plant sees it as one more coil that takes water at the supply temperature and gives it back at the mains temperature (the water drawn is replaced by mains water). The load is DHW for the energy indicators: the plant splits the energy of its generators and pumps between HEATING and DHW by the heat delivered to each kind of load.

Water from the plant hotter than the use temperature is mixed by the user with mains water: the whole demand is met, with less water from the plant. Water colder than the use temperature is used as it comes: only the heat from the mains temperature to the supply temperature is met, the rest is unmet (`Q_unmet`) and the time step is flagged (`low_temperature`). A plant or circuit that is off or cannot heat (e.g. a two-pipe plant cooling) meets nothing.

#### Parameters

- **water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Plant or circuit that gives the hot water.
- **preheat_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Preheating by another system: the water drawn enters it (mains water replaces it) and leaves at its temperature; it gives the heat up to that temperature (all the demand, mixed with mains water, if hotter than the use temperature) and the `water_system` (the backup) heats the rest from there. For installations whose preheating and backup are separate systems, e.g. a central solar plant of a block of flats preheating the water of every flat, each with its own boiler, or two tanks in series. A solar tank with a boiler after it is one plant with the boiler in series (`connection` "SERIES" of its generator).
- **input_variables** [_variable_list_, default = []]: Variables of other components used in the expressions.
- **volume_flow** [_math_exp_, unit = "l/h", default = "0"]: Hot water used, at the use temperature (negative values count as 0). Usually a daily volume times a schedule, e.g. `"120 * f"` with `f` the hourly profile below.
- **use_temperature** [_math_exp_, unit = "°C", default = "60"]: Temperature of the water used. It can use `T_month` (as below) and the input variables.
- **mains_monthly_temperatures** [_float_list_, unit = "°C", default = Sevilla, DB-HE Anejo G]: Mains water temperature of each month: [11, 11, 13, 14, 16, 19, 21, 21, 20, 16, 13, 11].
- **mains_temperature** [_math_exp_, unit = "°C", default = "T_month"]: Mains water temperature; `T_month` is the value of the month from the previous parameter.
- **distribution_losses** [_float_, unit = "frac", default = 0]: Losses of the distribution network without recirculation, as a fraction of the demand.
- **solar_fraction** [_math_exp_, unit = "frac", default = "0"]: Part of the demand met by a solar system that is not simulated (e.g. the solar contribution of a project of the CTE, which can change with the month: `"[0.33, 0.5, 0.69, 0.89, 1, 1, 1, 1, 1, 0.73, 0.38, 0.28][month - 1]"`); besides the `input_variables`, the expression can use `month` (1-12). That part does not reach the preheat system nor the water system; it is reported as SOLAR_THERMAL energy for DHW (`Energy_indicators`) and is renewable in the HE4 of `CTE_compliance`.

#### Variables

- **volume_flow** (l/h), **T_use** (°C): Hot water used and its temperature.
- **T_mains** (°C), **T_supply** (°C): Mains water temperature and supply temperature of the plant or circuit.
- **T_preheat** (°C), **Q_preheat** (W): Temperature of the preheat system and heat it gives (mains temperature and 0 without one).
- **Q_solar** (W): Part of the demand met by the `solar_fraction` (included in `Q_supplied`).
- **water_flow** (dm³/s): Water taken from the plant, at its supply temperature.
- **Q_demand** (W): Heat of the demand, with the distribution losses.
- **Q_supplied** (W), **Q_unmet** (W): Heat given by the plant and heat not met.
- **low_temperature** (flag): 1 when the plant heats but its water is colder than the use temperature (demand partly unmet).

The plants and circuits store the load of their DHW demands in the variable **Q_dhw** (W), part of their **Q_loads**.

**Example:**
<pre><code class="python">
...

from opensimula.cte import dhw_profile_schedules

# Day, week and year schedules with the hourly profile of dwellings (DB-HE Anejo D table c)
for c in dhw_profile_schedules("dhw_profile"):
    pro.new_component(c.pop("type"), c.pop("name")).set_parameters(c)
pro.new_component("DHW_demand", "dhw").set_parameters({
    "water_system": "boiler_plant",
    "input_variables": ["f = dhw_profile.values"],
    "volume_flow": "120 * f",  # 120 l/day at 60 °C
    "mains_monthly_temperatures": [8, 8, 10, 12, 14, 17, 20, 19, 17, 13, 10, 8],
})
</code></pre>

**Hourly profile of dwellings.** The DB-HE (Anejo D, table c) gives the share of the daily DHW demand used in each hour, the same every day:

| Hour | % | Hour | % | Hour | % | Hour | % |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 6 | 3 | 12 | 5 | 18 | 5 |
| 1 | 0 | 7 | 10 | 13 | 5 | 19 | 7 |
| 2 | 0 | 8 | 7 | 14 | 4 | 20 | 6 |
| 3 | 0 | 9 | 7 | 15 | 3 | 21 | 6 |
| 4 | 0 | 10 | 6 | 16 | 4 | 22 | 5 |
| 5 | 1 | 11 | 6 | 17 | 4 | 23 | 5 |

`opensimula.cte.dhw_profile_schedules(name)` returns it as three components (a Day_schedule, a Week_schedule and the Year_schedule `name`, as dicts) whose variable `values` is the fraction of the daily volume of each hour. The DB-HE gives no profile for other uses: there the schedule is the user's.

### Radiator

Radiator, with the data of its EN 442 test. Equipment data, like a Water_coil: an `HVAC_radiator_system` uses it. Its heat output follows the characteristic equation of EN 442:

Q = Q_nom · (ΔT_lm / ΔT_lm,nom)^n

with ΔT_lm the logarithmic mean temperature difference between the water, entering at T_wi and leaving at T_wo, and the air of the room T_a: ΔT_lm = (T_wi − T_wo) / ln((T_wi − T_a) / (T_wo − T_a)); ΔT_lm,nom is that of the nominal conditions (75 / 65 / 20 °C: 49.83 K). For a water flow m the outlet temperature is the one at which the heat given by the water, ρ·c·m·(T_wi − T_wo), is the heat to the room. So the output falls with the temperature of the water: a radiator of 1000 W at 75 / 65 / 20 °C gives about 465 W with water at 50 °C and its nominal flow.

#### Parameters

- **nominal_heat_output** [_float_, unit = "W", default = 1000, min = 0]: Heat output at the nominal conditions.
- **exponent** [_float_, default = 1.3, min = 0.5, max = 2]: Exponent n of the characteristic equation (about 1.3 for panel radiators, 1.25-1.35 for most).
- **nominal_conditions** [_float_list_, unit = "°C", default = [75, 65, 20]]: Water inlet, water outlet and air temperatures of the nominal heat output.
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 0, min = 0]: Water flow of one radiator with the valve fully open. 0: the flow of the nominal conditions (nominal heat output with the temperature drop of the nominal conditions).
- **radiant_fraction** [_float_, unit = "frac", default = 0.3, min = 0, max = 1]: Part of the heat given by radiation to the surfaces of the room (about 0.2-0.4 for panel radiators, less for convectors); the rest goes to the air.

### HVAC_radiator_system

![HVAC_radiator_system](img/HVAC_radiator_system.png)

Radiators of a zone (`Space` or `Load_space`) fed by a water plant or circuit; heating only. The radiators, `number_of_units` of the `radiator` equipment, take water from the water system at its supply temperature and give it back colder: for the plant they are one more coil (`Q_heating_coils`), and the energy is reported by its generators.

With `control` "THERMOSTATIC" a thermostatic valve (or a zone thermostat) adjusts the water flow to hold the heating setpoint of the zone: the radiators give the heat the zone needs, up to the heat they give with their nominal flow and the water they get (then the zone stays below the setpoint). With less flow the water leaves them colder. With "NONE" the valve is fully open and the radiators give all they can.

The `radiant_fraction` of the heat of the radiator goes by radiation to the surfaces of the zone: it is distributed over them by area, or among floor, ceiling and walls with `radiant_distribution` (and by area within each group), reflected and absorbed with the long-wave radiosity of the building, and the surfaces give part of it to the air in the same time step and store the rest (in the office of the examples about 36 %). In a `Load_space` it goes to its thermal mass node. The rest of the heat goes to the air. So, to hold the same air temperature, radiators with a larger radiant part give somewhat more heat (part of what warms the surfaces is lost through the envelope).

For the zone the radiators are an uncontrolled system: the zone may have another system that controls it, e.g. one that only cools.

#### Parameters

- **space** [_component_, default = "not_defined", component type = Space or Load_space]: Zone heated by the radiators.
- **radiator** [_component_, default = "not_defined", component type = Radiator]: Radiator equipment.
- **number_of_units** [_int_, default = 1, min = 1]: Number of radiators of the zone (identical).
- **water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Plant or circuit that gives the hot water.
- **input_variables** [_variable_list_, default = []]: Variables of other components used in the expressions.
- **heating_setpoint** [_math_exp_, unit = "°C", default = "20"]: Heating setpoint of the zone.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If 0 the radiators are off (their valves closed).
- **control** [_option_, default = "THERMOSTATIC", options = ["THERMOSTATIC", "NONE"]]: "THERMOSTATIC": the water flow is adjusted to hold the heating setpoint. "NONE": the valve is fully open.
- **radiant_distribution** [_float_list_, unit = "frac", default = []]: Fractions of the radiant heat to the floor, ceiling and walls of a Space, e.g. [0.3, 0.2, 0.5]; within each group by area. [] (default): over all the surfaces by area, as the radiant internal gains.

#### Variables

- **on_off** (flag): Availability of the radiators.
- **state** (flag): 1 while they give heat, 0 otherwise.
- **heating_setpoint** (°C): Heating setpoint of the zone.
- **Q** (W): Heat given to the zone.
- **Q_radiant** (W): Part of Q given by radiation to the surfaces (or thermal mass) of the zone.
- **F_load** (frac): Heat over the heat the radiators can give in that time step.
- **water_flow** (dm³/s): Water flow through the radiators.
- **T_wi** (°C), **T_wo** (°C): Water inlet (supply of the water system) and outlet temperatures.

**Example** (two radiators of 2000 W in an office, from a boiler plant):
<pre><code class="python">
...

pro.new_component("Radiator", "panel").set_parameters({"nominal_heat_output": 2000, "exponent": 1.3})
pro.new_component("HVAC_radiator_system", "radiators").set_parameters({
    "space": "office", "radiator": "panel", "number_of_units": 2,
    "water_system": "boiler_plant", "heating_setpoint": "20"})
</code></pre>

**Ceiling and wall radiant panels** (heating) are modelled as radiators with their own data: the nominal conditions and exponent of their test (EN 14037: exponents about 1.1), a large radiant fraction, and a distribution of the radiation that leaves out the surface they are on. E.g. four ceiling panels that radiate to the floor and walls:
<pre><code class="python">
...

pro.new_component("Radiator", "ceiling_panel").set_parameters({
    "nominal_heat_output": 1200, "exponent": 1.1, "nominal_conditions": [55, 45, 20],
    "radiant_fraction": 0.7})
pro.new_component("HVAC_radiator_system", "panels").set_parameters({
    "space": "office", "radiator": "ceiling_panel", "number_of_units": 4,
    "water_system": "boiler_plant", "radiant_distribution": [0.5, 0, 0.5]})
</code></pre>

### HVAC_radiant_floor_system

![HVAC_radiant_floor_system](img/HVAC_radiant_floor_system.png)

Radiant floor (or ceiling) of a `Space` (with `multiplier` 1) fed by a water plant or circuit; heating only. The pipes are in the heat source plane of the construction of its `surfaces` (`source_layer` of the Construction): the transfer functions of the construction give, in each time step, the heat that goes from the plane to each side and the temperature of the plane, so the floor stores heat and gives it to the room with its own delay. For the plant it is one more coil (`Q_heating_coils`), and the energy is reported by its generators.

The water gives the source plane, with the effectiveness of the pipes,

Q = ε·ρ·c·m·(T_wi − T_plane),  ε = 1 − exp(−UA / (ρ·c·m)),

with UA = area / R_t and R_t (m²K/W per m² of floor) the resistances between the water and the plane of the thermal resistance method of EN ISO 11855: the convection of the water inside the pipes (laminar, Nu = 4.36, or turbulent, Gnielinski, with the flow of each circuit), the wall of the pipe, T·ln(d / d_i) / (2π·λ_pipe), and the layer around the pipes, T·ln(T / (π·d)) / (2π·λ), with T the pipe spacing, d and d_i the outer and inner diameters and λ the conductivity of the layer just before the source plane (that of `source_layer`). The water leaves at T_wo = T_wi − Q / (ρ·c·m), between T_wi and the temperature of the plane. With several surfaces the flow is shared by area and the heat is the same per m² in all of them.

The surfaces can be exterior, underground or interior (both sides in the building: a slab between two zones heats the zone above and, through its insulation, a little the one below). Usually the pipes are in the screed: split the screed in two layers and put `source_layer` after the first one, counting from side 0. Mind the side 0 of the surface: for a floor of the zone (`altitude` −90) side 1 is the room, so the layers go from below (insulation, screed) to the room (tiles); for an interior slab defined as the ceiling of the zone below, side 0 is that zone and side 1 the zone above.

A zone thermostat opens the valve in proportion to the air temperature (`control` "PROPORTIONAL"): fully open at heating_setpoint − throttling_range / 2 and closed at heating_setpoint + throttling_range / 2. With "NONE" the valve is always open. The water flow is the valve opening times `nominal_water_flow`. Lower the supply temperature of the plant (35-45 °C), or feed the floor from an `HVAC_water_circuit` with a mixing valve.

For the zone it is an uncontrolled system, like the radiators: the zone may have another system that controls it, e.g. one that only cools.

#### Parameters

- **space** [_component_, default = "not_defined", component type = Space]: Zone heated by the floor (that of the thermostat).
- **surfaces** [_component_list_, default = [], component type = Building_surface]: Surfaces with the pipes; their constructions must have `source_layer`.
- **water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Plant or circuit that gives the hot water.
- **nominal_water_flow** [_float_, unit = "dm³/s", default = 0.1, min = 0]: Water flow of all the circuits with the valve fully open (EN 1264 designs: a drop of 5-10 K at the design heat).
- **number_of_circuits** [_int_, default = 1, min = 1]: Number of circuits that share the flow (for the convection of the water in the pipes).
- **pipe_spacing** [_float_, unit = "m", default = 0.15, min = 0.01]: Distance between the pipes, T.
- **pipe_diameter** [_float_, unit = "m", default = 0.016, min = 0.001]: Outer diameter of the pipes.
- **pipe_wall_thickness** [_float_, unit = "m", default = 0.002, min = 0]: Thickness of the wall of the pipes.
- **pipe_conductivity** [_float_, unit = "W/(m·K)", default = 0.35, min = 0.001]: Conductivity of the pipes (PE-X about 0.35).
- **input_variables** [_variable_list_, default = []]: Variables of other components used in the expressions.
- **heating_setpoint** [_math_exp_, unit = "°C", default = "20"]: Heating setpoint of the zone.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If 0 the floor is off (its valve closed).
- **control** [_option_, default = "PROPORTIONAL", options = ["PROPORTIONAL", "NONE"]]: "PROPORTIONAL": a zone thermostat opens the valve in proportion to the air temperature within the throttling range. "NONE": the valve is always open.
- **throttling_range** [_float_, unit = "K", default = 2, min = 0.01]: Range of air temperatures, centred on the heating setpoint, from the valve fully open to closed.

#### Variables

- **on_off** (flag): Availability of the floor.
- **state** (flag): 1 while it gives heat, 0 otherwise.
- **heating_setpoint** (°C): Heating setpoint of the zone.
- **Q** (W): Heat of the water to the source planes (it reaches the zones through the surfaces, with the delay of the floor).
- **q_source** (W/m²): Q per m² of the surfaces.
- **T_source** (°C): Temperature of the source plane (mean by area).
- **valve** (frac): Opening of the valve.
- **water_flow** (dm³/s): Water flow through the pipes.
- **T_wi** (°C), **T_wo** (°C): Water inlet (supply of the water system) and outlet temperatures.

**Example** (radiant floor in the floor of an office, from a plant at 40 °C):
<pre><code class="python">
...

pro.new_component("Construction", "radiant_floor").set_parameters({
    "materials": ["insulation", "screed", "screed", "tile"],
    "thicknesses": [0.05, 0.03, 0.03, 0.01],
    "source_layer": 2})  # the pipes 4 cm under the floor surface
...
pro.new_component("HVAC_radiant_floor_system", "floor_heating").set_parameters({
    "space": "office", "surfaces": ["office_floor"], "water_system": "boiler_plant",
    "nominal_water_flow": 0.15, "heating_setpoint": "20"})
</code></pre>
