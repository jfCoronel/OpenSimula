from opensimula.Component import Component
from opensimula.Parameters import Parameter_float, Parameter_math_exp, Parameter_options


class Heat_recovery(Component):
    """Air-to-air heat recovery (plate exchanger, wheel, enthalpy exchanger).

    Equipment data, used by an HVAC_MZW_system: it exchanges heat (and, with a latent
    effectiveness, moisture) between the outdoor air the system takes and the air it
    exhausts from the zones. With the smaller of the two mass flows m_min, the heat
    the outdoor air takes is

        Q = f · ε_s · m_min · c_p · (T_exhaust − T_outdoor),

    and its humidity changes in the same way with ε_l. The nominal effectivenesses are
    corrected by expressions of the inlet temperatures (T_o outdoor, T_e exhaust) and
    the flows over the nominal one (F_o, F_e). f (0 to 1) is the part of the
    recovery used: 1 always with ``control`` "NONE"; with "SUPPLY_SETPOINTS" a bypass
    gives only the recovery that brings the mixed air towards the supply setpoints of
    the system (none when it would move it away, e.g. heating the outdoor air when the
    system needs to cool).
    """

    def __init__(self, name, project):
        Component.__init__(self, name, project)
        self.parameter("type").value = "Heat_recovery"
        self.parameter("description").value = "Air-to-air heat recovery"
        self.add_parameter(Parameter_float("sensible_effectiveness", 0.75, "frac", min=0, max=1))
        self.add_parameter(Parameter_float("latent_effectiveness", 0, "frac", min=0, max=1))
        # flow of the nominal effectiveness (0: the effectiveness does not depend on it)
        self.add_parameter(Parameter_float("nominal_air_flow", 0, "m³/s", min=0))
        # corrections of the nominal effectivenesses: T_o, T_e, F_o, F_e
        self.add_parameter(Parameter_math_exp("sensible_effectiveness_expression", "1", "frac"))
        self.add_parameter(Parameter_math_exp("latent_effectiveness_expression", "1", "frac"))
        self.add_parameter(Parameter_options("control", "SUPPLY_SETPOINTS", ["NONE", "SUPPLY_SETPOINTS"]))
        # electric power of the wheel motor or the controls, while it recovers
        self.add_parameter(Parameter_float("power", 0, "W", min=0))

    def pre_simulation(self, n_time_steps, delta_t):
        super().pre_simulation(n_time_steps, delta_t)
        self.props = self._sim_.props

    def effectiveness(self, m_outdoor, T_o, m_exhaust, T_e):
        """Sensible and latent effectiveness at the conditions (nominal ones times
        their expressions), between 0 and 1.

        Args:
            m_outdoor, m_exhaust (float): mass flows (kg/s).
            T_o, T_e (float): inlet temperatures of the outdoor and exhaust air (°C).

        Returns:
            tuple: (ε_s, ε_l).
        """
        V_nom = self.parameter("nominal_air_flow").value
        rho = self.props["RHO_A"]
        var_dic = {"T_o": T_o, "T_e": T_e,
                   "F_o": m_outdoor / rho / V_nom if V_nom > 0 else 1.0,
                   "F_e": m_exhaust / rho / V_nom if V_nom > 0 else 1.0}
        result = []
        for kind in ("sensible", "latent"):
            eps = self.parameter(f"{kind}_effectiveness").value
            if eps > 0:
                eps *= self.parameter(f"{kind}_effectiveness_expression").evaluate(var_dic)
            result.append(min(max(eps, 0.0), 1.0))
        return tuple(result)

    def recover(self, m_outdoor, T_o, w_o, m_exhaust, T_e, w_e, fraction=1.0):
        """Outdoor air after the recovery.

        Args:
            m_outdoor (float): mass flow of the outdoor air (kg/s).
            T_o, w_o (float): outdoor air (°C, g/kg).
            m_exhaust (float): mass flow of the exhaust air (kg/s).
            T_e, w_e (float): exhaust air (°C, g/kg).
            fraction (float): part of the recovery used (bypass).

        Returns:
            tuple: (T, w) of the outdoor air after the recovery, and the exhaust air
                after it (T, w).
        """
        if m_outdoor <= 0 or m_exhaust <= 0 or fraction <= 0:
            return T_o, w_o, T_e, w_e
        m_min = min(m_outdoor, m_exhaust)
        eps_s, eps_l = self.effectiveness(m_outdoor, T_o, m_exhaust, T_e)
        eps_s *= fraction
        eps_l *= fraction
        dT = eps_s * m_min * (T_e - T_o)
        dw = eps_l * m_min * (w_e - w_o)
        return (T_o + dT / m_outdoor, w_o + dw / m_outdoor,
                T_e - dT / m_exhaust, w_e - dw / m_exhaust)
