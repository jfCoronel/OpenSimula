from opensimula.Component import Component
from opensimula.Message import Message
from opensimula.Parameters import Parameter_float, Parameter_math_exp, Parameter_options


class MDX_indoor_unit(Component):
    """Indoor unit of a multizone direct expansion system (multisplit, VRF).

    Equipment data, used by an HVAC_MDX_system. Its capacities at other conditions are
    the nominal ones times the capacity expressions of the outdoor unit of the system,
    evaluated with the air entering this unit; the sensible cooling capacity times its
    own expression. When the sensible capacity is larger than the total one the coil is
    dry: the total capacity is the sensible one.
    """

    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "MDX_indoor_unit"
        self.parameter("description").value = "Indoor unit of a multizone direct expansion system"
        self.add_parameter(Parameter_float("nominal_air_flow", 0.2, "m³/s", min=0))
        self.add_parameter(Parameter_float("nominal_total_cooling_capacity", 0, "W", min=0))
        self.add_parameter(Parameter_float("nominal_sensible_cooling_capacity", 0, "W", min=0))
        self.add_parameter(Parameter_math_exp("sensible_cooling_capacity_expression", "1", "frac"))
        self.add_parameter(Parameter_float("nominal_heating_capacity", 0, "W", min=0))
        self.add_parameter(Parameter_float("fan_power", 0, "W", min=0))
        self.add_parameter(Parameter_options("fan_operation", "CONTINUOUS", ["CONTINUOUS", "CYCLING"]))

    def check(self):
        errors = super().check()
        name = self.parameter("name").value
        if self.parameter("nominal_sensible_cooling_capacity").value > \
                self.parameter("nominal_total_cooling_capacity").value:
            errors.append(Message(f"Error: {name}, nominal_sensible_cooling_capacity cannot be larger "
                                  "than nominal_total_cooling_capacity", "ERROR"))
        return errors

    def cooling_capacities(self, outdoor_unit, var_dic):
        """Total and sensible cooling capacities (W) at the conditions."""
        total = self.parameter("nominal_total_cooling_capacity").value * \
            outdoor_unit.capacity_factor("cooling", var_dic)
        sensible = self.parameter("nominal_sensible_cooling_capacity").value * \
            self.parameter("sensible_cooling_capacity_expression").evaluate(var_dic)
        sensible = max(sensible, 0.0)
        return max(total, sensible), sensible

    def heating_capacity(self, outdoor_unit, var_dic):
        """Heating capacity (W) at the conditions."""
        return self.parameter("nominal_heating_capacity").value * \
            outdoor_unit.capacity_factor("heating", var_dic)

    def fan_power(self, F_load):
        """Power of the fan (W) at the part load F_load (heat to the air too)."""
        power = self.parameter("fan_power").value
        if self.parameter("fan_operation").value == "CYCLING":
            return power * F_load
        return power
