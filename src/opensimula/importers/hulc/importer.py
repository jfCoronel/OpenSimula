"""Conversion of a HULC input file (.ctehexml) into an OpenSimula project dictionary.

The dictionary has the format of ``Project.read_dict()``.

Based on the HULC importer written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.
"""

import re
import copy
import math
import os
import sys
from collections import Counter

from . import geometry as geo
from . import infiltration as hulc_infiltration
from . import thermal_bridges as hulc_thermal_bridges
from opensimula.cte import mains_temperatures, province_capital

from .systems import convert_systems
from .ctehexml import (
    read_file,
    extract_bdl_block,
    extract_general_data,
    parse_bdl_objects,
)
from .materials import (
    OPAQUE_OPENING_CONSTRUCTION,
    material_to_component,
    construction_to_component,
    glass_type_to_component,
    frame_to_component,
    frame_conduct_by_gap,
    gap_to_component,
    normalize_spaces,
    find_in_catalogue,
    read_catalogue,
)


def _num(x, default=0.0):
    """Convert a value to float, returning ``default`` if not possible.

    Args:
        x: Value.
        default (float): Value returned if the conversion fails.

    Returns:
        float: Converted value.
    """
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return default


# Folders of a HULC installation (Windows) where its catalogue is looked for
WINDOWS_CATALOGUE_FOLDERS = []
CATALOGUE_NAME = "BDCatalogo.bdc"
# Provinces whose climates are those of the Canary Islands (files zona<zone>c.met)
CANARY_PROVINCES = ("Las Palmas", "Santa Cruz de Tenerife")
# Region of the conversion factors (documento reconocido del RITE) of some provinces;
# the others: PENINSULA
FACTOR_REGIONS = {"las palmas": "CANARIAS", "santa cruz de tenerife": "CANARIAS",
                  "illes balears": "BALEARES", "baleares": "BALEARES", "balears": "BALEARES",
                  "ceuta": "CEUTA_MELILLA", "melilla": "CEUTA_MELILLA"}


def indicator_components(space_types, general_data, factors_document="RITE_2016"):
    """Energy_indicators, Comfort_indicators and CTE_compliance of a HULC project, as
    the rating of HULC: the reference area is that of the habitable spaces (TYPE
    CONDITIONED or UNCONDITIONED), the hours outside setpoint those of the
    conditioned ones (1 K), the limits of the climate zone and use of the building,
    the conversion factors of its region.

    Args:
        space_types (dict): {space: HULC TYPE}.
        general_data (dict): general data of the file (zonaClimatica, provincia,
            tipoUso).
        factors_document (str): document of the conversion factors (Energy_indicators
            ``factors_document``: "RITE_2016" or "CEE_2027").

    Returns:
        list: the three component dicts ("energy", "comfort", "cte").
    """
    habitable = [s for s, t in space_types.items() if t in ("CONDITIONED", "UNCONDITIONED")]
    conditioned = [s for s, t in space_types.items() if t == "CONDITIONED"]
    residential = str(general_data.get("tipoUso", "")).strip().lower().startswith("residencial")
    province = str(general_data.get("provincia", "")).strip().lower()
    zone = str(general_data.get("zonaClimatica", "")).strip().replace("α", "alpha")
    if zone.lower().startswith("alfa"):  # HULC writes "alfa3"
        zone = "alpha" + zone[4:]
    return [
        {"type": "Energy_indicators", "name": "energy",
         "description": "Energy of the building (HULC rating): habitable spaces",
         "zones": habitable,
         "conversion_factors": FACTOR_REGIONS.get(province, "PENINSULA"),
         "factors_document": factors_document},
        {"type": "Comfort_indicators", "name": "comfort",
         "description": "Hours outside setpoint of the conditioned spaces", "zones": conditioned,
         "tolerance": 1},
        {"type": "CTE_compliance", "name": "cte", "energy_indicators": "energy",
         "comfort_indicators": "comfort", "climate_zone": zone,
         "building_use": "RESIDENTIAL_PRIVATE" if residential else "OTHER"},
    ]


def find_catalogue(catalogue=None):
    """Path of the HULC catalogue (BDCatalogo.bdc).

    It is the one given (a file, or a folder that contains it), the one of the
    ``HULC_CATALOGUE`` environment variable or, on Windows, the one of the HULC
    installation. On macOS and Linux it must be given.

    Args:
        catalogue (str, optional): file or folder of the catalogue.

    Returns:
        str or None: path of the catalogue, None if it is not found.

    Raises:
        FileNotFoundError: if the catalogue given does not exist.
    """
    given = catalogue or os.environ.get("HULC_CATALOGUE")
    if given:
        if os.path.isdir(given):
            path = os.path.join(given, CATALOGUE_NAME)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"no {CATALOGUE_NAME} in the folder {given}")
            return path
        if not os.path.isfile(given):
            raise FileNotFoundError(f"HULC catalogue not found: {given}")
        return given
    if sys.platform.startswith("win"):
        for folder in WINDOWS_CATALOGUE_FOLDERS:
            path = os.path.join(os.path.expandvars(folder), CATALOGUE_NAME)
            if os.path.isfile(path):
                return path
    return None


def cte_weather_file(folder, climate_zone, province):
    """Weather file of the CTE DB-HE for a climate zone, in a folder of the CTE
    climates (zonaD3.met, zonaA3c.met for the Canary Islands...).

    Args:
        folder (str): folder with the CTE weather files.
        climate_zone (str): climate zone of the project, e.g. "D3".
        province (str): province of the project.

    Returns:
        str: path of the weather file.

    Raises:
        FileNotFoundError: if the folder has no file for that zone.
    """
    zone = str(climate_zone).strip().replace("α", "Alfa")
    if zone.lower().startswith("alfa"):
        zone = "Alfa" + zone[4:]
    canary = str(province).strip() in CANARY_PROVINCES or zone.startswith("Alfa")
    name = f"zona{zone}{'c' if canary else ''}.met"
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"no weather file {name} (climate zone {climate_zone}, "
                                f"{province}) in {folder}")
    return path


