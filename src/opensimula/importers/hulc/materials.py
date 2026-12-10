"""Conversion of HULC materials, constructions, glazings, frames and opening types.

BDL objects (from the .ctehexml file or from the HULC catalogue
``BDCatalogo.bdc``) are converted into OpenSimula components:

- MATERIAL -> Material
- LAYERS -> Construction
- GLASS-TYPE -> Glazing
- NAME-FRAME / WINDOW-FRAME -> Frame
- GAP -> Opening_type (refers to a Glazing and a Frame)

Glazing: HULC describes the glass in a SIMPLIFIED way, with the shading
coefficient (SHADING-COEF) and the glass conductance (GLASS-CONDUCTANCE).
OpenSimula needs a more detailed model (solar_tau, reflectances, g, U). The
LBNL "Simple Glazing System" model (Arasteh, Kohler and Griffith, 2009, the
one used by EnergyPlus in WindowMaterial:SimpleGlazingSystem) converts U and
SHGC into the other optical properties with published correlations:

- g (SHGC) = SHADING-COEF * 0.86 (checked against the HULC interface: for
  HOR_DC_4-6-6, SHADING-COEF=0.882352941176471 and HULC shows
  "Factor Solar (g_gl,n)=0.759" -> 0.759/0.882352941176471 = 0.860). HULC does
  not store "g" in the .bdc; its interface computes it with this factor.
- solar_tau (Tsol) with the Arasteh/Kohler/Griffith correlation of SHGC and U.
- solar_rho from Tsol, SHGC and the film resistances Ri,s/Ro,s of the same
  model with an energy balance (T+A+R=1, SHGC=T+N*A), taking the inward
  flowing fraction N=Ro,s/(Ri,s+Ro,s) (usual convention; this last formula
  could not be checked word by word against the original source, so solar_rho
  is more uncertain than solar_tau).
- lw_epsilon = 0.84, the constant of the LBNL model for this case.

Source: Arasteh, D., J.C. Kohler, B. Griffith (2009), "Modeling Windows in
EnergyPlus with Simple Performance Indices", LBNL; also in the EnergyPlus
Engineering Reference, "Window Calculation" module.

Based on the HULC importer written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.
"""

from collections import defaultdict

from .ctehexml import parse_bdl_objects

# Construction assigned to the OPAQUE part of the openings (Opening_type).
# OpenSimula always needs a "construction" for the opening even if its opaque
# fraction is ~0 (floating point residue of 1 - glazing_fraction -
# frame_fraction). In blind doors (frame_fraction = 1) this construction
# stands for the opaque leaf of the door.
OPAQUE_OPENING_CONSTRUCTION = "CONSTRUCCION_HUECO_OPACO"


def material_to_component(obj):
    """Convert a BDL MATERIAL object into an OpenSimula "Material" component.

    Mapping (HULC -> OpenSimula): CONDUCTIVITY -> conductivity [W/(m·K)],
    DENSITY -> density [kg/m³], SPECIFIC-HEAT -> specific_heat [J/(kg·K)].
    Some HULC materials (e.g. air gaps) are defined by RESISTANCE instead of
    conductivity: then use_resistance=True and thermal_resistance are used.

    Args:
        obj (dict): Parsed BDL object.

    Returns:
        dict: Material component.
    """
    props = obj["props"]

    component = {
        "type": "Material",
        "name": obj["name"],
    }

    # In BDL, TYPE tells how the material is defined:
    #   TYPE = PROPERTIES  -> conductivity, density and specific heat.
    #   TYPE = RESISTANCE  -> thermal resistance (air gaps, etc.).
    definition_type = props.get("TYPE", "PROPERTIES")

    if definition_type == "RESISTANCE" or "RESISTANCE" in props:
        # Material defined by thermal resistance.
        component["use_resistance"] = True
        component["thermal_resistance"] = float(props.get("RESISTANCE", 1))
        # density and specific_heat are required by OpenSimula even with
        # resistance; if missing, the model defaults are kept.
        if "DENSITY" in props:
            component["density"] = float(props["DENSITY"])
        if "SPECIFIC-HEAT" in props:
            component["specific_heat"] = float(props["SPECIFIC-HEAT"])
    else:
        # Usual case: defined by conductivity.
        component["conductivity"] = float(props.get("CONDUCTIVITY", 1))
        component["density"] = float(props.get("DENSITY", 1000))
        component["specific_heat"] = float(props.get("SPECIFIC-HEAT", 1000))

    return component


