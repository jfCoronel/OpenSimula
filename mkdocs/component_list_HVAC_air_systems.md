## Component List for air side HVAC system definition
### HVAC_perfect_system

Component for the perfect conditioning of a space. With this component we can obtain the heating and cooling loads (sensible and latent).

#### Parameters
- **spaces** [_component_, default = "not_defined", component type = Space or Load_space]: Reference to the "Space" or "Load_space" component to be controlled by this system.
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **outdoor_air_flow** [_math_exp_, unit = "m³/s", default = "0"]: Outside air flow rate (ventilation) supplied to the space. This flow rate is only entered if the system is in operation. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **heating_setpoint** [_math_exp_, unit = "°C", default = "20"]: Space heating setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **cooling_setpoint** [_math_exp_, unit = "°C", default = "25"]: Space Cooling setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **humidifying_setpoint** [_math_exp_, unit = "%", default = "0"]: Space relative humidity setpoint for humidification. If the relative humidity of the space is below this value, latent heat is added to maintain the relative humidity. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **dehumidifying_setpoint** [_math_exp_, unit = "%", default = "100"]: Space relative humidity setpoint for dehumidification. If the relative humidity of the space is higher this value, latent heat is removed to maintain the relative humidity. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If this value is 0, the system will be off, otherwise it will be on. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.

The load supplied by the system is that required to maintain the space within the specified temperature and humidity set points, including ventilation if present.

**Example:**
<pre><code class="python">
...

system = osm.components.HVAC_perfect_system("system",project)
param = {
        "spaces": "spaces_1",
        "outdoor_air_flow": "0.1",
        "heating_setpoint": "20",
        "cooling_setpoint": "27",
        "humidifying_setpoint": "30",
        "dehumidifying_setpoint": "70",
        "input_variables":["f = HVAC_schedule.values"],
        "system_on_off": "f"
}
system.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __Q_sensible__ [W]: Sensible heat supplied by the system, positive for heating and negative for cooling.
- __Q_latent__ [W]: Latent heat supplied by the system, positive for humidification, negative for dehumidification.
- __Q_total__ [W]: Total heat supplied by the system, sum of latent and sensible.
- __outdoor_air_flow__ [m³/s]: Outside air flow rate (ventilation) supplied to the space.
- __heating_setpoint__ [°C]: Heating setpoint temperature.
- __cooling_setpoint__ [°C]: Cooling setpoint temperature.
- __humidifying_setpoint__ [%]: Low relative humidity setpoint.
- __dehumidifying_setpoint__ [%]: High relative humidity setpoint.
- __state__ [flag]: Operation of the system: off (0), heating (1), colling (-1), venting (3).

### DX_unit

Component to define a direct expansion air conditioning equipment. It can be used to define compact or split 1x1 units. 

This equipment can be used for one or more HVAC systems.

#### Parameters
- **nominal_air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Nominal inlet air flow.
- **nominal_total_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Total cooling gross capacity at nominal cooling conditions.
- **nominal_sensible_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Sensible cooling gross capacity at nominal cooling conditions.
- **nominal_cooling_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the equipment at nominal cooling conditions. It must include all the consumptions: compressor, external fan, etc. except the power specified in “indoor_fan_power”.
- **indoor_fan_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the indoor fan, this power will be added as heat to the air stream.
- **nominal_cooling_conditions** [_float-list_, unit = "ºC", default = [27, 19, 35]]: Nominal cooling conditions, in order: indoor dry bulb temperature, indoor wet bulb temperature, outdoor dry bulb temperature.
- **total_cooling_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the total cooling capacity of the equipment in conditions different from the nominal ones. 
- **sensible_cooling_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the sensible cooling capacity of the equipment in conditions different from the nominal ones.
- **cooling_power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electric power consumption at cooling full load operation of the equipment in conditions different from the nominal ones.
- **EER_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the EER, defined as cooling total load supplied by de equipment divided by de electric power consumption, of the equipment in conditions different from the nominal ones. This expression should reflect the partial load behavior of the equipment.
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heating capacity at nominal heating conditions.
- **nominal_heating_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the equipment at nominal heating conditions. It must include all the consumptions: compressor, external fan, etc, except the power specified in “no_load_power”.
- **nominal_heating_conditions** [_float-list_, unit = "ºC", default = [20, 7, 6]]: Nominal heating conditions, in order: indoor dry bulb temperature, outdoor dry bulb temperature, outdoor wet bulb temperature.
- **heating_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the heating capacity of the equipment in conditions different from the nominal ones. 
- **heating_power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electric power consumption at heating full load operation of the equipment in conditions different from the nominal ones.
- **COP_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the COP, defined as heating load supplied by de equipment divided by de electric power consumption, of the equipment in conditions different from the nominal ones. This expression should reflect the partial load behavior of the equipment.
- **indoor_fan_operation** [_option_, default = "CONTINUOUS", options = ["CONTINUOUS","CYCLING"]]: If the value is “CONTINUOUS” the fan will always run, consuming electrical energy and adding heat to the air stream, even when there is no load. If we specify “CYCLING” the fan will run a fraction of time equal to the partial load at which the equipment operates, therefore, when there is no load there will be no consumption of the fan.
- **dry_coil_model** [_option_, default = "SENSIBLE", options = ["SENSIBLE","TOTAL","ADP"]]: When calculating the total and sensible capacity of the equipment under non-nominal conditions, it is possible that the total capacity is lower than the sensible capacity. In such a case it will be assumed that the coil does not dehumidify and that the total capacity is equal to the sensible capacity. We will use for both values the value of the sensible if the chosen option is “SENSIBLE” and the total if the chosen option is “TOTAL”. With the option “ADP” the apparatus dew point / bypass factor model is used instead: the bypass factor is obtained from the nominal total and sensible capacities and air flow (BF = exp(-A_0/m), with m the air mass flow), and the coil is dry when the humidity ratio of the apparatus dew point is not lower than the inlet one; the capacity of a dry coil is then the total capacity at the inlet wet bulb temperature where the coil starts to be wet, and a wet coil cannot remove more latent heat than the ADP model allows (sensible capacity = max(sensible expression, total capacity × SHR of the ADP model)). This avoids the extrapolation of the capacity expressions below the catalogue wet bulb temperatures to find the dry coil conditions.
- **power_dry_coil_correction** [_boolean_, default = True]: When the total and sensible power are equal, dry coil, the power expression may be incorrect. If this parameter is activated the simulation will look for the wet bulb temperature that makes the total and sensible capacities equal (with "dry_coil_model" = "ADP", the wet bulb temperature where the coil starts to be wet) and use that temperature in the expression that corrects the cooling power.
- **expression_max_values** [_float-list_, unit = "-", default = [60,30,60,30,1.5,1]]: Maximum values allowed in the mathematical expressions. The order is [ _T_idb_ [ºC] , _T_iwb_ [ºC] ,_T_odb_ [ºC], _T_owb_ [ºC], _F_air_ [frac], _F_load_ [frac] ]. If any variable exceeds these values, the maximum value is taken.
- **expression_min_values** [_float-list_, unit = "-", default = [0,0,-30,-30,0,0]]: Minimum values allowed in the mathematical expressions. The order is [ _T_idb_ [ºC] , _T_iwb_ [ºC] ,_T_odb_ [ºC], _T_owb_ [ºC], _F_air_ [frac], _F_load_ [frac] ]. If any variable is lower than these values, the minimum value is taken.

All mathematical expressions can include the following independent variables.