def _unique_objects(objects):
    """The BDL objects without repetitions: HULC files may define the same object
    (MATERIAL, NAME-FRAME, CONSTRUCTION...) several times, always with the same
    properties; the first definition is kept.

    Args:
        objects (list): BDL objects (dicts with "type", "name" and "props").

    Returns:
        list: the objects, each (type, name) once.

    Raises:
        ValueError: if two definitions of the same object differ.
    """
    seen = {}
    unique = []
    for obj in objects:
        key = (obj["type"], obj["name"])
        if key in seen:
            if obj["props"] != seen[key]["props"]:
                raise ValueError(f"the {obj['type']} \"{obj['name']}\" is defined twice with "
                                 "different properties")
            continue
        seen[key] = obj
        unique.append(obj)
    return unique


# Default irradiance of the automatic control of the movable shading (W/m²)
SHADING_IRRADIANCE = 300


def shading_threshold(value):
    """Irradiance on the window (W/m²) above which the automatic control turns the
    movable shading on, from ``HayConAutDisSomMov`` of HULC: 0, 200, 300 or 500, or
    "NO" (no control, 0) and "SI" (200), as the authors of HULC describe it.

    Args:
        value: Value of ``HayConAutDisSomMov`` (number or text).

    Returns:
        float: Irradiance (W/m²); 0 without automatic control.
    """
    text = str(value).strip().strip('"').strip().upper()
    if text in ("SI", "SÍ"):
        return 200.0
    if text == "NO":
        return 0.0
    return _num(text.replace(",", "."), 0.0)

MONTH_NAMES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre")


def _month_number(name, default):
    """Number (1-12) of a month given by its Spanish name, as in the general data."""
    name = str(name or "").strip().lower().replace("setiembre", "septiembre")
    return MONTH_NAMES.index(name) + 1 if name in MONTH_NAMES else default


def _shading_variants(geometry_components, opening_types, shading_by_window, months):
    """Opening_type variants for the windows with movable shading with automatic control
    and assign them; returns the new Opening_types.

    The shading lets the fraction transmisividadJulio of the solar radiation through in
    the period of the shading elements of the general data (months, both included) when
    the irradiance on the window is above the threshold of its control."""
    by_name = {ot["name"]: ot for ot in opening_types}
    first, last = months
    period = (f"{first} <= month <= {last}" if first <= last
              else f"(month >= {first} or month <= {last})")
    variants = {}
    for comp in geometry_components:
        if comp.get("type") != "Opening" or comp.get("name") not in shading_by_window:
            continue
        base = by_name.get(comp.get("opening_type"))
        if base is None:
            continue
        value, threshold = shading_by_window[comp["name"]]
        name = f"{base['name']} (shading {value:g} above {threshold:g})"
        if name not in variants:
            variant = copy.deepcopy(base)
            variant["name"] = name
            variant["shading_factor"] = f"{value:g} if {period} and E_sol > {threshold:g} else 1"
            variants[name] = variant
        comp["opening_type"] = name
    return list(variants.values())


# Blinds of the residential buildings (Condiciones técnicas, Tablas 6 and 13): actuated
# from 8 to 24 h in the shading period and from 0 to 8 h the rest of the year; without
# data of the device, g × 0.7 and U × (0.70 + 0.30/(1 + 0.165 U)) while actuated
BLINDS_G = 0.7


def blinds_U_factor(U):
    """Factor of the U of a window while its blind is actuated (Condiciones técnicas,
    Tabla 13, without data of the device)."""
    return 0.70 + 0.30 / (1 + 0.165 * U)


def _window_U(opening_type, by_name):
    """U of a window (W/m²K): glazing and frame weighted by their fractions."""
    U = 0.0
    glazing = by_name.get(opening_type.get("glazing"))
    if glazing is not None:
        U += opening_type.get("glazing_fraction", 0.9) * glazing["U"]
    frame = by_name.get(opening_type.get("frame"))
    if frame is not None:
        U += opening_type.get("frame_fraction", 0.1) / (frame["thermal_resistance"] + 0.04 + 0.13)
    return U


def _blind_variants(geometry_components, components, months):
    """Opening_type variants with the blinds of the residential buildings for the
    windows (opening types with glazing) and assign them; returns the new
    Opening_types. The blind acts independently of the movable shading of the window
    (its factor multiplies the one of the variant of _shading_variants)."""
    by_name = {c["name"]: c for c in components if c.get("type") in ("Opening_type", "Glazing", "Frame")}
    first, last = months
    period = (f"{first} <= month <= {last}" if first <= last
              else f"(month >= {first} or month <= {last})")
    actuated = f"(({period} and hour >= 8) or (not ({period}) and hour < 8))"
    variants = {}
    for comp in geometry_components:
        if comp.get("type") != "Opening":
            continue
        base = variants.get(comp.get("opening_type")) or by_name.get(comp.get("opening_type"))
        if base is None or base.get("glazing_fraction", 0.9) <= 0:
            continue
        name = f"{base['name']} (blinds)"
        if name not in variants:
            variant = copy.deepcopy(base)
            variant["name"] = name
            shading = str(base.get("shading_factor", "1"))
            blind = f"{BLINDS_G:g} if {actuated} else 1"
            variant["shading_factor"] = blind if shading == "1" else f"({shading}) * ({blind})"
            factor = blinds_U_factor(_window_U(base, by_name))
            variant["U_factor"] = f"{factor:.4f} if {actuated} else 1"
            variants[name] = variant
        comp["opening_type"] = name
    return list(variants.values())