def construction_to_component(obj, absorptance=None):
    """Convert a BDL LAYERS object into an OpenSimula "Construction" component.

    Mapping (HULC -> OpenSimula): MATERIAL (list of names) -> materials,
    THICKNESS (list) -> thicknesses. HULC gives the layers from outside to
    inside; they are passed in the same order.

    The solar absorptance is not in the LAYERS object but in the
    EXTERIOR-WALL/ROOF/UNDERGROUND-WALL objects that use it (ABSORPTANCE); it
    is extracted by the importer and passed here because a LAYERS may be
    shared by several walls. Without it, the CTE default 0.6 is used. The
    inner face has no equivalent data in HULC and takes the same value.
    lw_epsilon = 0.9 is the usual value of non-metallic building materials
    (HULC gives no emissivity field).

    Args:
        obj (dict): Parsed BDL object.
        absorptance (float, optional): Real solar absorptance (solar_alpha);
            None for the default 0.6.

    Returns:
        dict: Construction component.
    """
    props = obj["props"]

    # MATERIAL and THICKNESS may be a list or, with only one layer, a simple
    # value. Always normalised to a list.
    materials = props.get("MATERIAL", [])
    thicknesses = props.get("THICKNESS", [])
    if not isinstance(materials, list):
        materials = [materials]
    if not isinstance(thicknesses, list):
        thicknesses = [thicknesses]

    solar_alpha_value = 0.6 if absorptance is None else float(absorptance)

    component = {
        "type": "Construction",
        "name": obj["name"],
        "materials": [str(m) for m in materials],
        "thicknesses": [float(t) for t in thicknesses],
        # Radiant properties of the two faces [outer, inner].
        "solar_alpha": [solar_alpha_value, solar_alpha_value],
        "lw_epsilon": [0.9, 0.9],
    }
    return component