- _T_idb_ [ºC]: Indoor dry bulb temperature, at the coil inlet of the indoor unit.
- _T_iwb_ [ºC]: Indoor wet bulb temperature, at the coil inlet of the indoor unit.
- _T_odb_ [ºC]: Outdoor dry bulb temperature.
- _T_owb_ [ºC]: Outdoor wet bulb temperature.
- _F_air_ [frac]: Actual supply air flow divided by nominal supply air flow.

"EER_expression" and "COP_expression" may also include the variable _F_load_, 
which represents the partial load state of the equipment, calculated as the thermal power 
supplied at a given instant divided by the cooling or heating capacity at the current operation conditions.


**Example:**
<pre><code class="python">
...

equipment = osm.components.DX_unit("equipment",project)
param = {
            "nominal_air_flow": 0.417,
            "nominal_total_cooling_capacity": 6000,
            "nominal_sensible_cooling_capacity": 4800,
            "nominal_cooling_power": 2400,
            "indoor_fan_power": 240,
            "indoor_fan_operation": "CONTINUOUS",
            "total_cooling_capacity_expression": "0.88078 + 0.014248 * T_iwb + 0.00055436 * T_iwb**2 - 0.0075581 * T_odb + 3.2983E-05 * T_odb**2 - 0.00019171 * T_odb * T_iwb",
            "sensible_cooling_capacity_expression": "0.50060 - 0.046438 * T_iwb - 0.00032472 * T_iwb**2 - 0.013202 * T_odb + 7.9307E-05 * T_odb**2 + 0.069958 * T_idb - 3.4276E-05 * T_idb**2",
            "cooling_power_expression": "0.11178 + 0.028493 * T_iwb - 0.00041116 * T_iwb**2 + 0.021414 * T_odb + 0.00016113 * T_odb**2 - 0.00067910 * T_odb * T_iwb",
            "EER_expression": "0.20123 - 0.031218 * F_load + 1.9505 * F_load**2 - 1.1205 * F_load**3",
            "nominal_heating_capacity": 6500,
            "nominal_heating_power": 2825,
            "heating_capacity_expression": "0.81474	+ 0.030682602 * T_owb + 3.2303E-05 * T_owb**2",
            "heating_power_expression": "1.2012 - 0.040063 * T_owb + 0.0010877 * T_owb**2",
            "COP_expression": "0.085652 + 0.93881 * F_load - 0.18344 * F_load**2 + 0.15897 * F_load**3"
}
equipment.set_parameters(param)
</code></pre>

### HVAC_DX_system

Component for the simulation of an air-conditioning system for a space and using equipment in direct expansion "DX_unit".

A ducted unit can serve several zones: all of them get the same supply air, `air_flow_fractions` of the air flow each, and the return air of the unit is the mixture of that of the zones in the same proportions. With `control` "SPACE" the unit runs on the thermostat of one zone (`control_space`, by default the first one): it gives that zone the load that holds it at its setpoints, and the other zones get their share of the same air without their own control (an uncontrolled system of each zone; their temperature floats). With "RETURN_AIR" it holds the return air, the mixture of the zones, at the setpoints, and all the zones get the air as an uncontrolled system. With one zone both are the same, the usual system of one zone.

![HVAC_DX_system](img/HVAC_DX_system.png)


#### Parameters
- **spaces** [_component_list_, default = ["not_defined"], component type = Space or Load_space]: The "Space" or "Load_space" components air-conditioned by this system: one (the usual case, it can be given as a single name) or several (ducted unit for several zones).
- **air_flow_fractions** [_float_list_, unit = "frac", default = [1], min = 0, max = 1]: Fraction of the air flow supplied to each zone of `spaces` (and of the return air taken from it). They must sum 1.
- **control** [_option_, default = "SPACE", options = ["SPACE", "RETURN_AIR"]]: "SPACE": the unit holds the setpoints in the zone of the thermostat (`control_space`); "RETURN_AIR": it holds the return air (mixture of the zones) at the setpoints.
- **control_space** [_component_, default = "not_defined", component type = Space or Load_space]: Zone of the thermostat, one of `spaces`, with `control` "SPACE" ("not_defined": the first one). The primary air of an `HVAC_MZW_system` sent to the terminal (`supply_to` "TERMINAL") is taken from this zone.
- **equipment** [_component_, default = "not_defined", component type = DX_unit]: Reference to the "DX_unit" component used by this system.
- **heat_recovery** [_component_, default = "not_defined", component type = Heat_recovery]: Optional heat recovery between the outdoor air and the air exhausted (the return air, as much as the outdoor air). With its `control` "SUPPLY_SETPOINTS" it recovers only when that lowers the load of the unit, and only the part that brings the zone (or the return air) to the setpoint (partial bypass); none when it would raise the load, e.g. it does not heat the outdoor air while the unit cools. With "NONE", always all of it. Not used with primary air at the inlet of the unit.
- **air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Inlet air flow used for all the simulation.
- **outdoor_air_fraction** [_math_exp_, unit = "frac", default = 0]: Outdoor air flow fraction used for the simulation. The outside air is mixed with the return air from the room before it enters the indoor coil. If an `HVAC_MZW_system` sends its air to the inlet of this unit (`supply_to` "TERMINAL"), that primary air is the outdoor air of the unit: this parameter must be 0 (and no economizer).
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **heating_setpoint** [_math_exp_, unit = "°C", default = "20"]: Space heating setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **cooling_setpoint** [_math_exp_, unit = "°C", default = "25"]: Space Cooling setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If this value is 0, the system will be off, otherwise it will be on. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **economizer** [_option_, default = "NO", options = ["NO","TEMPERATURE","TEMPERATURE_NOT_INTEGRATED","ENTHALPY","ENTHALPY_LIMITED"]]: Free cooling using outside air (economizer). If the option selected is “NO” no economizer will be used, for the other options the economizer will be used with different control strategies explained below. 
- **economizer_DT** [_float_, unit = "ºC", default = 0, min = 0]: For economizers type “TEMPERATURE” and “TEMPERATURE_NOT_INTEGRATED” set the temperature difference between the return air and the outside air at which the economizer starts to operate.
- **economizer_enthalpy_limit** [_float_, unit = "kJ/kg", default = 0, min = 0]: For economizers type ENTHALPY_LIMITED set the maximun outdoor air enthalpy at which the economizer does not operate.


__Economizer__ 

The different types of economizer operation are as follows:

* "TEMPERATURE": Temperature controlled economizer will be implemented.
* "TEMPERATURE_NOT_INTEGRATED": Temperature controlled economizer will be implemented, this economizer operates the same as the “TEMPERATURE” type but only works when the economizer is able to give the full sensible load of the space.
* "ENTHALPY": Enthalpy controlled economizer will be implemented. It works in the same way as the “TEMPERATURE” type but compares the enthalpies of the return and outside air instead of the temperatures. 
* "ENTHALPY_LIMITED": Enthalpy controlled economizer will be implemented. It works the same as the “ENTHALPY” type but compares the enthalpy of the outside air with the fixed value set in the “economizer_enthalpy_limit” parameter.

The operation of the "TEMPERATURE" economizer control_type is as follows:

* If the outdoor air temperature is higher than the room temperature minus the value of the parameter “economizer_DT”, the economizer does not operate and the outdoor air flow rate is nominal. 
* If the room has cooling load, the outdoor air temperature is lower than the room temperature minus the value of the parameter “economizer_DT", and by increasing the outside air flow rate the entire room load can be provided, the outside air flow rate will be the one required for this purpose.
* If the room has cooling load, the outdoor air temperature is lower than the room temperature minus the value of the parameter “economizer_DT", and the cooling load of the space cannot be provided only with outdoor air, then all the supply air will be outdoor and the coil will provide the remaining sensible cooling load. This mode will not work if the economizer type is “TEMPERATURE_NOT_INTEGRATED”. 

