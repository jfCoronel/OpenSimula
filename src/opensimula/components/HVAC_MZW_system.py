import numpy as np
from opensimula.Message import Message
from opensimula.Parameters import (
    Parameter_boolean,
    Parameter_component,
    Parameter_component_list,
    Parameter_float,
    Parameter_float_list,
    Parameter_variable_list,
    Parameter_math_exp,
    Parameter_math_exp_list,
    Parameter_options,
    Parameter_options_list,
)
from opensimula.Component import Component
from opensimula.Variable import Variable
import psychrolib as sicro
from opensimula.comfort import Zone_control
from opensimula.energy import Energy_use, mode_from_state, positive, where


class HVAC_MZW_system(Component):  # HVAC Multizone Water system
    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "HVAC_MZW_system"
        self.parameter("description").value = "HVAC Multizone Water system"
        self.add_parameter(
            Parameter_component_list(
                "spaces", ["not_defined", "not_defined"], ["Space", "Load_space"]
            )
        )
        self.add_parameter(
            Parameter_float_list(
                "air_flow_fractions", [0.5, 0.5], min=0, max=1, unit="frac"
            )
        )
        self.add_parameter(
            Parameter_component("cooling_coil", "not_defined", ["Water_coil"])
        )
        self.add_parameter(
            Parameter_component("heating_coil", "not_defined", ["Water_coil"])
        )
        self.add_parameter(
            Parameter_component("supply_fan", "not_defined", ["Fan"])
        )
        self.add_parameter(
            Parameter_component("return_fan", "not_defined", ["Fan"])
        )
        self.add_parameter(
            Parameter_component("heat_recovery", "not_defined", ["Heat_recovery"])
        )
        # where the air of each zone goes: to the zone, or to the inlet of its terminal
        self.add_parameter(Parameter_options_list("supply_to", [], ["SPACE", "TERMINAL"]))
        self.add_parameter(Parameter_float("air_flow", 1, "m³/s", min=0))
        self.add_parameter(
            Parameter_float("return_air_flow", 1, "m³/s", min=0)
        )  # Not used when return fan is not defined
        self.add_parameter(
            Parameter_float_list(
                "return_air_flow_fractions", [0.5, 0.5], min=0, max=1, unit="frac"
            )
        )
        self.add_parameter(
            Parameter_float_list(
                "min_air_flow_fractions", [0.3333, 0.4286], min=0, max=1, unit="frac"
            )
        )
        self.add_parameter(Parameter_math_exp("outdoor_air_fraction", "0", "frac"))
        self.add_parameter(Parameter_math_exp("outdoor_air_flow", "0", "m³/s"))
        self.add_parameter(Parameter_variable_list("input_variables", []))
        self.add_parameter(Parameter_math_exp("supply_heating_setpoint", "10", "°C"))
        self.add_parameter(Parameter_math_exp("supply_cooling_setpoint", "15", "°C"))
        self.add_parameter(
            Parameter_options("heating_setpoint_position", "SYSTEM_OUTPUT", ["SYSTEM_OUTPUT", "COIL_OUTPUT"])
        )
        self.add_parameter(
            Parameter_options("cooling_setpoint_position", "SYSTEM_OUTPUT", ["SYSTEM_OUTPUT", "COIL_OUTPUT"])
        )

        self.add_parameter(
            Parameter_math_exp_list("spaces_setpoint", ["20", "20"], "°C")
        )
        self.add_parameter(Parameter_math_exp("system_on_off", "1", "on/off"))
        self.add_parameter(
            Parameter_options("fan_operation", "CONTINUOUS", ["CONTINUOUS", "CYCLING"])
        )
        self.add_parameter(
            Parameter_options("water_source", "UNKNOWN", ["UNKNOWN", "WATER_SYSTEM"])
        )
        self.add_parameter(
            Parameter_component("cooling_water_system", "not_defined", ["HVAC_water_system", "HVAC_water_circuit"])
        )
        self.add_parameter(
            Parameter_component("heating_water_system", "not_defined", ["HVAC_water_system", "HVAC_water_circuit"])
        )
        self.add_parameter(Parameter_float("cooling_water_flow", 1, "dm³/s", min=0))
        self.add_parameter(Parameter_float("heating_water_flow", 1, "dm³/s", min=0))
        self.add_parameter(Parameter_float("inlet_cooling_water_temp", 7, "ºC"))
        self.add_parameter(Parameter_float("inlet_heating_water_temp", 50, "ºC"))
        self.add_parameter(
            Parameter_options(
                "water_flow_control", "ON_OFF", ["ON_OFF", "PROPORTIONAL"]
            )
        )
        self.add_parameter(
            Parameter_options(
                "economizer",
                "NO",
                [
                    "NO",
                    "TEMPERATURE",
                    "TEMPERATURE_NOT_INTEGRATED",
                    "ENTHALPY",
                    "ENTHALPY_LIMITED",
                ],
            )
        )
        self.add_parameter(Parameter_float("economizer_DT", 0, "ºC", min=0))
        self.add_parameter(
            Parameter_float("economizer_enthalpy_limit", 0, "kJ/kg", min=0)
        )
        self.add_parameter(Parameter_boolean("reheat", False))
        self.add_parameter(Parameter_boolean("vav", False))
        self.add_parameter(
            Parameter_component_list(
                "reheat_coils", ["not_defined", "not_defined"], ["Water_coil"]
            )
        )
        self.add_parameter(
            Parameter_options("reheat_water_source", "UNKNOWN", ["UNKNOWN", "WATER_SYSTEM"])
        )
        self.add_parameter(
            Parameter_component("reheat_water_system", "not_defined", ["HVAC_water_system", "HVAC_water_circuit"])
        )


        # Variables
        self.add_variable(
            Variable("state", unit="flag")
        )  # 0: 0ff, 1: Heating, 2: Heating max cap, -1:Cooling, -2:Cooling max cap, 3: Venting
        self.add_variable(Variable("T_OA", unit="°C"))
        self.add_variable(Variable("T_OAwb", unit="°C"))
        self.add_variable(Variable("T_MA", unit="°C"))
        self.add_variable(Variable("T_MAwb", unit="°C"))
        self.add_variable(Variable("F_load", unit="frac"))
        self.add_variable(Variable("F_flow", unit="frac"))
        self.add_variable(Variable("outdoor_air_fraction", unit="frac"))
        self.add_variable(Variable("m_air_flow", unit="kg/s"))
        self.add_variable(Variable("m_return_air_flow", unit="kg/s"))
        self.add_variable(Variable("T_SA", unit="°C"))
        self.add_variable(Variable("w_SA", unit="g/kg"))
        self.add_variable(Variable("T_CA", unit="°C"))
        self.add_variable(Variable("w_CA", unit="g/kg"))
        self.add_variable(Variable("Q_sensible", unit="W"))
        self.add_variable(Variable("Q_latent", unit="W"))
        self.add_variable(Variable("Q_total", unit="W"))
        self.add_variable(Variable("supply_fan_power", unit="W"))
        self.add_variable(Variable("return_fan_power", unit="W"))
        self.add_variable(Variable("supply_heating_setpoint", unit="°C"))
        self.add_variable(Variable("supply_cooling_setpoint", unit="°C"))
        self.add_variable(Variable("epsilon", unit="frac"))
        self.add_variable(Variable("epsilon_adp", unit="frac"))
        self.add_variable(Variable("T_iw", unit="°C"))
        self.add_variable(Variable("T_ow", unit="°C"))
        self.add_variable(Variable("T_ADP", unit="°C"))
        self.add_variable(
            Variable("T_ZA", unit="°C")
        )  # Return air temperature, zone mixture
        self.add_variable(
            Variable("T_RA", unit="°C")
        )  # Return air temperature, after fan
        self.add_variable(Variable("w_RA", unit="g/kg"))
        # heat recovery: outdoor air after it, exhaust air after it, heat given to the
        # outdoor air and part of the recovery used
        self.add_variable(Variable("T_HR", unit="°C"))
        self.add_variable(Variable("w_HR", unit="g/kg"))
        self.add_variable(Variable("T_EA", unit="°C"))
        self.add_variable(Variable("m_exhaust_air_flow", unit="kg/s"))
        self.add_variable(Variable("Q_heat_recovery", unit="W"))
        self.add_variable(Variable("Q_heat_recovery_latent", unit="W"))
        self.add_variable(Variable("F_heat_recovery", unit="frac"))
        self.add_variable(Variable("heat_recovery_power", unit="W"))

    def check(self):
        errors = super().check()
        # Test spaces
        if len(self.parameter("spaces").value) == 0 or any(
            x == "not_defined" for x in self.parameter("spaces").value
        ):
            msg = "spaces have not been correctly defined"
            errors.append(Message(msg, "ERROR"))
        # Test air fractions
        if len(self.parameter("air_flow_fractions").value) != len(
            self.parameter("spaces").value
        ):
            msg = "air_flow_fractions must have the same number of elements as spaces"
            errors.append(Message(msg, "ERROR"))
        # Test air fractions sum equal to 1
        if abs(sum(self.parameter("air_flow_fractions").value) - 1) > 0.0001:
            msg = "air_flow_fractions must sum equal to 1"
            errors.append(Message(msg, "ERROR"))
        # Test return air fractions
        if len(self.parameter("return_air_flow_fractions").value) != len(
            self.parameter("spaces").value
        ):
            msg = "return_air_flow_fractions must have the same number of elements as spaces"
            errors.append(Message(msg, "ERROR"))
        # Test air fractions sum equal to 1
        if abs(sum(self.parameter("return_air_flow_fractions").value) - 1) > 0.0001:
            msg = "return_air_flow_fractions must sum equal to 1"
            errors.append(Message(msg, "ERROR"))
        # Test supply fan defined
        if self.parameter("supply_fan").value == "not_defined":
            msg = (
                f"{self.parameter('name').value}, must define its supply fan equipment."
            )
            errors.append(Message(msg, "ERROR"))
        # Test cooling water system defined
        if self.parameter("water_source").value == "WATER_SYSTEM" and self.parameter("cooling_water_system").value == "not_defined":
            msg = (
                f"{self.parameter('name').value}, must define its cooling water system."
            )
            errors.append(Message(msg, "ERROR"))
        # Test heating water system defined
        if self.parameter("water_source").value == "WATER_SYSTEM" and self.parameter("heating_water_system").value == "not_defined":
            msg = (
                f"{self.parameter('name').value}, must define its heating water system."
            )
            errors.append(Message(msg, "ERROR"))
        # Test reheat water system defined
        if self.parameter("reheat_water_source").value == "WATER_SYSTEM" and self.parameter("reheat_water_system").value == "not_defined":
            msg = (
                f"{self.parameter('name').value}, must define its reheat water system."
            )
            errors.append(Message(msg, "ERROR"))
        # Primary air to the terminals: constant volume without reheat
        supply_to = self.parameter("supply_to").value
        if supply_to and len(supply_to) not in (1, len(self.parameter("spaces").value)):
            msg = f"{self.parameter('name').value}, supply_to must have one value for each space (or one for all of them)."
            errors.append(Message(msg, "ERROR"))
        if "TERMINAL" in supply_to and (self.parameter("vav").value or self.parameter("reheat").value):
            msg = f"{self.parameter('name').value}, supply_to TERMINAL needs constant volume without reheat."
            errors.append(Message(msg, "ERROR"))
        # Test minimum outdoor air given only once
        if _not_zero(self.parameter("outdoor_air_fraction").value) and _not_zero(
            self.parameter("outdoor_air_flow").value
        ):
            msg = f"{self.parameter('name').value}, outdoor_air_fraction and outdoor_air_flow cannot be used at the same time."
            errors.append(Message(msg, "ERROR"))
        # VAV systems get the outdoor air from the return air flow
        if self.parameter("vav").value and _not_zero(self.parameter("outdoor_air_flow").value):
            msg = f"{self.parameter('name').value}, outdoor_air_flow cannot be used in VAV systems."
            errors.append(Message(msg, "ERROR"))
        # Test file_met defined
        if self.project().parameter("simulation_file_met").value == "not_defined":
            msg = f"{self.parameter('name').value}, file_met must be defined in the project 'simulation_file_met'."
            errors.append(Message(msg, "ERROR"))

        return errors

    def pre_simulation(self, n_time_steps, delta_t):
        # Add variables before pre_simulation of Component
        self.spaces = self.parameter("spaces").component
        for i in range(len(self.spaces)):
            self.add_variable(Variable(f"spaces_setpoint_{i}", unit="°C"))
            self.add_variable(Variable(f"Q_reheat_{i}", unit="W"))
            self.add_variable(Variable(f"T_SA_{i}", unit="°C"))
            self.add_variable(Variable(f"m_air_flow_{i}", unit="kg/s"))
            self.add_variable(Variable(f"F_flow_{i}", unit="frac"))

        super().pre_simulation(n_time_steps, delta_t)
        # Sicro
        sicro.SetUnitSystem(sicro.SI)
        self.props = self._sim_.props
        self.file_met = self.project().parameter("simulation_file_met").component

        # Parameters
        self.air_flow_fractions = self.parameter("air_flow_fractions").value
        self.return_air_flow_fractions = self.parameter(
            "return_air_flow_fractions"
        ).value
        self.min_air_flow_fractions = self.parameter("min_air_flow_fractions").value
        self.c_coil = self.parameter("cooling_coil").component
        self.h_coil = self.parameter("heating_coil").component
        self.supply_fan = self.parameter("supply_fan").component
        self.return_fan = self.parameter("return_fan").component
        self.heat_recovery = self.parameter("heat_recovery").component
        supply_to = list(self.parameter("supply_to").value) or ["SPACE"]
        if len(supply_to) == 1:
            supply_to = supply_to * len(self.spaces)
        self.to_terminal = [x == "TERMINAL" for x in supply_to]
        self.air_flow = self.parameter("air_flow").value
        self.return_air_flow = self.parameter("return_air_flow").value
        self.reheat_coils = self.parameter("reheat_coils").component

        # Water flows and temperatures
        self.cooling_water_flow = self.parameter("cooling_water_flow").value/1000 # Convert to m³/s 
        self.heating_water_flow = self.parameter("heating_water_flow").value/1000 # Convert to m³/s
        self.cooling_water_temp = self.parameter("inlet_cooling_water_temp").value
        self.heating_water_temp = self.parameter("inlet_heating_water_temp").value
        self.reheat_water_temp = self.heating_water_temp
        # Water systems: the inlet water temperatures come from them in each iteration
        from_system = self.parameter("water_source").value == "WATER_SYSTEM"
        self.heating_ws = self.parameter("heating_water_system").component if from_system else None
        self.cooling_ws = self.parameter("cooling_water_system").component if from_system else None
        reheat_from_system = self.parameter("reheat_water_source").value == "WATER_SYSTEM"
        self.reheat_ws = self.parameter("reheat_water_system").component if reheat_from_system else None
        self.rho_MA = self.props["RHO_A"]
        # Fan operation
        self.fan_operation = self.parameter("fan_operation").value
        # adp model
        self.water_flow_control = self.parameter("water_flow_control").value
        # VAV, REHEAT
        self.is_vav = self.parameter("vav").value
        self.is_reheat = self.parameter("reheat").value
        self.zone_exhaust_flow = np.zeros(len(self.spaces)) # Zone exhaust air flow 
        for i in range(len(self.spaces)):
            self.zone_exhaust_flow[i] = (self.air_flow * self.air_flow_fractions[i]
            ) - (self.return_air_flow * self.return_air_flow_fractions[i])

    def pre_iteration(self, time_index, date, daylight_saving):
        super().pre_iteration(time_index, date, daylight_saving)
        # Outdoor air
        self.T_OA = self.file_met.variable("temperature").values[time_index]
        self.T_OAwb = self.file_met.variable("wet_bulb_temp").values[time_index]
        self.w_OA = self.file_met.variable("abs_humidity").values[time_index]
        self.variable("T_OA").values[time_index] = self.T_OA
        self.variable("T_OAwb").values[time_index] = self.T_OAwb
        self.rho_OA = 1 / sicro.GetMoistAirVolume(
            self.T_OA, self.w_OA / 1000, self.props["ATM_PRESSURE"]
        )

        # variables dictonary
        var_dic = self.get_parameter_variable_dictionary(time_index)
        # outdoor air fraction
        self.F_OA_min = self.parameter("outdoor_air_fraction").evaluate(var_dic)
        self.F_OA = self.F_OA_min
        self.V_OA = self.parameter("outdoor_air_flow").evaluate(var_dic)
        # setpoints
        self.T_heat_sp = self.parameter("supply_heating_setpoint").evaluate(var_dic)
        self.variable("supply_heating_setpoint").values[time_index] = self.T_heat_sp
        self.T_cool_sp = self.parameter("supply_cooling_setpoint").evaluate(var_dic)
        self.variable("supply_cooling_setpoint").values[time_index] = self.T_cool_sp
        if self.is_reheat or self.is_vav:
            self.T_space_sp = []
            for i in range(len(self.parameter("spaces").value)):
                val = self.parameter("spaces_setpoint").evaluate(i, var_dic)
                self.T_space_sp.append(val)
                self.variable(f"spaces_setpoint_{i}").values[time_index] = val
        # on/off
        self.on_off = self.parameter("system_on_off").evaluate(var_dic)
        if self.on_off == 0:
            self.state = 0
            self.variable("state").values[time_index] = 0
            self.on_off = False
        else:
            self.on_off = True
        # Starting with the system venting
        self.F_load = 0
        self.epsilon = 0
        self.epsilon_adp = 0
        # Initial mass flows
        self.m_air_supply = self.air_flow * self.props["RHO_A"]

        self.F_flow_total = 1.0 # Total flow fraction
        self._reset_heat_recovery()
        self.F_flow = np.ones(len(self.spaces)) # Flow fraction for each space

    def iteration(self, time_index, date, daylight_saving, n_iter):
        super().iteration(time_index, date, daylight_saving, n_iter)
        if self.on_off:
            self.F_econo = 0.0
            self._calculate_return_air(time_index)
            self._calculate_mixed_air(self.F_OA)
            self._calculate_required_Q()
            if self.parameter("economizer").value != "NO":
                self._simulate_economizer()  # Calculation of new f_oa
                self._calculate_mixed_air(self.F_OA+self.F_econo)
                self._calculate_required_Q()
            self._simulate_system()
            self._send_air_to_spaces(time_index)
            self._send_water_to_systems()
        return True

    def _send_water_to_systems(self):
        # Loads of the coils to the water systems (positive when the coil heats the
        # water); flow: the design one the fraction of the time (ON_OFF) or of the
        # flow (PROPORTIONAL, estimated) the coil works
        if self.heating_ws is not None and self.state in (1, 2):
            self.heating_ws.add_coil_load(
                -self.Q_coil, self.parameter("heating_water_flow").value * self.F_load
            )
        elif self.cooling_ws is not None and self.state in (-1, -2):
            self.cooling_ws.add_coil_load(  # sensible and latent heat (condensation)
                -self.Q_coil - self.M_w * self.props["LAMBDA"],
                self.parameter("cooling_water_flow").value * self.F_load,
            )
        if self.reheat_ws is not None and self.is_reheat:
            Q = float(np.sum(self.Q_reheat))
            if Q > 0:
                self.reheat_ws.add_coil_load(-Q, self._reheat_flow)

    def _calculate_return_air(self, time_index):
        v_return = 0
        self.T_ZA = 0
        self.w_RA = 0
        for i in range(len(self.spaces)):
            space = self.spaces[i]
            v_return_i = (self.air_flow * self.air_flow_fractions[i] * self.F_flow[i]
                        - self.zone_exhaust_flow[i])
            if v_return_i < 0:
                v_return_i = 0  # No negative return air    
            v_return += v_return_i
            self.T_ZA += v_return_i * space.variable("temperature").values[time_index]
            self.w_RA += v_return_i * space.variable("abs_humidity").values[time_index]
        self.T_ZA /= v_return
        self.w_RA /= v_return
        rho_ZA = 1 / sicro.GetMoistAirVolume(self.T_ZA, self.w_RA / 1000, self.props["ATM_PRESSURE"])
        self.m_return_zones = v_return * rho_ZA  # air coming back from the zones

        # Calculate F_OA based on return air flow
        if self.is_vav:
            self.F_OA = (self.air_flow * self.F_flow_total - v_return) / (self.air_flow* self.F_flow_total)
            # with the return equal to the supply the rounding may leave it slightly
            # negative, and the mixed air humidity with it
            self.F_OA = min(max(self.F_OA, 0.0), 1.0)
        elif self.V_OA > 0:
            self._set_outdoor_air_from_flow(rho_ZA)

        # Zone mass balance: the minimum outdoor air is exhausted from the zones
        self.m_return = self.m_air_supply * (1 - self.F_OA)
        if self.return_fan is None or self.m_return <= 0:  # No return fan
            self.T_RA = self.T_ZA
        else:
            # Calculate flow fraction in return fan
            Q_return_fan = self._get_fan_power(
                "return", self.F_load, v_return/self.return_air_flow
            )
            self.T_RA = Q_return_fan / (self.m_return * self.props["C_PA"]) + self.T_ZA
          

    def _set_outdoor_air_from_flow(self, rho_ZA):
        # Outdoor air flow given at zone air conditions (the air exhausted from the zones)
        self.F_OA_min = min(self.V_OA * rho_ZA / self.m_air_supply, 1)
        self.F_OA = self.F_OA_min

    def _calculate_mixed_air(self, f_oa):
        # Mixed air, with the outdoor air after the heat recovery
        T_o, w_o = self._recover_heat(f_oa)
        self.T_MA, self.w_MA, self.T_MAwb = self._mix_air(f_oa, T_o, w_o, self.T_RA, self.w_RA)

    # _______________ heat recovery _______________
    def _reset_heat_recovery(self):
        self.T_HR, self.w_HR = self.T_OA, self.w_OA
        self.T_EA = self.Q_hr = self.Q_hr_latent = self.F_hr = self.m_exhaust = 0.0

    def _recover_heat(self, f_oa):
        """Outdoor air after the heat recovery, between it and the air exhausted
        through the system (the return air not recirculated), and the part of the
        recovery used (its control)."""
        self._reset_heat_recovery()
        self.T_EA = self.T_RA
        if self.heat_recovery is None:
            return self.T_OA, self.w_OA
        m_oa = f_oa * self.m_air_supply
        m_exhaust = max(self.m_return_zones - self.m_air_supply * (1 - f_oa), 0.0)

        def mixed(fraction):
            T, w, T_e, w_e = self.heat_recovery.recover(m_oa, self.T_OA, self.w_OA, m_exhaust,
                                                        self.T_RA, self.w_RA, fraction)
            return f_oa * T + (1 - f_oa) * self.T_RA, (T, w, T_e)

        fraction = 1.0
        if self.heat_recovery.parameter("control").value == "SUPPLY_SETPOINTS":
            # only the recovery that brings the mixed air towards the supply setpoints
            low, high = self._mixed_air_band()
            T_0, _ = mixed(0.0)
            T_1, _ = mixed(1.0)
            if T_0 < low and T_1 > T_0:
                fraction = min(1.0, (low - T_0) / (T_1 - T_0))
            elif T_0 > high and T_1 < T_0:
                fraction = min(1.0, (T_0 - high) / (T_0 - T_1))
            else:
                fraction = 0.0
        _, (T, w, T_e) = mixed(fraction)
        self.m_exhaust = m_exhaust
        if m_oa > 0 and m_exhaust > 0 and fraction > 0:
            self.F_hr = fraction
            self.T_HR, self.w_HR, self.T_EA = T, w, T_e
            self.Q_hr = m_oa * self.props["C_PA"] * (T - self.T_OA)
            self.Q_hr_latent = m_oa * (w - self.w_OA) / 1000 * self.props["LAMBDA"]
        return self.T_HR, self.w_HR

    def _mixed_air_band(self):
        """Mixed air temperatures that give the supply setpoints (without coils)."""
        dT_fan = self._get_fan_power("supply", self.F_load, self.F_flow_total) / (
            self.m_air_supply * self.props["C_PA"])
        low = self.T_heat_sp - (dT_fan if self.parameter("heating_setpoint_position").value == "SYSTEM_OUTPUT" else 0)
        high = self.T_cool_sp - (dT_fan if self.parameter("cooling_setpoint_position").value == "SYSTEM_OUTPUT" else 0)
        return low, max(low, high)

    def _mix_air(self, f, T1, w1, T2, w2):
        T = f * T1 + (1 - f) * T2
        w = f * w1 + (1 - f) * w2
        if T > 100:
            T_wb = 50  # Inventado
        else:
            T_wb = sicro.GetTWetBulbFromHumRatio(
                T, w / 1000, self.props["ATM_PRESSURE"]
            )
        return (T, w, T_wb)

    def _calculate_required_Q(self):
        # Calculate the required Q to mantain the supply air temperature (0 when the
        # mixed air is between the setpoints)
        self.Q_required = 0
        T_with_fan = (
            self._get_fan_power("supply", self.F_load, self.F_flow_total)
            /(self.m_air_supply*self.props["C_PA"])
            + self.T_MA
        )
        if self.parameter("heating_setpoint_position").value == "SYSTEM_OUTPUT":
          if T_with_fan < self.T_heat_sp:
            self.Q_required = self.m_air_supply * self.props["C_PA"] * (self.T_heat_sp - T_with_fan)
        elif self.parameter("heating_setpoint_position").value == "COIL_OUTPUT":
           if self.T_MA < self.T_heat_sp:
               self.Q_required = self.m_air_supply * self.props["C_PA"] * (self.T_heat_sp - self.T_MA)
    
        if self.parameter("cooling_setpoint_position").value == "SYSTEM_OUTPUT":
          if T_with_fan > self.T_cool_sp:
            self.Q_required = self.m_air_supply * self.props["C_PA"] * (self.T_cool_sp - T_with_fan)
        elif self.parameter("cooling_setpoint_position").value == "COIL_OUTPUT":
           if self.T_MA > self.T_cool_sp:
               self.Q_required = self.m_air_supply * self.props["C_PA"] * (self.T_cool_sp - self.T_MA)

        if abs(self.Q_required) < 0.0001:  # Problems with convergence
            self.Q_required = 0

    def _get_fan_power(self, fan, f_load, f_flow=1):
        if self.is_vav:
            if fan == "supply":
                return self.supply_fan.get_power(self.air_flow * f_flow)
            elif fan == "return":
                if self.return_fan is None:  # No return fan
                    return 0
                else:
                    return self.return_fan.get_power(self.return_air_flow * f_flow)
        else:
            if fan == "supply":
                if self.fan_operation == "CONTINUOUS":
                    return self.supply_fan.get_power(self.air_flow)
                elif self.fan_operation == "CYCLING":
                    return self.supply_fan.get_power(self.air_flow) * f_load
            elif fan == "return":
                if self.return_fan is None:  # No return fan
                    return 0
                else:
                    if self.fan_operation == "CONTINUOUS":
                        return self.return_fan.get_power(self.return_air_flow)
                    elif self.fan_operation == "CYCLING":
                        return self.return_fan.get_power(self.return_air_flow) * f_load

    def _simulate_economizer(self):
        if (self.parameter("economizer").value == "TEMPERATURE" or self.parameter("economizer").value == "TEMPERATURE_NOT_INTEGRATED"):
            on_economizer = (self.T_OA < self.T_RA - self.parameter("economizer_DT").value)
        elif self.parameter("economizer").value == "ENTHALPY":
            h_OA = sicro.GetMoistAirEnthalpy(self.T_OA, self.w_OA / 1000)
            h_RA = sicro.GetMoistAirEnthalpy(self.T_RA, self.w_RA / 1000)
            on_economizer = h_OA < h_RA
        elif self.parameter("economizer").value == "ENTHALPY_LIMITED":
            h_OA = sicro.GetMoistAirEnthalpy(self.T_OA, self.w_OA / 1000)
            on_economizer = (h_OA < self.parameter("economizer_enthalpy_limit").value * 1000)

        if on_economizer:
            if self.Q_required < 0:
                # more outdoor air in place of return air: the mixed air changes by
                # (T_OA - T_RA) per unit of outdoor air fraction
                mrhocp = self.m_air_supply * self.props["C_PA"]
                Q_rest_oa = mrhocp * (1 - self.F_OA) * (self.T_OA - self.T_RA)
                if Q_rest_oa < self.Q_required:
                    # the outdoor air that brings the mixed air to the setpoint
                    self.F_econo = self.Q_required / (mrhocp * (self.T_OA - self.T_RA))
                else:
                    if (self.parameter("economizer").value== "TEMPERATURE_NOT_INTEGRATED"):
                        self.F_econo = 0.0
                    else:
                        self.F_econo = 1 - self.F_OA
            elif self.Q_required > 0:  # Heating
                self.F_econo = 0.0
        else:
            self.F_econo = 0.0

    def _simulate_system(self):
        heating = self.h_coil is not None and self.Q_required > 0
        cooling = self.c_coil is not None and self.Q_required < 0
        # From a water system: no heating (cooling) if it is off or its water is
        # colder (warmer) than the mixed air
        if heating and self.heating_ws is not None:
            self.heating_water_temp = self.heating_ws.get_heating_coil_inlet_T()
            heating = self.heating_ws.can_heat() and self.heating_water_temp >= self.T_MA
        if cooling and self.cooling_ws is not None:
            self.cooling_water_temp = self.cooling_ws.get_cooling_coil_inlet_T()
            cooling = self.cooling_ws.can_cool() and self.cooling_water_temp <= self.T_MA
        if heating:
            self._simulate_heating()
        elif cooling:
            self._simulate_cooling()
        else:  # Venting
            self.state = 3
            self.F_load = 0
            self.Q_coil = 0
            self.T_CA = self.T_MA
            self.w_CA = self.w_MA
        # Calculate supply air temperature with fan power
        self.T_SA = self.T_CA + self._get_fan_power("supply", self.F_load, self.F_flow_total
            ) / (self.m_air_supply * self.props["C_PA"])
        self.w_SA = self.w_CA
        self.T_SAwb = sicro.GetTWetBulbFromHumRatio(
            self.T_SA, self.w_SA / 1000, self.props["ATM_PRESSURE"]
        )

    def _simulate_heating(self):
        capacity, self.epsilon = self.h_coil.get_heating_capacity(
            self.T_MA,
            self.T_MAwb,
            self.heating_water_temp,
            self.air_flow * self.F_flow_total,
            self.heating_water_flow,
        )
        self.M_w = 0  # No latent load in heating
        # Q_required is only the coil capacity
        if capacity < self.Q_required:  # Coil capacity is not enough
            self.F_load = 1
            self.Q_coil = capacity
            self.state = 2
        else:
            self.Q_coil = self.Q_required
            self.F_load = self.Q_coil / capacity
            self.state = 1
        self.T_CA = self.T_MA + self.Q_coil / (self.m_air_supply * self.props["C_PA"])
        self.w_CA = self.w_MA

    def _simulate_cooling(self):
        capacity_sen, capacity_lat, self.T_ADP, self.epsilon, self.epsilon_adp = (
            self.c_coil.get_cooling_capacity(
                self.T_MA,
                self.T_MAwb,
                self.cooling_water_temp,
                self.air_flow * self.F_flow_total,
                self.cooling_water_flow,
            )
        )
        Q_required = -self.Q_required
        # Q_required is only the coil capacity
        if capacity_sen < Q_required:  # Coil capacity is not enough
            self.state = -2
            self.F_load = 1
            self.Q_coil = -capacity_sen
            self.T_CA = self.T_MA + self.Q_coil / (
                self.m_air_supply * self.props["C_PA"]
            )
            self.M_w = -(capacity_lat) / self.props["LAMBDA"]
        else:
            self.state = -1
            self.Q_coil = -Q_required
            self.F_load = Q_required / capacity_sen
            self.T_CA = self.T_MA + self.Q_coil / (
                self.m_air_supply * self.props["C_PA"]
            )
            if self.water_flow_control == "ON_OFF":
                self.M_w = -(capacity_lat * self.F_load) / self.props["LAMBDA"]
            elif self.water_flow_control == "PROPORTIONAL":
                Q_lat, self.T_ADP, self.epsilon_adp = (
                    self.c_coil.get_latent_cooling_load(
                        self.T_MA,
                        self.T_MAwb,
                        self.cooling_water_temp,
                        self.air_flow * self.F_flow_total,
                        self.cooling_water_flow,
                        self.T_CA,
                    )
                )
                self.M_w = -Q_lat / self.props["LAMBDA"]
        self.w_CA = self.M_w / self.m_air_supply + self.w_MA
        # Test saturation
        w_sat = sicro.GetSatHumRatio(self.T_CA, self.props["ATM_PRESSURE"])*1000
        if self.w_CA > w_sat:
            self.w_CA = w_sat
            self.M_w = (self.w_CA - self.w_MA) * self.m_air_supply

    def _send_air_to_spaces(self, time_index):
        self.Q_reheat = np.zeros(len(self.spaces))
        self._reheat_flow = 0  # dm³/s, to the reheat water system
        reheat_available = True
        if self.is_reheat and self.reheat_ws is not None:
            self.reheat_water_temp = self.reheat_ws.get_heating_coil_inlet_T()
            reheat_available = self.reheat_ws.can_heat() and self.reheat_water_temp > self.T_SA
        self.F_flow_total = 0
        self.rho_CA = 1 / sicro.GetMoistAirVolume(
            self.T_CA, self.w_CA / 1000, self.props["ATM_PRESSURE"]
        )
        for i in range(len(self.spaces)):
            air_flow = {
                "name": self.parameter("name").value,
                "M_a": 0,
                "T_a": self.T_SA,
                "w_a": self.w_SA,
                "Q_s": 0,
                "M_w": 0,
            }
            space = self.spaces[i]
            reheat_needed = True
            f_air_flow = 1.0
            # Remove uncontrolled system if exists
            space.del_uncontrol_system(self.parameter("name").value)
            # Add maximun air flow as uncontrolled system
            air_flow["M_a"] = (self.air_flow * self.rho_CA * self.air_flow_fractions[i])
            space.add_uncontrol_system(air_flow)
            if self.to_terminal[i]:  # for the inlet of the terminal (it takes it from the zone)
                space.set_primary_air(air_flow)
            reheat_needed = True
            # VAV control
            if self.is_vav:
                f_air_flow = self._get_vav_supply_fraction_required(i, space, self.air_flow * self.rho_CA * self.air_flow_fractions[i])
                if f_air_flow >= 1.0:
                    reheat_needed = False
                if f_air_flow < self.min_air_flow_fractions[i]:
                    f_air_flow = self.min_air_flow_fractions[i]
                    # Set uncontrolled system with min air flow
                    air_flow["M_a"] = (self.air_flow * self.rho_CA * self.air_flow_fractions[i] * f_air_flow)
                    space.add_uncontrol_system(air_flow)
                    reheat_needed = True
                else:
                    # changing de VAV flow, remove uncontrolled system
                    space.del_uncontrol_system(self.parameter("name").value)
                    reheat_needed = False
                    air_flow["M_a"] = (self.air_flow * self.rho_CA * self.air_flow_fractions[i] * f_air_flow)
                    space.set_control_system(air_flow)
                self.F_flow[i] = f_air_flow
            else:
                self.F_flow[i] = 1.0
            self.F_flow_total += self.air_flow_fractions[i] * f_air_flow
            # Reheat control
            if self.is_reheat:
                reheat_coil = self.reheat_coils[i]
                if reheat_coil is not None and reheat_needed and reheat_available:
                    # Reheat coil
                    water_flow = reheat_coil.parameter(
                        "nominal_heating_water_flow"
                    ).value/1000  # Convert to m³/s
                    capacity, epsilon = reheat_coil.get_heating_capacity(
                        self.T_SA,
                        self.T_SAwb,
                        self.reheat_water_temp,
                        self.air_flow * f_air_flow,
                        water_flow,
                    )
                    Q_reheat_required = self._get_Q_reheat_required(i, space)
                    if capacity > Q_reheat_required:
                        self.Q_reheat[i] = Q_reheat_required
                    else:
                        self.Q_reheat[i] = capacity
                    if capacity > 0:
                        self._reheat_flow += water_flow * 1000 * self.Q_reheat[i] / capacity
                    space.set_control_system(
                        {
                            "M_a": 0,
                            "T_a": 0,
                            "w_a": 0,
                            "Q_s": self.Q_reheat[i],
                            "M_w": 0,
                        }
                    )
        # Update supply mass flow with the new total flow fraction           
        self.m_air_supply = self.air_flow * self.F_flow_total * self.rho_CA
        

    def _get_vav_supply_fraction_required(self, i, space, max_m_air_flow):
        K_t, F_t = space.get_thermal_equation(False)
        T_flo = F_t / K_t
        if T_flo < self.T_space_sp[i]:
            Q_sens_required = K_t * self.T_space_sp[i] - F_t
            Q_system_max = ( max_m_air_flow
                * self.props["C_PA"]
                * (self.T_SA - self.T_space_sp[i])
            )
            Q_sens_system = Q_system_max + Q_sens_required
            vav_supply_fraction = Q_sens_system / Q_system_max
        else:
            vav_supply_fraction = 1.0
        return vav_supply_fraction

    def _get_Q_reheat_required(self, i, space):
        K_t, F_t = space.get_thermal_equation(False)
        T_flo = F_t / K_t
        if T_flo < self.T_space_sp[i]:
            Q_reheat = K_t * self.T_space_sp[i] - F_t
        else:
            Q_reheat = 0
        return Q_reheat

    def post_iteration(self, time_index, date, daylight_saving, converged):
        super().post_iteration(time_index, date, daylight_saving, converged)
        self.variable("state").values[time_index] = self.state
        if self.state != 0:  # on
            self.variable("T_MA").values[time_index] = self.T_MA
            self.variable("T_MAwb").values[time_index] = self.T_MAwb
            self.variable("m_air_flow").values[time_index] = self.m_air_supply
            self.variable("m_return_air_flow").values[time_index] = self.m_return
            self.variable("F_flow").values[time_index] = self.F_flow_total
            for i in range(len(self.parameter("spaces").value)):
                self.variable(f"F_flow_{i}").values[time_index] = self.F_flow[i]
                m_i = (
                    self.air_flow
                    * self.rho_CA
                    * self.air_flow_fractions[i]
                    * self.F_flow[i]
                )
                self.variable(f"m_air_flow_{i}").values[time_index] = m_i
                if self.is_reheat:
                    self.variable(f"Q_reheat_{i}").values[time_index] = self.Q_reheat[i]
                    self.variable(f"T_SA_{i}").values[time_index] = (
                        self.T_SA + self.Q_reheat[i] / (m_i * self.props["C_PA"])
                    )
                else:
                    self.variable(f"T_SA_{i}").values[time_index] = self.T_SA
            self.variable("outdoor_air_fraction").values[time_index] = (self.F_OA+self.F_econo)
            self.variable("T_CA").values[time_index] = self.T_CA
            self.variable("w_CA").values[time_index] = self.w_CA
            self.variable("T_SA").values[time_index] = self.T_SA
            self.variable("w_SA").values[time_index] = self.w_SA
            self.variable("T_ZA").values[time_index] = self.T_ZA
            self.variable("T_RA").values[time_index] = self.T_RA
            self.variable("w_RA").values[time_index] = self.w_RA
            self.variable("F_load").values[time_index] = self.F_load
            if self.heat_recovery is not None:
                values = {"T_HR": self.T_HR, "w_HR": self.w_HR, "T_EA": self.T_EA,
                          "m_exhaust_air_flow": self.m_exhaust,
                          "Q_heat_recovery": self.Q_hr, "Q_heat_recovery_latent": self.Q_hr_latent,
                          "F_heat_recovery": self.F_hr,
                          "heat_recovery_power": self.heat_recovery.parameter("power").value
                          if self.F_hr > 0 else 0.0}
                for key, value in values.items():
                    self.variable(key).values[time_index] = value
            self.variable("supply_fan_power").values[time_index] = self._get_fan_power(
                "supply", self.F_load, self.F_flow_total
            )
            self.variable("return_fan_power").values[time_index] = self._get_fan_power(
                "return", self.F_load, self.F_flow_total
            )
            if self.state == 1 or self.state == 2:  # Heating
                Q_sys = self.Q_coil
                self.variable("Q_sensible").values[time_index] = Q_sys
                self.variable("Q_total").values[time_index] = Q_sys
                self.variable("T_iw").values[time_index] = self.heating_water_temp
                self.variable("T_ow").values[time_index] = (
                    self.heating_water_temp
                    - Q_sys
                    / (
                        self.heating_water_flow
                        * self.props["RHOCP_W"](self.heating_water_temp)
                    )
                )
                self.variable("T_ADP").values[time_index] = 0
                self.variable("epsilon").values[time_index] = self.epsilon
            elif self.state == -1 or self.state == -2:  # Cooling
                Q_s = self.Q_coil
                Q_l = -self.M_w * self.props["LAMBDA"]
                self.variable("Q_sensible").values[time_index] = Q_s
                self.variable("Q_latent").values[time_index] = Q_l
                self.variable("Q_total").values[time_index] = -Q_s + Q_l
                self.variable("T_iw").values[time_index] = self.cooling_water_temp
                self.variable("T_ow").values[time_index] = self.cooling_water_temp + (
                    -Q_s + Q_l
                ) / (
                    self.cooling_water_flow
                    * self.props["RHOCP_W"](self.cooling_water_temp)
                )
                self.variable("T_ADP").values[time_index] = self.T_ADP
                self.variable("epsilon").values[time_index] = self.epsilon
                self.variable("epsilon_adp").values[time_index] = self.epsilon_adp

    def get_energy_use(self):
        """Electricity of the fans (air transport) and, when the coils are not fed
        by a water system, their heat as heat without equipment (thermal).

        Returns:
            list: `Energy_use` items (W at each time step).
        """
        v = self.variable
        state = v("state").values
        uses = [Energy_use("ELECTRICITY", "AIR_TRANSPORT",
                           v("supply_fan_power").values + v("return_fan_power").values
                           + v("heat_recovery_power").values,
                           mode_from_state(state))]
        heating = np.zeros(len(state))
        unknown_coils = self.parameter("water_source").value == "UNKNOWN"
        if unknown_coils:
            heating += where(np.isin(state, [1, 2]), v("Q_sensible").values)
        unknown_reheat = (self.parameter("reheat").value
                          and self.parameter("reheat_water_source").value == "UNKNOWN")
        if unknown_reheat:
            n = len(self.parameter("spaces").component)
            heating += positive(sum(v(f"Q_reheat_{i}").values for i in range(n)))
        if unknown_coils or unknown_reheat:
            uses.append(Energy_use("THERMAL", "HEATING_WITHOUT_EQUIPMENT", heating))
        if unknown_coils:
            uses.append(Energy_use("THERMAL", "COOLING_WITHOUT_EQUIPMENT",
                                   where(np.isin(state, [-1, -2]), v("Q_total").values)))
        return uses

    def get_zone_setpoints(self):
        """Its zones, each one with its setpoint (spaces_setpoint, the same for
        heating and cooling), when it controls them (VAV or reheat); a constant volume
        system without reheat (e.g. primary air) does not control their temperature.

        Returns:
            list: one `Zone_control` per zone (values at each time step).
        """
        if not (self.parameter("vav").value or self.parameter("reheat").value):
            return []
        on = self.variable("state").values != 0
        controls = []
        for i, zone in enumerate(self.parameter("spaces").component):
            sp = np.array(self.variable(f"spaces_setpoint_{i}").values, dtype=float)
            controls.append(Zone_control(zone, sp, sp.copy(), on))
        return controls


def _not_zero(expression):
    try:
        return float(expression) != 0
    except ValueError:  # Expression with variables
        return True

def primary_air_to_terminal(project, space):
    """True if an HVAC_MZW_system of the project sends its air to the inlet of the
    terminal unit of the zone (``supply_to`` "TERMINAL")."""
    for comp in project.component_list(comp_type="HVAC_MZW_system"):
        spaces = comp.parameter("spaces").component
        supply_to = list(comp.parameter("supply_to").value)
        for i, sp in enumerate(spaces):
            if sp is space and supply_to and \
                    (supply_to[0] if len(supply_to) == 1 else supply_to[i] if i < len(supply_to) else "") == "TERMINAL":
                return True
    return False
