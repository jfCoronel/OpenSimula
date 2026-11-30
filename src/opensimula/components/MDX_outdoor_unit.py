from opensimula.Component import Component
from opensimula.Message import Message
from opensimula.Parameters import Parameter_float, Parameter_float_list, Parameter_math_exp


class MDX_outdoor_unit(Component):
    """Outdoor unit of a multizone direct expansion system (multisplit, VRF).

    Equipment data, used by an HVAC_MDX_system. The capacities and the full load
    powers at other conditions are the nominal ones times the expressions of the
    temperatures (T_idb, T_iwb: air entering the indoor units, T_odb, T_owb: outdoor
    air); at part load the power is the full load power times the part load
    expression of F_load, the load over the capacity at those conditions.
    """

    VARIABLES = ("T_idb", "T_iwb", "T_odb", "T_owb", "F_load")

    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "MDX_outdoor_unit"
        self.parameter("description").value = "Outdoor unit of a multizone direct expansion system"
        self.add_parameter(Parameter_float("nominal_cooling_capacity", 0, "W", min=0))
        self.add_parameter(Parameter_float("nominal_cooling_power", 0, "W", min=0))
        self.add_parameter(Parameter_math_exp("cooling_capacity_expression", "1", "frac"))
        self.add_parameter(Parameter_math_exp("cooling_power_expression", "1", "frac"))
        self.add_parameter(Parameter_math_exp("cooling_part_load_expression", "F_load", "frac"))
        self.add_parameter(Parameter_float("nominal_heating_capacity", 0, "W", min=0))
        self.add_parameter(Parameter_float("nominal_heating_power", 0, "W", min=0))
        self.add_parameter(Parameter_math_exp("heating_capacity_expression", "1", "frac"))
        self.add_parameter(Parameter_math_exp("heating_power_expression", "1", "frac"))
        self.add_parameter(Parameter_math_exp("heating_part_load_expression", "F_load", "frac"))
        # limits of T_idb, T_iwb, T_odb, T_owb and F_load in the expressions
        self.add_parameter(Parameter_float_list("expression_max_values", [60, 30, 60, 30, 1], "-"))
        self.add_parameter(Parameter_float_list("expression_min_values", [0, 0, -30, -30, 0], "-"))

    def check(self):
        errors = super().check()
        name = self.parameter("name").value
        for key in ("expression_max_values", "expression_min_values"):
            if len(self.parameter(key).value) != 5:
                errors.append(Message(f"Error: {name}, {key} must have 5 values "
                                      "(T_idb, T_iwb, T_odb, T_owb, F_load)", "ERROR"))
        for mode in ("cooling", "heating"):
            if self.parameter(f"nominal_{mode}_capacity").value > 0 and \
                    self.parameter(f"nominal_{mode}_power").value <= 0:
                errors.append(Message(f"Error: {name}, nominal_{mode}_power must be > 0", "ERROR"))
        return errors

    def variables(self, T_idb, T_iwb, T_odb, T_owb, F_load=1.0):
        """Dictionary of the variables of the expressions, within their limits."""
        high = self.parameter("expression_max_values").value
        low = self.parameter("expression_min_values").value
        values = [T_idb, T_iwb, T_odb, T_owb, F_load]
        return {k: min(max(v, low[i]), high[i]) for i, (k, v) in enumerate(zip(self.VARIABLES, values))}

    def capacity_factor(self, mode, var_dic):
        """Capacity at the conditions over the nominal one ("cooling" or "heating")."""
        return self.parameter(f"{mode}_capacity_expression").evaluate(var_dic)

    def capacity(self, mode, var_dic):
        """Capacity (W) at the conditions."""
        return self.parameter(f"nominal_{mode}_capacity").value * self.capacity_factor(mode, var_dic)

    def power(self, mode, load, var_dic):
        """Power (W) of the compressor giving the load (W, positive) at the conditions.

        Returns:
            tuple: (power, F_load).
        """
        capacity = self.capacity(mode, var_dic)
        if load <= 0 or capacity <= 0:
            return 0.0, 0.0
        F_load = min(load / capacity, 1.0)
        var_dic = dict(var_dic)
        var_dic["F_load"] = F_load
        full = self.parameter(f"nominal_{mode}_power").value * \
            self.parameter(f"{mode}_power_expression").evaluate(var_dic)
        return full * self.parameter(f"{mode}_part_load_expression").evaluate(var_dic), F_load