def _lbnl_optical_properties(shgc, u_glass):
    """Compute (solar_tau, solar_rho) from (SHGC, U) with the LBNL "Simple Glazing System".

    Tsol (normal incidence solar transmittance):

    - U > 4.5, SHGC < 0.7206:  Tsol = 0.939998*SHGC^2 + 0.20332*SHGC
    - U > 4.5, SHGC >= 0.7206: Tsol = 1.30415*SHGC - 0.30515
    - U < 3.4, SHGC <= 0.15:   Tsol = 0.41040*SHGC
    - U < 3.4, SHGC > 0.15:    Tsol = 0.085775*SHGC^2 + 0.963954*SHGC - 0.084958
    - 3.4 <= U <= 4.5: linear interpolation between both cases.

    Summer film resistances Ri,s/Ro,s (to get the inward flowing fraction N of
    the absorbed heat), with d = SHGC - Tsol:

    - U > 4.5: Ri,s = 1/(29.436546 d^3 - 21.943415 d^2 + 9.945872 d + 7.426151),
      Ro,s = 1/(2.225824 d + 20.57708)
    - U < 3.4: Ri,s = 1/(199.8208128 d^3 - 90.639733 d^2 + 19.737055 d + 6.766575),
      Ro,s = 1/(5.763355 d + 20.541528)

    With N = Ro,s/(Ri,s+Ro,s) and Tsol + Asol + Rsol = 1, SHGC = Tsol + N*Asol:
    Asol = (SHGC - Tsol) / N, Rsol = 1 - Tsol - Asol. The formula of N could
    not be checked against the original document, so solar_rho is more
    uncertain than solar_tau (verified against the EnergyPlus Engineering
    Reference).

    Args:
        shgc (float): Solar heat gain coefficient.
        u_glass (float): U-value of the glass [W/m²K].

    Returns:
        tuple: (solar_tau, solar_rho).
    """
    def _tsol(shgc, u):
        def high(s):  # U > 4.5
            if s < 0.7206:
                return 0.939998 * s**2 + 0.20332 * s
            return 1.30415 * s - 0.30515

        def low(s):  # U < 3.4
            if s <= 0.15:
                return 0.41040 * s
            return 0.085775 * s**2 + 0.963954 * s - 0.084958

        if u <= 3.4:
            return low(shgc)
        if u >= 4.5:
            return high(shgc)
        # linear interpolation in the range 3.4-4.5
        t_low, t_high = low(shgc), high(shgc)
        frac = (u - 3.4) / (4.5 - 3.4)
        return t_low + frac * (t_high - t_low)

    def _film_resistances(d, u):
        def high(d):  # U > 4.5
            ri = 1.0 / (29.436546 * d**3 - 21.943415 * d**2 + 9.945872 * d + 7.426151)
            ro = 1.0 / (2.225824 * d + 20.57708)
            return ri, ro

        def low(d):  # U < 3.4
            ri = 1.0 / (199.8208128 * d**3 - 90.639733 * d**2 + 19.737055 * d + 6.766575)
            ro = 1.0 / (5.763355 * d + 20.541528)
            return ri, ro

        if u <= 3.4:
            return low(d)
        if u >= 4.5:
            return high(d)
        ri_l, ro_l = low(d)
        ri_h, ro_h = high(d)
        frac = (u - 3.4) / (4.5 - 3.4)
        return (ri_l + frac * (ri_h - ri_l), ro_l + frac * (ro_h - ro_l))

    tsol = _tsol(shgc, u_glass)
    tsol = max(0.0, min(shgc, tsol))  # tsol cannot physically exceed shgc
    d = max(shgc - tsol, 1e-6)
    ri_s, ro_s = _film_resistances(d, u_glass)
    n_inward = ro_s / (ri_s + ro_s)
    asol = d / n_inward
    rsol = 1.0 - tsol - asol
    rsol = max(0.0, min(1.0, rsol))  # bounded to [0,1] for safety
    return tsol, rsol


def glass_type_to_component(obj):
    """Convert a BDL GLASS-TYPE object into an OpenSimula "Glazing" component.

    HULC data: SHADING-COEF (shading coefficient, referred to g=0.86) and
    GLASS-CONDUCTANCE (U of the glass [W/m²K]). Mapping with the LBNL "Simple
    Glazing System" model (see the module docstring): g = SHADING-COEF * 0.86,
    solar_tau = Tsol(SHGC, U), solar_rho = Rsol(SHGC, U, Tsol),
    U = GLASS-CONDUCTANCE, lw_epsilon = 0.84.

    Args:
        obj (dict): Parsed BDL object.

    Returns:
        dict: Glazing component.
    """
    props = obj["props"]

    shading_coef = float(props.get("SHADING-COEF", 1.0))
    u_glass = float(props.get("GLASS-CONDUCTANCE", 5.686))

    # Solar factor (SHGC) = SHADING-COEF * 0.86, as the HULC interface does
    # (HOR_DC_4-6-6: SHADING-COEF=0.88235 -> g=0.759 = 0.88235*0.860).
    g_approx = shading_coef * 0.86
    g_approx = max(0.0, min(1.0, g_approx))  # bounded to [0,1] for safety

    solar_tau, solar_rho = _lbnl_optical_properties(g_approx, u_glass)

    component = {
        "type": "Glazing",
        "name": obj["name"],
        "solar_tau": round(solar_tau, 4),
        "g": [round(g_approx, 4), round(g_approx, 4)],
        "U": u_glass,
        "solar_rho": [round(solar_rho, 4), round(solar_rho, 4)],
        # Long wave emissivity of glass without low-e coating.
        "lw_epsilon": [0.84, 0.84],
    }
    return component


