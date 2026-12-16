from opensimula.Component import Component
from opensimula.Message import Message
from opensimula.Parameters import Parameter_float, Parameter_component, Parameter_math_exp


class Opening_type(Component):
    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "Opening_type"
        self.parameter(
            "description").value = "Window or doors with glazing, construction, frame and shading."

        self.add_parameter(Parameter_component(
            "glazing", "not_defined", ["Glazing"]))
        self.add_parameter(Parameter_component(
            "frame", "not_defined", ["Frame"]))
        self.add_parameter(Parameter_component(
            "construction", "not_defined", ["Construction"]))
        self.add_parameter(Parameter_float(
            "glazing_fraction", 0.9, "frac", min=0, max=1))
        self.add_parameter(Parameter_float(
            "frame_fraction", 0.1, "frac", min=0, max=1))
        # Movable shading (blinds, awnings...): fraction of the solar radiation on the
        # opening that goes through it, an expression of month, hour, T_ext, E_sol
        self.add_parameter(Parameter_math_exp("shading_factor", "1", "frac"))
        # Shutters, blinds... that change the conduction of the opening: factor of its
        # thermal transmittance (U), an expression of month, hour, T_ext, E_sol
        self.add_parameter(Parameter_math_exp("U_factor", "1", "frac"))

    def check(self):
        errors = super().check()
        # Test glazing defined
        if self.parameter("glazing").value == "not_defined" and self.parameter("glazing_fraction").value > 0:
            msg = f"{self.parameter('name').value}, glazing must be defined."
            errors.append(Message(msg, "ERROR"))
        # Test frame defined
        if self.parameter("frame").value == "not_defined" and self.parameter("frame_fraction").value > 0:
            msg = f"{self.parameter('name').value}, frame must be defined."
            errors.append(Message(msg, "ERROR"))
        # Test construction defined
        self.construction_fraction = 1 - \
            self.parameter("glazing_fraction").value - \
            self.parameter("frame_fraction").value
        if self.parameter("construction").value == "not_defined" and self.construction_fraction > 0:
            msg = f"{self.parameter('name').value}, construction must be defined."
            errors.append(Message(msg, "ERROR"))
        return errors

    def pre_simulation(self, n_time_steps, delta_t):
        super().pre_simulation(n_time_steps, delta_t)
        self._calc_thermal_resistance()
        try:  # a constant expression is evaluated once
            self._constant_shading_ = min(max(float(self.parameter("shading_factor").value), 0.0), 1.0)
        except ValueError:
            self._constant_shading_ = None
        try:
            self._constant_U_factor_ = max(float(self.parameter("U_factor").value), 1e-6)
        except ValueError:
            self._constant_U_factor_ = None

    def _calc_thermal_resistance(self):
        f_glazing = self.parameter("glazing_fraction").value
        f_frame = self.parameter("frame_fraction").value
        f_construction = 1 - f_glazing - f_frame
        r_glazing = 0
        r_frame = 0
        r_construction = 0

        if (f_glazing > 0):
            r_glazing = self.parameter(
                "glazing").component.thermal_resistance()
        if (f_frame > 0):
            r_frame = self.parameter("frame").component.parameter(
                "thermal_resistance").value
        if (f_construction > 0):
            r_construction = self.parameter(
                "construction").component.thermal_resistance()

        self._thermal_resistance = r_glazing*f_glazing + \
            r_frame*f_frame + r_construction*f_construction

    def shading_factor(self, month, hour, T_ext, E_sol):
        """Fraction of the solar radiation on an opening that goes through its movable
        shading.

        Args:
            month (int): month (1-12)
            hour (float): hour of the day (0-24), official time (with the daylight saving
                of the project, as the schedules)
            T_ext (float): outdoor dry bulb temperature (°C)
            E_sol (float): solar irradiance on the opening (W/m²), direct and diffuse,
                with the shadows of the obstacles and the setback

        Returns:
            float: shading factor, between 0 and 1
        """
        expression = self.parameter("shading_factor")
        if self._constant_shading_ is not None:
            return self._constant_shading_
        value = expression.evaluate({"month": month, "hour": hour, "T_ext": T_ext, "E_sol": E_sol})
        return min(max(float(value), 0.0), 1.0)

    def U_factor(self, month, hour, T_ext, E_sol):
        """Factor of the thermal transmittance of the opening (shutters, blinds...).

        Args:
            month (int): month (1-12)
            hour (float): hour of the day (0-24), official time (with the daylight saving
                of the project, as the schedules)
            T_ext (float): outdoor dry bulb temperature (°C)
            E_sol (float): solar irradiance on the opening (W/m²)

        Returns:
            float: factor of U, greater than 0
        """
        if self._constant_U_factor_ is not None:
            return self._constant_U_factor_
        value = self.parameter("U_factor").evaluate(
            {"month": month, "hour": hour, "T_ext": T_ext, "E_sol": E_sol})
        return max(float(value), 1e-6)

    def variable_U(self):
        """True if the thermal transmittance of the opening changes with time."""
        return self._constant_U_factor_ is None or self._constant_U_factor_ != 1

    def thermal_resistance(self):
        return self._thermal_resistance

    def radiant_property(self, prop, radiation_type, side, theta=0):
        f_glazing = self.parameter("glazing_fraction").value
        f_frame = self.parameter("frame_fraction").value
        f_construction = 1 - f_glazing - f_frame

        value = 0
        if (f_glazing > 0):
            value += f_glazing * \
                self.parameter("glazing").component.radiant_property(
                    prop, radiation_type, side, theta)
        if (f_frame > 0):
            value += f_frame * \
                self.parameter("frame").component.radiant_property(
                    prop, radiation_type, side, theta)
        if (f_construction > 0):
            value += f_construction * \
                self.parameter("construction").component.radiant_property(
                    prop, radiation_type, side, theta)

        return value