def _without_space_ventilation(components, served):
    """ESTO2 rule: the spaces served by real systems lose the ventilation of
    INF-FLOW/AREA (tertiary uses) that the demand engine of HULC puts in their
    infiltration; their outdoor air is the one of the system (vVentilacion). The
    infiltration of the envelope (CTE crack model, only while the space is empty)
    stays. Each Space_type with that term gets a variant "<type> (system air)" for
    those spaces.

    Args:
        components (list[dict]): Components of the geometry (modified in place).
        served (list[str]): Spaces served by the converted systems.

    Returns:
        list[str]: Spaces that lost the ventilation term.
    """
    types = {c["name"]: c for c in components if c.get("type") == "Space_type"}
    variants, changed = {}, []
    for comp in list(components):
        if comp.get("type") != "Space" or comp["name"] not in served:
            continue
        base = types.get(comp["spaces_type"])
        vent = base.get("_ventilation") if base else None
        expr = str(base.get("infiltration", "")) if base else ""
        if not vent or not expr.endswith(" + " + vent):
            continue
        name = f"{base['name']} (system air)"
        if name not in variants:
            variants[name] = {k: v for k, v in base.items() if k != "_ventilation"}
            variants[name].update(name=name, infiltration=expr[:-len(" + " + vent)])
            components.insert(components.index(base) + 1, variants[name])
        comp["spaces_type"] = name
        changed.append(comp["name"])
    return changed


def declared_renewables(general_data):
    """Renewable energy declared in the general data of a HULC file, that HULC
    deducts in the primary energy and the CO₂ (not simulated): electricity produced
    on site (``panelFotoVoltaicoAutoConsumido``, ``valoresMensualesELE``) and the
    contribution to DHW (``contribucionResACS``, ``valoresMensualesACS``).

    The monthly fields are groups of 14 values separated by ";": the source (e.g.
    "Fotovoltaica insitu", "Solar Térmica ACS", "Ninguno"), a second name and the
    12 monthly values (kWh).

    Args:
        general_data (dict): ``<DatosGenerales>`` of the file (extract_general_data).

    Returns:
        dict: {"ELECTRICITY": {...}, "DHW": {...}} with "annual" (kWh) and
        "monthly" ({source: [12 values in kWh]}), only the services with energy.
    """
    result = {}
    for service, annual_tag, monthly_tag in (
            ("ELECTRICITY", "panelFotoVoltaicoAutoConsumido", "valoresMensualesELE"),
            ("DHW", "contribucionResACS", "valoresMensualesACS")):
        try:
            annual = float(str(general_data.get(annual_tag, "0") or "0").replace(",", "."))
        except ValueError:
            annual = 0.0
        monthly = {}
        fields = [f.strip() for f in str(general_data.get(monthly_tag, "")).split(";")]
        for k in range(0, len(fields) - 13, 14):
            source = fields[k]
            try:
                values = [float(v.replace(",", ".")) for v in fields[k + 2:k + 14]]
            except ValueError:
                continue
            if source and source != "Ninguno" and sum(values) > 0:
                monthly[source] = values
        if annual > 0 or monthly:
            if annual <= 0:
                annual = sum(sum(v) for v in monthly.values())
            result[service] = {"annual": annual, "monthly": monthly}
    return result


def _layer_thickness(material, thickness):
    """Thickness of a layer as HULC counts it for the net height of the spaces: the
    air chambers (resistances, the layer brings a nominal thickness) with the
    thickness of their name ("... 2 cm")."""
    m = re.search(r"c[aá]mara de aire.*?(\d+(?:[.,]\d+)?)\s*cm", str(material), re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", ".")) / 100
    return thickness


def shade_vertices(props):
    """Vertices of a BUILDING-SHADE of HULC, in the coordinates of the building.

    HULC writes them in two ways: the vertices V1, V2, ... or a rectangle as the
    explicit surfaces (corner X, Y, Z, WIDTH, HEIGHT, TILT and AZIMUTH).

    Args:
        props (dict): Properties of the BUILDING-SHADE object.

    Returns:
        list[list[float]]: Vertices [x, y, z] (m); empty if it has neither.
    """
    vertices = []
    k = 1
    while f"V{k}" in props:
        vertices.append([float(c) for c in props[f"V{k}"]])
        k += 1
    if vertices:
        return vertices
    if "WIDTH" in props and "HEIGHT" in props:
        w, h = _num(props["WIDTH"]), _num(props["HEIGHT"])
        corner = (_num(props.get("X", 0.0)), _num(props.get("Y", 0.0)),
                  _num(props.get("Z", 0.0)))
        verts, _ = geo._hulc_local_to_world(
            corner, _num(props.get("AZIMUTH", 0.0)), _num(props.get("TILT", 90.0)),
            [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)])
        return [[float(c) for c in v] for v in verts]
    return []


