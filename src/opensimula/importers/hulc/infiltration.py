"""Infiltration of a HULC building as the CTE procedure computes it.

HULC (the demand engine of the CTE DB-HE tool) does not use the AIR-CHANGES/HR of
the spaces: it computes one constant outdoor-air flow for the whole building with
the crack model of Tabla 14 of the "Condiciones técnicas de los procedimientos para
la evaluación de la eficiencia energética de los edificios" (IDAE), a pressure
balance with a constant wind:

- wind speed 2.8 m/s, dynamic pressure 0.5·ρ·v² with the air density at the
  altitude of the building;
- flow of each element q = C·A·(Δp/100)^n (m³/h), C in m³/h·m² at 100 Pa:
  opaque envelope C = permeability (16 new / 29 existing buildings, n 0.67),
  windows and doors their INF-COEF (n 0.67);
- pressure coefficients: half of every wall at +0.25 and half at −0.50, roofs
  −0.60; the internal pressure closes the mass balance;
- residential buildings: the ventilation (``<valorImpulsionAire>``) is an
  extraction qv and the admission openings are sized to pass qv at 6 Pa
  (C·A = qv/(6/100)^0.5, n 0.5, half windward and half leeward); the outdoor air
  is the total inflow of the balance.

The envelope is that of the conditioned zone (exterior surfaces of the conditioned
spaces and the walls between them and the unconditioned ones). The flow (all
inflows) is spread over the habitable spaces (conditioned and unconditioned) by NET
volume (height minus the thickness of the slab or roof above); the non-habitable
ones keep their own air changes.

Checked against HULC runs of small test boxes: tertiary within 1.5 % (6 % with an
adiabatic roof), residential with 64.8–259.2 m³/h of ventilation within 1.5 %.
The 6 Pa of the admission openings is fitted to those runs, not taken from a
document.
"""

import math

#: Wind speed of the CTE procedure (m/s)
WIND_SPEED = 2.8
#: Pressure coefficients: windward and leeward halves of the walls, roofs
CP_WINDWARD, CP_LEEWARD, CP_ROOF = 0.25, -0.50, -0.60
#: Flow exponent of cracks and windows
N_CRACK = 0.67
#: Admission openings of residential ventilation: exponent and design pressure (Pa)
N_ADMISSION, ADMISSION_PRESSURE = 0.5, 6.0
#: Permeability of the opaque envelope (m³/h·m² at 100 Pa): new and existing
PERMEABILITY_NEW, PERMEABILITY_EXISTING = 16.0, 29.0
#: Default INF-COEF of a window without one (m³/h·m² at 100 Pa)
DEFAULT_WINDOW_COEFFICIENT = 60.0
#: Air changes of the summer nights of residential buildings (0-8 h)
SUMMER_NIGHT_ACH = 4.0


def air_density(altitude, temperature=20.0):
    """Dry air density at an altitude (standard atmosphere).

    Args:
        altitude (float): Altitude (m).
        temperature (float): Air temperature (°C).

    Returns:
        float: Density (kg/m³).
    """
    pressure = 101325 * (1 - 2.25577e-5 * altitude) ** 5.2559
    return pressure / (287.05 * (temperature + 273.15))


def _bisect(f, a, b, tol=1e-9, n=200):
    fa = f(a)
    for _ in range(n):
        m = 0.5 * (a + b)
        fm = f(m)
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
        if b - a < tol:
            break
    return 0.5 * (a + b)


def building_flow(walls, roofs, altitude=0.0, extraction=0.0):
    """Outdoor-air flow of a building with the pressure balance of the CTE.

    Args:
        walls (float): Σ C·A of the walls and their windows and doors (m³/h at 100 Pa).
        roofs (float): Σ C·A of the roofs and their skylights (m³/h at 100 Pa).
        altitude (float): Altitude of the building (m).
        extraction (float): Mechanical extraction (m³/h); residential ventilation,
            with admission openings sized for it.

    Returns:
        float: Total inflow (m³/h), constant.
    """
    p_dyn = 0.5 * air_density(altitude) * WIND_SPEED ** 2
    items = [(walls / 2, CP_WINDWARD * p_dyn, N_CRACK),
             (walls / 2, CP_LEEWARD * p_dyn, N_CRACK),
             (roofs, CP_ROOF * p_dyn, N_CRACK)]
    if extraction > 0:
        admission = extraction / (ADMISSION_PRESSURE / 100) ** N_ADMISSION
        items += [(admission / 2, CP_WINDWARD * p_dyn, N_ADMISSION),
                  (admission / 2, CP_LEEWARD * p_dyn, N_ADMISSION)]
    items = [it for it in items if it[0] > 0]
    if not items:
        return float(extraction)

    def net_inflow(p_int):
        # decreasing with the internal pressure
        return sum(math.copysign(a * (abs(p - p_int) / 100) ** n, p - p_int)
                   for a, p, n in items) - extraction

    high = max(p for _, p, _ in items)
    low = min(p for _, p, _ in items) - 1.0
    while net_inflow(low) < 0:
        low -= 10 * (high - low)
    p_int = _bisect(net_inflow, low, high)
    return sum(a * ((p - p_int) / 100) ** n for a, p, n in items if p > p_int)