def frame_to_component(obj):
    """Convert a BDL NAME-FRAME (or WINDOW-FRAME) object into an OpenSimula "Frame" component.

    HULC data: FRAME-CONDUCT (frame conductance [W/m²K], AIR-TO-AIR as in
    EN ISO 10077: it includes the inner and outer surface resistances),
    FRAME-ABS (solar absorptance), FRAME-WIDTH (not used).

    OpenSimula's Frame needs the SURFACE-TO-SURFACE thermal_resistance [m²K/W]
    (it adds its own surface films) and solar_alpha. So Rsi+Rse = 0.17 m²K/W
    (CTE value) is subtracted before inverting; R = 1/FRAME-CONDUCT would
    count the surface resistances twice.

    Args:
        obj (dict): Parsed BDL object.

    Returns:
        dict: Frame component.
    """
    props = obj["props"]

    u_frame = float(props.get("FRAME-CONDUCT", 5.7))
    abs_frame = float(props.get("FRAME-ABS", 0.8))

    R_SURFACES_CTE = 0.13 + 0.04  # standard Rsi + Rse (vertical surface)

    # Surface-to-surface resistance, bounded to a small positive minimum
    # (avoids 0 or negative values for a very high FRAME-CONDUCT).
    if u_frame > 0:
        resistance = round(max(1.0 / u_frame - R_SURFACES_CTE, 0.01), 4)
    else:
        resistance = 0.2

    component = {
        "type": "Frame",
        "name": obj["name"],
        "thermal_resistance": resistance,
        "solar_alpha": [abs_frame, abs_frame],
    }
    return component


def frame_conduct_by_gap(objects):
    """Read from the WINDOW objects the EFFECTIVE FRAME-CONDUCT (and FRAME-ABS) of each opening type.

    In the GAP, the frame is the catalogue one (NAME-FRAME: wood, metal...).
    But HULC, for each window, computes an "equivalent frame" that groups the
    real frame + the thermal bridge of the spacer between panes (UNE-EN ISO
    10077-1) + the ``porcentajeIncrementoU`` of the GAP, and stores it in each
    WINDOW object as FRAME-CONDUCT (e.g. 9.224 W/m²K in the ATECYR building,
    versus 2.0 of the wooden frame of the GAP).

    This value is NOT air-to-air (unlike the FRAME-CONDUCT of the NAME-FRAME
    catalogue): 9.224 > 1/(Rsi+Rse) = 1/0.17 = 5.88 W/m²K, the physical
    maximum of an air-to-air U; subtracting 0.17 would give a negative value.
    It is a surface-to-surface conductance, converted with R = 1/FRAME-CONDUCT.

    Args:
        objects (list): Parsed BDL objects.

    Returns:
        dict: ``{gap_name: (frame_conduct, frame_abs)}`` only for the GAPs
        whose windows give a consistent FRAME-CONDUCT.
    """
    by_gap = defaultdict(list)
    for o in objects:
        if o.get("type") != "WINDOW":
            continue
        p = o["props"]
        g = p.get("GAP")
        fc = p.get("FRAME-CONDUCT")
        if not g or fc is None:
            continue
        try:
            fc = float(fc)
            fa = float(p.get("FRAME-ABS", 0.7))
        except (TypeError, ValueError):
            continue
        by_gap[g].append((fc, fa))
    result = {}
    for g, lst in by_gap.items():
        fcs = [x[0] for x in lst]
        if fcs and (max(fcs) - min(fcs)) < 1e-3:   # consistent among windows
            result[g] = (fcs[0], lst[0][1])
    return result


