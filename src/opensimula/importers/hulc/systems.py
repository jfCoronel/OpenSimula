"""Conversion of the HVAC systems of a HULC project (``<Sistemas>`` of the XML part of
the .ctehexml) into OpenSimula systems.

The equipment of HULC (CALENER) is described by nominal values and performance curves
(``CurvaComportamiento``): polynomials of one to three variables (part load, dry and wet
bulb temperatures...), with their limits. They become the expressions of the equipment
components of OpenSimula. Converted for now:

- ``SIS_Autonomo`` / ``SIS_Autonomo2`` (an ``EQ_ED_UnidadExterior`` and one
  ``UT_ED_UnidadInterior`` per zone) -> HVAC_MDX_system with MDX_outdoor_unit and
  MDX_indoor_unit.
- ``SIS_ClimatizacionUnizona`` (an ``EQ_ED_AireAire_BDC`` in one zone) -> HVAC_DX_system
  with DX_unit.
- ``SIS_Conductos`` / ``SIS_Conductos2`` (a ducted ``EQ_ED_AireAire_SF`` or
  ``EQ_ED_AireAire_BDC`` and one ``UT_ImpulsionAire`` per zone) -> HVAC_DX_system for
  several zones (thermostat of zonaControl), with economizer and Heat_recovery.
- ``SIS_Acs`` and ``SIS_Mixto`` (boilers ``EQ_Caldera`` and air-to-water heat pumps
  ``EQ_ED_AireAgua_BDC``, a tank ``EQ_Acumulador_AC``, hot water terminal units
  ``UT_AguaCaliente`` and DHW demands ``DemandaACS``) -> HVAC_water_system with its
  HVAC_water_generator (Boiler, Chiller_heat_pump) and Water_tank, an HVAC_water_circuit
  for the radiators (HVAC_radiator_system, Radiator) and DHW_demand.

The setpoints and the operation of each zone are those of the ideal system the importer
gives it (the system conditions of HULC), so the real systems keep the same control.
"""

import re
import xml.etree.ElementTree as ET

from opensimula.cte import dhw_profile_schedules

# Independent variables of the HULC curves -> variables of the expressions of OpenSimula
CURVE_VARIABLES = {
    "Factor Carga Parcial": "F_load",
    "Temperatura seca exterior": "T_odb",
    "Temperatura humeda exterior": "T_owb",
    "Temperatura seca entrada": "T_idb",
    "Temperatura seca interior": "T_idb",
    "Temperatura humeda interior": "T_iwb",
    "Temperatura humeda entrada": "T_iwb",
    "Temperatura impulsion": "T_wo",
    "Temperatura de impulsion": "T_wo",
}
# Fuels of HULC (tipoEnergia, without accents, lower case) -> Boiler.fuel
FUELS = {
    "gas natural": "NATURAL_GAS",
    "electricidad": "ELECTRICITY",
    "gasoleo": "DIESEL",
    "gasoleo-c": "DIESEL",
    "glp": "LPG",
    "biomasa": "BIOMASS",
    "biomasa densificada (pelets)": "BIOMASS",
    "biomasa no densificada": "BIOMASS",
}
WATER_CP = 4186  # J/(kg·K), for the nominal water flows
DHW_PROFILE = "dhw_profile_residential"
# The expressions clip their variables themselves (to the limits of each curve): the
# global limits of the equipment are left wide.
WIDE_MAX = 200.0
WIDE_MIN = -200.0


def _text(element, tag, default=None):
    """Text of a child element without the quotes HULC puts around names."""
    child = element.find(tag)
    if child is None or child.text is None:
        return default
    return child.text.strip().strip('"').strip()


def _float(element, tag, default=0.0):
    try:
        return float(_text(element, tag))
    except (TypeError, ValueError):
        return default