**Example:**
<pre><code class="python">
...

system = osm.components.HVAC_DX_system("system",project)
param = {
        "spaces": "spaces_1",
        "equipment": "HVAC_equipment",
        "air_flow": 0.417,
        "outdoor_air_fraction": 0,
        "heating_setpoint": "20",
        "cooling_setpoint": "27",
        "system_on_off": "1"
}
system.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __state__ [flag]: Operation of the system: off (0), heating (1), heating at maximum capacity (2), colling (-1), cooling at maximum capacity (-2), venting (3).
- __Q_sensible__ [W]: Sensible heat supplied by the system, positive for heating and cooling.
- __Q_latent__ [W]: Latent heat supplied by the system, positive for dehumidification.
- __Q_total__ [W]: Total heat supplied by the system, sensible + latent. 
- __heating_setpoint__ [°C]: Heating setpoint temperature.
- __cooling_setpoint__ [°C]: Cooling setpoint temperature.
- __power__ [W]: Electrical power consumed by the system (including indoor fan).
- __indoor_fan_power__ [W]: Electrical power consumed by the indoor fan.
- __EER__ [frac]: System efficiency ratio for cooling, defined as the total thermal load supplied divided by the electrical power consumed.
- __COP__ [frac]: System efficiency ratio for heating, defined as the thermal load supplied divided by the electrical power consumed.
- __m_air_flow__ [kg/s]: Dry air mass flow rate supplied.       
- __outdoor_air_fraction__ [frac]: fraction of outside air in supply air.       
- __T_OA__ [ºC]: Outdoor air dry bulb temperature.
- __T_OAwb__ [ºC]: Outdoor air wet bulb temperature.
- __T_RA__ [ºC]: Return air dry bulb temperature, mixture of the zones (that of the zone with one zone).
- __T_HR__ [ºC]: Outdoor air after the heat recovery (with a heat recovery).
- __Q_heat_recovery__ [W], __Q_heat_recovery_latent__ [W]: Sensible and latent heat the heat recovery gives the outdoor air (negative: it cools or dries it).
- __F_heat_recovery__ [frac]: Part of the heat recovery used (0: bypass).
- __heat_recovery_power__ [W]: Electric power of the heat recovery while it works (counted as air transport).
- __T_MA__ [ºC]: Mixed air dry bulb temperature, at the coil inlet of the indoor unit.
- __T_MAwb__ [ºC]: Mixed air wet bulb temperature, at the coil inlet of the indoor unit.
- __F_air__ [frac]: Actual supply air flow divided by nominal supply air flow.
- __F_load__ [frac]: Partial load state of the system, calculated as the thermal power 
supplied at a given instant divided by the cooling or heating capacity at the current operation conditions. Positive for heating and negative for cooling
- __T_SA__ [ºC]: Supply air dry bulb temperature.
- __w_SA__ [g/kg]: Supply air absolute humidity.
- __efficiency_degradation__ [frac]: EER or COP degradation factor obtained from the _EER_expression_ or _COP_expression_ of the equipment.

### MDX_outdoor_unit

Outdoor unit of a multizone direct expansion system (multisplit, VRF), used by an `HVAC_MDX_system`. Only manufacturer data: its nominal capacities and powers and the expressions that correct them at other conditions, as those of the CALENER-GT catalogue (HULC).

At given conditions the capacity is the nominal one times the capacity expression; the power at full load the nominal one times the power expression; and at part load the power at full load times the part load expression, a function of _F_load_, the load of the outdoor unit over its capacity at those conditions. The capacity expressions also correct the capacities of the indoor units (`MDX_indoor_unit`), each one with the air entering it.

#### Parameters
- **nominal_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Total cooling capacity at the nominal cooling conditions. 0: the unit does not cool.
- **nominal_cooling_power** [_float_, unit = "W", default = 0, min = 0]: Electric power of the unit (compressor, outdoor fan) cooling at full load at the nominal conditions; the indoor fans are in the indoor units.
- **cooling_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Cooling capacity over the nominal one at the conditions; usually of _T_iwb_ and _T_odb_ (capTotRef_T in HULC).
- **cooling_power_expression** [_math_exp_, unit = "frac", default = "1"]: Power at full load over the nominal one at the conditions, cooling (conRef_T).
- **cooling_part_load_expression** [_math_exp_, unit = "frac", default = "F_load"]: Power at part load over the power at full load at the same conditions, a function of _F_load_ (conRef_FCP). The default, F_load, is a power proportional to the load.
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heating capacity at the nominal heating conditions. 0: the unit does not heat.
- **nominal_heating_power** [_float_, unit = "W", default = 0, min = 0]: Electric power of the unit heating at full load at the nominal conditions.
- **heating_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Heating capacity over the nominal one at the conditions; usually of _T_idb_ and _T_owb_ (capCal_T).
- **heating_power_expression** [_math_exp_, unit = "frac", default = "1"]: Power at full load over the nominal one at the conditions, heating (conCal_T).
- **heating_part_load_expression** [_math_exp_, unit = "frac", default = "F_load"]: Power at part load over the power at full load at the same conditions, heating (conCal_FCP).
- **expression_max_values** [_float-list_, unit = "-", default = [60, 30, 60, 30, 1]]: Maximum values of the variables in the expressions, in the order [_T_idb_, _T_iwb_, _T_odb_, _T_owb_, _F_load_]; a larger value is replaced by the maximum.
- **expression_min_values** [_float-list_, unit = "-", default = [0, 0, -30, -30, 0]]: Minimum values of the variables in the expressions, in the same order.

The expressions can use these variables:

- _T_idb_ [ºC], _T_iwb_ [ºC]: Dry and wet bulb temperatures of the air entering the indoor units (for the outdoor unit, the mean of those of the indoor units in the mode, weighted by their loads; for an indoor unit, its own).
- _T_odb_ [ºC], _T_owb_ [ºC]: Outdoor dry and wet bulb temperatures.
- _F_load_ [frac]: Load of the outdoor unit over its capacity at the conditions (part load expressions).

### MDX_indoor_unit

Indoor unit of a multizone direct expansion system, used by an `HVAC_MDX_system` (one for each zone). Only manufacturer data. Its capacities at other conditions are the nominal ones times the capacity expressions of the outdoor unit of the system, evaluated with the air entering this unit; its sensible cooling capacity, times its own expression. When the sensible capacity is larger than the total one the coil is dry and the total capacity is the sensible one: the sensible expression should grow as the air gets drier (lower _T_iwb_), as capSenRef_T of HULC, so that a coil cooling a zone without moisture gains stops drying it.

#### Parameters
- **nominal_air_flow** [_float_, unit = "m³/s", default = 0.2, min = 0]: Supply air flow of the unit.
- **nominal_total_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Total cooling capacity at the nominal cooling conditions.
- **nominal_sensible_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Sensible cooling capacity at the nominal cooling conditions (not larger than the total one).
- **sensible_cooling_capacity_expression** [_math_exp_, unit = "frac", default = "1"]: Sensible cooling capacity over the nominal one at the conditions; usually of _T_iwb_, _T_idb_ and _T_odb_ (capSenRef_T in HULC), the same variables as the expressions of `MDX_outdoor_unit`.
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heating capacity at the nominal heating conditions.
- **fan_power** [_float_, unit = "W", default = 0, min = 0]: Electric power of the fan of the unit, added as heat to the air.
- **fan_operation** [_option_, default = "CONTINUOUS", options = ["CONTINUOUS", "CYCLING"]]: "CONTINUOUS": the fan runs whenever the unit is on, also without load. "CYCLING": the fan runs the part of the time the unit gives heat or cold (its power times its part load).

