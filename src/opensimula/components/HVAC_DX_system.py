import numpy as np
from opensimula.Message import Message
from opensimula.Parameters import Parameter_component, Parameter_component_list, Parameter_float, Parameter_float_list, Parameter_variable_list, Parameter_math_exp, Parameter_options
from opensimula.Component import Component
from opensimula.Variable import Variable
import psychrolib as sicro
from opensimula.comfort import Zone_control
from opensimula.energy import Energy_use, mode_from_state, positive, where


class HVAC_DX_system(Component):
    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "HVAC_DX_system"
        self.parameter("description").value = "HVAC Direct Expansion system for time simulation"
        self.add_parameter(Parameter_component("equipment", "not_defined", ["DX_unit"]))
        self.add_parameter(Parameter_component("heat_recovery", "not_defined", ["Heat_recovery"]))
        # zones served (a ducted unit can serve several, all with the same supply air),
        # air_flow_fractions of the air flow each; controlled by the thermostat of one
        # zone or by the return air of all of them
        self.add_parameter(Parameter_component_list("spaces", ["not_defined"], ["Space", "Load_space"]))
        self.add_parameter(Parameter_float_list("air_flow_fractions", [1], "frac", min=0, max=1))
        self.add_parameter(Parameter_options("control", "SPACE", ["SPACE", "RETURN_AIR"]))
        self.add_parameter(Parameter_component("control_space", "not_defined", ["Space", "Load_space"]))
        self.add_parameter(Parameter_float("air_flow", 1, "m³/s", min=0))
        self.add_parameter(Parameter_math_exp("outdoor_air_fraction", "0", "frac"))
        self.add_parameter(Parameter_variable_list("input_variables", []))
        self.add_parameter(Parameter_math_exp("heating_setpoint", "20", "°C"))
        self.add_parameter(Parameter_math_exp("cooling_setpoint", "25", "°C"))
        self.add_parameter(Parameter_math_exp("system_on_off", "1", "on/off"))
        self.add_parameter(Parameter_options("economizer", "NO", ["NO", "TEMPERATURE","TEMPERATURE_NOT_INTEGRATED","ENTHALPY","ENTHALPY_LIMITED"]))
        self.add_parameter(Parameter_float("economizer_DT", 0, "ºC", min=0))
        self.add_parameter(Parameter_float("economizer_enthalpy_limit", 0, "kJ/kg", min=0))
        
        # Variables
        self.add_variable(Variable("state", unit="flag")) # 0: 0ff, 1: Heating, 2: Heating max cap, -1:Cooling, -2:Cooling max cap, 3: Venting 
        self.add_variable(Variable("T_OA", unit="°C"))
        self.add_variable(Variable("T_OAwb", unit="°C"))
        self.add_variable(Variable("T_RA", unit="°C"))
        self.add_variable(Variable("T_MA", unit="°C"))
        self.add_variable(Variable("T_MAwb", unit="°C"))
        self.add_variable(Variable("F_air", unit="frac"))
        self.add_variable(Variable("F_load", unit="frac"))
        self.add_variable(Variable("outdoor_air_fraction", unit="frac"))
        self.add_variable(Variable("m_air_flow", unit="kg/s"))
        self.add_variable(Variable("T_SA", unit="°C"))
        self.add_variable(Variable("w_SA", unit="g/kg"))
        self.add_variable(Variable("Q_total", unit="W"))
        self.add_variable(Variable("Q_sensible", unit="W"))
        self.add_variable(Variable("Q_latent", unit="W"))
        self.add_variable(Variable("power", unit="W"))
        self.add_variable(Variable("indoor_fan_power", unit="W"))
        self.add_variable(Variable("heating_setpoint", unit="°C"))
        self.add_variable(Variable("cooling_setpoint", unit="°C"))
        self.add_variable(Variable("EER", unit="frac"))
        self.add_variable(Variable("COP", unit="frac"))
        self.add_variable(Variable("efficiency_degradation", unit="frac"))
        # heat recovery: outdoor air after it, heat given to the outdoor air and part used
        self.add_variable(Variable("T_HR", unit="°C"))
        self.add_variable(Variable("Q_heat_recovery", unit="W"))
        self.add_variable(Variable("Q_heat_recovery_latent", unit="W"))
        self.add_variable(Variable("F_heat_recovery", unit="frac"))
        self.add_variable(Variable("heat_recovery_power", unit="W"))


    def check(self):
        errors = super().check()
        # Test equipment defined
        if self.parameter("equipment").value == "not_defined":
            msg = f"{self.parameter('name').value}, must define its equipment."
            errors.append(Message(msg, "ERROR"))
        # Test spaces defined
        spaces = self.parameter("spaces").value
        if len(spaces) == 0 or any(x == "not_defined" for x in spaces):
            msg = f"{self.parameter('name').value}, must define its space."
            errors.append(Message(msg, "ERROR"))
        fractions = self.parameter("air_flow_fractions").value
        if len(fractions) != len(spaces):
            msg = f"{self.parameter('name').value}, air_flow_fractions must have the same number of elements as spaces."
            errors.append(Message(msg, "ERROR"))
        elif abs(sum(fractions) - 1) > 0.0001:
            msg = f"{self.parameter('name').value}, air_flow_fractions must sum 1."
            errors.append(Message(msg, "ERROR"))
        control_space = self.parameter("control_space").value
        if control_space != "not_defined":
            if control_space not in spaces:
                msg = f"{self.parameter('name').value}, control_space must be one of its spaces."
                errors.append(Message(msg, "ERROR"))
            elif len(fractions) == len(spaces) and fractions[spaces.index(control_space)] <= 0:
                msg = f"{self.parameter('name').value}, the air_flow_fraction of control_space must be > 0."
                errors.append(Message(msg, "ERROR"))
        elif len(fractions) == len(spaces) and fractions and fractions[0] <= 0:
            msg = f"{self.parameter('name').value}, the air_flow_fraction of the first space (the zone of the thermostat) must be > 0."
            errors.append(Message(msg, "ERROR"))
        # Primary air to the inlet of the unit: it is its outdoor air
        from opensimula.components.HVAC_MZW_system import primary_air_to_terminal, _not_zero
        space = self._control_space() if spaces else None
        if space is not None and primary_air_to_terminal(self.project(), space):
            if _not_zero(self.parameter("outdoor_air_fraction").value) or self.parameter("economizer").value != "NO":
                msg = (f"{self.parameter('name').value}, its zone gets primary air at the inlet of the unit "
                       "(supply_to TERMINAL): outdoor_air_fraction must be 0 and economizer NO.")
                errors.append(Message(msg, "ERROR"))
        # Test file_met defined
        if self.project().parameter("simulation_file_met").value == "not_defined":
            msg = f"{self.parameter('name').value}, file_met must be defined in the project 'simulation_file_met'."
            errors.append(Message(msg, "ERROR"))
        return errors

    def pre_simulation(self, n_time_steps, delta_t):
        super().pre_simulation(n_time_steps, delta_t)
        self._equipment = self.parameter("equipment").component
        self._spaces = self.parameter("spaces").component
        self._space = self._control_space()  # the zone of the thermostat (primary air)
        self._c = self._spaces.index(self._space)
        self._fractions = list(self.parameter("air_flow_fractions").value)
        self._f_c = self._fractions[self._c]
        self._return_control = self.parameter("control").value == "RETURN_AIR"
        self._file_met = self.project().parameter("simulation_file_met").component
        sicro.SetUnitSystem(sicro.SI)
        self.props = self._sim_.props
        self._air_flow = self.parameter("air_flow").value
        self._f_air = self._air_flow / self._equipment.parameter("nominal_air_flow").value
        self._f_load = 0
        self._no_load_heat = self._equipment.get_fan_heat(0)
        self._rho_i = self.props["RHO_A"] 
        self._economizer = self.parameter("economizer").value != "NO"
        self._heat_recovery = (self.parameter("heat_recovery").component
                               if self.parameter("heat_recovery").value != "not_defined" else None)
        self._economizer_DT = self.parameter("economizer_DT").value

    def pre_iteration(self, time_index, date, daylight_saving):
        super().pre_iteration(time_index, date, daylight_saving)
        # Outdoor air
        self._T_odb = self._file_met.variable("temperature").values[time_index]
        self._T_owb = self._file_met.variable("wet_bulb_temp").values[time_index]
        self._w_o = self._file_met.variable("abs_humidity").values[time_index]
        self.variable("T_OA").values[time_index] = self._T_odb
        self.variable("T_OAwb").values[time_index] = self._T_owb
        self._outdoor_rho = 1/sicro.GetMoistAirVolume(self._T_odb,self._w_o/1000,self.props["ATM_PRESSURE"])
        # air entering by the outdoor air inlet: outdoor air, or the primary air
        self._T_oa, self._w_oa, self._M_primary = self._T_odb, self._w_o, None
        self._reset_heat_recovery()
        # variables dictonary
        var_dic = self.get_parameter_variable_dictionary(time_index)

        # outdoor air fraction
        self._outdoor_air_fraction = self.parameter("outdoor_air_fraction").evaluate(var_dic)
        self._f_oa = self._outdoor_air_fraction

        # setpoints
        self._T_heat_sp = self.parameter("heating_setpoint").evaluate(var_dic)
        self.variable("heating_setpoint").values[time_index] = self._T_heat_sp
        self._T_cool_sp = self.parameter("cooling_setpoint").evaluate(var_dic)
        self.variable("cooling_setpoint").values[time_index] = self._T_cool_sp
        # on/off
        self._on_off = self.parameter("system_on_off").evaluate(var_dic)
        if self._on_off == 0:
            self._state = 0
            self.variable("state").values[time_index] = 0
            self._on_off = False
        else:
            self._on_off = True
    
    def _control_space(self):
        """The zone of the thermostat: control_space, or the first of the spaces."""
        if self.parameter("control_space").value != "not_defined":
            return self.parameter("control_space").component
        return self.parameter("spaces").component[0]

    def iteration(self, time_index, date, daylight_saving, n_iter):
        super().iteration(time_index, date, daylight_saving, n_iter)
        space_air = {"M_a": 0, "T_a": 0, "w_a":0, "Q_s":0, "M_w":0 }
        supply = None  # air for the zones that get it as an uncontrolled system
        if self._on_off:
            primary = self._space.take_primary_air(self._air_flow * self.props["RHO_A"])
            if primary is not None:
                self._M_primary = primary["M_a"]
                self._T_oa, self._w_oa = primary["T_a"], primary["w_a"]
                self._f_oa = self._outdoor_air_fraction = self._M_primary / (self._air_flow * self.props["RHO_A"])
            # return air: that of the zones, in proportion to their air flows
            self._T_z = [sp.variable("temperature").values[time_index] for sp in self._spaces]
            self._w_z = [sp.variable("abs_humidity").values[time_index] for sp in self._spaces]
            self._T_ret = sum(f * T for f, T in zip(self._fractions, self._T_z))
            self._w_ret = sum(f * w for f, w in zip(self._fractions, self._w_z))
            # Calculate Q_required
            if self._M_primary is None:  # outdoor air (before the heat recovery)
                self._T_oa, self._w_oa = self._T_odb, self._w_o
            self._reset_heat_recovery()
            self._calculate_required_Q()
            if (self._economizer):
                self._simulate_economizer() # Calculation of new f_oa
                self._calculate_required_Q()
            if self._recover_heat():
                self._calculate_required_Q()
            space_air = self._simulate_system()
            supply = self._supply_air()
        name = self.parameter("name").value
        if self._return_control:
            self._space.set_control_system({"M_a": 0, "T_a": 0, "w_a": 0, "Q_s": 0, "M_w": 0})
        for i, space in enumerate(self._spaces):
            if i == self._c and not self._return_control:
                space.set_control_system(space_air)
            elif supply is not None and self._fractions[i] > 0:
                space.add_uncontrol_system({"name": name, **supply, "M_a": self._fractions[i] * supply["M_a"]})
            else:
                space.del_uncontrol_system(name)
        return True

    def _control_zone_air(self):
        """Air entering the zone of the thermostat, its share of the supply air seen from
        the zone: its part of the outdoor air and of the return of the other zones (the
        part of its own return cancels out); kg/s, °C, g/kg."""
        M_oa = self._f_c * self._m_oa()
        f_others = 1 - self._f_c
        if f_others <= 1e-9:
            return M_oa, self._T_oa, self._w_oa
        T_others = (self._T_ret - self._f_c * self._T_z[self._c]) / f_others
        w_others = (self._w_ret - self._f_c * self._w_z[self._c]) / f_others
        M_ret = self._f_c * max(self._air_flow * self._rho_i - self._m_oa(), 0) * f_others
        M = M_oa + M_ret
        if M <= 0:
            return 0, self._T_oa, self._w_oa
        return (M, (M_oa * self._T_oa + M_ret * T_others) / M,
                (M_oa * self._w_oa + M_ret * w_others) / M)

    def _supply_air(self):
        """Supply air (the whole air flow) at the supply temperature and humidity."""
        m = self._air_flow * self._rho_i
        T_sa = self._Q_eq / (m * self.props["C_PA"]) + self._T_idb
        w_sa = self._M_w / m + self._w_i
        return {"M_a": m, "T_a": T_sa, "w_a": w_sa, "Q_s": 0, "M_w": 0}

    # _______________ heat recovery _______________
    def _reset_heat_recovery(self):
        self._T_hr, self._w_hr = self._T_odb, self._w_o
        self._Q_hr = self._Q_hr_latent = self._F_hr = 0.0

    def _recover_heat(self):
        """Outdoor air through the heat recovery, against the air exhausted (the return
        air, as much as the outdoor air). With control "SUPPLY_SETPOINTS" it recovers
        only when that lowers the load of the unit, and only what brings the zone to the
        setpoint (partial bypass); none when it would raise it (e.g. it does not heat the
        outdoor air when the unit cools). With "NONE", always all. Not with primary air
        at the inlet of the unit.

        Returns:
            bool: True if the outdoor air changed.
        """
        if self._heat_recovery is None or self._M_primary is not None:
            return False
        m_oa = self._m_oa()
        if m_oa <= 0:
            return False
        fraction = 1.0
        if self._heat_recovery.parameter("control").value == "SUPPLY_SETPOINTS":
            T, _, _, _ = self._heat_recovery.recover(m_oa, self._T_odb, self._w_o, m_oa,
                                                     self._T_ret, self._w_ret)
            if self._Q_required > 0 and T > self._T_odb:
                Q0, key = self._Q_to_heat_sp, "_Q_to_heat_sp"
            elif self._Q_required < 0 and T < self._T_odb:
                Q0, key = self._Q_to_cool_sp, "_Q_to_cool_sp"
            else:
                return False
            # the loads to the setpoint are linear in the part of the recovery used
            self._T_oa, self._w_oa = T, self._w_o
            self._calculate_required_Q()
            Q1 = getattr(self, key)
            if Q1 * Q0 < 0 and Q0 != Q1:  # all of it would overshoot the setpoint
                fraction = Q0 / (Q0 - Q1)
        T, w, _, _ = self._heat_recovery.recover(m_oa, self._T_odb, self._w_o, m_oa,
                                                 self._T_ret, self._w_ret, fraction)
        self._T_oa, self._w_oa = self._T_hr, self._w_hr = T, w
        self._F_hr = fraction
        self._Q_hr = m_oa * self.props["C_PA"] * (T - self._T_odb)
        self._Q_hr_latent = m_oa * (w - self._w_o) / 1000 * self.props["LAMBDA"]
        return True

    def _calculate_required_Q(self):
        if self._return_control:
            self._calculate_required_Q_return()
            return
        # load of the zone of the thermostat, with its share of the air; the unit gives
        # it to that zone with its share of the air flow
        K_t,F_t = self._space.get_thermal_equation(False)
        M_a, T_a, _ = self._control_zone_air()
        m_cp_oa = M_a * self.props["C_PA"]
        K_ts = K_t + m_cp_oa
        F_ts = F_t + m_cp_oa * T_a + self._f_c * self._no_load_heat
        T_flo = F_ts/K_ts
        # loads to the setpoints (also inside the band, for the heat recovery)
        self._Q_to_heat_sp = (K_ts * self._T_heat_sp - F_ts) / self._f_c
        self._Q_to_cool_sp = (K_ts * self._T_cool_sp - F_ts) / self._f_c
        if T_flo > self._T_cool_sp:
            self._Q_required = self._Q_to_cool_sp
        elif T_flo < self._T_heat_sp:
            self._Q_required = self._Q_to_heat_sp
        else: 
            self._Q_required = 0
        if abs(self._Q_required) < 0.0001: # Problems with convergence
            self._Q_required = 0

    def _calculate_required_Q_return(self):
        """Load that holds the return air (mixture of the zones) at the setpoints: each
        zone, with its share of the supply air (mixed air of this iteration), is linear
        in the load of the unit, T_j = a_j + b_j·Q, and so is the return air."""
        name = self.parameter("name").value
        m_cp = self._air_flow * self._rho_i * self.props["C_PA"]
        f_oa = min(self._m_oa() / (self._air_flow * self._rho_i), 1)
        T_mix = f_oa * self._T_oa + (1 - f_oa) * self._T_ret
        A = B = 0
        for f, space in zip(self._fractions, self._spaces):
            if f <= 0:
                continue
            space.del_uncontrol_system(name)  # its own air, of the last iteration
            K, F = space.get_thermal_equation(False)
            K_j = K + f * m_cp
            A += f * (F + f * m_cp * T_mix + f * self._no_load_heat) / K_j
            B += f * f / K_j
        self._Q_to_heat_sp = (self._T_heat_sp - A) / B
        self._Q_to_cool_sp = (self._T_cool_sp - A) / B
        if A > self._T_cool_sp:
            self._Q_required = self._Q_to_cool_sp
        elif A < self._T_heat_sp:
            self._Q_required = self._Q_to_heat_sp
        else:
            self._Q_required = 0
        if abs(self._Q_required) < 0.0001:
            self._Q_required = 0
    
    def _simulate_economizer(self): 
        if (self.parameter("economizer").value == "TEMPERATURE" or self.parameter("economizer").value == "TEMPERATURE_NOT_INTEGRATED"):
            on_economizer = self._T_odb < self._T_ret-self._economizer_DT
        elif (self.parameter("economizer").value == "ENTHALPY"):
            h_odb = sicro.GetMoistAirEnthalpy(self._T_odb,self._w_o/1000)
            h_space = sicro.GetMoistAirEnthalpy(self._T_ret,self._w_ret/1000)
            on_economizer = h_odb < h_space
        elif (self.parameter("economizer").value == "ENTHALPY_LIMITED"):
            h_odb = sicro.GetMoistAirEnthalpy(self._T_odb,self._w_o/1000)
            on_economizer = h_odb < self.parameter("economizer_enthalpy_limit").value * 1000
            
        if (on_economizer):
            if (self._Q_required < 0):
                mrhocp =  self._air_flow * self.props["C_PA"]* self._outdoor_rho
                Q_rest_ae = mrhocp * (1-self._f_oa) * (self._T_odb - self._T_ret)
                if  Q_rest_ae < self._Q_required:
                    self._f_oa += self._Q_required/(mrhocp * (self._T_odb-self._T_ret))
                    self._Q_required = 0
                else:        
                    if (self.parameter("economizer").value == "TEMPERATURE_NOT_INTEGRATED"):
                        self._f_oa = self._outdoor_air_fraction
                    else:
                        self._f_oa = 1
            elif (self._Q_required > 0): # Heating 
                self._f_oa = self._outdoor_air_fraction
        else:
            self._f_oa = self._outdoor_air_fraction
    
    def _simulate_system(self):
        # Venting
        state = 3
        f_load = 0
        Q_coil = 0
        Q_eq = self._equipment.get_fan_heat(0)
        M_w = 0

        self._T_idb, self._w_i, self._T_iwb = self._mix_air(self._f_oa, self._T_oa, self._w_oa, self._T_ret, self._w_ret)
        self._rho_i = 1/sicro.GetMoistAirVolume(self._T_idb,self._w_i/1000,self.props["ATM_PRESSURE"])

        if self._Q_required > 0: # Heating    
            Q_eq,Q_coil,f_load = self._equipment.get_heating_load(self._T_idb, self._T_iwb, self._T_odb, self._T_owb,self._f_air,self._Q_required)
            if f_load == 1:  # at its capacity
                state = 2
            else:
                state = 1
        elif self._Q_required < 0: # Cooling
            Q_eq, Q_coil, Q_lat,f_load = self._equipment.get_cooling_load(self._T_idb, self._T_iwb, self._T_odb,self._T_owb,self._f_air,self._Q_required)
            if f_load == 1:
                state = -2
            else:
                state = -1
            M_w = -(Q_lat) / self.props["LAMBDA"]
            Q_coil = -Q_coil
            Q_eq = -Q_eq

        self._state = state
        self._Q_coil = Q_coil 
        self._Q_eq = Q_eq
        self._M_w = M_w
        self._f_load = f_load

        if self._return_control:  # all the zones get the supply air
            return {"M_a": 0, "T_a": 0, "w_a": 0, "Q_s": 0, "M_w": 0}
        M_a, T_a, w_a = self._control_zone_air()
        air_flow = {"M_a": M_a,
                    "T_a": T_a,
                    "w_a": w_a,
                    "Q_s": self._f_c * Q_eq,
                    "M_w": self._f_c * self._M_w }
        return air_flow  

    def _m_oa(self):
        """Mass flow of the air entering by the outdoor air inlet (kg/s)."""
        if self._M_primary is not None:
            return self._M_primary
        return self._air_flow * self._f_oa * self._rho_i

    def _mix_air(self, f, T1, w1, T2, w2):
        T = f * T1 + (1-f)*T2
        w = f * w1 + (1-f)*w2
        if (T > 100):
            T_wb = 50 # Inventado
        else:
            T_wb = sicro.GetTWetBulbFromHumRatio(T,w/1000,self.props["ATM_PRESSURE"])
        return (T,w,T_wb)        

    def post_iteration(self, time_index, date, daylight_saving, converged):
        super().post_iteration(time_index, date, daylight_saving, converged)
        self.variable("state").values[time_index] = self._state
        if self._heat_recovery is not None:
            self.variable("T_HR").values[time_index] = self._T_hr
            self.variable("Q_heat_recovery").values[time_index] = self._Q_hr
            self.variable("Q_heat_recovery_latent").values[time_index] = self._Q_hr_latent
            self.variable("F_heat_recovery").values[time_index] = self._F_hr
            if self._F_hr > 0:
                self.variable("heat_recovery_power").values[time_index] = \
                    self._heat_recovery.parameter("power").value
        if self._state != 0 : # on
            self.variable("T_RA").values[time_index] = self._T_ret
            self.variable("T_MA").values[time_index] = self._T_idb
            self.variable("T_MAwb").values[time_index] = self._T_iwb
            m_supply = self._air_flow * self._rho_i
            self.variable("m_air_flow").values[time_index] = m_supply
            self.variable("outdoor_air_fraction").values[time_index] = self._f_oa
            self.variable("T_SA").values[time_index] = self._Q_eq/(m_supply*self.props["C_PA"]) + self._T_idb
            self.variable("w_SA").values[time_index] = self._M_w/(self._air_flow * self._rho_i) +self._w_i
            self.variable("F_air").values[time_index] = self._f_air
            self.variable("F_load").values[time_index] = self._f_load
            if self._state == 1 or self._state == 2: # Heating
                power,fan_power, F_COP = self._equipment.get_heating_power(self._T_idb,self._T_iwb,self._T_odb,self._T_owb,self._f_air,self._Q_required)
                Q_sys = self._Q_coil
                self.variable("Q_sensible").values[time_index] = Q_sys
                self.variable("Q_total").values[time_index] = Q_sys
                self.variable("power").values[time_index] = power
                self.variable("indoor_fan_power").values[time_index] = fan_power
                if power>0:
                    self.variable("COP").values[time_index] = Q_sys/power
                    self.variable("efficiency_degradation").values[time_index] = F_COP
            elif self._state == -1 or self._state == -2: #Cooling
                power,fan_power,F_EER = self._equipment.get_cooling_power(self._T_idb,self._T_iwb,self._T_odb,self._T_owb,self._f_air,self._Q_required)
                Q_s = -self._Q_coil 
                Q_l = -self._M_w * self.props["LAMBDA"]
                self.variable("Q_sensible").values[time_index] = Q_s
                self.variable("Q_latent").values[time_index] = Q_l
                self.variable("Q_total").values[time_index] = Q_s + Q_l
                self.variable("power").values[time_index] = power
                self.variable("indoor_fan_power").values[time_index] = fan_power
                if power>0: 
                    self.variable("EER").values[time_index] = (Q_s+Q_l)/power
                    self.variable("efficiency_degradation").values[time_index] = F_EER
            else: # venting
                self.variable("power").values[time_index] = self._equipment.get_fan_power(0)
                self.variable("indoor_fan_power").values[time_index] = self._equipment.get_fan_power(0)

    def get_energy_use(self):
        """Electricity of the unit (compressor for heating or cooling, indoor fan for
        air transport) and the ambient energy the heat pump takes in heating.

        Returns:
            list: `Energy_use` items (W at each time step).
        """
        state = self.variable("state").values
        fan = self.variable("indoor_fan_power").values
        compressor = positive(self.variable("power").values - fan)
        heating = np.isin(state, [1, 2])
        cooling = np.isin(state, [-1, -2])
        Q_heating = where(heating, self.variable("Q_sensible").values)
        return [
            Energy_use("ELECTRICITY", "HEATING", where(heating, compressor)),
            Energy_use("ELECTRICITY", "COOLING", where(cooling, compressor)),
            Energy_use("ELECTRICITY", "AIR_TRANSPORT",
                       np.array(fan, dtype=float) + np.asarray(self.variable("heat_recovery_power").values, dtype=float),
                       mode_from_state(state)),
            Energy_use("AMBIENT", "HEATING", where(heating, positive(Q_heating - compressor))),
        ]

    def get_zone_setpoints(self):
        """The zone of its thermostat (all its zones with control RETURN_AIR), with its
        heating and cooling setpoints.

        Returns:
            list: `Zone_control` items (values at each time step).
        """
        v = self.variable
        zones = (self.parameter("spaces").component if self.parameter("control").value == "RETURN_AIR"
                 else [self._control_space()])
        return [Zone_control(zone,
                             np.array(v("heating_setpoint").values, dtype=float),
                             np.array(v("cooling_setpoint").values, dtype=float),
                             v("state").values != 0) for zone in zones]