def read_ctehexml(path, project_name=None, catalogue=None,
                  include_geometry=True,
                  weather_file=None, weather_type="MET",
                  include_hvac=True,
                  infiltration=None, internal_load_W_m2=4.4,
                  ventilation_ach=None,
                  use_cte_schedules=True,
                  include_unconditioned=False,
                  use_window_frame_conduct=True,
                  flatten_roof=False,
                  vertical_underground_walls=True,
                  building_azimuth_sign=1,
                  systems="IDEAL",
                  indicators=True,
                  thermal_bridges=True,
                  residential_blinds=True,
                  factors_document="RITE_2016"):
    """Read a HULC .ctehexml file and return an OpenSimula project dictionary.

    Args:
        path (str): Path of the .ctehexml file.
        project_name (str, optional): Name of the OpenSimula project. If None,
            that of the HULC project (``<nomPro>``), or the name of the file
            when it is empty or the default text of HULC.
        catalogue (str, optional): HULC catalogue (BDCatalogo.bdc), the file or
            the folder that contains it. The materials, glazings and frames
            that the .ctehexml refers to only by name are completed with the
            properties of the catalogue. If None, the ``HULC_CATALOGUE``
            environment variable or, on Windows, the HULC installation (see
            `find_catalogue`); needed when the file refers to such elements.
        include_geometry (bool): Add Building, Space, Building_surface,
            Opening, schedules, etc. from the geometry of the file.
        weather_file (str, optional): Weather file, or a folder with the
            weather files of the CTE (the one of the climate zone of the
            project is taken, see `cte_weather_file`); a File_met component
            is added and referenced by ``simulation_file_met``.
        weather_type (str): ``file_type`` of the File_met ("MET" or "TMY3").
        include_hvac (bool): Add systems to the conditioned spaces (see
            ``systems``); False: none.
        systems (str): "IDEAL": an HVAC_perfect_system in each conditioned space
            (the demand of the building); "HULC": the systems of the HULC project
            that can be converted (see `systems.convert_systems`). The conditioned
            spaces served by systems not converted yet keep the ideal one; those
            without any system in HULC get the ideal one in residential buildings
            (the substitution system of the reference) and none in the others
            (free floating, as in the self-referenced rating).
        infiltration (float, optional): Infiltration air changes per hour.
        internal_load_W_m2 (float): Internal load [W/m²] used when the space
            has no conditions in the file.
        ventilation_ach (float, optional): Hygienic ventilation air changes
            per hour. ``infiltration`` and ``ventilation_ach`` are only used in
            the spaces whose INF-METHOD is CRACK (those HULC does not apply
            literally). With None (recommended) they are computed from the
            file data, reproducing the breakdown of the HULC HE-1 report:

            - ventilation = INF-FLOW weighted by PERCENTAGE-AIR-CHANGES over
              the habitable volume:
              (p0*|INF-FLOW[0]| + p1*|INF-FLOW[1]|)/(p0+p1) / V; without
              INF-FLOW, ``<valorImpulsionAire>`` (l/s -> m³/h) / V.
            - infiltration = ``<ValorN50Medido>``/20 if there is an
              airtightness test; otherwise the AIR-CHANGES/HR of the
              SPACE-CONDITIONS (n50 reference of INF-METHOD=CRACK) / 20;
              otherwise 0.33 ach with a warning.

            A number forces that value (for sensitivity tests).
        use_cte_schedules (bool): Use the CTE schedules instead of the ones of
            the file.
        include_unconditioned (bool): If False, only the TYPE=CONDITIONED
            spaces of HULC get an HVAC_perfect_system (and so a demand); the
            UNCONDITIONED and UNHABITED ones float, as in HULC. True only for
            diagnosis.
        use_window_frame_conduct (bool): If True, when the FRAME-CONDUCT that
            HULC stores in a WINDOW object is GREATER than that of the
            catalogue frame (HULC has added the spacer bridge and the
            ``porcentajeIncrementoU``), an own Frame of the opening type is
            generated with that effective value (R = 1/FRAME-CONDUCT, without
            subtracting films: it is not an air-to-air value). If the WINDOW
            only copies the catalogue FRAME-CONDUCT (blind doors, no spacer),
            nothing changes.
        flatten_roof (bool): DIAGNOSIS ONLY (it falsifies the geometry):
            replaces the real pitched roof by an equivalent flat ceiling. It
            was added to isolate the view factor issue of OpenSimula under
            the roof.
        vertical_underground_walls (bool): With True, the HULC classification
            is kept: walls declared UNDERGROUND-WALL (crawl space walls, walls
            against the ground...) are UNDERGROUND even if vertical. With False
            (diagnosis only) those vertical walls become EXTERIOR (they receive
            sun and outdoor air that HULC does not apply), to avoid the ISO
            13370 of OpenSimula on vertical surfaces. Horizontal slabs are
            UNDERGROUND in both cases.
        building_azimuth_sign (int): Sign applied to BUILD-PARAMETERS.AZIMUTH.
        indicators (bool): With the geometry and the systems, add the indicators of
            the rating of HULC (see `indicator_components`): Energy_indicators
            "energy", Comfort_indicators "comfort" and CTE_compliance "cte".
        thermal_bridges (bool): With the geometry, the ``thermal_bridges`` (W/K) of
            each habitable space: the ψ of the THERMAL-BRIDGE objects of the file
            times the lengths measured on the geometry, as HULC (see
            `thermal_bridges.space_ua`).
        residential_blinds (bool): In residential buildings, the blinds of the windows
            of the Condiciones técnicas (Tablas 6 and 13), mandatory in the evaluation
            of residential buildings: actuated from 8 to 24 h in the shading period of
            the general data (30 % of the window darkened) and from 0 to 8 h the rest of
            the year (100 %); while actuated, without data of the device, solar factor
            × 0.7 and U × (0.70 + 0.30/(1 + 0.165 U)). A variant of the opening type of
            each window, `<type> (blinds)`, with `shading_factor` and `U_factor`.
        factors_document (str): Conversion factors of the indicators: "RITE_2016"
            (documento reconocido del RITE) or "CEE_2027" (documento reconocido of the
            factors in force from 21/02/2027).

    Returns:
        tuple: (project, report), the OpenSimula project dictionary and a
            report dictionary with useful information (components resolved
            from the catalogue, unresolved ones, etc.).
    """
    xml_text = read_file(path)

    # --- XML header ---
    general_data = extract_general_data(xml_text)
    renewables = declared_renewables(general_data)
    for service, data in renewables.items():
        print(f"HULC import, warning: the file declares {data['annual']:.0f} kWh/year of "
              f"renewable {'electricity produced on site' if service == 'ELECTRICITY' else 'energy for DHW'}"
              f" ({', '.join(data['monthly']) or 'annual value'}), not imported: the primary "
              f"energy and the CO₂ of OpenSimula will be higher than those of HULC.")

    # --- BDL block ---
    bdl_text = extract_bdl_block(xml_text)
    objects = _unique_objects(parse_bdl_objects(bdl_text))

    # --- Filter by type and convert ---
    components = []
    defined_material_names = set()

    for obj in objects:
        if obj["type"] == "MATERIAL":
            comp = material_to_component(obj)
            components.append(comp)
            defined_material_names.add(comp["name"])

    constructions = []
    # Solar ABSORPTANCE: HULC gives it for each wall (EXTERIOR-WALL / ROOF /
    # UNDERGROUND-WALL objects, not in LAYERS). Each base construction (LAYERS)
    # takes the first valid value of its walls; the walls with another value get
    # a variant of the construction (below, after the geometry). Values outside
    # (0, 1] are not valid (HULC may store garbage, e.g. 2.9e-39, in walls where
    # it does not use it) and are ignored.
    absorptance_by_construction = {}
    absorptance_by_wall = {}
    for obj in objects:
        if obj["type"] in ("EXTERIOR-WALL", "ROOF", "UNDERGROUND-WALL"):
            p = obj["props"]
            if "ABSORPTANCE" not in p:
                continue
            base = p.get("CONSTRUCCION_MURO", p.get("CONSTRUCTION", ""))
            value = _num(p["ABSORPTANCE"], -1.0)
            if not 0.0 < value <= 1.0:
                continue
            absorptance_by_wall[obj["name"]] = (base, value)
            absorptance_by_construction.setdefault(base, value)

    # Movable shading of the windows: only those with an automatic control of the device
    # (HayConAutDisSomMov: irradiance on the window above which it is on, W/m², 0, 200,
    # 300 or 500, or NO = 0 and SI = 200; older
    # files without it get the 300 HULC writes in its input file); then
    # transmisividadJulio is the fraction of the solar radiation that goes through.
    # Without control (0) transmisividadJulio is only the solar factor of the check of
    # the solar control (q_sol;jul, HE1).
    shading_by_window = {}
    for obj in objects:
        props = obj["props"]
        if obj["type"] == "WINDOW" and "transmisividadJulio" in props:
            value = _num(props["transmisividadJulio"], 1.0)
            threshold = shading_threshold(props.get("HayConAutDisSomMov", SHADING_IRRADIANCE))
            if 0.0 <= value < 1.0 and threshold > 0:
                shading_by_window[obj["name"]] = (value, threshold)
    shading_months = (_month_number(general_data.get("MesIniPerSom"), 6),
                      _month_number(general_data.get("MesFinPerSom"), 9))

    for obj in objects:
        if obj["type"] == "LAYERS":
            constructions.append(construction_to_component(
                obj, absorptance_by_construction.get(obj["name"])))

    # --- Openings (glazings, frames and opening types) ---
    # Glazings and frames first, the Opening_type refer to them by name.
    glazings = []
    frames = []
    opening_types = []
    for obj in objects:
        if obj["type"] == "GLASS-TYPE":
            glazings.append(glass_type_to_component(obj))
        elif obj["type"] in ("NAME-FRAME", "WINDOW-FRAME"):
            frames.append(frame_to_component(obj))
        elif obj["type"] == "GAP":
            opening_types.append(gap_to_component(obj))

    # --- References to elements NOT defined in the .ctehexml (they come
    #     from the HULC catalogue) ---
    # Materials referenced by the constructions:
    referenced_materials = set()
    for c in constructions:
        for material_name in c["materials"]:
            referenced_materials.add(material_name)
    missing_materials = referenced_materials - defined_material_names

    # Glazings and frames referenced by the opening types:
    defined_glazing_names = {v["name"] for v in glazings}
    defined_frame_names = {m["name"] for m in frames}
    referenced_glazings = {h["glazing"] for h in opening_types}
    referenced_frames = {h["frame"] for h in opening_types}
    missing_glazings = referenced_glazings - defined_glazing_names
    missing_frames = referenced_frames - defined_frame_names

    # --- Resolution of the missing ones with the catalogue ---
    resolved_from_catalogue = []
    unresolved = sorted(missing_materials | missing_glazings | missing_frames)

    if missing_materials or missing_glazings or missing_frames:
        catalogue = find_catalogue(catalogue)
        if catalogue is None:
            raise ValueError(
                f"the project refers to {len(unresolved)} elements of the HULC catalogue "
                f"({', '.join(unresolved[:3])}...): give the catalogue (BDCatalogo.bdc) "
                "with catalogue= (--catalogue) or the HULC_CATALOGUE environment variable")
        cat_materials, cat_glazings, cat_frames = read_catalogue(catalogue)
        # Indexes by normalised name (collapsed spaces), to resolve
        # references that differ from the catalogue only in spaces.
        idx_materials = {normalize_spaces(n): n for n in cat_materials}
        idx_glazings = {normalize_spaces(n): n for n in cat_glazings}
        idx_frames = {normalize_spaces(n): n for n in cat_frames}
        unresolved = []

        # Materials
        for name in sorted(missing_materials):
            comp = find_in_catalogue(name, cat_materials, idx_materials)
            if comp is not None:
                comp = dict(comp)
                comp["name"] = name  # keep the name as referenced
                components.append(comp)
                defined_material_names.add(name)
                resolved_from_catalogue.append(("Material", name))
            else:
                unresolved.append(name)
        # Glazings
        for name in sorted(missing_glazings):
            comp = find_in_catalogue(name, cat_glazings, idx_glazings)
            if comp is not None:
                comp = dict(comp)
                comp["name"] = name
                glazings.append(comp)
                resolved_from_catalogue.append(("Glazing", name))
            else:
                unresolved.append(name)
        # Frames
        for name in sorted(missing_frames):
            comp = find_in_catalogue(name, cat_frames, idx_frames)
            if comp is not None:
                comp = dict(comp)
                comp["name"] = name
                frames.append(comp)
                resolved_from_catalogue.append(("Frame", name))
            else:
                unresolved.append(name)

    # Order of the component list (readability and dependencies):
    #   materials -> glazings -> frames -> constructions -> opening types

    # Construction for the OPAQUE part of the openings (blind door leaf and
    # floating point residue of the fractions). Always generated because all
    # the Opening_type refer to it: a standard ~4 cm wooden door leaf
    # (U ≈ 2 W/m²K).
    if not any(m.get("name") == "MADERA_PUERTA_OPACA"
               for m in components if m.get("type") == "Material"):
        components.append({
            "type": "Material", "name": "MADERA_PUERTA_OPACA",
            "conductivity": 0.18, "density": 600, "specific_heat": 1600,
        })
    constructions.append({
        "type": "Construction", "name": OPAQUE_OPENING_CONSTRUCTION,
        "materials": ["MADERA_PUERTA_OPACA"], "thicknesses": [0.04],
        "solar_alpha": [0.6, 0.6], "lw_epsilon": [0.9, 0.9],
    })

    # --- Effective frame of the opening (FRAME-CONDUCT of each WINDOW) ---
    # HULC stores a FRAME-CONDUCT in each WINDOW. It may be:
    #   (a) a COPY of the FRAME-CONDUCT of the catalogue frame (GAP ->
    #       NAME-FRAME), when there is no spacer bridge nor
    #       porcentajeIncrementoU (e.g. blind doors). Nothing changes: the
    #       catalogue Frame (air-to-air value, Rsi+Rse subtracted) is kept.
    #   (b) a value RECALCULATED by HULC grouping frame + spacer bridge +
    #       porcentajeIncrementoU, detected because it is GREATER than the
    #       catalogue one. It is not air-to-air (e.g. 9.224 in ATECYR > 1/0.17
    #       = 5.88): R = 1/FRAME-CONDUCT without subtracting anything. An own
    #       Frame of the opening type is generated.
    if use_window_frame_conduct:
        fc_by_gap = frame_conduct_by_gap(objects)
        for ot in opening_types:
            info = fc_by_gap.get(ot["name"])
            if info is None:
                continue
            fc, fa = info
            if fc <= 0:
                continue
            current_frame = next((m for m in frames if m["name"] == ot["frame"]), None)
            current_r = current_frame.get("thermal_resistance") if current_frame else None
            # Air-to-air FRAME-CONDUCT of the catalogue, rebuilt from its
            # surface-to-surface R (frame_to_component subtracted 0.17).
            catalogue_fc = (1.0 / (current_r + 0.17)
                            if (current_r is not None and current_r > 0) else 0.0)
            # Only case (b): the window value exceeds the catalogue one.
            if fc <= catalogue_fc + 0.05:
                continue
            new_r = max(round(1.0 / fc, 4), 0.005)   # no subtraction; defensive floor
            new_name = f"{ot['name']}__MARCO_HULC"
            if not any(m["name"] == new_name for m in frames):
                frames.append({
                    "type": "Frame",
                    "name": new_name,
                    "thermal_resistance": new_r,
                    "solar_alpha": [round(fa, 4), round(fa, 4)],
                })
            ot["frame"] = new_name

    components.extend(glazings)
    components.extend(frames)
    components.extend(constructions)
    components.extend(opening_types)

    # --- Project dictionary ---
    if project_name is None:
        # the name of the HULC project, or that of the file when it is empty or the
        # default text of HULC
        project_name = str(general_data.get("nomPro", "")).strip()
        if not project_name or project_name == "Nombre del Proyecto":
            project_name = os.path.splitext(os.path.basename(path))[0]

    # --- Geometry (optional) ---
    # Building, Space, Building_surface, Opening, ... from the geometry module.
    n_geometry = {}
    if include_geometry:
        tree = geo.parse_bdl_tree(bdl_text)
        floors = geo.extract_geometry(tree)
        # REAL internal loads of the file (SPACE-CONDITIONS objects:
        # occupancy, lighting, equipment, infiltration), so that the model
        # uses the same loads as HULC instead of a generic profile.
        conditions = geo.extract_space_conditions(tree)
        # Conditions of the systems (setpoints, operation and
        # heating/cooling season), also from the file. Their REAL
        # schedules (SCHEDULE-PD -> Year/Week/Day_schedule) are translated
        # below.
        sys_conditions = geo.extract_system_conditions(tree)
        sys_by_space = geo.extract_system_conditions_by_space(tree)
        schedule_names = set()
        for c in conditions.values():
            for k in ("people_schedule", "lighting_schedule",
                      "equip_schedule", "inf_schedule"):
                if c.get(k):
                    schedule_names.add(c[k])
        for c in sys_conditions.values():
            for k in ("heat_temp_sch", "cool_temp_sch", "heating_schedule",
                      "cooling_schedule", "season_sch"):
                if c.get(k):
                    schedule_names.add(c[k])
        schedule_components, schedule_map = geo.translate_schedules(
            tree, sorted(schedule_names))
        # Total thickness of each translated Construction, to give the
        # exterior_perimeter_wall_thickness of the UNDERGROUND slabs the
        # REAL thickness of the perimeter wall instead of the OpenSimula
        # default (0.3 m).
        construction_thicknesses = {
            c["name"]: round(sum(_layer_thickness(m, t) for m, t in
                                 zip(c.get("materials", []), c["thicknesses"])), 4)
            for c in constructions if c.get("thicknesses")
        }

        # Infiltration and hygienic ventilation data of the .ctehexml (so
        # that geometry_to_components computes the ach of the
        # INF-METHOD=CRACK spaces):
        #  - <valorImpulsionAire>: HS3 supply flow in l/s.
        #  - <ValorN50Medido>: n50 of the blower door test (0 if
        #    <ensayoPermeabilidad> = NO).
        #  - BUILD-PARAMETERS.INF-FLOW: pair (base, peak) in m³/h of the
        #    infiltration computed by HULC.
        #  - BUILD-PARAMETERS.PERCENTAGE-AIR-CHANGES: pair (base h, peak h)
        #    with which HULC weights INF-FLOW along the day.
        #  - SYSTEM-CONDITIONS.RECOV-EFF: efficiency of the ventilation
        #    heat recovery (0 if none). It is the field used by the DOE-2
        #    engine of HULC; it matches <recuperacionCalor> of the XML.
        supply_flow_m3h = _num(general_data.get("valorImpulsionAire")) * 3.6
        n50_measured = _num(general_data.get("ValorN50Medido")) or None
        heat_recovery = 0.0
        inf_flow = None
        pct_air_changes = None
        build_parameters = {}
        for obj in objects:
            if obj["type"] == "BUILD-PARAMETERS":
                build_parameters = obj["props"]
                v = obj["props"].get("INF-FLOW")
                if isinstance(v, list):
                    inf_flow = [abs(_num(x)) for x in v]
                elif v is not None:
                    inf_flow = [abs(_num(v))]
                p = obj["props"].get("PERCENTAGE-AIR-CHANGES")
                if isinstance(p, list):
                    pct_air_changes = [_num(x) for x in p]
                elif p is not None:
                    pct_air_changes = [_num(p)]
            elif obj["type"] == "SYSTEM-CONDITIONS":
                eff = _num(obj["props"].get("RECOV-EFF", 0.0))
                if eff > heat_recovery:
                    heat_recovery = eff

        # Infiltration of the habitable spaces as HULC computes it (CTE crack model
        # with a constant wind, infiltration.py), unless forced by the caller.
        residential = str(general_data.get("tipoUso", "")).strip().lower().startswith("residencial")
        cte_infiltration = None
        if infiltration is None and ventilation_ach is None:
            cte_infiltration = {
                "altitude": _num(general_data.get("altitud")),
                "permeability": hulc_infiltration.permeability(build_parameters, general_data),
                "residential": residential,
                "extraction": supply_flow_m3h,
            }
        geometry_components = geo.geometry_to_components(
            floors,
            include_hvac=include_hvac,
            infiltration=infiltration,
            ventilation_ach=ventilation_ach,
            supply_flow_m3h=supply_flow_m3h or None,
            inf_flow=inf_flow,
            pct_air_changes=pct_air_changes,
            n50_measured=n50_measured,
            heat_recovery=heat_recovery,
            internal_load_W_m2=internal_load_W_m2,
            use_cte_schedules=use_cte_schedules,
            flatten_roof=flatten_roof,
            vertical_underground_walls=vertical_underground_walls,
            space_conditions=conditions,
            schedule_map=schedule_map,
            schedule_components=schedule_components,
            system_conditions=sys_conditions,
            system_conditions_by_space=sys_by_space,
            include_unconditioned=include_unconditioned,
            construction_thicknesses=construction_thicknesses,
            seasons=residential,
            cte_infiltration=cte_infiltration)

        if thermal_bridges:
            psi = hulc_thermal_bridges.bridge_psi(objects)
            habitable = {sp["nombre"] for fl in floors for sp in fl["espacios"]
                         if sp["tipo"] in ("CONDITIONED", "UNCONDITIONED")}
            bridges = hulc_thermal_bridges.space_ua(geometry_components, psi, habitable)
            total = 0.0
            for comp in geometry_components:
                if comp.get("type") == "Space" and comp.get("name") in bridges:
                    ua = bridges[comp["name"]][0]
                    if ua:
                        comp["thermal_bridges"] = round(ua, 3)
                        total += ua * comp.get("multiplier", 1)
            if total:
                print(f"HULC import: thermal bridges of the habitable spaces = {total:.1f} W/K "
                      "(ψ of the file × lengths of the geometry, steady state).")

        # UNDERGROUND surfaces refer to a construction with the unique name
        # "<base>__<surface>". Those copies are created from the base
        # construction because OpenSimula MODIFIES each UNDERGROUND
        # construction when adding the ground layer (it appends a material
        # and a thickness to "materials"/"thicknesses"). It must be a DEEP
        # copy: with a shallow dict(original), two UNDERGROUND surfaces
        # sharing a base construction would share the lists, and the
        # ground layer added to the first one would leak into the second
        # (more materials than thicknesses -> IndexError).
        base_by_name = {c["name"]: c for c in constructions}
        copies = []
        for comp in geometry_components:
            if (comp.get("type") == "Building_surface"
                    and comp.get("surface_type") == "UNDERGROUND"):
                copy_name = comp.get("construction", "")
                if "__" in copy_name:
                    base = copy_name.split("__", 1)[0]
                    if base in base_by_name:
                        original = base_by_name[base]
                        new = copy.deepcopy(original)
                        new["name"] = copy_name
                        copies.append(new)
        # Copies go before the geometry (they must exist when the
        # surfaces refer to them).
        components.extend(copies)
        # Walls whose absorptance differs from that of their base construction:
        # a variant of the construction with their absorptance.
        variants = {}
        for comp in geometry_components:
            if comp.get("type") != "Building_surface" or comp.get("name") not in absorptance_by_wall:
                continue
            base, value = absorptance_by_wall[comp["name"]]
            if comp.get("construction") != base or base not in base_by_name:
                continue
            if abs(value - absorptance_by_construction[base]) > 1e-6:
                variant_name = f"{base} (absorptance {value:g})"
                if variant_name not in variants:
                    variant = copy.deepcopy(base_by_name[base])
                    variant["name"] = variant_name
                    variant["solar_alpha"] = [value, value]
                    variants[variant_name] = variant
                comp["construction"] = variant_name
        components.extend(variants.values())
        # Windows with movable shading with automatic control: a variant of their opening type
        components.extend(_shading_variants(geometry_components, opening_types,
                                            shading_by_window, shading_months))
        if residential_blinds and str(general_data.get("tipoUso", "")).strip().lower().startswith("residencial"):
            # Blinds of the residential buildings (Condiciones técnicas, Tablas 6 and 13)
            components.extend(_blind_variants(geometry_components, components, shading_months))
        system_report = None
        if include_hvac and systems == "HULC":
            # the real systems take the setpoints and the operation of the ideal
            # system of each zone, and replace it
            zone_controls = {c["spaces"]: c for c in geometry_components
                             if c.get("type") == "HVAC_perfect_system"}
            # mains water: HULC uses hourly values; for now the monthly ones of the
            # DB-HE (Anejo G) for the province, corrected with the altitude
            capital = province_capital(general_data.get("provincia", ""))
            altitude = _num(general_data.get("altitud")) if general_data.get("altitud") else None
            mains = mains_temperatures(capital, altitude) if capital else None
            multipliers = {c["name"]: c.get("multiplier", 1) for c in geometry_components
                           if c.get("type") == "Space"}
            converted = convert_systems(xml_text, zone_controls, mains, multipliers)
            if capital is None:
                converted["warnings"].append(
                    f"province {general_data.get('provincia')!r} not in Anejo G: mains water TRed (annual)")
            # conditioned spaces without any system in HULC: in residential
            # buildings the substitution system of the reference (their demand is
            # compared with tabulated values computed with the whole dwelling
            # conditioned): the ideal one; in the other buildings (self-referenced
            # rating) they float freely
            residential = str(general_data.get("tipoUso", "")).strip().lower().startswith("residencial")
            without = sorted(z for z in zone_controls
                             if z not in converted["served"] and z not in converted["pending"])
            remove = set(converted["served"]) | (set() if residential else set(without))
            # zones with real systems for one service only (e.g. radiators): in
            # residential buildings the substitution system gives the other one
            partial = {}
            if residential:
                for zone, services in converted["services"].items():
                    missing = {"HEATING", "COOLING"} - set(services)
                    if zone in zone_controls and missing:
                        partial[zone] = missing
            kept = []
            for c in geometry_components:
                if c.get("type") == "HVAC_perfect_system" and c["spaces"] in remove:
                    if c["spaces"] not in partial:
                        continue
                    c = dict(c)
                    if "HEATING" not in partial[c["spaces"]]:
                        c["heating_setpoint"] = "-100"
                    if "COOLING" not in partial[c["spaces"]]:
                        c["cooling_setpoint"] = "100"
                kept.append(c)
            geometry_components = kept + converted["components"]
            system_air = _without_space_ventilation(geometry_components, converted["served"])
            system_report = {
                "residential": residential,
                "served": converted["served"],
                "substitution": {z: sorted(m) for z, m in partial.items()},
                "pending": sorted(z for z in converted["pending"] if z in zone_controls),
                "without_space_ventilation": system_air,
                "without_system": without,
                "skipped": converted["skipped"],
                "warnings": converted["warnings"],
            }
        elif systems not in ("IDEAL", "HULC"):
            raise ValueError(f"systems must be IDEAL or HULC, not {systems}")
        # Shades of the building (BUILDING-SHADE: neighbouring buildings, porches,
        # overhangs...), as Solar_surface that cast shadows
        building = next((c["name"] for c in geometry_components if c.get("type") == "Building"),
                        None)
        if building is not None:
            for obj in objects:
                if obj["type"] != "BUILDING-SHADE":
                    continue
                vertices = shade_vertices(obj["props"])
                shade = geo.shade_to_component(obj["name"], vertices, building)
                if shade is not None:
                    geometry_components.append(shade)
        for c in geometry_components:
            c.pop("_ventilation", None)
        components.extend(geometry_components)
        if indicators and include_hvac:
            space_types = {sp["nombre"]: sp.get("tipo", "") for floor in floors
                           for sp in floor["espacios"]}
            components.extend(indicator_components(space_types, general_data, factors_document))
        n_geometry = dict(Counter(c["type"] for c in geometry_components))
        n_geometry["Construction_underground_copies"] = len(copies)
        if variants:
            n_geometry["Construction_absorptance_variants"] = len(variants)

    # --- Weather file ---
    # OpenSimula needs a File_met component referenced by the project
    # parameter "simulation_file_met". Only added if a file is given; the
    # component is named after the file.
    met_name = None
    if weather_file is not None and os.path.isdir(weather_file):
        weather_file = cte_weather_file(weather_file, general_data.get("zonaClimatica", ""),
                                        general_data.get("provincia", ""))
    if weather_file is not None:
        met_name = os.path.splitext(os.path.basename(weather_file))[0]
        components.append({
            "type": "File_met",
            "name": met_name,
            "file_type": weather_type,        # "MET" or "TMY3"
            "file_name": weather_file,
        })

    # --- True north correction (BUILD-PARAMETERS.AZIMUTH) ---
    # HULC gives the azimuth of each wall in LOCAL coordinates of the project;
    # BUILD-PARAMETERS.AZIMUTH (one per project, different from the AZIMUTH
    # of each wall) is the rotation that aligns that local system with true
    # north. It is a rigid rotation of the whole building: it is added to the
    # azimuth of each surface AND its ref_point is rotated by the same angle
    # (rotating the azimuth without moving ref_point breaks the building in
    # 3D). x_polygon/y_polygon and width/height are local and do not change.
    building_azimuth = 0.0
    for obj in objects:
        if obj["type"] == "BUILD-PARAMETERS":
            building_azimuth = float(obj["props"].get("AZIMUTH", 0.0)) * building_azimuth_sign
            break
    if building_azimuth:
        theta = math.radians(building_azimuth)
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        for c in components:
            if c.get("type") not in ("Building_surface", "Solar_surface"):
                continue
            if "azimuth" in c:
                c["azimuth"] = round(
                    ((c["azimuth"] + building_azimuth + 180.0) % 360.0) - 180.0, 4)
            if "ref_point" in c and c["ref_point"] is not None:
                x0, y0, z0 = c["ref_point"]
                x1 = x0 * cos_t - y0 * sin_t
                y1 = x0 * sin_t + y0 * cos_t
                c["ref_point"] = [round(x1, 4), round(y1, 4), z0]

    project = {
        "name": project_name,
        "time_step": 3600,
        "n_time_steps": 8760,
        "initial_time": "01/01/2001 00:00:00",
        # HULC works in official time: the schedules move one hour in summer
        # (last Sunday of March to last Sunday of October, 2001)
        "daylight_saving": True,
        "daylight_saving_start_time": "25/03/2001 02:00:00",
        "daylight_saving_end_time": "28/10/2001 03:00:00",
        "components": components,
    }
    if met_name is not None:
        project["simulation_file_met"] = met_name

    report = {
        "climate_zone": general_data.get("zonaClimatica", "?"),
        "province": general_data.get("provincia", "?"),
        "n_materials": len(
            [c for c in components if c["type"] == "Material"]
        ),
        "n_constructions": len(constructions),
        "n_glazings": len(glazings),
        "n_frames": len(frames),
        "n_opening_types": len(opening_types),
        "geometry_components": n_geometry,
        "resolved_from_catalogue": resolved_from_catalogue,
        "unresolved": unresolved,
        "systems": system_report if include_geometry else None,
        "declared_renewables": renewables,
    }

    return project, report