### HVAC_MDX_system

![HVAC_MDX_system](img/HVAC_MDX_system.png)

Multizone direct expansion system: an outdoor unit (`MDX_outdoor_unit`) and one indoor unit (`MDX_indoor_unit`) for each zone (`Space` or `Load_space`): a multisplit, or a system with variable refrigerant flow (VRF).

Each indoor unit controls its zone. It mixes its outdoor air (`outdoor_air_flows`) with the air of the zone and gives the heat or the cold that holds the heating or cooling setpoint of the zone, up to its capacity at the conditions. The outdoor unit limits the sum: if the loads of the indoor units in a mode are larger than its capacity in that mode, all of them are reduced in the same proportion (`F_capacity_heating`, `F_capacity_cooling`). The power of the compressor follows from the load of the outdoor unit, its capacity at the conditions, with the temperatures of the air entering the indoor units weighted by their loads, and its part load expression.

The `mode` sets what the system does when some zones need heat and others cold:

- "LOAD_PRIORITY": one mode in each time step, that of the larger demand; the zones that need the other one are not served (their units only run their fans).
- "COOLING_PRIORITY" / "HEATING_PRIORITY": one mode in each time step, cooling (heating) whenever a zone needs it, the other mode only when no zone needs it.
- "HEAT_RECOVERY": each indoor unit heats or cools as its zone needs (heat recovery VRF, three pipes). The compressor works in the mode of the larger load, with the power of that mode, and the outdoor unit gives the outdoor air the rest of the balance of the refrigerant, Q_outdoor = Q_cooling + P − Q_heating: when the cold dominates it rejects the heat that the heated zones do not take (their heat comes free from the condenser); when the heat dominates it takes from the outdoor air the heat that the cooled zones do not give.

For the indicators, the electricity of the compressor goes to heating and cooling (split by their loads when both are given), the fans to air transport, and the heat taken from the outdoor air (−Q_outdoor, when negative) is ambient energy of the heating.

#### Parameters
- **outdoor_unit** [_component_, default = "not_defined", component type = MDX_outdoor_unit]: Outdoor unit.
- **spaces** [_component-list_, default = [], component type = Space or Load_space]: Zones served, one for each indoor unit.
- **indoor_units** [_component-list_, default = [], component type = MDX_indoor_unit]: Indoor unit of each zone, in the order of spaces (the same unit can be used for several zones).
- **outdoor_air_flows** [_float-list_, unit = "m³/s", default = []]: Outdoor air of each indoor unit, mixed with the air of its zone before its coil (at most its air flow). []: none; one value: the same for all the units. If an `HVAC_MZW_system` sends its air to the inlet of the unit of a zone (`supply_to` "TERMINAL"), that primary air is its outdoor air, and its value here must be 0.
- **input_variables** [_variable_list_, default = []]: Variables of other components used in the expressions.
- **heating_setpoints** [_math_exp_list_, unit = "°C", default = ["20"]]: Heating setpoint of each zone; one value: the same for all of them.
- **cooling_setpoints** [_math_exp_list_, unit = "°C", default = ["25"]]: Cooling setpoint of each zone; one value: the same for all of them.
- **units_on_off** [_math_exp_list_, unit = "on/off", default = ["1"]]: If 0, that indoor unit is off; one value: the same for all of them.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If 0, the whole system is off.
- **mode** [_option_, default = "LOAD_PRIORITY", options = ["LOAD_PRIORITY", "COOLING_PRIORITY", "HEATING_PRIORITY", "HEAT_RECOVERY"]]: What the system does when some zones need heat and others cold (see above).

**Example** (the multisplit 4×1 of a HULC building, with the "Defecto" curves of the catalogue):
<pre><code class="python">
...

pro.new_component("MDX_outdoor_unit", "outdoor").set_parameters({
    "nominal_cooling_capacity": 11000, "nominal_cooling_power": 4400,
    "cooling_capacity_expression": "0.880785 + 0.0142476*T_iwb + 0.000554364*T_iwb**2 - 0.00755806*T_odb + 3.29832e-05*T_odb**2 - 0.000191711*T_iwb*T_odb",
    "cooling_power_expression": "0.11178 + 0.0284933*T_iwb - 0.000411156*T_iwb**2 + 0.0214143*T_odb + 0.000161125*T_odb**2 - 0.000679104*T_iwb*T_odb",
    "cooling_part_load_expression": "0.20123 - 0.0312175*F_load + 1.9505*F_load**2 - 1.12051*F_load**3",
    "nominal_heating_capacity": 11600, "nominal_heating_power": 4300,
    "heating_capacity_expression": "0.814741 + 0.0306826*T_owb + 3.23028e-05*T_owb**2",
    "heating_power_expression": "1.20122 - 0.0400633*T_owb + 0.0010877*T_owb**2",
    "heating_part_load_expression": "0.0856522 + 0.938814*F_load - 0.183436*F_load**2 + 0.15897*F_load**3"})
pro.new_component("MDX_indoor_unit", "unit_4kW").set_parameters({
    "nominal_air_flow": 0.333, "nominal_total_cooling_capacity": 4000,
    "nominal_sensible_cooling_capacity": 3200, "nominal_heating_capacity": 4200, "fan_power": 40,
    "sensible_cooling_capacity_expression": "0.500602 - 0.0464383*T_iwb - 0.00032472*T_iwb**2 + 0.0699578*T_idb - 3.42756e-05*T_idb**2 - 0.0132021*T_odb + 7.93065e-05*T_odb**2"})
...
pro.new_component("HVAC_MDX_system", "multisplit").set_parameters({
    "outdoor_unit": "outdoor", "spaces": ["room_1", "room_2", "room_3", "room_4"],
    "indoor_units": ["unit_3kW", "unit_2kW", "unit_2kW", "unit_4kW"],
    "heating_setpoints": ["21"], "cooling_setpoints": ["25"]})
</code></pre>

#### Variables

- __mode__ [flag]: Mode of the compressor: heating (1), cooling (-1), no load or off (0).
- __T_OA__ [ºC]: Outdoor air dry bulb temperature.
- __Q_heating__ [W]: Heat given by the indoor units heating (coils).
- __Q_cooling__ [W]: Cold given by the indoor units cooling, sensible + latent (coils).
- __Q_outdoor__ [W]: Heat of the outdoor unit to the outdoor air, Q_cooling + compressor_power − Q_heating: positive when it rejects heat, negative when it takes it.
- __F_load__ [frac]: Load of the outdoor unit over its capacity at the conditions, in the mode of the compressor.
- __F_capacity_heating__, __F_capacity_cooling__ [frac]: Part of the loads of the indoor units given in each mode, 1 unless the outdoor unit is short of capacity.
- __compressor_power__ [W]: Electric power of the outdoor unit.
- __fan_power__ [W]: Electric power of the fans of the indoor units.
- __power__ [W]: compressor_power + fan_power.
- __COP__ [frac]: Q_heating / compressor_power, when the compressor heats.
- __EER__ [frac]: Q_cooling / compressor_power, when the compressor cools.
- __state_i__ [flag]: Operation of the indoor unit of zone i (0 the first one): off (0), heating (1), heating at maximum capacity (2), cooling (-1), cooling at maximum capacity (-2), only the fan (3).
- __heating_setpoint_i__, __cooling_setpoint_i__ [°C]: Setpoints of zone i.
- __Q_sensible_i__ [W]: Sensible heat of the coil of the indoor unit i, positive heating and negative cooling.
- __Q_latent_i__ [W]: Latent heat removed by the coil of the indoor unit i.
- __F_load_i__ [frac]: Part load of the indoor unit i.
- __T_SA_i__ [ºC]: Supply air temperature of the indoor unit i.
- __fan_power_i__ [W]: Electric power of the fan of the indoor unit i.