def parse_curves(xml_text):
    """Performance curves of the file.

    Args:
        xml_text (str): content of the .ctehexml.

    Returns:
        dict: {name: {"property", "variables", "min", "max", "coefficients",
            "exponents"}}, exponents as a list of tuples (one per term).
    """
    curves = {}
    for block in re.findall(r"<CurvaComportamiento\b.*?</CurvaComportamiento>", xml_text, re.S):
        element = ET.fromstring(block)
        n = int(_float(element, "numeroVariablesIndependientes", 1))
        variables = [_text(element, f"nombreVI_{i}", "") for i in range(1, n + 1)]
        coefficients = [float(x) for x in _text(element, "coeficientes", "").split(";") if x.strip()]
        flat = [int(float(x)) for x in _text(element, "exponentes", "").split(";") if x.strip()]
        exponents = [tuple(flat[i * n:(i + 1) * n]) for i in range(len(coefficients))]
        curves[element.get("nombre")] = {
            "property": _text(element, "tipoPropiedad", ""),
            "variables": variables,
            "min": [_float(element, f"minVI_{i}", WIDE_MIN) for i in range(1, n + 1)],
            "max": [_float(element, f"maxVI_{i}", WIDE_MAX) for i in range(1, n + 1)],
            "coefficients": coefficients,
            "exponents": exponents,
        }
    return curves


def curve_expression(curve, rename=None):
    """Expression of OpenSimula of a HULC curve: its polynomial with each variable
    clipped to the limits of the curve.

    Args:
        curve (dict): a curve of `parse_curves`.
        rename (dict, optional): other names for the variables of the equipment, e.g.
            {"T_owb": "T_wbci"}.

    Returns:
        str: the expression, e.g. "(0.8 + 0.01*T_iwb ...)".

    Raises:
        ValueError: if a variable of the curve is not known.
    """
    names = []
    for variable, low, high in zip(curve["variables"], curve["min"], curve["max"]):
        if variable not in CURVE_VARIABLES:
            raise ValueError(f"variable of a HULC curve not known: {variable}")
        name = CURVE_VARIABLES[variable]
        name = (rename or {}).get(name, name)
        names.append(f"min(max({name}, {low:g}), {high:g})")
    terms = []
    for coefficient, exponents in zip(curve["coefficients"], curve["exponents"]):
        if coefficient == 0:
            continue
        factors = [f"{coefficient!r}"]
        for name, exponent in zip(names, exponents):
            if exponent == 1:
                factors.append(name)
            elif exponent > 1:
                factors.append(f"{name}**{exponent}")
        terms.append("*".join(factors))
    return "(" + (" + ".join(terms) if terms else "0") + ")"


