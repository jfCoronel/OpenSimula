import numpy as np
import psychrolib as sicro

from opensimula.Component import Component
from opensimula.Message import Message
from opensimula.Parameters import (
    Parameter_component,
    Parameter_component_list,
    Parameter_float_list,
    Parameter_math_exp,
    Parameter_math_exp_list,
    Parameter_options,
    Parameter_variable_list,
)
from opensimula.Variable import Variable
from opensimula.comfort import Zone_control
from opensimula.energy import Energy_use, positive

MODES = ["LOAD_PRIORITY", "COOLING_PRIORITY", "HEATING_PRIORITY", "HEAT_RECOVERY"]


class HVAC_MDX_system(Component):
    """Multizone direct expansion system (multisplit, VRF): an outdoor unit and one
    indoor unit for each zone.

    Each indoor unit (MDX_indoor_unit) controls its zone: it mixes its outdoor air with
    the air of the zone and gives the heat or cold that holds the setpoints, up to its
    capacity. The outdoor unit (MDX_outdoor_unit) limits the sum: if the loads of the
    indoor units in a mode are larger than its capacity in that mode, all of them are
    reduced in the same proportion. The power of the compressor follows from the load of
    the outdoor unit, its capacity at the conditions (with the temperatures of the air
    entering the indoor units weighted by their loads) and its part load.

    With ``mode`` "LOAD_PRIORITY", "COOLING_PRIORITY" or "HEATING_PRIORITY" the system
    works in one mode in each time step (that of the larger demand, or cooling / heating
    whenever a zone needs it) and the zones that need the other one are not served. With
    "HEAT_RECOVERY" each indoor unit heats or cools as its zone needs; the compressor
    works in the mode of the larger load and the outdoor unit gives the outdoor air the
    rest of the balance, Q_outdoor = Q_cooling + P − Q_heating (heat rejected when
    positive, taken from the outdoor air when negative).
    """

    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "HVAC_MDX_system"
        self.parameter("description").value = "Multizone direct expansion system"
        self.add_parameter(Parameter_component("outdoor_unit", "not_defined", ["MDX_outdoor_unit"]))
        self.add_parameter(Parameter_component_list("spaces", [], ["Space", "Load_space"]))
        self.add_parameter(Parameter_component_list("indoor_units", [], ["MDX_indoor_unit"]))
        self.add_parameter(Parameter_float_list("outdoor_air_flows", [], "m³/s", min=0))
        self.add_parameter(Parameter_variable_list("input_variables", []))
        self.add_parameter(Parameter_math_exp_list("heating_setpoints", ["20"], "°C"))
        self.add_parameter(Parameter_math_exp_list("cooling_setpoints", ["25"], "°C"))
        self.add_parameter(Parameter_math_exp_list("units_on_off", ["1"], "on/off"))
        self.add_parameter(Parameter_math_exp("system_on_off", "1", "on/off"))
        self.add_parameter(Parameter_options("mode", "LOAD_PRIORITY", MODES))
        # 1 heating, -1 cooling (the mode of the compressor), 0 no load or off
        self.add_variable(Variable("mode", unit="flag"))
        self.add_variable(Variable("T_OA", unit="°C"))
        self.add_variable(Variable("Q_heating", unit="W"))
        self.add_variable(Variable("Q_cooling", unit="W"))
        self.add_variable(Variable("Q_outdoor", unit="W"))
        self.add_variable(Variable("F_load", unit="frac"))
        self.add_variable(Variable("F_capacity_heating", unit="frac"))
        self.add_variable(Variable("F_capacity_cooling", unit="frac"))
        self.add_variable(Variable("compressor_power", unit="W"))
        self.add_variable(Variable("fan_power", unit="W"))
        self.add_variable(Variable("power", unit="W"))
        self.add_variable(Variable("COP", unit="frac"))
        self.add_variable(Variable("EER", unit="frac"))

    ZONE_VARIABLES = (("state", "flag"), ("heating_setpoint", "°C"), ("cooling_setpoint", "°C"),
                      ("Q_sensible", "W"), ("Q_latent", "W"), ("F_load", "frac"),
                      ("T_SA", "°C"), ("fan_power", "W"))

    def check(self):
        errors = super().check()
        name = self.parameter("name").value
        if self.parameter("outdoor_unit").value == "not_defined":
            errors.append(Message(f"Error: {name}, outdoor_unit must be defined", "ERROR"))
        n = len(self.parameter("spaces").value)
        if n == 0:
            errors.append(Message(f"Error: {name}, spaces must have at least one zone", "ERROR"))
        if len(self.parameter("indoor_units").value) != n:
            errors.append(Message(f"Error: {name}, indoor_units must have one unit for each space", "ERROR"))
        for key in ("outdoor_air_flows", "heating_setpoints", "cooling_setpoints", "units_on_off"):
            if len(self.parameter(key).value) not in (0, 1, n):
                errors.append(Message(f"Error: {name}, {key} must have one value for each space "
                                      "(or one for all of them)", "ERROR"))
        from opensimula.components.HVAC_MZW_system import primary_air_to_terminal
        flows = list(self.parameter("outdoor_air_flows").value)
        for i, space in enumerate(self.parameter("spaces").component or []):
            flow = flows[0] if len(flows) == 1 else flows[i] if i < len(flows) else 0
            if space is not None and flow > 0 and primary_air_to_terminal(self.project(), space):
                errors.append(Message(f"Error: {name}, {space.parameter('name').value} gets primary air at the "
                                      "inlet of its indoor unit (supply_to TERMINAL): its outdoor_air_flows "
                                      "must be 0", "ERROR"))
        if self.project().parameter("simulation_file_met").value == "not_defined":
            errors.append(Message(f"Error: {name}, file_met must be defined in the project "
                                  "'simulation_file_met'", "ERROR"))
        return errors

    def _per_zone(self, key, default):
        values = list(self.parameter(key).value)
        if not values:
            values = [default]
        return values * self.n if len(values) == 1 else values

    def pre_simulation(self, n_time_steps, delta_t):
        self.spaces = list(self.parameter("spaces").component)
        self.n = len(self.spaces)
        for key in [k for k in self._variables_ if any(k.startswith(f"{v}_") and k[len(v) + 1:].isdigit()
                                                       for v, _ in self.ZONE_VARIABLES)]:
            self.del_variable(self._variables_[key])
        for i in range(self.n):
            for v, unit in self.ZONE_VARIABLES:
                self.add_variable(Variable(f"{v}_{i}", unit=unit))
        super().pre_simulation(n_time_steps, delta_t)
        sicro.SetUnitSystem(sicro.SI)
        self.props = self._sim_.props
        self.outdoor = self.parameter("outdoor_unit").component
        self.units = list(self.parameter("indoor_units").component)
        self.file_met = self.project().parameter("simulation_file_met").component
        self.mode = self.parameter("mode").value
        self.outdoor_air_flows = [float(v) for v in self._per_zone("outdoor_air_flows", 0.0)]
        self.name = self.parameter("name").value

    def pre_iteration(self, time_index, date, daylight_saving):
        super().pre_iteration(time_index, date, daylight_saving)
        met = self.file_met
        self.T_odb = met.variable("temperature").values[time_index]
        self.T_owb = met.variable("wet_bulb_temp").values[time_index]
        self.w_o = met.variable("abs_humidity").values[time_index]
        var_dic = self.get_parameter_variable_dictionary(time_index)
        self.on = self.parameter("system_on_off").evaluate(var_dic) != 0
        par = self.parameter
        self.T_heat = [par("heating_setpoints").evaluate(i if len(par("heating_setpoints").value) > 1 else 0, var_dic)
                       for i in range(self.n)]
        self.T_cool = [par("cooling_setpoints").evaluate(i if len(par("cooling_setpoints").value) > 1 else 0, var_dic)
                       for i in range(self.n)]
        on_off = par("units_on_off")
        self.unit_on = [self.on and on_off.evaluate(i if len(on_off.value) > 1 else 0, var_dic) != 0
                        for i in range(self.n)] if on_off.value else [self.on] * self.n
        self._reset_results()

    def _reset_results(self):
        self.zones = [None] * self.n
        self.Q_heating = self.Q_cooling = self.Q_outdoor = 0.0
        self.P = self.F_load = 0.0
        self.F_cap = {"heating": 1.0, "cooling": 1.0}
        self.compressor_mode = 0

    # _______________ iteration _______________
    def _zone_demand(self, i, time_index):
        """What the indoor unit i would give its zone, without the outdoor unit."""
        space, unit = self.spaces[i], self.units[i]
        z = {"state": 0, "F": 0.0, "Q_sen": 0.0, "Q_lat": 0.0, "Q_coil": 0.0, "mode": None}
        if not self.unit_on[i]:
            return z
        props = self.props
        T_z = space.variable("temperature").values[time_index]
        w_z = space.variable("abs_humidity").values[time_index]
        V = unit.parameter("nominal_air_flow").value
        # air entering by its outdoor air inlet: outdoor air, or the primary air of an
        # HVAC_MZW_system sent to the inlet of the unit
        primary = space.take_primary_air(V * props["RHO_A"])
        if primary is None:
            m_oa = min(self.outdoor_air_flows[i], V) * props["RHO_A"]
            T_oa, w_oa = self.T_odb, self.w_o
        else:
            m_oa, T_oa, w_oa = primary["M_a"], primary["T_a"], primary["w_a"]
        f_oa = m_oa / (V * props["RHO_A"]) if V > 0 else 0.0
        T_in = f_oa * T_oa + (1 - f_oa) * T_z
        w_in = f_oa * w_oa + (1 - f_oa) * w_z
        T_inwb = sicro.GetTWetBulbFromHumRatio(T_in, max(w_in, 1e-6) / 1000, props["ATM_PRESSURE"])
        q0 = unit.fan_power(0)
        q1 = unit.fan_power(1) - q0
        K, F = space.get_thermal_equation(False)
        K_t = K + m_oa * props["C_PA"]
        F_t = F + m_oa * props["C_PA"] * T_oa + q0
        T_free = F_t / K_t
        z.update({"state": 3, "T_in": T_in, "w_in": w_in, "T_inwb": T_inwb, "m_oa": m_oa,
                  "T_oa": T_oa, "w_oa": w_oa,
                  "m": V * props["RHO_A"], "q0": q0, "q1": q1})
        var_dic = self.outdoor.variables(T_in, T_inwb, self.T_odb, self.T_owb)
        if T_free < self.T_heat[i]:
            Q_r = K_t * self.T_heat[i] - F_t
            cap = unit.heating_capacity(self.outdoor, var_dic)
            if cap > 0 and Q_r > 1e-4:
                F_l = min(Q_r / (cap + q1), 1.0)
                z.update({"mode": "heating", "F": F_l, "cap": cap, "Q_coil": cap * F_l,
                          "Q_sen": cap * F_l})
        elif T_free > self.T_cool[i]:
            Q_r = F_t - K_t * self.T_cool[i]  # positive: heat to remove
            total, sensible = unit.cooling_capacities(self.outdoor, var_dic)
            if sensible > q1 and Q_r > 1e-4:
                F_l = min(Q_r / (sensible - q1), 1.0)
                z.update({"mode": "cooling", "F": F_l, "cap": total, "cap_sen": sensible,
                          "Q_sen": sensible * F_l, "Q_lat": (total - sensible) * F_l,
                          "Q_coil": total * F_l})
        return z

    def _scale(self, z, factor):
        for key in ("F", "Q_sen", "Q_lat", "Q_coil"):
            z[key] *= factor

    def _outdoor_conditions(self, zones, mode):
        """Variables of the expressions of the outdoor unit: the air entering the indoor
        units in the mode, weighted by their loads."""
        weights = np.array([z["Q_coil"] for z in zones])
        T_in = np.array([z["T_in"] for z in zones])
        T_inwb = np.array([z["T_inwb"] for z in zones])
        return self.outdoor.variables(float(np.dot(weights, T_in) / weights.sum()),
                                      float(np.dot(weights, T_inwb) / weights.sum()),
                                      self.T_odb, self.T_owb)

    def iteration(self, time_index, date, daylight_saving, n_iter):
        super().iteration(time_index, date, daylight_saving, n_iter)
        self._reset_results()
        zones = [self._zone_demand(i, time_index) for i in range(self.n)]
        demand = {m: sum(z["Q_coil"] for z in zones if z["mode"] == m) for m in ("heating", "cooling")}
        # modes served in this time step
        if self.mode == "HEAT_RECOVERY":
            served = [m for m in ("heating", "cooling") if demand[m] > 0]
        elif self.mode == "COOLING_PRIORITY":
            served = ["cooling"] if demand["cooling"] > 0 else (["heating"] if demand["heating"] > 0 else [])
        elif self.mode == "HEATING_PRIORITY":
            served = ["heating"] if demand["heating"] > 0 else (["cooling"] if demand["cooling"] > 0 else [])
        else:
            served = [] if demand["heating"] + demand["cooling"] <= 0 else \
                (["heating"] if demand["heating"] > demand["cooling"] else ["cooling"])
        for z in zones:
            if z["mode"] is not None and z["mode"] not in served:
                self._scale(z, 0.0)
                z["mode"] = None
        # capacity of the outdoor unit in each mode
        conditions = {}
        for m in served:
            in_mode = [z for z in zones if z["mode"] == m]
            conditions[m] = self._outdoor_conditions(in_mode, m)
            capacity = self.outdoor.capacity(m, conditions[m])
            load = sum(z["Q_coil"] for z in in_mode)
            if load > capacity:
                self.F_cap[m] = max(capacity, 0.0) / load
                for z in in_mode:
                    self._scale(z, self.F_cap[m])
        self.Q_heating = sum(z["Q_coil"] for z in zones if z["mode"] == "heating")
        self.Q_cooling = sum(z["Q_coil"] for z in zones if z["mode"] == "cooling")
        # compressor: in the mode of the larger load
        if self.Q_heating > 0 or self.Q_cooling > 0:
            mode = "cooling" if self.Q_cooling >= self.Q_heating else "heating"
            self.compressor_mode = -1 if mode == "cooling" else 1
            load = self.Q_cooling if mode == "cooling" else self.Q_heating
            self.P, self.F_load = self.outdoor.power(mode, load, conditions[mode])
        self.Q_outdoor = self.Q_cooling + self.P - self.Q_heating
        # the zones
        for i, z in enumerate(zones):
            space = self.spaces[i]
            if z["state"] == 0:
                space.set_control_system({"M_a": 0, "T_a": 0, "w_a": 0, "Q_s": 0, "M_w": 0})
                continue
            fan = z["q0"] + z["q1"] * z["F"]
            if z["mode"] == "heating":
                Q_s = z["Q_sen"] + fan
                z["state"] = 2 if z["F"] >= 1 - 1e-9 or self.F_cap["heating"] < 1 else 1
            elif z["mode"] == "cooling":
                Q_s = -z["Q_sen"] + fan
                z["state"] = -2 if z["F"] >= 1 - 1e-9 or self.F_cap["cooling"] < 1 else -1
            else:
                Q_s = fan
                z["state"] = 3
            z["fan"] = fan
            z["Q_s"] = Q_s
            M_w = -z["Q_lat"] / self.props["LAMBDA"]
            space.set_control_system({"M_a": z["m_oa"], "T_a": z["T_oa"], "w_a": z["w_oa"],
                                      "Q_s": Q_s, "M_w": M_w})
        self.zones = zones
        return True

    def post_iteration(self, time_index, date, daylight_saving, converged):
        super().post_iteration(time_index, date, daylight_saving, converged)
        fans = 0.0
        for i, z in enumerate(self.zones):
            values = {"state": z["state"], "heating_setpoint": self.T_heat[i],
                      "cooling_setpoint": self.T_cool[i]}
            if z["state"] != 0:
                fans += z["fan"]
                sign = -1 if z["mode"] == "cooling" else 1
                values.update({"Q_sensible": sign * z["Q_sen"], "Q_latent": z["Q_lat"],
                               "F_load": z["F"], "fan_power": z["fan"],
                               "T_SA": z["T_in"] + z["Q_s"] / (z["m"] * self.props["C_PA"])
                               if z["m"] > 0 else z["T_in"]})
            for key, value in values.items():
                self.variable(f"{key}_{i}").values[time_index] = value
        values = {"mode": self.compressor_mode, "T_OA": self.T_odb, "Q_heating": self.Q_heating,
                  "Q_cooling": self.Q_cooling, "Q_outdoor": self.Q_outdoor, "F_load": self.F_load,
                  "F_capacity_heating": self.F_cap["heating"], "F_capacity_cooling": self.F_cap["cooling"],
                  "compressor_power": self.P, "fan_power": fans, "power": self.P + fans,
                  "COP": self.Q_heating / self.P if self.P > 0 and self.compressor_mode == 1 else 0,
                  "EER": self.Q_cooling / self.P if self.P > 0 and self.compressor_mode == -1 else 0}
        for key, value in values.items():
            self.variable(key).values[time_index] = value

    # _______________ indicators _______________
    def get_energy_use(self):
        """Electricity of the compressor (split between heating and cooling by their
        loads when both are given, with heat recovery), of the fans of the indoor units
        (air transport) and the ambient energy taken by the outdoor unit.

        Returns:
            list: `Energy_use` items (W at each time step).
        """
        v = lambda key: np.asarray(self.variable(key).values, dtype=float)
        Q_h, Q_c, P = v("Q_heating"), v("Q_cooling"), v("compressor_power")
        total = Q_h + Q_c
        share = np.divide(Q_h, total, out=np.zeros_like(total), where=total > 0)
        mode = v("mode")
        return [
            Energy_use("ELECTRICITY", "HEATING", P * share),
            Energy_use("ELECTRICITY", "COOLING", P * (1 - share)),
            Energy_use("ELECTRICITY", "AIR_TRANSPORT", v("fan_power"), mode.astype(int)),
            Energy_use("AMBIENT", "HEATING", positive(-v("Q_outdoor"))),
        ]

    def get_zone_setpoints(self):
        """Its zones, each one with its heating and cooling setpoints.

        Returns:
            list: one `Zone_control` for each zone (values at each time step).
        """
        controls = []
        for i, space in enumerate(self.parameter("spaces").component):
            v = lambda key: np.asarray(self.variable(f"{key}_{i}").values)
            controls.append(Zone_control(space, v("heating_setpoint").astype(float),
                                         v("cooling_setpoint").astype(float), v("state") != 0))
        return controls