### Water_coil

Component to define water coil equipment for air heating or cooling. 

This equipment can be used for one or more HVAC systems.

#### Parameters
- **nominal_air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Nominal inlet air flow.
- **nominal_cooling_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Nominal inlet cooling water flow.
- **nominal_total_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Total cooling capacity at nominal cooling conditions.
- **nominal_sensible_cooling_capacity** [_float_, unit = "W", default = 0, min = 0]: Sensible cooling capacity at nominal cooling conditions.
- **nominal_cooling_conditions** [_float-list_, unit = "ºC", default = [27, 19, 7]]: Nominal cooling conditions, in order: inlet dry bulb temperature, inlet wet bulb temperature, inlet water temperature.
- **nominal_heating_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Nominal inlet heating water flow.
- **nominal_heating_capacity** [_float_, unit = "W", default = 0, min = 0]: Heating capacity at nominal heating conditions.
- **nominal_heating_conditions** [_float-list_, unit = "ºC", default = [20, 15, 50]]: Nominal heating conditions, in order: inlet dry bulb temperature, inlet wet bulb temperature, inlet water temperature.
- **heating_epsilon_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the heating effectiveness of the equipment in conditions different from the nominal ones. 
- **cooling_epsilon_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the total cooling effectiveness of the equipment in conditions different from the nominal ones. 
- **cooling_adp_epsilon_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the ADP cooling effectiveness of the equipment in conditions different from the nominal ones. The ADP effectiveness is defined as 1 - bypass factor.
- **expression_max_values** [_float-list_, unit = "-", default = [60,30,99,2,2]]: Maximum values allowed in the mathematical expressions. The order is [ _T_idb_ [ºC] , _T_iwb_ [ºC] ,_T_iw_ [ºC], _F_air_ [frac], _F_water_ [frac] ]. If any variable exceeds these values, the maximum value is taken.
- **expression_min_values** [_float-list_, unit = "-", default = [-30,-30,0,0,0]]: Minimum values allowed in the mathematical expressions. The order is [ _T_idb_ [ºC] , _T_iwb_ [ºC] ,_T_iw_ [ºC], _F_air_ [frac], _F_water_ [frac] ]. If any variable is lower than these values, the minimum value is taken.

All mathematical expressions can include the following independent variables.

- _T_idb_ [ºC]: Air dry bulb temperature, at the coil inlet.
- _T_iwb_ [ºC]: Air wet bulb temperature, at the coil inlet.
- _T_iw_ [ºC]: Water inlet temperature.
- _F_air_ [frac]: Actual air flow divided by nominal air flow.
- _F_water_ [frac]: Actual water flow divided by nominal cooling or heating water flow.


**Example:**
<pre><code class="python">
...

equipment = osm.components.Water_coil("coil",project)
param = {
        "nominal_air_flow": 0.28536,
        "nominal_heating_capacity": 0,
        "nominal_total_cooling_capacity": 7164,
        "nominal_sensible_cooling_capacity": 5230,
        "nominal_cooling_water_flow": 3.415e-4
}
equipment.set_parameters(param)
</code></pre>


### Fan

Component to define fans. 

This equipment can be used for one or more HVAC systems.

#### Parameters
- **nominal_air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Nominal air flow.
- **nominal_pressure** [_float_, unit = "Pa", default = 1, min = 0]: Nominal static pressure rise.
- **nominal_power** [_float_, unit = "W", default = 0, min = 0]: Electrical power consumed by the equipment at nominal cooling conditions.
- **pressure_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the static pressure rise of the equipment in conditions different from the nominal ones. 
- **power_expression** [_math_exp_, unit = "frac", default = "1"]: Mathematical expression to correct the electrical power consumed by the equipment in conditions different from the nominal ones. 

All mathematical expressions can include the following independent variables.

- _F_air_ [frac]: Actual air flow divided by nominal air flow.


**Example:**
<pre><code class="python">
...

equipment = osm.components.Fan("fan",project)
param = {
        "nominal_air_flow":0.28867,
        "nominal_pressure": 498,
        "nominal_power": 201.45,
}
equipment.set_parameters(param)
</code></pre>


### Heat_recovery

Air-to-air heat recovery (plate or rotary exchanger, enthalpy exchanger), used by an `HVAC_MZW_system` or an `HVAC_DX_system`. It exchanges heat, and with a latent effectiveness also moisture, between the outdoor air that the system takes and the air it exhausts from the zones (the return air not recirculated, at the return temperature, after the return fan). With the smaller of the two mass flows, m_min, the outdoor air leaves it at

T = T_OA + f·ε_s·(m_min / m_OA)·(T_RA − T_OA),  w = w_OA + f·ε_l·(m_min / m_OA)·(w_RA − w_OA),

and the exhaust air gives the same heat. f (0 to 1) is the part of the recovery used. ε_s and ε_l are the nominal effectivenesses times their expressions, which may correct them with the inlet temperatures and the flows (with unbalanced flows the effectiveness applies to the smaller one); the result is kept between 0 and 1. The pressure drop of the exchanger goes in the data of the fans.

#### Parameters
- **sensible_effectiveness** [_float_, unit = "frac", default = 0.75, min = 0, max = 1]: Sensible effectiveness (plate exchangers 0.5-0.8, rotary 0.7-0.85).
- **latent_effectiveness** [_float_, unit = "frac", default = 0, min = 0, max = 1]: Latent effectiveness (moisture); 0 for a sensible exchanger, about 0.5-0.75 for an enthalpy wheel or membrane.
- **nominal_air_flow** [_float_, unit = "m³/s", default = 0, min = 0]: Air flow of the nominal effectivenesses, to compute _F_o_ and _F_e_. 0: both are 1.
- **sensible_effectiveness_expression** [_math_exp_, unit = "frac", default = "1"]: Correction of the sensible effectiveness, a function of _T_o_, _T_e_, _F_o_ and _F_e_ (e.g. from the catalogue of the exchanger at other flows).
- **latent_effectiveness_expression** [_math_exp_, unit = "frac", default = "1"]: Correction of the latent effectiveness, a function of the same variables.
- **control** [_option_, default = "SUPPLY_SETPOINTS", options = ["NONE", "SUPPLY_SETPOINTS"]]: "NONE": always recovers (f = 1). "SUPPLY_SETPOINTS": a bypass gives only the recovery that brings the mixed air towards the supply setpoints of the system, up to them and no further, and none when it would move it away: e.g. in winter it heats the outdoor air up to the supply heating setpoint, and it does not heat the outdoor air when the system needs to cool it (free cooling, nights of summer).
- **power** [_float_, unit = "W", default = 0, min = 0]: Electric power of the recovery while it works (wheel motor, controls).

The expressions can use these variables:

