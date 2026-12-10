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

The setpoints and the operation of each zone are those of the ideal system the importer
gives it (the system conditions of HULC), so the real systems keep the same control.
"""

import re
import xml.etree.ElementTree as ET

# Independent variables of the HULC curves -> variables of the expressions of OpenSimula
CURVE_VARIABLES = {
    "Factor Carga Parcial": "F_load",
    "Temperatura seca exterior": "T_odb",
    "Temperatura humeda exterior": "T_owb",
    "Temperatura seca entrada": "T_idb",
    "Temperatura seca interior": "T_idb",
    "Temperatura humeda interior": "T_iwb",
    "Temperatura humeda entrada": "T_iwb",
}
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


def curve_expression(curve):
    """Expression of OpenSimula of a HULC curve: its polynomial with each variable
    clipped to the limits of the curve.

    Args:
        curve (dict): a curve of `parse_curves`.

    Returns:
        str: the expression, e.g. "(0.8 + 0.01*T_iwb ...)".

    Raises:
        ValueError: if a variable of the curve is not known.
    """
    names = []
    for variable, low, high in zip(curve["variables"], curve["min"], curve["max"]):
        if variable not in CURVE_VARIABLES:
            raise ValueError(f"variable of a HULC curve not known: {variable}")
        names.append(f"min(max({CURVE_VARIABLES[variable]}, {low:g}), {high:g})")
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

    def __init__(self, xml_text, zone_controls):
        self.curves = parse_curves(xml_text)
        self.zone_controls = zone_controls
        self.components = []
        self.served = {}  # zone -> system name
        self.skipped = []  # (system, type, reason)
        self.warnings = []

    def curve(self, element, tag, default="1"):
        name = _text(element, tag)
        if not name:
            return default
        if name not in self.curves:
            self.warnings.append(f"curve {name} not found: 1 is used")
            return default
        return curve_expression(self.curves[name])

    def control(self, zone):
        """Setpoints and operation of a zone, from its ideal system."""
        ideal = self.zone_controls.get(zone)
        if ideal is None:
            self.warnings.append(f"zone {zone} has no conditions of a system: 20 / 25 °C, always on")
            return [], "20", "25", "1"
        return (list(ideal.get("input_variables", [])), ideal.get("heating_setpoint", "20"),
                ideal.get("cooling_setpoint", "25"), ideal.get("system_on_off", "1"))

    def multiplier(self, system):
        value = _float(system, "multiplicador", 1.0)
        if value != 1:
            self.warnings.append(f"{system.get('nombre')}: multiplier {value:g} not applied")

    # ______________ SIS_Autonomo, SIS_Autonomo2: multisplit / VRF ______________

    def autonomo(self, system):
        name = system.get("nombre")
        outdoor = system.find("equipos/EQ_ED_UnidadExterior")
        units = system.findall("unidades_terminales/UT_ED_UnidadInterior")
        if outdoor is None or not units:
            self.skipped.append((name, system.tag, "no outdoor unit or no indoor units"))
            return
        self.multiplier(system)
        outdoor_name = f"{name}_{outdoor.get('nombre')}"
        self.components.append({
            "type": "MDX_outdoor_unit",
            "name": outdoor_name,
            "description": f"HULC {outdoor.get('nombre')} ({_text(outdoor, 'nombre_usuario', '')})",
            "nominal_cooling_capacity": 1000 * _float(outdoor, "capTotRefNom"),
            "nominal_cooling_power": 1000 * _float(outdoor, "conRefNom"),
            "cooling_capacity_expression": self.curve(outdoor, "capTotRef_T"),
            # conRef_T, conCal_T: factors of the nominal full load power (not of the EIR)
            "cooling_power_expression": self.curve(outdoor, "conRef_T"),
            "cooling_part_load_expression": self.curve(outdoor, "conRef_FCP", "F_load"),
            "nominal_heating_capacity": 1000 * _float(outdoor, "capCalNom"),
            "nominal_heating_power": 1000 * _float(outdoor, "conCalNom"),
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
            n = _float(unit, "multiplicador", 1.0)
            unit_name = f"{name}_{unit.get('nombre')}"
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
            self.served[zone] = name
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
        unit_name = f"{name}_{equipment.get('nombre')}"
        air_flow = _float(equipment, "vImpulsionNom") / 3600
        self.components.append({
            "type": "DX_unit",
            "name": unit_name,
            "description": f"HULC {equipment.get('nombre')} ({_text(equipment, 'nombre_usuario', '')})",
            "nominal_air_flow": air_flow,
            "nominal_total_cooling_capacity": 1000 * _float(equipment, "capTotRefNom"),
            "nominal_sensible_cooling_capacity": 1000 * _float(equipment, "capSenRefNom"),
            "nominal_cooling_power": 1000 * _float(equipment, "conRefNom"),
            "total_cooling_capacity_expression": self.curve(equipment, "capTotRef_T"),
            "sensible_cooling_capacity_expression": self.curve(equipment, "capSenRef_T"),
            "cooling_power_expression": self.curve(equipment, "conRef_T"),
            # HULC: power at part load over that at full load; DX_unit: factor of the EER
            "EER_expression": f"F_load / max({self.curve(equipment, 'conRef_FCP', 'F_load')}, 1e-6)",
            "nominal_heating_capacity": 1000 * _float(equipment, "capCalNom"),
            "nominal_heating_power": 1000 * _float(equipment, "conCalNom"),
            "heating_capacity_expression": self.curve(equipment, "capCal_T"),
            "heating_power_expression": self.curve(equipment, "conCal_T"),
            "COP_expression": f"F_load / max({self.curve(equipment, 'conCal_FCP', 'F_load')}, 1e-6)",
            "indoor_fan_operation": "CYCLING",
            "expression_max_values": [WIDE_MAX] * 4 + [10, 1],
            "expression_min_values": [WIDE_MIN] * 4 + [0, 0],
        })
        variables, heating, cooling, on_off = self.control(zone)
        outdoor_air = _float(system, "vVentilacion") / 3600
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
        self.served[zone] = name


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
}


def convert_systems(xml_text, zone_controls):
    """OpenSimula components of the systems of a HULC file that can be converted.

    Args:
        xml_text (str): content of the .ctehexml.
        zone_controls (dict): {zone: ideal system dict} with the setpoints and the
            operation of each conditioned zone (input_variables, heating_setpoint,
            cooling_setpoint, system_on_off).

    Returns:
        dict: "components" (list of component dicts), "served" ({zone: system}),
            "pending" (zones served by systems not converted), "skipped" (list of
            (system, type, reason) not converted) and "warnings".
    """
    converter = _Converter(xml_text, zone_controls)
    match = re.search(r"<Sistemas>.*?</Sistemas>", xml_text, re.S)
    systems = list(ET.fromstring(match.group(0))) if match else []
    # a zone gets real systems only if all the systems that serve it can be
    # converted (e.g. radiators of a boiler for heating and split units for
    # cooling): otherwise it keeps its ideal system
    not_converted = {}
    for system in systems:
        if system.tag not in CONVERTERS:
            for zone in _zones(system):
                not_converted.setdefault(zone, system.get("nombre"))
    pending = set(not_converted)
    for system in systems:
        convert = CONVERTERS.get(system.tag)
        if convert is None:
            converter.skipped.append((system.get("nombre"), system.tag, "not converted yet"))
            continue
        blocked = sorted(z for z in _zones(system) if z in not_converted)
        if blocked:
            converter.skipped.append((
                system.get("nombre"), system.tag,
                "its zones " + ", ".join(blocked) + " are also served by systems not converted yet ("
                + ", ".join(sorted({not_converted[z] for z in blocked})) + ")"))
            pending |= _zones(system)
            continue
        convert(converter, system)
    return {"components": converter.components, "served": converter.served,
            "pending": sorted(pending - set(converter.served)),
            "skipped": converter.skipped, "warnings": converter.warnings}