class _Converter:
    """Systems of one file, with its curves and the ideal control of each zone."""

    def __init__(self, xml_text, zone_controls, mains_monthly=None, zone_multipliers=None):
        self.curves = parse_curves(xml_text)
        self.mains_monthly = mains_monthly
        self.zone_controls = zone_controls
        self.zone_multipliers = zone_multipliers or {}
        self.components = []
        self.served = {}  # zone -> system name
        self.services = {}  # zone -> {"HEATING", "COOLING"} given by its systems
        self.names = set()
        self.original = {}  # unique name -> name in HULC
        self.dhw_profile = False  # the schedules of the DHW profile are needed
        self.skipped = []  # (system, type, reason)
        self.warnings = []

    def curve(self, element, tag, default="1", rename=None):
        name = _text(element, tag)
        if not name:
            return default
        if name not in self.curves:
            self.warnings.append(f"curve {name} not found: 1 is used")
            return default
        return curve_expression(self.curves[name], rename)

    def is_one(self, element, tag):
        """True if the curve is missing or constant 1 (e.g. the "-unidad" curves)."""
        name = _text(element, tag)
        curve = self.curves.get(name) if name else None
        if curve is None:
            return True
        terms = [(c, e) for c, e in zip(curve["coefficients"], curve["exponents"]) if c != 0]
        return len(terms) == 1 and abs(terms[0][0] - 1) < 1e-9 and not any(terms[0][1])

    def is_proportional(self, element, tag):
        """True if the curve is missing or the part load itself (capTotRef_FCP = FCP: the
        total load, sensible and latent, proportional to the part load factor, of
        sensible load; as the DX_unit, whose latent load is F_load times the latent
        capacity)."""
        name = _text(element, tag)
        curve = self.curves.get(name) if name else None
        if curve is None:
            return True
        terms = [(c, e) for c, e in zip(curve["coefficients"], curve["exponents"]) if c != 0]
        return len(terms) == 1 and abs(terms[0][0] - 1) < 1e-9 and tuple(terms[0][1]) == (1,)

    def unique(self, name):
        """A name not used yet by the systems (HULC repeats e.g. "SIS")."""
        candidate, n = name, 2
        while candidate in self.names:
            candidate, n = f"{name}_{n}", n + 1
        self.names.add(candidate)
        self.original[candidate] = name
        return candidate

    def child(self, system_name, element):
        """Name of an equipment or unit of a system: HULC often starts it with the name
        of the system already (e.g. "SIS_EQ1"); with the system renamed, the new one."""
        own = element.get("nombre") or element.tag
        hulc = self.original.get(system_name, system_name)
        if own.startswith(hulc + "_"):
            return system_name + own[len(hulc):]
        return f"{system_name}_{own}"

    def mains(self, demand):
        """Mains water: monthly values of the DB-HE (Anejo G) for the province and
        altitude of the project, as HULC does hourly; TRed (annual) if not known."""
        if self.mains_monthly:
            return {"mains_monthly_temperatures": [round(t, 2) for t in self.mains_monthly],
                    "mains_temperature": "T_month"}
        return {"mains_temperature": f"{_float(demand, 'TRed', 15.0):g}"}

    def serve(self, zone, system, *services):
        self.served[zone] = system
        self.services.setdefault(zone, set()).update(services)

    def control(self, zone):
        """Setpoints and operation of a zone, from its ideal system."""
        ideal = self.zone_controls.get(zone)
        if ideal is None:
            self.warnings.append(f"zone {zone} has no conditions of a system: 20 / 25 °C, always on")
            return [], "20", "25", "1"
        return (list(ideal.get("input_variables", [])), ideal.get("heating_setpoint", "20"),
                ideal.get("cooling_setpoint", "25"), ideal.get("system_on_off", "1"))

    def multiplier(self, system):
        """Multiplier of a system: that number of equal systems, each one serving its
        zones, whose multipliers (FLOOR × SPACE) should be multiples of it. Here one
        system m times bigger (equipment scaled), serving the zones with their
        multipliers: the same at the same part load.

        Returns:
            int: the multiplier (1 if it is not a whole number >= 1).
        """
        name = system.get("nombre")
        value = _float(system, "multiplicador", 1.0)
        if value < 1 or value != round(value):
            self.warnings.append(f"{name}: multiplier {value:g} not applied")
            return 1
        m = int(value)
        for zone in sorted(_zones(system)):
            n = self.zone_multipliers.get(zone, 1)
            if n % m:
                self.warnings.append(f"{name}: multiplier {m}, but its zone {zone} has "
                                     f"multiplier {n} (not a multiple)")
        return m

    # ______________ SIS_Autonomo, SIS_Autonomo2: multisplit / VRF ______________

    def autonomo(self, system):
        name = system.get("nombre")
        outdoor = system.find("equipos/EQ_ED_UnidadExterior")
        units = system.findall("unidades_terminales/UT_ED_UnidadInterior")
        if outdoor is None or not units:
            self.skipped.append((name, system.tag, "no outdoor unit or no indoor units"))
            return
        m = self.multiplier(system)
        name = self.unique(name)
        services = _services(outdoor, "capTotRefNom", "capCalNom")
        outdoor_name = self.child(name, outdoor)
        self.components.append({
            "type": "MDX_outdoor_unit",
            "name": outdoor_name,
            "description": f"HULC {outdoor.get('nombre')} ({_text(outdoor, 'nombre_usuario', '')})",
            "nominal_cooling_capacity": m * 1000 * _float(outdoor, "capTotRefNom"),
            "nominal_cooling_power": m * 1000 * _float(outdoor, "conRefNom"),
            "cooling_capacity_expression": self.curve(outdoor, "capTotRef_T"),
            # conRef_T, conCal_T: factors of the nominal full load power (not of the EIR)
            "cooling_power_expression": self.curve(outdoor, "conRef_T"),
            "cooling_part_load_expression": self.curve(outdoor, "conRef_FCP", "F_load"),
            "nominal_heating_capacity": m * 1000 * _float(outdoor, "capCalNom"),
            "nominal_heating_power": m * 1000 * _float(outdoor, "conCalNom"),
            "heating_capacity_expression": self.curve(outdoor, "capCal_T"),
            "heating_power_expression": self.curve(outdoor, "conCal_T"),
            "heating_part_load_expression": self.curve(outdoor, "conCal_FCP", "F_load"),
            "expression_max_values": [WIDE_MAX] * 4 + [1],
            "expression_min_values": [WIDE_MIN] * 4 + [0],
        })
        sensible = self.curve(outdoor, "capSenRef_T")
        spaces, indoor_names, outdoor_air = [], [], []
        variables, heating, cooling, on_off = [], [], [], []
        for unit in units:
            zone = _text(unit, "zona", "")
            n = m * _float(unit, "multiplicador", 1.0)
            unit_name = self.child(name, unit)
            self.components.append({
                "type": "MDX_indoor_unit",
                "name": unit_name,
                "description": f"HULC {unit.get('nombre')} ({_text(unit, 'nombre_usuario', '')})",
                "nominal_air_flow": n * _float(unit, "vImpulsionNom") / 3600,
                "nominal_total_cooling_capacity": n * 1000 * _float(unit, "capTotRefNom"),
                "nominal_sensible_cooling_capacity": n * 1000 * _float(unit, "capSenRefNom"),
                "sensible_cooling_capacity_expression": sensible,
                "nominal_heating_capacity": n * 1000 * _float(unit, "capCalNom"),
            })
            unit_variables, heat, cool, on = self.control(zone)
            spaces.append(zone)
            indoor_names.append(unit_name)
            outdoor_air.append(n * _float(unit, "vVentilacion") / 3600)
            variables += [v for v in unit_variables if v not in variables]
            heating.append(heat)
            cooling.append(cool)
            on_off.append(on)
            self.serve(zone, name, *services)
        recovery = (_text(system, "recuperacionCalor", "No") or "No").upper().startswith("S")
        self.components.append({
            "type": "HVAC_MDX_system",
            "name": name,
            "description": f"HULC {system.tag} {name} ({_text(system, 'nombre_usuario', '')})",
            "outdoor_unit": outdoor_name,
            "spaces": spaces,
            "indoor_units": indoor_names,
            "outdoor_air_flows": outdoor_air,
            "input_variables": variables,
            "heating_setpoints": heating,
            "cooling_setpoints": cooling,
            "units_on_off": on_off,
            "mode": "HEAT_RECOVERY" if recovery else "LOAD_PRIORITY",
        })

    # ______________ SIS_ClimatizacionUnizona: one zone, air to air ______________

    def unizona(self, system):
        name = system.get("nombre")
        equipment = system.find("equipos/EQ_ED_AireAire_BDC")
        zone = _text(system, "zona", "")
        if equipment is None or not zone:
            self.skipped.append((name, system.tag, "no air-to-air equipment or no zone"))
            return
        m = self.multiplier(system)
        name = self.unique(name)
        unit_name = self.child(name, equipment)
        air_flow = m * _float(equipment, "vImpulsionNom") / 3600
        self.components.append(self.dx_unit(equipment, unit_name, air_flow, m))
        variables, heating, cooling, on_off = self.control(zone)
        outdoor_air = m * _float(system, "vVentilacion") / 3600
        self.components.append({
            "type": "HVAC_DX_system",
            "name": name,
            "description": f"HULC {system.tag} {name} ({_text(system, 'nombre_usuario', '')})",
            "equipment": unit_name,
            "spaces": zone,
            "air_flow": air_flow,
            "outdoor_air_fraction": f"{min(outdoor_air / air_flow, 1.0) if air_flow > 0 else 0:g}",
            "input_variables": variables,
            "heating_setpoint": heating,
            "cooling_setpoint": cooling,
            "system_on_off": on_off,
        })
        self.serve(zone, name, *_services(equipment, "capTotRefNom", "capCalNom"))

    def dx_unit(self, equipment, unit_name, air_flow, m=1):
        """DX_unit of an air-to-air equipment (EQ_ED_AireAire_BDC, EQ_ED_AireAire_SF), m
        equal units (multiplier of the system) as one m times bigger."""
        if not self.is_proportional(equipment, "capTotRef_FCP"):
            self.warnings.append(f"{unit_name}: curve capTotRef_FCP not applied (the total "
                                 "capacity used is proportional to the part load)")
        return {
            "type": "DX_unit",
            "name": unit_name,
            "description": f"HULC {equipment.get('nombre')} ({_text(equipment, 'nombre_usuario', '')})",
            "nominal_air_flow": air_flow,
            "nominal_total_cooling_capacity": m * 1000 * _float(equipment, "capTotRefNom"),
            "nominal_sensible_cooling_capacity": m * 1000 * _float(equipment, "capSenRefNom"),
            "nominal_cooling_power": m * 1000 * _float(equipment, "conRefNom"),
            "total_cooling_capacity_expression": self.curve(equipment, "capTotRef_T"),
            "sensible_cooling_capacity_expression": self.curve(equipment, "capSenRef_T"),
            "cooling_power_expression": self.curve(equipment, "conRef_T"),
            # HULC: power at part load over that at full load; DX_unit: factor of the EER
            "EER_expression": f"F_load / max({self.curve(equipment, 'conRef_FCP', 'F_load')}, 1e-6)",
            "nominal_heating_capacity": m * 1000 * _float(equipment, "capCalNom"),
            "nominal_heating_power": m * 1000 * _float(equipment, "conCalNom"),
            "heating_capacity_expression": self.curve(equipment, "capCal_T"),
            "heating_power_expression": self.curve(equipment, "conCal_T"),
            "COP_expression": f"F_load / max({self.curve(equipment, 'conCal_FCP', 'F_load')}, 1e-6)",
            "indoor_fan_operation": "CYCLING",
            "expression_max_values": [WIDE_MAX] * 4 + [10, 1],
            "expression_min_values": [WIDE_MIN] * 4 + [0, 0],
        }

    # ______________ SIS_Conductos, SIS_Conductos2: ducted unit, several zones ______________

    def conductos(self, system):
        """A ducted air-to-air unit for several zones (one supply outlet UT_ImpulsionAire
        per zone, its air flow): the thermostat of zonaControl controls it, the other
        zones get the same air in proportion to their air flow; without a control zone,
        the return air. SIS_Conductos2 adds outdoor air, heat recovery and free cooling."""
        name = system.get("nombre")
        equipment = system.find("equipos/EQ_ED_AireAire_BDC")
        if equipment is None:
            equipment = system.find("equipos/EQ_ED_AireAire_SF")
        units = system.findall("unidades_terminales/*")
        other = sorted({u.tag for u in units if u.tag != "UT_ImpulsionAire"})
        if equipment is None or not units or other:
            reason = ("terminal units not converted: " + ", ".join(other)) if other else \
                "no air-to-air equipment or no supply outlets"
            self.skipped.append((name, system.tag, reason))
            return
        flows = {}
        for unit in units:
            zone = _text(unit, "zona", "")
            flows[zone] = flows.get(zone, 0) + (_float(unit, "vImpulsionNom")
                                                * _float(unit, "multiplicador", 1.0))
        zones = list(flows)
        total = sum(flows.values())
        if not zones or total <= 0:
            self.skipped.append((name, system.tag, "supply outlets without air flow"))
            return
        m = self.multiplier(system)
        name = self.unique(name)
        unit_name = self.child(name, equipment)
        air_flow = m * (_float(equipment, "vImpulsionNom") or total) / 3600
        self.components.append(self.dx_unit(equipment, unit_name, air_flow, m))
        control_zone = _text(system, "zonaControl", "")
        if control_zone and control_zone not in flows:
            self.warnings.append(f"{name}: control zone {control_zone} has no supply outlet: "
                                 "control by the return air")
            control_zone = ""
        variables, heating, cooling, on_off = self.control(control_zone or zones[0])
        outdoor_air = m * _float(system, "vVentilacion") / 3600
        dx = {
            "type": "HVAC_DX_system",
            "name": name,
            "description": f"HULC {system.tag} {name} ({_text(system, 'nombre_usuario', '')})",
            "equipment": unit_name,
            "spaces": zones,
            "air_flow_fractions": [round(flows[z] / total, 6) for z in zones],
            "air_flow": air_flow,
            "outdoor_air_fraction": f"{min(outdoor_air / air_flow, 1.0) if air_flow > 0 else 0:g}",
            "input_variables": variables,
            "heating_setpoint": heating,
            "cooling_setpoint": cooling,
            "system_on_off": on_off,
        }
        dx["air_flow_fractions"][-1] = round(1 - sum(dx["air_flow_fractions"][:-1]), 6)
        if control_zone:
            dx.update({"control": "SPACE", "control_space": control_zone})
        else:
            dx["control"] = "RETURN_AIR"
        free_cooling = _text(system, "enfriamientoGratuito", "").lower()
        if "temperatura" in free_cooling:
            dx["economizer"] = "TEMPERATURE"
        elif "entalp" in free_cooling:
            dx["economizer"] = "ENTHALPY"
        if _text(system, "recuperacionCalor", "").upper().startswith("S"):
            recovery = f"{name}_heat_recovery"
            self.components.append({
                "type": "Heat_recovery",
                "name": recovery,
                "sensible_effectiveness": _float(system, "eficienciaRecuperador", 0.7),
                "control": "SUPPLY_SETPOINTS",
            })
            dx["heat_recovery"] = recovery
        self.components.append(dx)
        for zone in zones:
            self.serve(zone, name, *_services(equipment, "capTotRefNom", "capCalNom"))

    # ______________ SIS_Acs, SIS_Mixto: water plant, radiators, DHW ______________

    def boiler(self, equipment, name):
        fuel_text = _text(equipment, "tipoEnergia", "").lower()
        fuel_text = (fuel_text.replace("á", "a").replace("é", "e").replace("í", "i")
                     .replace("ó", "o").replace("ú", "u"))
        fuel = FUELS.get(fuel_text)
        if fuel is None:
            return None, f"fuel {_text(equipment, 'tipoEnergia')!r} not known"
        capacity = 1000 * _float(equipment, "capNom")
        if not self.is_one(equipment, "cap_T"):
            self.warnings.append(f"{name}: curve cap_T of the boiler not applied")
        # efficiency: nominal x supply temperature x part load, of the power (modulating
        # burners) and of the time (on/off): one of the two is usually 1
        efficiency = "*".join(self.curve(equipment, tag)
                              for tag in ("ren_T", "ren_FCP_Potencia", "ren_FCP_Tiempo")
                              if not self.is_one(equipment, tag)) or "1"
        return {
            "type": "Boiler",
            "name": name,
            "description": f"HULC {equipment.get('nombre')}",
            "fuel": fuel,
            "nominal_heating_capacity": capacity,
            "nominal_efficiency": _float(equipment, "renNom", 0.9),
            "nominal_water_flow": capacity / (WATER_CP * 10),
            "max_supply_temperature": 100,
            "efficiency_expression": efficiency,
            "expression_max_values": [WIDE_MAX, WIDE_MAX, 10, 1],
            "expression_min_values": [WIDE_MIN, WIDE_MIN, 0, 0],
        }, None

    def heat_pump(self, equipment, name):
        """Air-to-water heat pump (heating): capacity and power with the supply water
        and outdoor wet bulb temperatures, power with the part load."""
        rename = {"T_owb": "T_wbci", "T_odb": "T_ci"}
        capacity = 1000 * _float(equipment, "capNom")
        return {
            "type": "Chiller_heat_pump",
            "name": name,
            "description": f"HULC {equipment.get('nombre')} ({_text(equipment, 'nombre_usuario', '')})",
            "chiller_type": "HEAT_PUMP",
            "nominal_water_flow": capacity / (WATER_CP * 5),
            "nominal_heating_capacity": capacity,
            "nominal_heating_power": 1000 * _float(equipment, "conNom"),
            "heating_capacity_expression": self.curve(equipment, "cap_T", rename=rename),
            # power at full load (con_T) times its fraction at part load (con_FCP)
            "heating_power_expression": (f"{self.curve(equipment, 'con_T', rename=rename)}"
                                         f"*{self.curve(equipment, 'con_FCP', 'F_load')}"),
            "expression_max_values": [WIDE_MAX] * 3 + [10, 1],
            "expression_min_values": [WIDE_MIN] * 3 + [0, 0],
        }, None

    def water(self, system):
        """SIS_Acs and SIS_Mixto: a plant with its generators and tank (the tank is the
        water of the plant: its thermostat starts at the low setpoint and stops at the
        high one), the DHW demands on the plant and the radiators of the zones on a
        circuit with a mixing valve at the heating supply temperature."""
        name = system.get("nombre")
        equipment, tanks, unknown = [], [], []
        for element in system.findall("equipos/*"):
            if element.tag in ("EQ_Caldera", "EQ_ED_AireAgua_BDC"):
                equipment.append(element)
            elif element.tag == "EQ_Acumulador_AC":
                tanks.append(element)
            else:
                unknown.append(element.tag)
        units = system.findall("unidades_terminales/*")
        unknown += [u.tag for u in units if u.tag != "UT_AguaCaliente"]
        if unknown:
            self.skipped.append((name, system.tag, "equipment not converted yet: "
                                 + ", ".join(sorted(set(unknown)))))
            return
        if len(tanks) > 1:
            self.skipped.append((name, system.tag, "more than one tank"))
            return
        if not equipment:
            self.skipped.append((name, system.tag, "no boiler or heat pump"))
            return
        name = self.unique(name)
        # multiplier: that number of equal systems (generators, tank, terminal units and
        # demands), as one m times bigger
        m = self.multiplier(system)
        components, generators = [], []
        for element in equipment:
            eq_name = self.child(name, element)
            convert = self.boiler if element.tag == "EQ_Caldera" else self.heat_pump
            component, problem = convert(element, eq_name)
            if problem:
                self.skipped.append((name, system.tag, problem))
                return
            components.append(component)
            generators.append(f"{eq_name}_generator")
            components.append({"type": "HVAC_water_generator", "name": generators[-1],
                               "equipment": eq_name, "number_of_units": m})
        heating_T = _float(system, "tImpulsionCal", 50.0)
        dhw_T = _float(system, "tImpulsionACS", _float(system, "tImpulsion", 60.0))
        demands = system.findall("demandas/DemandaACS")
        plant = {"type": "HVAC_water_system", "name": name,
                 "description": f"HULC {system.tag} {_text(system, 'nombre_usuario', '')}",
                 "generators": generators, "system_on_off": "1"}
        if tanks:
            tank = tanks[0]
            high, low = _float(tank, "tConsignaAlta", 60.0), _float(tank, "tConsignaBaja", 55.0)
            components.append({
                "type": "Water_tank",
                "name": self.child(name, tank),
                "volume": m * _float(tank, "Volumen", 150.0),
                "UA": m * _float(tank, "UA", 1.5),
                "dead_band": max(high - low, 0),
                "ambient_temperature": f"{_float(tank, 'temperaturaAmbiente', 20.0):g}",
            })
            plant.update({"tank": components[-1]["name"], "heating_water_setpoint": f"{high:g}",
                          "initial_water_temp": high})
        else:
            setpoint = max(([dhw_T] if demands else []) + ([heating_T] if units else []) or [60])
            plant.update({"heating_water_setpoint": f"{setpoint:g}", "initial_water_temp": setpoint,
                          "total_water_volume": 50, "dhw_priority": bool(demands)})
        components.insert(0, plant)
        if units:
            circuit = f"{name}_heating"
            # HULC has no pumps: one without power, with the flow of the radiators
            capacity = m * sum(1000 * _float(u, "capNom") * _float(u, "multiplicador", 1.0) for u in units)
            components.append({"type": "Pump", "name": f"{circuit}_pump",
                               "nominal_water_flow": capacity / (WATER_CP * 10),
                               "nominal_pressure": 0, "nominal_power": 0})
            components.append({"type": "HVAC_water_circuit", "name": circuit, "water_system": name,
                               "pumps": [f"{circuit}_pump"], "pump_operation": "ON_LOAD",
                               "heating_supply_setpoint": f"{heating_T:g}"})
            for unit in units:
                zone = _text(unit, "zona", "")
                inputs, heating, _, on_off = self.control(zone)
                radiator = self.child(name, unit)
                # HULC: the maximum capacity of the unit, whatever the water temperature;
                # here a radiator with that output at the supply temperature of the circuit
                components.append({
                    "type": "Radiator",
                    "name": radiator,
                    "nominal_heat_output": m * 1000 * _float(unit, "capNom") * _float(unit, "multiplicador", 1.0),
                    "nominal_conditions": [heating_T, heating_T - 10, 20],
                    "radiant_fraction": 0,
                })
                components.append({
                    "type": "HVAC_radiator_system",
                    "name": f"{radiator}_system",
                    "space": zone,
                    "radiator": radiator,
                    "water_system": circuit,
                    "input_variables": inputs,
                    "heating_setpoint": heating,
                    "system_on_off": on_off,
                })
                self.serve(zone, name, "HEATING")
        for demand in demands:
            months = [_float(system, f"porcentajeES_{m:02d}", -1) for m in range(1, 13)]
            if min(months) < 0:
                months = [_float(system, "porcentajeES", 0.0)] * 12
            if len(set(months)) == 1:
                solar = f"{months[0] / 100:g}"
            else:
                solar = "[" + ", ".join(f"{m / 100:g}" for m in months) + "][month - 1]"
            components.append({
                "type": "DHW_demand",
                "name": self.child(name, demand),
                "water_system": name,
                "input_variables": [f"f = {DHW_PROFILE}.values"],
                "volume_flow": f"{m * _float(demand, 'conACSDiario'):g} * f",
                "use_temperature": f"{_float(demand, 'TUso', 60.0):g}",
                **self.mains(demand),
                "solar_fraction": solar,
            })
            self.dhw_profile = True
        self.components += components