- _T_o_ [ºC]: Temperature of the outdoor air entering the recovery.
- _T_e_ [ºC]: Temperature of the exhaust air entering the recovery (the return air).
- _F_o_ [frac], _F_e_ [frac]: Outdoor and exhaust air flows over `nominal_air_flow` (1 if it is 0).

**Example** (ventilation with heat recovery: 100 % outdoor air, no coils, the zones with their own systems):
<pre><code class="python">
...

pro.new_component("Heat_recovery", "recovery").set_parameters({"sensible_effectiveness": 0.75})
pro.new_component("HVAC_MZW_system", "ventilation").set_parameters({
    "spaces": ["office_1", "office_2"], "air_flow_fractions": [0.5, 0.5],
    "return_air_flow_fractions": [0.5, 0.5], "air_flow": 0.2, "return_air_flow": 0.2,
    "outdoor_air_fraction": "1", "supply_fan": "supply_fan", "return_fan": "return_fan",
    "heat_recovery": "recovery", "supply_heating_setpoint": "16", "supply_cooling_setpoint": "22"})
</code></pre>

### HVAC_SZW_system

Component for the simulation of single zone water air-conditioning system. It can be used for one space conditioning, using coil and fan equipments previously defined.

![HVAC_SZW_system](img/HVAC_SZW_system.png)

#### Parameters
- **space** [_component_, default = "not_defined", component type = Space or Load_space]: Reference to the "Space" or "Load_space" component to be air-conditioned by this system.
- **cooling_coil** [_component_, default = "not_defined", component type = Water_coil]: Reference to the "Water_coil" component used for cooling by this system.
- **heating_coil** [_component_, default = "not_defined", component type = Water_coil]: Reference to the "Water_coil" component used for heating by this system.
- **supply_fan** [_component_, default = "not_defined", component type = Fan]: Reference to the "Fan" component used as supply fan by this system.
- **return_fan** [_component_, default = "not_defined", component type = Fan]: Reference to the "Fan" component used as return fan by this system (if present).
- **air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Coil inlet air flow used for all the simulation.
- **return_air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Return air flow used if return fan present.
- **outdoor_air_fraction** [_math_exp_, unit = "frac", default = 0]: Outdoor air flow fraction at the coil inlet used for the simulation (fraction of the supply mass flow).
- **outdoor_air_flow** [_math_exp_, unit = "m³/s", default = 0]: Minimum outdoor air volumetric flow at return air conditions (where the air is exhausted), as an alternative to "outdoor_air_fraction" (only one of them can be used). The economizer can increase it. If an `HVAC_MZW_system` sends its air to the inlet of this unit (`supply_to` "TERMINAL"), that primary air is the outdoor air of the unit: this parameter and "outdoor_air_fraction" must be 0 (and no economizer).
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **heating_setpoint** [_math_exp_, unit = "°C", default = "20"]: Space heating setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **cooling_setpoint** [_math_exp_, unit = "°C", default = "25"]: Space cooling setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If this value is 0, the system will be off, otherwise it will be on. The mathematical expression may contain any of the variables declared in the "input_variables" parameter, to be able to reflect the time variation of this value.
- **fan_operation** [_option_, default = "CONTINUOUS", options = ["CONTINUOUS","CYCLING"]]: If the value is "CONTINUOUS" the fans will always run, consuming electrical energy and adding heat to the air stream, even when there is no load. If we specify "CYCLING" the fans will run a fraction of time equal to the partial load at which the equipment operates, therefore, when there is no load there will be no consumption of the fan.
- **water_source** [_option_, default = "UNKNOWN", options = ["UNKNOWN","WATER_SYSTEM"]]: If the value is "UNKNOWN", the simulation will be carried out assuming that the coils are always fed at a fixed inlet water temperature and flow, given by "inlet_cooling_water_temp"/"inlet_heating_water_temp" and "cooling_water_flow"/"heating_water_flow". If the value is "WATER_SYSTEM" the coils are connected to the "HVAC_water_system" components referenced in "cooling_water_system"/"heating_water_system", which supply the inlet water temperature and add the coil load to the water loop.
- **cooling_water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Reference to the "HVAC_water_system" component that supplies the cooling coil when "water_source" is "WATER_SYSTEM".
- **heating_water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Reference to the "HVAC_water_system" component that supplies the heating coil when "water_source" is "WATER_SYSTEM".
- **cooling_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Cooling coil design water flow.
- **heating_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Heating coil design water flow.
- **inlet_cooling_water_temp** [_float_, unit = "°C", default = 7]: Inlet cooling water temperature used when "water_source" is "UNKNOWN".
- **inlet_heating_water_temp** [_float_, unit = "°C", default = 50]: Inlet heating water temperature used when "water_source" is "UNKNOWN".
- **water_flow_control** [_option_, default = "ON_OFF", options = ["ON_OFF","PROPORTIONAL"]]: If the selected option is "ON_OFF" the coil will operate at design water flow the fraction of time necessary to give the sensible load (F_load) and zero flow the rest of the time, therefore the latent load will be calculated by multiplying the latent load at design flow by that fraction of time. If we select "PROPORTIONAL" it is assumed that the water flow rate is adjusted progressively, the required coil outlet temperature will be calculated and using the adp effectiveness the ADP and the supplied latent load will be obtained.
- **economizer** [_option_, default = "NO", options = ["NO","TEMPERATURE","TEMPERATURE_NOT_INTEGRATED","ENTHALPY","ENTHALPY_LIMITED"]]: Free cooling using outside air (economizer). If the option selected is "NO" no economizer will be used, for the other options the economizer see HVAC_DX_system.
- **economizer_DT** [_float_, unit = "ºC", default = 0, min = 0]: For economizers type "TEMPERATURE" and "TEMPERATURE_NOT_INTEGRATED" set the temperature difference between the return air and the outside air at which the economizer starts to operate.
- **economizer_enthalpy_limit** [_float_, unit = "kJ/kg", default = 0, min = 0]: For economizers type ENTHALPY_LIMITED set the maximum outdoor air enthalpy at which the economizer does not operate.

**Example:**
<pre><code class="python">
...

system = osm.components.HVAC_SZW_system("system",project)
param = {
        "space": "space_1",
        "cooling_coil": "cooling_coil",
        "heating_coil": "heating_coil",
        "supply_fan": "supply_fan",
        "air_flow": 0.28536,
        "outdoor_air_fraction": "0.33333",
        "cooling_water_flow": 3.415e-4,
        "cooling_setpoint": "23.333",
        "heating_setpoint": "20",
        "system_on_off": "1",
}
system.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __state__ [flag]: Operation of the system: off (0), heating (1), heating at maximum capacity (2), cooling (-1), cooling at maximum capacity (-2), venting (3).
- __Q_sensible__ [W]: Sensible heat supplied by the coil, positive for heating and negative for cooling.
- __Q_latent__ [W]: Latent heat removed by the coil, positive for dehumidification.
- __Q_total__ [W]: Total heat supplied by the coil, sensible + latent.
- __heating_setpoint__ [°C]: Heating setpoint temperature.
- __cooling_setpoint__ [°C]: Cooling setpoint temperature.
- __supply_fan_power__ [W]: Electrical power consumed by the supply fan.
- __return_fan_power__ [W]: Electrical power consumed by the return fan.
- __m_air_flow__ [kg/s]: Dry air mass flow rate at coil inlet.
- __m_return_air_flow__ [kg/s]: Dry air mass flow rate in return air.
- __outdoor_air_fraction__ [frac]: Fraction of outside air in supply air.
- __T_OA__ [ºC]: Outdoor air dry bulb temperature.
- __T_OAwb__ [ºC]: Outdoor wet bulb temperature.
- __T_MA__ [ºC]: Mixed air dry bulb temperature, at the coil inlet.
- __T_MAwb__ [ºC]: Mixed air wet bulb temperature, at the coil inlet.
- __T_RA__ [ºC]: Return air dry bulb temperature (after return fan if present).
- __F_load__ [frac]: Partial load state of the system, calculated as the thermal power supplied at a given instant divided by the cooling or heating capacity at the current operation conditions.
- __T_CA__ [ºC]: Coil outlet air dry bulb temperature.
- __w_CA__ [g/kg]: Coil outlet air absolute humidity.
- __T_SA__ [ºC]: Supply air dry bulb temperature (after supply fan).
- __w_SA__ [g/kg]: Supply air absolute humidity.
- __T_iw__ [ºC]: Coil inlet water temperature.
- __T_ow__ [ºC]: Coil outlet water temperature.
- __T_ADP__ [ºC]: ADP (Apparatus Dew Point) temperature of the coil.
- __epsilon__ [frac]: Coil effectiveness.
- __epsilon_adp__ [frac]: Coil ADP effectiveness = 1 - Bypass Factor.