def gap_to_component(obj):
    """Convert a BDL GAP object (opening type) into an OpenSimula "Opening_type" component.

    A GAP refers to GLASS-TYPE (the Glazing), NAME-FRAME (the Frame) and
    PORCENTAGE (percentage of the area taken by the FRAME). So
    frame_fraction = PORCENTAGE / 100 and glazing_fraction = 1 - frame_fraction.

    Args:
        obj (dict): Parsed BDL object.

    Returns:
        dict: Opening_type component.
    """
    props = obj["props"]

    frame_share = float(props.get("PORCENTAGE", 10.0)) / 100.0
    frame_share = max(0.0, min(1.0, frame_share))

    component = {
        "type": "Opening_type",
        "name": obj["name"],
        "glazing": str(props.get("GLASS-TYPE", "not_defined")),
        "frame": str(props.get("NAME-FRAME", "not_defined")),
        "glazing_fraction": round(1.0 - frame_share, 4),
        "frame_fraction": round(frame_share, 4),
        # OpenSimula splits the opening into glazing + frame + opaque
        # construction, with construction_fraction = 1 - glazing_fraction -
        # frame_fraction, and requires "construction" whenever that fraction
        # is > 0. Floating point residues (1 - 0.85 - 0.15 ~ 2.8e-17) would
        # make the check fail, so a reference construction is ALWAYS given;
        # its real fraction is ~0 (in blind doors, frame_fraction=1, the leaf
        # is represented by the Frame).
        "construction": OPAQUE_OPENING_CONSTRUCTION,
    }
    return component


# ===========================================================================
# HULC CATALOGUE (BDCatalogo.bdc)
# ===========================================================================

def normalize_spaces(name):
    """Collapse any sequence of spaces into one and strip the ends.

    HULC is not consistent among its own files: the same material may have a
    single space in the project .ctehexml and a double one in BDCatalogo.bdc
    (or vice versa), e.g. "Tabicón de LH doble [60 mm..." versus
    "Tabicón de LH doble  [60 mm...". Used only as a fallback lookup
    criterion, never for the final name of the component.

    Args:
        name (str): Name.

    Returns:
        str: Normalised name.
    """
    return " ".join(name.split())


def find_in_catalogue(name, catalogue, normalized_index):
    """Look up ``name`` in a loaded catalogue dictionary.

    First by exact match; if it fails, by the name with normalised spaces
    using ``normalized_index`` (``{normalized_name: original_name}``).

    Args:
        name (str): Name to look up.
        catalogue (dict): ``{name: component}``.
        normalized_index (dict): ``{normalized_name: original_name}``.

    Returns:
        dict | None: The component found, or None.
    """
    if name in catalogue:
        return catalogue[name]
    normalized_name = normalize_spaces(name)
    original = normalized_index.get(normalized_name)
    if original is not None:
        return catalogue[original]
    return None


def read_catalogue(catalogue_path):
    """Read the HULC catalogue (BDCatalogo.bdc).

    The file is in BDL format, like the EntradaGraficaLIDER section of the
    .ctehexml, so the same parser is used; but it is encoded in ISO-8859-1
    (Latin-1), not UTF-8. The project .ctehexml often stores only the NAMES of
    the materials, glazings and frames of the catalogue, without their
    physical properties; the catalogue provides them (linked by exact name).

    Args:
        catalogue_path (str): Path of the BDCatalogo.bdc file.

    Returns:
        tuple: (materials, glazings, frames), each one ``{name: OpenSimula component}``.
    """
    # Latin-1 encoding, not UTF-8.
    with open(catalogue_path, "r", encoding="ISO-8859-1") as f:
        text = f.read()

    objects = parse_bdl_objects(text)

    materials = {}
    glazings = {}
    frames = {}
    for obj in objects:
        if obj["type"] == "MATERIAL":
            materials[obj["name"]] = material_to_component(obj)
        elif obj["type"] == "GLASS-TYPE":
            glazings[obj["name"]] = glass_type_to_component(obj)
        elif obj["type"] in ("NAME-FRAME", "WINDOW-FRAME"):
            frames[obj["name"]] = frame_to_component(obj)
    return materials, glazings, frames