def _services(equipment, cooling_tag, heating_tag):
    """Services of an equipment: those with a nominal capacity."""
    return [service for service, tag in (("COOLING", cooling_tag), ("HEATING", heating_tag))
            if _float(equipment, tag) > 0]


def _zones(system):
    """Zones a HULC system serves (its terminal units, its zone or its control zone)."""
    zones = set()
    for tag in ("zona", "zonaControl"):
        for element in system.iter(tag):
            if element.text and element.text.strip().strip('"'):
                zones.add(element.text.strip().strip('"'))
    return zones


CONVERTERS = {
    "SIS_Autonomo": _Converter.autonomo,
    "SIS_Autonomo2": _Converter.autonomo,
    "SIS_ClimatizacionUnizona": _Converter.unizona,
    "SIS_Conductos": _Converter.conductos,
    "SIS_Conductos2": _Converter.conductos,
    "SIS_Acs": _Converter.water,
    "SIS_Mixto": _Converter.water,
}


def convert_systems(xml_text, zone_controls, mains_monthly=None, zone_multipliers=None):
    """OpenSimula components of the systems of a HULC file that can be converted.

    Args:
        xml_text (str): content of the .ctehexml.
        zone_controls (dict): {zone: ideal system dict} with the setpoints and the
            operation of each conditioned zone (input_variables, heating_setpoint,
            cooling_setpoint, system_on_off).
        mains_monthly (list, optional): mains water temperature of each month (°C) for
            the DHW demands; None: the annual value of each demand (TRed).
        zone_multipliers (dict, optional): {zone: multiplier (FLOOR × SPACE)}, to check
            those of the systems.

    Returns:
        dict: "components" (list of component dicts), "served" ({zone: system}),
            "services" ({zone: services given by its systems, "HEATING" and/or
            "COOLING"}), "pending" (zones served by systems not converted),
            "skipped" (list of (system, type, reason) not converted) and "warnings".
    """
    match = re.search(r"<Sistemas>.*?</Sistemas>", xml_text, re.S)
    systems = list(ET.fromstring(match.group(0))) if match else []
    # a zone gets real systems only if all the systems that serve it can be
    # converted (e.g. radiators of a boiler for heating and split units for
    # cooling): otherwise it keeps its ideal system. A system its converter cannot
    # convert (e.g. an unknown fuel) blocks its zones too: then convert again.
    not_converted = {}
    reasons = {}  # why a system could not be converted (kept for the next passes)
    for system in systems:
        if system.tag not in CONVERTERS:
            for zone in _zones(system):
                not_converted.setdefault(zone, system.get("nombre"))
    while True:
        converter = _Converter(xml_text, zone_controls, mains_monthly, zone_multipliers)
        pending = set(not_converted)
        failed = {}
        for system in systems:
            convert = CONVERTERS.get(system.tag)
            if convert is None:
                converter.skipped.append((system.get("nombre"), system.tag, "not converted yet"))
                continue
            blocked = sorted(z for z in _zones(system) if z in not_converted)
            if system.get("nombre") in reasons:
                converter.skipped.append((system.get("nombre"), system.tag,
                                          reasons[system.get("nombre")]))
                pending |= _zones(system)
                continue
            if blocked:
                converter.skipped.append((
                    system.get("nombre"), system.tag,
                    "its zones " + ", ".join(blocked) + " are also served by systems not converted ("
                    + ", ".join(sorted({not_converted[z] for z in blocked})) + ")"))
                pending |= _zones(system)
                continue
            n_skipped = len(converter.skipped)
            convert(converter, system)
            if len(converter.skipped) > n_skipped:
                failed.update({z: system.get("nombre") for z in _zones(system)})
                reasons[system.get("nombre")] = converter.skipped[-1][2]
        if not failed:
            break
        not_converted.update(failed)
    components = converter.components
    if converter.dhw_profile:
        components = dhw_profile_schedules(DHW_PROFILE) + components
    return {"components": components, "served": converter.served,
            "services": {z: sorted(v) for z, v in converter.services.items()},
            "pending": sorted(pending - set(converter.served)),
            "skipped": converter.skipped, "warnings": converter.warnings}