### HVAC_MZW_system

Component for the simulation of multi-zone water air-conditioning system. It can be used for multiple spaces conditioning, using coil and fan equipments previously defined. This system supports VAV (Variable Air Volume) and reheat configurations.

**Ventilation and primary air.** The coils are optional: without them the system only moves air (state "venting"), the mixed air plus the heat of the fans. With constant volume and without reheat the air is given to each zone as an uncontrolled system, so each zone may have its own system that controls it (fan coils with `HVAC_SZW_system`, `HVAC_DX_system`, the indoor units of an `HVAC_MDX_system`, radiators...): a primary air unit (with `outdoor_air_fraction` "1" and the supply setpoints of a "neutral" air), or the mechanical ventilation of a dwelling with heat recovery. Such a system does not control the temperature of its zones, and gives `Comfort_indicators` no setpoints (those of the terminal systems count). With `supply_to` "TERMINAL" the air of a zone goes instead to the inlet of its terminal unit, which mixes it with the air of the zone (its outdoor air). A `heat_recovery` exchanges heat between the outdoor air and the air exhausted through the system (the return air that is not recirculated) before the mixing box: see `Heat_recovery`.

![HVAC_MZW_system](img/HVAC_MZW_system.png)

#### Parameters
- **spaces** [_component_list_, default = ["not_defined", "not_defined"], component type = Space or Load_space]: List of references to the "Space" or "Load_space" components to be air-conditioned by this system.
- **air_flow_fractions** [_float_list_, unit = "frac", default = [0.5, 0.5], min = 0, max = 1]: Fraction of total supply air flow assigned to each space. The sum of all fractions must equal 1.
- **cooling_coil** [_component_, default = "not_defined", component type = Water_coil]: Reference to the "Water_coil" component used for cooling by this system.
- **heating_coil** [_component_, default = "not_defined", component type = Water_coil]: Reference to the "Water_coil" component used for central heating by this system.
- **supply_fan** [_component_, default = "not_defined", component type = Fan]: Reference to the "Fan" component used as supply fan by this system.
- **return_fan** [_component_, default = "not_defined", component type = Fan]: Reference to the "Fan" component used as return fan by this system (if present).
- **heat_recovery** [_component_, default = "not_defined", component type = Heat_recovery]: Heat recovery between the outdoor air and the exhaust air (if present).
- **supply_to** [_options_list_, default = [], options = ["SPACE", "TERMINAL"]]: Where the air of each zone goes, one value for each space (or one for all of them; [] all "SPACE"). "SPACE": to the zone, as an uncontrolled system (or controlling it, with VAV or reheat). "TERMINAL": to the inlet of the terminal unit of the zone (`HVAC_DX_system`, `HVAC_SZW_system` or the indoor unit of an `HVAC_MDX_system`), whose outdoor air it is: the unit mixes it with the air of the zone before its coil, as usual with VRF indoor units. Only with constant volume and without reheat. When the terminal is off (or the zone has none) the air reaches the zone directly.
- **air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Total system air flow at coil inlet for desgin conditions.
- **return_air_flow** [_float_, unit = "m³/s", default = 1, min = 0]: Total return air flow at design conditions, used if return fan present.
- **return_air_flow_fractions** [_float_list_, unit = "frac", default = [0.5, 0.5], min = 0, max = 1]: Fraction of return air flow from each space. The sum of all fractions must equal 1.
- **min_air_flow_fractions** [_float_list_, unit = "frac", default = [0.3333, 0.4286], min = 0, max = 1]: Minimum air flow fraction for each space when VAV is enabled.
- **outdoor_air_fraction** [_math_exp_, unit = "frac", default = "0"]: Outdoor air flow fraction at the coil inlet used for the simulation (fraction of the supply mass flow). In VAV systems the outdoor air is obtained from the mass balance of supply, return and zone exhaust flows, and this parameter is not used.
- **outdoor_air_flow** [_math_exp_, unit = "m³/s", default = "0"]: Minimum outdoor air volumetric flow at return air conditions (where the air is exhausted), as an alternative to "outdoor_air_fraction" (only one of them can be used). Not available in VAV systems.
- **input_variables** [_variable_list_, default = []]: List of variables from other components used in this component. They may be used in parameters of the type math_exp.
- **supply_heating_setpoint** [_math_exp_, unit = "°C", default = "10"]: Supply air heating setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **supply_cooling_setpoint** [_math_exp_, unit = "°C", default = "15"]: Supply air cooling setpoint temperature. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **heating_setpoint_position** [_option_, default = "SYSTEM_OUTPUT", options = ["SYSTEM_OUTPUT","COIL_OUTPUT"]]: Position where heating setpoint is controlled. "SYSTEM_OUTPUT" controls temperature after supply fan, "COIL_OUTPUT" controls at coil outlet.
- **cooling_setpoint_position** [_option_, default = "SYSTEM_OUTPUT", options = ["SYSTEM_OUTPUT","COIL_OUTPUT"]]: Position where cooling setpoint is controlled. "SYSTEM_OUTPUT" controls temperature after supply fan, "COIL_OUTPUT" controls at coil outlet.
- **spaces_setpoint** [_math_exp_list_, unit = "°C", default = ["20", "20"]]: Space temperature setpoint for each zone. Used for reheat and VAV control.
- **system_on_off** [_math_exp_, unit = "on/off", default = "1"]: If this value is 0, the system will be off, otherwise it will be on. The mathematical expression may contain any of the variables declared in the "input_variables" parameter.
- **fan_operation** [_option_, default = "CONTINUOUS", options = ["CONTINUOUS","CYCLING"]]: If the value is "CONTINUOUS" the fans will always run, consuming electrical energy and adding heat to the air stream, even when there is no load. If we specify "CYCLING" the fans will run a fraction of time equal to the partial load at which the equipment operates.
- **water_source** [_option_, default = "UNKNOWN", options = ["UNKNOWN","WATER_SYSTEM"]]: If the value is "UNKNOWN", the simulation will be carried out assuming that the coils are always fed at a fixed inlet water temperature and flow, given by "inlet_cooling_water_temp"/"inlet_heating_water_temp" and "cooling_water_flow"/"heating_water_flow". If the value is "WATER_SYSTEM" the coils are connected to the "HVAC_water_system" components referenced in "cooling_water_system"/"heating_water_system", which supply the inlet water temperature and add the coil load to the water loop.
- **cooling_water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Reference to the "HVAC_water_system" component that supplies the cooling coil when "water_source" is "WATER_SYSTEM".
- **heating_water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Reference to the "HVAC_water_system" component that supplies the central heating coil when "water_source" is "WATER_SYSTEM".
- **cooling_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Cooling coil design water flow.
- **heating_water_flow** [_float_, unit = "dm³/s", default = 1, min = 0]: Central heating coil design water flow.
- **inlet_cooling_water_temp** [_float_, unit = "°C", default = 7]: Inlet cooling water temperature used when "water_source" is "UNKNOWN".
- **inlet_heating_water_temp** [_float_, unit = "°C", default = 50]: Inlet heating water temperature used when "water_source" is "UNKNOWN".
- **water_flow_control** [_option_, default = "ON_OFF", options = ["ON_OFF","PROPORTIONAL"]]: If the selected option is "ON_OFF" the coil will operate at design water flow the fraction of time necessary to give the sensible load (F_load) and zero flow the rest of the time. If we select "PROPORTIONAL" it is assumed that the water flow rate is adjusted progressively.
- **economizer** [_option_, default = "NO", options = ["NO","TEMPERATURE","TEMPERATURE_NOT_INTEGRATED","ENTHALPY","ENTHALPY_LIMITED"]]: Free cooling using outside air (economizer). If the option selected is "NO" no economizer will be used, for the other options the economizer see HVAC_DX_system.
- **economizer_DT** [_float_, unit = "ºC", default = 0, min = 0]: For economizers type "TEMPERATURE" and "TEMPERATURE_NOT_INTEGRATED" set the temperature difference between the return air and the outside air at which the economizer starts to operate.
- **economizer_enthalpy_limit** [_float_, unit = "kJ/kg", default = 0, min = 0]: For economizers type ENTHALPY_LIMITED set the maximum outdoor air enthalpy at which the economizer does not operate.
- **reheat** [_boolean_, default = False]: Enable reheat coils for each zone.
- **vav** [_boolean_, default = False]: Enable Variable Air Volume (VAV) control for each zone.
- **reheat_coils** [_component_list_, default = ["not_defined", "not_defined"], component type = Water_coil]: List of reheat coil references for each zone (required if reheat is enabled).
- **reheat_water_source** [_option_, default = "UNKNOWN", options = ["UNKNOWN","WATER_SYSTEM"]]: Same behaviour as "water_source" but applied to the reheat coils. If "WATER_SYSTEM" the reheat coils are connected to the "HVAC_water_system" referenced in "reheat_water_system".
- **reheat_water_system** [_component_, default = "not_defined", component type = HVAC_water_system or HVAC_water_circuit]: Reference to the "HVAC_water_system" component that supplies the reheat coils when "reheat_water_source" is "WATER_SYSTEM".