def permeability(build_parameters, general_data):
    """Permeability C of the opaque envelope (m³/h·m² at 100 Pa).

    BUILD-PARAMETERS.PERMEABILIDAD if the file has it; otherwise the second field
    of ``<datoGeneralNuevo>`` when it is "NO;C;..." (existing building); otherwise
    16 for new buildings (TYPE-CASE = Nuevo or no data) and 29 for existing ones.

    Args:
        build_parameters (dict): Properties of the BUILD-PARAMETERS object.
        general_data (dict): ``<DatosGenerales>`` of the .ctehexml.

    Returns:
        float: Permeability.
    """
    try:
        return float(build_parameters["PERMEABILIDAD"])
    except (KeyError, TypeError, ValueError):
        pass
    fields = str(general_data.get("datoGeneralNuevo", "")).split(";")
    if fields[0].strip().upper() == "NO" and len(fields) > 1:
        try:
            return float(fields[1])
        except ValueError:
            pass
    case = str(build_parameters.get("TYPE-CASE", "Nuevo")).strip().lower()
    return PERMEABILITY_NEW if case.startswith("nuevo") or not case else PERMEABILITY_EXISTING


def _surface_area(comp):
    if comp.get("shape") == "POLYGON":
        xs, ys = comp.get("x_polygon", []), comp.get("y_polygon", [])
        return abs(sum(xs[i] * ys[(i + 1) % len(xs)] - xs[(i + 1) % len(xs)] * ys[i]
                       for i in range(len(xs)))) / 2
    return float(comp.get("width", 0)) * float(comp.get("height", 0))


def envelope_coefficients(components, conditioned, opening_coefficients, c_opaque):
    """Σ C·A of the walls and of the roofs of the envelope of the conditioned zone.

    The envelope is the exterior surfaces of the conditioned spaces and the interior
    ones between a conditioned space and one that is not (checked with HULC: a box
    with an unconditioned space next to it gets the flow of the box alone with that
    wall exterior). Horizontal surfaces (|altitude| > 45°) go with the roofs.

    Args:
        components (list[dict]): Components of the geometry (Building_surface, Opening).
        conditioned (dict): {space: multiplier} of the conditioned spaces.
        opening_coefficients (dict): {opening: INF-COEF or None}.
        c_opaque (float): Permeability of the opaque envelope.

    Returns:
        tuple[float, float]: (walls, roofs) in m³/h at 100 Pa.
    """
    surfaces = {}
    for c in components:
        if c.get("type") != "Building_surface" or not c.get("spaces"):
            continue
        spaces = c["spaces"]
        if c.get("surface_type") == "EXTERIOR" and spaces[0] in conditioned:
            mult = conditioned[spaces[0]]
            roof = float(c.get("altitude", 0)) > 45
        elif (c.get("surface_type") == "INTERIOR" and len(spaces) == 2
                and (spaces[0] in conditioned) != (spaces[1] in conditioned)):
            mult = conditioned.get(spaces[0], conditioned.get(spaces[1]))
            roof = abs(float(c.get("altitude", 0))) > 45
        else:
            continue
        surfaces[c["name"]] = {"area": _surface_area(c), "ca": 0.0, "roof": roof,
                               "mult": mult}
    for c in components:
        s = surfaces.get(c.get("surface")) if c.get("type") == "Opening" else None
        if s is not None:
            area = float(c.get("width", 0)) * float(c.get("height", 0))
            coef = opening_coefficients.get(c["name"])
            s["area"] -= area
            s["ca"] += area * (DEFAULT_WINDOW_COEFFICIENT if coef is None else coef)
    walls = roofs = 0.0
    for s in surfaces.values():
        ca = (max(s["area"], 0.0) * c_opaque + s["ca"]) * s["mult"]
        if s["roof"]:
            roofs += ca
        else:
            walls += ca
    return walls, roofs