**Example:**
<pre><code class="python">
...

system = osm.components.HVAC_MZW_system("system",project)
param = {
        "spaces": ["space_1", "space_2"],
        "air_flow_fractions": [0.6, 0.4],
        "cooling_coil": "cooling_coil",
        "heating_coil": "heating_coil",
        "supply_fan": "supply_fan",
        "air_flow": 0.5,
        "outdoor_air_fraction": "0.2",
        "cooling_water_flow": 5e-4,
        "supply_cooling_setpoint": "13",
        "supply_heating_setpoint": "40",
        "spaces_setpoint": ["22", "20"],
        "system_on_off": "1",
        "vav": True,
        "reheat": True,
        "reheat_coils": ["reheat_coil_1", "reheat_coil_2"]
}
system.set_parameters(param)
</code></pre>

#### Variables

After the simulation we will have the following variables of this component:

- __state__ [flag]: Operation of the system: off (0), heating (1), heating at maximum capacity (2), cooling (-1), cooling at maximum capacity (-2), venting (3).
- __Q_sensible__ [W]: Sensible heat supplied by the main coil, positive for heating and negative for cooling.
- __Q_latent__ [W]: Latent heat removed by the coil, positive for dehumidification.
- __Q_total__ [W]: Total heat supplied by the main coil, sensible + latent.
- __supply_heating_setpoint__ [°C]: Supply air heating setpoint temperature.
- __supply_cooling_setpoint__ [°C]: Supply air cooling setpoint temperature.
- __supply_fan_power__ [W]: Electrical power consumed by the supply fan.
- __return_fan_power__ [W]: Electrical power consumed by the return fan.
- __m_air_flow__ [kg/s]: Total dry air mass flow rate at coil inlet.
- __m_return_air_flow__ [kg/s]: Total dry air mass flow rate in return air.
- __F_flow__ [frac]: Total system air flow fraction (for VAV systems).
- __outdoor_air_fraction__ [frac]: Fraction of outside air in supply air.
- __T_OA__ [ºC]: Outdoor air dry bulb temperature.
- __T_OAwb__ [ºC]: Outdoor wet bulb temperature.
- __T_MA__ [ºC]: Mixed air dry bulb temperature, at the coil inlet.
- __T_MAwb__ [ºC]: Mixed air wet bulb temperature, at the coil inlet.
- __T_ZA__ [ºC]: Mixed zone air temperature (weighted average from all zones).
- __T_RA__ [ºC]: Return air dry bulb temperature (after return fan if present).
- __w_RA__ [g/kg]: Return air absolute humidity.
- __F_load__ [frac]: Partial load state of the system, calculated as the thermal power supplied at a given instant divided by the cooling or heating capacity at the current operation conditions.
- __T_CA__ [ºC]: Coil outlet air dry bulb temperature.
- __w_CA__ [g/kg]: Coil outlet air absolute humidity.
- __T_SA__ [ºC]: Supply air dry bulb temperature (after supply fan).
- __w_SA__ [g/kg]: Supply air absolute humidity.
- __T_iw__ [ºC]: Coil inlet water temperature.
- __T_ow__ [ºC]: Coil outlet water temperature.
- __T_ADP__ [ºC]: ADP (Apparatus Dew Point) temperature of the coil.
- __epsilon__ [frac]: Coil effectiveness.
- __epsilon_adp__ [frac]: Coil ADP effectiveness = 1 - Bypass Factor.
- __T_HR__ [ºC]: Outdoor air temperature after the heat recovery (with heat recovery).
- __w_HR__ [g/kg]: Outdoor air absolute humidity after the heat recovery.
- __T_EA__ [ºC]: Exhaust air after the heat recovery.
- __m_exhaust_air_flow__ [kg/s]: Dry air mass flow exhausted through the heat recovery (the return air not recirculated).
- __Q_heat_recovery__ [W]: Sensible heat given by the heat recovery to the outdoor air, positive heating it and negative cooling it.
- __Q_heat_recovery_latent__ [W]: Latent heat given to the outdoor air (positive humidifying it).
- __F_heat_recovery__ [frac]: Part of the recovery used (1 - bypass).
- __heat_recovery_power__ [W]: Electric power of the heat recovery (wheel motor, controls), in air transport.

For each space (i = 0, 1, 2, ...):
- __spaces_setpoint_i__ [°C]: Temperature setpoint for space i.
- __Q_reheat_i__ [W]: Reheat power supplied to space i (if reheat enabled).
- __T_SA_i__ [ºC]: Supply air temperature to space i (after reheat if enabled).
- __m_air_flow_i__ [kg/s]: Air mass flow rate supplied to space i.
- __F_flow_i__ [frac]: Air flow fraction for space i (relative to nominal flow).











