"""Geometry, schedules and space/system conditions of a HULC ``.ctehexml`` file.

Parses the BDL block of a HULC ``.ctehexml`` file rebuilding its nesting tree
(FLOOR -> SPACE -> walls/roofs -> WINDOW), computes the 3D position and
orientation of the surfaces, translates the HULC schedules (SCHEDULE-PD,
WEEK-SCHEDULE-PD, DAY-SCHEDULE-PD) and the SPACE-CONDITIONS / SYSTEM-CONDITIONS
objects, and converts all of it into OpenSimula component dictionaries
(Building, Space_type, Space, Building_surface, Opening, HVAC_perfect_system,
schedules).

Based on the HULC importer written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.

Why the parser is hierarchical: the flat parser used for materials, glazings
and constructions collects every BDL object as a list, but geometry is a tree::

    FLOOR
      └─ SPACE
           └─ EXTERIOR-WALL / ROOF / ... (surfaces of the space)
                └─ WINDOW (openings of that surface)

and we need to know which wall belongs to which space and floor.

HULC locates each surface in one of two ways:

1. Explicit: the surface has its own X, Y, Z, AZIMUTH, TILT and POLYGON
   (e.g. walls and roofs of an under-roof floor). Position and orientation are
   given; only the change of convention to OpenSimula is needed.
2. Implicit: the surface only says ``LOCATION = SPACE-Vn``, i.e. "I am the
   n-th side of the polygon of the space". Its position and azimuth are
   computed from the 2D polygon of the space, the Z of the floor and the
   height of the space: each side Vn -> Vn+1 defines a vertical wall, whose
   azimuth comes from the direction of the side and its width from its length.
"""

import re
import math
import numpy as np


# ===========================================================================
# 1. HIERARCHICAL BDL PARSER
# ===========================================================================

_RE_HEADER = re.compile(r'^(\s*)"([^"]+)"\s*=\s*([A-Z][A-Z0-9\-]*)\s*$')
# Mind the slash "/": HULC uses keys such as AREA/PERSON, LIGHTING-W/AREA,
# EQUIPMENT-W/AREA, AIR-CHANGES/HR or INF-FLOW/AREA. Without "/" in the
# character class those lines did not match and the properties were silently
# dropped: precisely the ones defining the internal loads of each space.
_RE_PAIR = re.compile(r'^\s*([A-Za-z0-9_/\-]+)\s*=\s*(.*?)\s*$')


def _multiplier(props):
    """MULTIPLIER of a BDL FLOOR or SPACE (1 if missing or not a whole number >= 1)."""
    try:
        value = float(props.get("MULTIPLIER", 1))
    except (TypeError, ValueError):
        return 1
    return int(value) if value >= 1 and value == int(value) else 1


def _parse_value(text):
    """Converts the right-hand side of KEY = VALUE into a Python value.

    Same logic as in the main importer module, replicated for independence.

    Args:
        text (str): Right-hand side of a BDL property line.

    Returns:
        list | str | int | float: Parsed value (lists for "( ... )" values,
        unquoted strings, integers, floats or the raw text).
    """
    text = text.strip()
    if text.startswith("(") and text.endswith(")"):
        inner = text[1:-1]
        return [_parse_value(e) for e in inner.split(",") if e.strip() != ""]
    if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
        return text[1:-1]
    try:
        if re.fullmatch(r"[-+]?\d+", text):
            return int(text)
        return float(text)
    except ValueError:
        return text


def _join_multiline_lists(lines):
    """Joins BDL lists split over several lines into a single line.

    HULC splits long lists, for example::

        WEEK-SCHEDULES = ( "HA25_HS0_SS_",
        "HA25_HS1_SS_",
        "HA25_HS2_SS_")

    Without joining them the parser only saw the first element and dropped
    the rest, so schedules (WEEK-SCHEDULES, DAY-SCHEDULES) and long value
    lists were silently truncated.

    Args:
        lines (list[str]): Lines of the BDL text.

    Returns:
        list[str]: Lines with every multi-line list joined into one line.
    """
    joined = []
    buffer_ = None
    for line in lines:
        if buffer_ is not None:
            buffer_ += " " + line.strip()
            if buffer_.count("(") <= buffer_.count(")"):
                joined.append(buffer_)
                buffer_ = None
            continue
        # Does it open a list without closing it on the same line?
        if "=" in line and line.count("(") > line.count(")"):
            buffer_ = line.rstrip()
        else:
            joined.append(line)
    if buffer_ is not None:      # list not closed at the end of the file
        joined.append(buffer_)
    return joined


def parse_bdl_tree(bdl_text):
    """Parses BDL text rebuilding the nesting tree from the indentation.

    Each object is a dict::

        {
            "nombre": ...,
            "tipo": ...,
            "props": {key: value, ...},
            "hijos": [ ...other objects... ],
            "indent": number of indentation spaces of its header,
        }

    About the HULC format: every object closes ITS OWN block of properties
    with "..", even when it will have more indented children below. The ".."
    does NOT mark the end of the hierarchy, only the end of the property list
    of that object. Nesting FLOOR -> SPACE -> wall -> WINDOW is therefore
    decided EXCLUSIVELY by indentation: an object is a child of the last
    previous object with SMALLER indentation.

    Property lines (KEY = VALUE) are always assigned to the last object whose
    header has been read (the "current" one), until its ".." appears.

    Args:
        bdl_text (str): BDL text (content of the CDATA of the .ctehexml).

    Returns:
        list[dict]: Root objects of the tree.
    """
    roots = []
    # 'stack' holds the chain of ancestors by indentation (not by closings).
    stack = []
    # 'current' is the object receiving properties right now.
    current = None
    receiving_props = False

    for line in _join_multiline_lists(bdl_text.splitlines()):
        if line.strip() == "":
            continue
        if line.lstrip().startswith("$"):
            continue

        # The ".." closing only means "end of the properties of the current
        # object". It does not affect the hierarchy (based on indentation).
        if line.strip() == "..":
            receiving_props = False
            current = None
            continue

        m_header = _RE_HEADER.match(line)
        if m_header:
            indent = len(m_header.group(1).expandtabs(4))
            obj = {
                "nombre": m_header.group(2),
                "tipo": m_header.group(3),
                "props": {},
                "hijos": [],
                "indent": indent,
            }
            # The parent is the last object of the stack with SMALLER indentation.
            while stack and stack[-1]["indent"] >= indent:
                stack.pop()
            if stack:
                stack[-1]["hijos"].append(obj)
            else:
                roots.append(obj)
            stack.append(obj)
            current = obj
            receiving_props = True
            continue

        m_pair = _RE_PAIR.match(line)
        if m_pair and current is not None and receiving_props:
            key = m_pair.group(1)
            current["props"][key] = _parse_value(m_pair.group(2))

    return roots


# ===========================================================================
# 2. GEOMETRIC UTILITIES
# ===========================================================================

def _find_objects(roots, obj_type):
    """Walks the tree and returns ALL the objects of a given type.

    Args:
        roots (list[dict]): Root objects of the BDL tree.
        obj_type (str): BDL type (e.g. "POLYGON", "FLOOR", "SPACE").

    Returns:
        list[dict]: Objects of that type, wherever they are in the hierarchy.
    """
    found = []

    def walk(node):
        if node["tipo"] == obj_type:
            found.append(node)
        for h in node["hijos"]:
            walk(h)

    for r in roots:
        walk(r)
    return found


def _extract_polygon(polygon_obj):
    """Extracts the list of vertices of a POLYGON object.

    The vertices come as V1 = ( x, y ), V2 = ( x, y ), ...

    Args:
        polygon_obj (dict): POLYGON object of the BDL tree.

    Returns:
        list[tuple[float, float]]: Vertices [(x, y), ...].
    """
    vertices = []
    i = 1
    while f"V{i}" in polygon_obj["props"]:
        v = polygon_obj["props"][f"V{i}"]
        # v is a list [x, y]
        if isinstance(v, list) and len(v) >= 2:
            vertices.append((float(v[0]), float(v[1])))
        i += 1
    return vertices


def _polygon_orientation(polygon):
    """Orientation of a polygon from the sign of its shoelace area.

    HULC gives the space polygons counterclockwise, but the orientation is
    checked so that the exterior normal of each side ALWAYS points outwards.

    Args:
        polygon (list[tuple[float, float]]): Vertices of the polygon.

    Returns:
        float: +1.0 if counterclockwise (CCW), -1.0 if clockwise (CW).
    """
    s = 0.0
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 1.0 if s >= 0 else -1.0


def _side_azimuth(p1, p2, orientation=1.0):
    """OpenSimula azimuth of the vertical wall on side p1->p2 of a plan polygon.

    OpenSimula convention (Surface.py): the azimuth is the angle of the
    EXTERIOR NORMAL of the surface measured from the -Y axis of the building,
    positive towards East: South 0, East 90, West -90, North 180.

    For a counterclockwise polygon (orientation=+1) the exterior normal of
    each side points to the RIGHT of the direction of travel:
    d = (dx, dy) -> n_ext = (dy, -dx). For a clockwise polygon
    (orientation=-1) the exterior is on the left and the normal is reversed.
    Finally az = atan2(n_x, -n_y) gives S:0, E:90, W:-90, N:180.

    (An earlier version used atan2(dy, dx), i.e. E:0, N:90, which is NOT the
    OpenSimula convention.)

    Args:
        p1 (tuple[float, float]): First vertex of the side.
        p2 (tuple[float, float]): Second vertex of the side.
        orientation (float): +1.0 for a CCW polygon, -1.0 for a CW one.

    Returns:
        float: Azimuth in degrees, in (-180, 180].
    """
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    nx = orientation * dy        # exterior normal x
    ny = orientation * (-dx)     # exterior normal y
    az = math.degrees(math.atan2(nx, -ny))
    if az > 180:
        az -= 360
    elif az <= -180:
        az += 360
    return az


def _side_length(p1, p2):
    """Length of a side of the polygon (width of the wall).

    Args:
        p1 (tuple[float, float]): First vertex of the side.
        p2 (tuple[float, float]): Second vertex of the side.

    Returns:
        float: Length of the side.
    """
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def _eave_azimuth(x, y, polygon, tol=0.5):
    """Azimuth of the side of the space polygon starting at the vertex (x, y).

    For an explicit surface (wall or roof) whose HULC X, Y matches a vertex of
    the space polygon, finds the side STARTING at the nearest vertex and
    returns the azimuth of its EXTERIOR NORMAL in the OpenSimula convention
    (South 0, East 90, West -90, North 180).

    Args:
        x (float): X of the surface.
        y (float): Y of the surface.
        polygon (list[tuple[float, float]]): Polygon of the space.
        tol (float): Unused tolerance.

    Returns:
        float: Azimuth in degrees.
    """
    n = len(polygon)
    orientation = _polygon_orientation(polygon)
    # Nearest vertex of the polygon to (x, y).
    idx = min(range(n),
              key=lambda i: math.hypot(polygon[i][0] - x, polygon[i][1] - y))
    p1 = polygon[idx]
    p2 = polygon[(idx + 1) % n]
    return _side_azimuth(p1, p2, orientation)


# ---------------------------------------------------------------------------
# TRANSFORMATION OF EXPLICIT SURFACES: HULC local -> world -> OpenSimula
# ---------------------------------------------------------------------------
#
# Explicit surfaces (pitched roofs, walls and slabs that HULC defines with
# their own local polygon + X, Y, Z + AZIMUTH + TILT) cannot use the HULC
# local polygon directly as the OpenSimula surface polygon: HULC and
# OpenSimula use DIFFERENT conventions for the local coordinate system of the
# surface, so the same 2D polygon ends up in different places (roof pitches
# and slabs "flying" outside the building).
#
# The conversion is done in two steps:
#   1) Rebuild the REAL 3D (world) coordinates of the vertices with the HULC
#      convention (validated against the walls of the under-roof floor, whose
#      position is known).
#   2) Express those world vertices with the OpenSimula parameters (azimuth,
#      altitude, ref_point, x_polygon, y_polygon), inverting the
#      transformation OpenSimula applies internally (Polygon_3D).
# The round trip has been checked with ~1e-2 m accuracy on walls and roofs.


def _hulc_local_to_world(corner, azimuth_hulc, tilt_hulc, poly_local):
    """Step 1: local 2D polygon of a HULC explicit surface to 3D world coordinates.

    HULC (DOE-2/BDL) convention, decoded and checked:

    - corner = (X, Y, Z) world coordinates of the surface (Z already includes
      the floor).
    - AZIMUTH: angle of the EXTERIOR NORMAL measured clockwise from North
      (+Y) (North 0, East 90, South 180, West 270). With X = East, Y = North
      the horizontal projection of the normal is (sin A, cos A).
    - TILT: angle of the plane with the horizontal (90 vertical, 0 flat roof
      facing up).
    - World normal: n = (sin A · sin T, cos A · sin T, cos T).
    - The HULC local x axis is horizontal, the normal rotated +90º:
      ux = (-cos A, sin A, 0).
    - The local y axis goes up the plane: uy = n × ux.

    Args:
        corner (tuple[float, float, float]): World (X, Y, Z) of the surface.
        azimuth_hulc (float): HULC AZIMUTH (degrees).
        tilt_hulc (float): HULC TILT (degrees).
        poly_local (list[tuple[float, float]]): Local 2D polygon of the surface.

    Returns:
        tuple[list[numpy.ndarray], numpy.ndarray]: 3D world vertices and the
        world normal.
    """
    A = math.radians(azimuth_hulc)
    T = math.radians(tilt_hulc)
    n = np.array([math.sin(A) * math.sin(T),
                  math.cos(A) * math.sin(T),
                  math.cos(T)])
    ux = np.array([-math.cos(A), math.sin(A), 0.0])
    norm = np.linalg.norm(ux)
    if norm > 1e-9:
        ux = ux / norm
    else:
        # Horizontal surface (tilt 0 or 180): the local x axis is undefined by
        # the azimuth; world +X is taken as reference.
        ux = np.array([1.0, 0.0, 0.0])
    uy = np.cross(n, ux)
    C = np.array(corner, dtype=float)
    verts = [C + u * ux + v * uy for (u, v) in poly_local]
    return verts, n


def _world_to_opensimula(world_verts, normal):
    """Step 2: 3D world vertices as an OpenSimula POLYGON surface.

    Inverts the internal transformation of OpenSimula (Polygon_3D). OpenSimula
    defines the normal of the surface as
    n = (cos(alt)·sin(az), -cos(alt)·cos(az), sin(alt)), hence
    alt = asin(n_z) and az = atan2(n_x, -n_y); its local surface system has
    x_axis = (cos az, sin az, 0) and y_axis = n × x_axis. The ref_point is the
    first vertex; the others are projected on (x_axis, y_axis) to get the 2D
    surface polygon.

    Args:
        world_verts (list[numpy.ndarray]): 3D world vertices.
        normal (numpy.ndarray): Normal of the surface.

    Returns:
        tuple[float, float, list[float], list[float], list[float]]: azimuth,
        altitude, ref_point, x_polygon and y_polygon.
    """
    n = np.array(normal, dtype=float)
    ln = np.linalg.norm(n)
    if ln > 1e-9:
        n = n / ln
    alt = math.degrees(math.asin(max(-1.0, min(1.0, n[2]))))
    az = math.degrees(math.atan2(n[0], -n[1]))
    azr = math.radians(az)
    x_axis = np.array([math.cos(azr), math.sin(azr), 0.0])
    y_axis = np.cross(n, x_axis)
    origin = np.array(world_verts[0], dtype=float)
    x_poly, y_poly = [], []
    for P in world_verts:
        d = np.array(P, dtype=float) - origin
        x_poly.append(round(float(d @ x_axis), 4))
        y_poly.append(round(float(d @ y_axis), 4))
    ref_point = [round(float(origin[0]), 4),
                 round(float(origin[1]), 4),
                 round(float(origin[2]), 4)]
    return round(az, 4), round(alt, 4), ref_point, x_poly, y_poly


def _explicit_surface_to_opensimula(x, y, z_world, azimuth_hulc,
                                    tilt_hulc, poly_local):
    """Explicit HULC surface data to OpenSimula POLYGON surface parameters.

    Wraps the two steps; used for pitched roofs and explicit walls and slabs.

    Args:
        x (float): HULC X of the surface.
        y (float): HULC Y of the surface.
        z_world (float): World Z of the surface (local Z + Z of the floor).
        azimuth_hulc (float): HULC AZIMUTH (degrees).
        tilt_hulc (float): HULC TILT (degrees).
        poly_local (list[tuple[float, float]]): Local 2D polygon of the surface.

    Returns:
        tuple[float, float, list[float], list[float], list[float]]: azimuth,
        altitude, ref_point, x_polygon and y_polygon.
    """
    verts, normal = _hulc_local_to_world(
        (x, y, z_world), azimuth_hulc, tilt_hulc, poly_local)
    return _world_to_opensimula(verts, normal)


def shade_to_component(name, vertices, building):
    """A BUILDING-SHADE of HULC (a flat polygon given by its vertices V1, V2, ... in
    the coordinates of the building) as a Solar_surface that casts shadows.

    The plane is the one of the vertices; its normal is taken upwards (or towards
    the south for vertical planes, a shade casts shadows on both sides). The local
    axes are those of OpenSimula (x horizontal, y = normal × x) with the origin in
    the first vertex.

    Args:
        name (str): Name of the shade.
        vertices (list[list[float]]): Vertices [x, y, z] (m), at least 3.
        building (str): Name of the Building component.

    Returns:
        dict | None: The Solar_surface, or None if the vertices do not make a
        polygon (fewer than 3 or no area).
    """
    pts = [tuple(float(c) for c in v) for v in vertices]
    if len(pts) < 3:
        return None
    # Newell's normal
    nx = ny = nz = 0.0
    for i, (x0, y0, z0) in enumerate(pts):
        x1, y1, z1 = pts[(i + 1) % len(pts)]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    norm = math.sqrt(nx * nx + ny * ny + nz * nz)
    if norm < 1e-9:
        return None
    nx, ny, nz = nx / norm, ny / norm, nz / norm
    if nz < -1e-9 or (abs(nz) <= 1e-9 and (ny > 1e-9 or (abs(ny) <= 1e-9 and nx < 0))):
        nx, ny, nz = -nx, -ny, -nz
    altitude = math.degrees(math.asin(max(-1.0, min(1.0, nz))))
    if abs(nz) > 1 - 1e-9:
        azimuth = 0.0
    else:
        # normal = (cos(alt) sin(az), -cos(alt) cos(az), sin(alt))
        azimuth = math.degrees(math.atan2(nx, -ny))
    az, alt = math.radians(azimuth), math.radians(altitude)
    normal = (math.cos(alt) * math.sin(az), -math.cos(alt) * math.cos(az), math.sin(alt))
    x_axis = (math.cos(az), math.sin(az), 0.0)
    y_axis = (normal[1] * x_axis[2] - normal[2] * x_axis[1],
              normal[2] * x_axis[0] - normal[0] * x_axis[2],
              normal[0] * x_axis[1] - normal[1] * x_axis[0])
    o = pts[0]
    xs, ys = [], []
    for p in pts:
        d = (p[0] - o[0], p[1] - o[1], p[2] - o[2])
        xs.append(round(sum(a * b for a, b in zip(d, x_axis)), 4))
        ys.append(round(sum(a * b for a, b in zip(d, y_axis)), 4))
    signed = sum(xs[i] * ys[(i + 1) % len(xs)] - xs[(i + 1) % len(xs)] * ys[i]
                 for i in range(len(xs))) / 2
    if abs(signed) < 1e-6:
        return None
    return {
        "type": "Solar_surface",
        "name": name,
        "building": building,
        "ref_point": [round(c, 4) for c in o],
        "azimuth": round(((azimuth + 180.0) % 360.0) - 180.0, 4),
        "altitude": round(altitude, 4),
        "shape": "POLYGON",
        "x_polygon": xs,
        "y_polygon": ys,
    }


# Overhang and fins of a WINDOW (DOE-2.2 dictionary, WINDOW, Figure 26)
WINDOW_SHADE_KEYS = (
    "OVERHANG-A", "OVERHANG-B", "OVERHANG-W", "OVERHANG-D", "OVERHANG-ANGLE",
    "LEFT-FIN-A", "LEFT-FIN-B", "LEFT-FIN-H", "LEFT-FIN-D",
    "RIGHT-FIN-A", "RIGHT-FIN-B", "RIGHT-FIN-H", "RIGHT-FIN-D",
)


def window_shade_vertices(wall, window):
    """3D vertices of the overhang and fins of a HULC window.

    DOE-2 convention (DOE-2.2 dictionary, WINDOW, Figure 26), seen from outside,
    with the window from (x, y) (lower left corner) to (x + width, y + height) on
    its wall:

    - Overhang: starts OVERHANG-A to the left of the left side of the window and
      OVERHANG-B above its top, OVERHANG-W wide and OVERHANG-D deep;
      OVERHANG-ANGLE is the angle with the window (90 perpendicular, less than 90
      tilted down). Only with W and D.
    - Fins: LEFT-FIN-A to the left of the window (RIGHT-FIN-A to the right of
      it), their top LEFT-FIN-B below the top of the window (above if
      negative), LEFT-FIN-H high and LEFT-FIN-D deep, perpendicular to the
      wall. Only with H and D.

    They are attached to the wall: the depths are from its outer face.

    Args:
        wall (dict): Building_surface of the wall (ref_point, azimuth, altitude in
            the coordinates of the building).
        window (dict): Opening data of the importer (x, y, ancho, alto, shades).

    Returns:
        list[list[list[float]]]: Vertices of each shade (overhang, left fin,
        right fin, those defined).
    """
    p = window.get("shades", {})
    az = math.radians(wall.get("azimuth", 0.0))
    alt = math.radians(wall.get("altitude", 0.0))
    o = np.array(wall.get("ref_point", [0.0, 0.0, 0.0]), dtype=float)
    n = np.array([math.cos(alt) * math.sin(az), -math.cos(alt) * math.cos(az), math.sin(alt)])
    ux = np.array([math.cos(az), math.sin(az), 0.0])
    uy = np.cross(n, ux)
    point = lambda u, v: o + u * ux + v * uy
    x, y, w, h = window["x"], window["y"], window["ancho"], window["alto"]
    shades = []
    W, D = p.get("OVERHANG-W", 0.0), p.get("OVERHANG-D", 0.0)
    if W > 0 and D > 0:
        angle = math.radians(p.get("OVERHANG-ANGLE", 90.0))
        d = math.sin(angle) * n - math.cos(angle) * uy  # below 90: tilted down
        a = point(x - p.get("OVERHANG-A", 0.0), y + h + p.get("OVERHANG-B", 0.0))
        shades.append([a, a + W * ux, a + W * ux + D * d, a + D * d])
    for side in ("LEFT", "RIGHT"):
        H, D = p.get(f"{side}-FIN-H", 0.0), p.get(f"{side}-FIN-D", 0.0)
        if H > 0 and D > 0:
            u = x - p.get(f"{side}-FIN-A", 0.0) if side == "LEFT" else x + w + p.get(f"{side}-FIN-A", 0.0)
            top = point(u, y + h - p.get(f"{side}-FIN-B", 0.0))
            shades.append([top - H * uy, top - H * uy + D * n, top + D * n, top])
    return [[[float(c) for c in v] for v in s] for s in shades]


# ===========================================================================
# 3. EXTRACTION OF THE GEOMETRY INTO AN INTERMEDIATE STRUCTURE
# ===========================================================================

def extract_geometry(roots):
    """Builds the intermediate structure of floors, spaces and surfaces.

    Computes 3D coordinates / orientations where needed. The structure keeps
    the original (Spanish) keys::

        [
          {
            "nombre": "P02",
            "z": Z of the floor,
            "altura": height of the floor,
            "espacios": [
                {
                  "nombre": "P02_E01",
                  "tipo": "CONDITIONED" / "UNHABITED" / ...,
                  "space_conditions": name of its SPACE-CONDITIONS,
                  "altura": ...,
                  "poligono": [(x, y), ...],
                  "superficies": [
                      {
                        "nombre": ...,
                        "tipo_hulc": "EXTERIOR-WALL" / "ROOF" / ...,
                        "construccion": "MURO EXTERIOR",
                        "vecino": NEXT-TO space,
                        "localizacion": "explicita" / "implicita",
                        # if explicit:
                        "x", "y", "z", "azimuth", "tilt", "poligono_local",
                        # if implicit (computed):
                        "location", "azimuth_calc", "ancho_calc", "lado", "tilt",
                        "huecos": [{nombre, gap, ancho, alto, x, y, setback}, ...],
                      }, ...
                  ],
                }, ...
            ],
          }, ...
        ]

    Args:
        roots (list[dict]): Root objects of the BDL tree (parse_bdl_tree).

    Returns:
        list[dict]: Floors of the building.
    """
    # Index of all the POLYGON objects by name (they are at the top level of
    # the tree, before the floors).
    polygons = {}
    for obj in _find_objects(roots, "POLYGON"):
        polygons[obj["nombre"]] = _extract_polygon(obj)

    floors = []
    for floor in _find_objects(roots, "FLOOR"):
        floor_data = {
            "nombre": floor["nombre"],
            "z": float(floor["props"].get("Z", 0)),
            "altura": float(floor["props"].get("FLOOR-HEIGHT", 0)),
            "multiplicador": _multiplier(floor["props"]),
            "espacios": [],
        }

        for space in [h for h in floor["hijos"] if h["tipo"] == "SPACE"]:
            poly_name = space["props"].get("POLYGON", "")
            polygon = polygons.get(poly_name, [])

            space_data = {
                "nombre": space["nombre"],
                "tipo": space["props"].get("TYPE", ""),
                # Name of the SPACE-CONDITIONS object defining the internal
                # loads (occupancy, lighting, equipment, infiltration) of this
                # space; see extract_space_conditions().
                "space_conditions": space["props"].get("SPACE-CONDITIONS", ""),
                "altura": float(space["props"].get("HEIGHT", floor_data["altura"])),
                # installed lighting power of the space (W/m², HE3)
                "potencia_iluminacion": (float(space["props"]["POWER"])
                                         if "POWER" in space["props"] else None),
                # equal spaces it stands for: MULTIPLIER of the floor times its own
                "multiplicador": floor_data["multiplicador"] * _multiplier(space["props"]),
                "poligono": polygon,
                "superficies": [],
            }

            for wall in space["hijos"]:
                if wall["tipo"] not in (
                    "EXTERIOR-WALL", "INTERIOR-WALL",
                    "UNDERGROUND-WALL", "ROOF",
                ):
                    continue

                props = wall["props"]
                # HULC creates construction variants by absorptance with names
                # like "MURO EXTERIOR0.65". The REAL construction with the
                # layers (LAYERS object) is the base one, named by the field
                # CONSTRUCCION_MURO; it links to the Construction component.
                construction = props.get("CONSTRUCCION_MURO",
                                         props.get("CONSTRUCTION", ""))
                surface = {
                    "nombre": wall["nombre"],
                    "tipo_hulc": wall["tipo"],
                    "construccion": construction,
                    "huecos": [],
                    # Neighbour space (interior walls only), given by NEXT-TO.
                    # OpenSimula needs this second space for INTERIOR surfaces.
                    "vecino": props.get("NEXT-TO", ""),
                }

                # Explicit or implicit location?
                if "AZIMUTH" in props and "TILT" in props:
                    surface["localizacion"] = "explicita"
                    surface["x"] = float(props.get("X", 0))
                    surface["y"] = float(props.get("Y", 0))
                    surface["z"] = float(props.get("Z", 0))
                    surface["azimuth"] = float(props["AZIMUTH"])
                    surface["tilt"] = float(props["TILT"])
                    # Explicit walls define their outline with their own
                    # POLYGON in local 2D coordinates of the surface.
                    own_poly = props.get("POLYGON", "")
                    surface["poligono_local"] = polygons.get(own_poly, [])
                else:
                    # Implicit: LOCATION = SPACE-Vn -> side n of the polygon.
                    surface["localizacion"] = "implicita"
                    location = str(props.get("LOCATION", ""))
                    surface["location"] = location
                    m = re.match(r"SPACE-V(\d+)", location)
                    if m and polygon:
                        n = int(m.group(1))
                        # Side n goes from vertex n to n+1 (cyclic).
                        p1 = polygon[(n - 1) % len(polygon)]
                        p2 = polygon[n % len(polygon)]
                        orientation = _polygon_orientation(polygon)
                        surface["azimuth_calc"] = round(
                            _side_azimuth(p1, p2, orientation), 2)
                        surface["ancho_calc"] = round(_side_length(p1, p2), 4)
                        surface["lado"] = (p1, p2)
                        surface["tilt"] = 90.0  # vertical wall
                    else:
                        # BOTTOM, TOP, etc. (horizontal floors/ceilings).
                        surface["tilt"] = 0.0 if location in ("BOTTOM", "TOP") else None

                # Openings (WINDOW) hanging from this surface.
                for win in wall["hijos"]:
                    if win["tipo"] != "WINDOW":
                        continue
                    wp = win["props"]
                    surface["huecos"].append({
                        "nombre": win["nombre"],
                        "gap": wp.get("GAP", ""),
                        "ancho": float(wp.get("WIDTH", 0)),
                        "alto": float(wp.get("HEIGHT", 0)),
                        "x": float(wp.get("X", 0)),
                        "y": float(wp.get("Y", 0)),
                        # Setback of the opening from the outer face of the
                        # wall (reveal), SETBACK [m] in HULC. OpenSimula uses
                        # it for the self-shading of the opening
                        # (Opening.setback); without it every opening is flush
                        # with the facade, overestimating the direct solar
                        # gain of recessed openings.
                        "setback": float(wp.get("SETBACK", 0.0)),
                        # air permeability of the window (m³/h·m² at 100 Pa), for the
                        # infiltration of the building (infiltration.py)
                        "inf_coef": (float(wp["INF-COEF"]) if wp.get("INF-COEF") is not None
                                     else None),
                        # Overhang and fins of the window (DOE-2 keywords)
                        "shades": {k: float(wp[k]) for k in WINDOW_SHADE_KEYS if k in wp},
                    })

                space_data["superficies"].append(surface)

            floor_data["espacios"].append(space_data)
        floors.append(floor_data)

    return floors


# ===========================================================================
# 4. CONVERSION OF THE GEOMETRY INTO OPENSIMULA COMPONENTS
# ===========================================================================
#
# HULC -> OpenSimula angles:
#   - azimuth: see _azimuth_to_opensimula (fallback without space polygon).
#   - altitude (OpenSimula) vs tilt (HULC): in HULC TILT=90 is a vertical wall
#     and TILT=0 a horizontal surface. In OpenSimula "altitude" is 0 for a
#     vertical wall and 90 (facing up) or -90 for a horizontal one, so
#     altitude_os = 90 - tilt_hulc.
#
# HULC surface type -> OpenSimula surface_type:
#   EXTERIOR-WALL, ROOF        -> "EXTERIOR"
#   INTERIOR-WALL              -> "INTERIOR"
#   UNDERGROUND-WALL           -> "UNDERGROUND"


def _azimuth_to_opensimula(az_hulc):
    """HULC ORIENTATION azimuth to OpenSimula azimuth.

    Used as fallback when there is no space polygon to get the normal from.
    HULC measures the azimuth clockwise from North (North 0, East 90,
    South 180, West 270); OpenSimula from -Y (South) positive towards East
    (South 0, East 90, West -90, North 180): az_os = 180 - az_hulc, normalised
    to (-180, 180].

    Args:
        az_hulc (float): HULC azimuth (degrees).

    Returns:
        float: OpenSimula azimuth (degrees).
    """
    az = 180.0 - (az_hulc % 360.0)
    if az > 180.0:
        az -= 360.0
    elif az <= -180.0:
        az += 360.0
    return round(az, 4)


def _tilt_to_altitude(tilt_hulc):
    """HULC TILT to OpenSimula altitude (= 90 - tilt).

    Args:
        tilt_hulc (float | None): HULC TILT (degrees).

    Returns:
        float: OpenSimula altitude (degrees); 0.0 if tilt_hulc is None.
    """
    if tilt_hulc is None:
        return 0.0
    return round(90.0 - tilt_hulc, 4)


_SURFACE_TYPE = {
    "EXTERIOR-WALL": "EXTERIOR",
    "ROOF": "EXTERIOR",
    "INTERIOR-WALL": "INTERIOR",
    "UNDERGROUND-WALL": "UNDERGROUND",
}


def _cte_schedule_components():
    """Schedule components of a simplified CTE residential profile.

    FALLBACK: it only drives the loads of a space without its own SCHEDULE-PD
    in the .ctehexml. With complete HULC files it is never activated; it is
    kept so that an incomplete .ctehexml degrades gracefully instead of
    failing.

    Simplified but representative profiles:

    - Internal loads (0..1 factor on the density): higher in the
      evening/night, lower mid-morning.
    - Heating setpoint: 17 °C at night (0-7 h), 20 °C otherwise.
    - Cooling setpoint: 27 °C at night, 25 °C during the day.
    - Ventilation: 50 % at night, 100 % during the day (factor on the
      hygienic air changes of the Space_type).

    Times in seconds from midnight: 7 h = 25200 s, 15 h = 54000 s,
    23 h = 82800 s. These profiles approximate the CTE operational
    conditions; the exact hourly values are in the CTE document.

    Returns:
        list[dict]: Day_schedule, Week_schedule and Year_schedule components.
    """
    comps = []

    # --- Internal loads profile (0..1 factor) ---
    # Typical day: night and evening high (1.0), morning-midday low (0.5).
    comps.append({
        "type": "Day_schedule",
        "name": "dia_cargas",
        "time_steps": [25200, 28800, 28800],   # 7h + 8h + 8h, rest (1h) auto
        "values": [1.0, 0.5, 1.0, 0.5],         # 0-7:1, 7-15:0.5, 15-23:1, 23-24:0.5
        "interpolation": "STEP",
    })
    comps.append({
        "type": "Week_schedule",
        "name": "semana_cargas",
        "days_schedules": ["dia_cargas"],       # same profile every day
    })
    comps.append({
        "type": "Year_schedule",
        "name": "anual_cargas",
        "periods": [],                          # a single period all year
        "weeks_schedules": ["semana_cargas"],
    })

    # --- Heating setpoint (°C) ---
    comps.append({
        "type": "Day_schedule",
        "name": "dia_calef",
        "time_steps": [25200, 57600],           # 7h + 16h, rest (1h) auto
        "values": [17, 20, 17],                 # night 17, day 20, night 17
        "interpolation": "STEP",
    })
    comps.append({
        "type": "Week_schedule",
        "name": "semana_calef",
        "days_schedules": ["dia_calef"],
    })
    comps.append({
        "type": "Year_schedule",
        "name": "anual_calef",
        "periods": [],
        "weeks_schedules": ["semana_calef"],
    })

    # --- Cooling setpoint (°C) ---
    comps.append({
        "type": "Day_schedule",
        "name": "dia_refrig",
        "time_steps": [25200, 57600],           # 7h + 16h, rest (1h) auto
        "values": [27, 25, 27],                 # night 27, day 25, night 27
        "interpolation": "STEP",
    })
    comps.append({
        "type": "Week_schedule",
        "name": "semana_refrig",
        "days_schedules": ["dia_refrig"],
    })
    comps.append({
        "type": "Year_schedule",
        "name": "anual_refrig",
        "periods": [],
        "weeks_schedules": ["semana_refrig"],
    })

    # --- VENTILATION profile (0..1 factor on the hygienic flow) ---
    # The CTE does not apply a flat ventilation flow: it is modulated along
    # the day (higher with occupancy, reduced at night).
    comps.append({
        "type": "Day_schedule",
        "name": "dia_ventila",
        "time_steps": [25200, 57600],   # 7h (25200s) + 16h (57600s), rest auto
        "values": [0.5, 1.0, 0.5],       # night 50%, day 100%, night 50%
        "interpolation": "STEP",
    })
    comps.append({
        "type": "Week_schedule",
        "name": "semana_ventila",
        "days_schedules": ["dia_ventila"],
    })
    comps.append({
        "type": "Year_schedule",
        "name": "anual_ventila",
        "periods": [],
        "weeks_schedules": ["semana_ventila"],
    })

    return comps


def translate_schedules(roots, schedule_names):
    """Translates HULC (BDL) schedules into OpenSimula components.

    HULC and OpenSimula use the same three-level hierarchy::

        SCHEDULE-PD       -> Year_schedule    (seasonal periods)
        WEEK-SCHEDULE-PD  -> Week_schedule    (7 days, Monday to Sunday)
        DAY-SCHEDULE-PD   -> Day_schedule     (24 hourly values)

    Format details:

    - SCHEDULE-PD lists MONTH/DAY with the END date of each period and one
      WEEK-SCHEDULES per period. Year_schedule expects the cuts as "DD/MM"
      and one more week than periods, so the last cut (31/12, implicit) is
      dropped.
    - WEEK-SCHEDULE-PD is already ordered Monday..Sunday, as Week_schedule
      (indexed with date.weekday(), 0 = Monday).
    - DAY-SCHEDULE-PD gives 24 hourly values. Day_schedule requires
      len(time_steps) == len(values) - 1, hence 23 steps of 3600 s.

    The weeks and days needed by the requested schedules are emitted too.

    Args:
        roots (list[dict]): Root objects of the BDL tree.
        schedule_names (list[str]): SCHEDULE-PD names to translate (those
            referenced by the SPACE-CONDITIONS / SYSTEM-CONDITIONS).

    Returns:
        tuple[list[dict], dict]: Schedule components and the map
        {bdl_name: opensimula_name} of the year schedules.
    """
    days = {o["nombre"]: o for o in _find_objects(roots, "DAY-SCHEDULE-PD")}
    weeks = {o["nombre"]: o for o in _find_objects(roots, "WEEK-SCHEDULE-PD")}
    years = {o["nombre"]: o for o in _find_objects(roots, "SCHEDULE-PD")}

    components = []
    done = set()
    schedule_map = {}

    def slug(name, prefix):
        # Safe names for OpenSimula (no spaces or odd characters).
        clean = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
        return f"{prefix}_{clean}"

    def emit_day(name):
        key = ("dia", name)
        if key in done:
            return slug(name, "dia")
        obj = days.get(name)
        if obj is None:
            return None
        vals = obj["props"].get("VALUES", [])
        vals = [vals] if not isinstance(vals, list) else list(vals)
        if not vals:
            return None
        components.append({
            "type": "Day_schedule",
            "name": slug(name, "dia"),
            # 24 hourly values -> 23 one-hour steps (len(values) - 1).
            "time_steps": [3600] * (len(vals) - 1),
            "values": [float(v) for v in vals],
            "interpolation": "STEP",
        })
        done.add(key)
        return slug(name, "dia")

    def emit_week(name):
        key = ("sem", name)
        if key in done:
            return slug(name, "sem")
        obj = weeks.get(name)
        if obj is None:
            return None
        ds = obj["props"].get("DAY-SCHEDULES", [])
        ds = [ds] if not isinstance(ds, list) else list(ds)
        day_names = [emit_day(d) for d in ds]
        day_names = [d for d in day_names if d]
        if not day_names:
            return None
        # Week_schedule accepts exactly 1 or 7 days.
        if len(day_names) not in (1, 7):
            day_names = (day_names + [day_names[-1]] * 7)[:7]
        components.append({
            "type": "Week_schedule",
            "name": slug(name, "sem"),
            "days_schedules": day_names,
        })
        done.add(key)
        return slug(name, "sem")

    for name in schedule_names:
        obj = years.get(name)
        if obj is None:
            continue
        ws = obj["props"].get("WEEK-SCHEDULES", [])
        ws = [ws] if not isinstance(ws, list) else list(ws)
        months = obj["props"].get("MONTH", [])
        month_days = obj["props"].get("DAY", [])
        months = [months] if not isinstance(months, list) else list(months)
        month_days = [month_days] if not isinstance(month_days, list) else list(month_days)

        week_names = [emit_week(w) for w in ws]
        week_names = [s for s in week_names if s]
        if not week_names:
            continue

        # HULC gives the END date of each period; the last one is 31/12 and is
        # dropped, because Year_schedule needs one more week than cuts.
        periods = []
        for month, day in list(zip(months, month_days))[:-1]:
            periods.append(f"{int(day):02d}/{int(month):02d}")
        # Consistency: number of weeks = number of periods + 1.
        if len(week_names) != len(periods) + 1:
            periods = periods[:max(0, len(week_names) - 1)]
            week_names = week_names[:len(periods) + 1]

        components.append({
            "type": "Year_schedule",
            "name": slug(name, "anual"),
            "periods": periods,
            "weeks_schedules": week_names,
        })
        schedule_map[name] = slug(name, "anual")

    return components, schedule_map


def extract_system_conditions(roots):
    """Extracts the HULC system conditions (SYSTEM-CONDITIONS objects).

    Each conditioned space refers to a SYSTEM-CONDITIONS defining::

        HEAT-TEMP-SCH    = "Horario-Calefaccion-t"   heating setpoint
        COOL-TEMP-SCH    = "Horario-Refrigeracion-t" cooling setpoint
        HEATING-SCHEDULE = "FUN_GESTORIA"            when the system runs
        COOLING-SCHEDULE = "FUN_GESTORIA"
        SEASON-SCH       = "SSHA"                    season (1=winter, 0=summer)
        OUTSIDE-AIR-FLOW = 0                         outdoor air flow

    SEASON-SCH is the season switch: 1 when heating is available (winter) and
    0 when cooling is (summer). Without it, a system with both setpoints
    active all year heats to 20 °C in summer too and the space never reaches
    the 25 °C cooling setpoint: the cooling demand is almost zero.

    Args:
        roots (list[dict]): Root objects of the BDL tree.

    Returns:
        dict: {system_conditions_name: {"heat_temp_sch", "cool_temp_sch",
        "heating_schedule", "cooling_schedule", "season_sch",
        "outside_air_flow", "tipo"}}.
    """
    conds = {}
    for obj in _find_objects(roots, "SYSTEM-CONDITIONS"):
        p = obj["props"]
        try:
            oaf = float(p.get("OUTSIDE-AIR-FLOW", 0.0))
        except (TypeError, ValueError):
            oaf = 0.0
        conds[obj["nombre"]] = {
            "heat_temp_sch": p.get("HEAT-TEMP-SCH", ""),
            "cool_temp_sch": p.get("COOL-TEMP-SCH", ""),
            "heating_schedule": p.get("HEATING-SCHEDULE", ""),
            "cooling_schedule": p.get("COOLING-SCHEDULE", ""),
            "season_sch": p.get("SEASON-SCH", ""),
            "outside_air_flow": oaf,
            "tipo": p.get("TYPE", ""),
        }
    return conds


def extract_system_conditions_by_space(roots):
    """Map of each space to the SYSTEM-CONDITIONS it refers to.

    Args:
        roots (list[dict]): Root objects of the BDL tree.

    Returns:
        dict: {space_name: system_conditions_name}.
    """
    space_map = {}
    for obj in _find_objects(roots, "SPACE"):
        sc = obj["props"].get("SYSTEM-CONDITIONS")
        if sc:
            space_map[obj["nombre"]] = sc
    return space_map


def extract_space_conditions(roots):
    """Extracts the real internal loads declared in the .ctehexml.

    HULC defines the operational conditions of each space in SPACE-CONDITIONS
    objects, referred by name from each SPACE::

        "P02_E01" = SPACE ... SPACE-CONDITIONS = "GESTORIA_1"

        "GESTORIA_1" = SPACE-CONDITIONS
            AREA/PERSON       = 10        (m²/person -> 0.1 people/m²)
            PEOPLE-HG-SENS    = 74.2      (sensible W per person)
            PEOPLE-HG-LAT     = 45.42     (latent W per person)
            LIGHTING-W/AREA   = 7.4       (lighting W/m²)
            EQUIPMENT-W/AREA  = 4.5       (equipment W/m²)
            AIR-CHANGES/HR    = 1         (infiltration air changes per hour)
            ...

    Unhabitable spaces usually point to conditions with everything at 0
    (e.g. "NIVEL_ESTANQUEIDAD_1"), which translates by itself.

    Args:
        roots (list[dict]): Root objects of the BDL tree.

    Returns:
        dict: {conditions_name: {parameters already converted to OpenSimula}}.
    """
    conds = {}
    for obj in _find_objects(roots, "SPACE-CONDITIONS"):
        p = obj["props"]

        def num(key, default=0.0):
            v = p.get(key)
            if v is None:
                return default
            try:
                return float(v)
            except (TypeError, ValueError):
                return default

        area_per_person = num("AREA/PERSON", 0.0)
        # HULC gives m²/person; OpenSimula wants people/m².
        people_density = (1.0 / area_per_person) if area_per_person > 0 else 0.0

        conds[obj["nombre"]] = {
            "people_density": round(people_density, 4),
            "people_sensible": num("PEOPLE-HG-SENS", 70.0),
            "people_latent": num("PEOPLE-HG-LAT", 35.0),
            "light_density": num("LIGHTING-W/AREA", 0.0),
            "other_gains_density": num("EQUIPMENT-W/AREA", 0.0),
            # Radiant fraction: HULC gives the CONVECTIVE fraction in *-SPLIT-CR.
            "people_radiant_fraction": round(1.0 - num("PEOPLE-SPLIT-CR", 0.4), 4),
            "other_gains_radiant_fraction": round(
                1.0 - num("EQUIPMENT-SPLIT-CR", 0.5), 4),
            # LIGHTING-SPLIT-CR: CONVECTIVE fraction of lighting ->
            # light_radiant_fraction = 1 - that (instead of the OpenSimula
            # default 0.6).
            "light_radiant_fraction": round(1.0 - num("LIGHTING-SPLIT-CR", 0.4), 4),
            # EQUIP-SENSIBLE / EQUIP-LATENT: sensible/latent split of the
            # equipment load, in PERCENT adding up to 100 (e.g. 90/10).
            # other_gains_density already holds the total (EQUIPMENT-W/AREA);
            # other_gains_latent_fraction is the latent fraction of THAT total.
            "other_gains_latent_fraction": round(
                num("EQUIP-LATENT", 0.0)
                / max(num("EQUIP-SENSIBLE", 100.0) + num("EQUIP-LATENT", 0.0), 1e-9),
                4) if ("EQUIP-LATENT" in p or "EQUIP-SENSIBLE" in p) else 0.0,
            # Infiltration: AIR-CHANGES/HR (air changes per hour) is preferred,
            # it is directly what OpenSimula needs. Otherwise INF-FLOW/AREA
            # (flow per area, another HULC method, common in unhabitable
            # spaces such as crawl spaces: INF-METHOD=AIR-CHANGE with
            # INF-FLOW/AREA instead of AIR-CHANGES/HR). Without the volume of
            # the space a non-zero INF-FLOW/AREA cannot be converted
            # accurately, but 0 needs no conversion. If neither is present
            # there is NO real HULC value: tiene_air_changes=False tells the
            # caller that a default value will be used.
            "infiltration": (num("AIR-CHANGES/HR", 0.0) if "AIR-CHANGES/HR" in p
                              else 0.0),
            # INF-FLOW/AREA: HULC applies it as a ventilation flow (m³/h per m² of
            # floor) with the INF-SCHEDULE
            "inf_flow_area": num("INF-FLOW/AREA", 0.0) if "INF-FLOW/AREA" in p else 0.0,
            "tiene_air_changes": (
                "AIR-CHANGES/HR" in p
                or ("INF-FLOW/AREA" in p and num("INF-FLOW/AREA", None) == 0.0)
            ),
            # Furniture mass (thermal inertia). HULC gives FURN-WEIGHT in kg/m²
            # of area COVERED by furniture, and FURN-FRACTION is the fraction
            # of the floor covered. OpenSimula Space.furniture_weight is kg/m²
            # of TOTAL floor, so both are multiplied.
            "furn_weight": num("FURN-WEIGHT", 0.0),
            "furn_fraction": num("FURN-FRACTION", 0.0),
            # HULC infiltration method. With INF-METHOD = AIR-CHANGE,
            # AIR-CHANGES/HR is the flow applied as is; with INF-METHOD =
            # CRACK / CRACK-AIR-CHANGE that value is a REFERENCE at test
            # pressure (n50-like) that the HULC engine (DOE-2) reduces with
            # the crack model to the real mean infiltration (~0.1-0.4 ach in
            # standard dwellings). See geometry_to_components().
            "inf_method": p.get("INF-METHOD", ""),
            # Schedules HULC associates to each load (SCHEDULE-PD objects).
            "people_schedule": p.get("PEOPLE-SCHEDULE", ""),
            "lighting_schedule": p.get("LIGHTING-SCHEDULE", ""),
            "equip_schedule": p.get("EQUIP-SCHEDULE", ""),
            "inf_schedule": p.get("INF-SCHEDULE", ""),
        }
    return conds


def _space_type_name(cond_name):
    """Name of the OpenSimula Space_type for some HULC space conditions.

    Args:
        cond_name (str): Name of the SPACE-CONDITIONS object.

    Returns:
        str: Space_type name.
    """
    return f"Uso_{cond_name}"


def _fix_slab_spaces_order(components):
    """Reorders the "spaces" list of horizontal INTERIOR slabs.

    OpenSimula assigns the "side" of each space by its POSITION in "spaces":
    spaces[0] -> side 0 (the face the exterior normal, given by "altitude",
    points to) and spaces[1] -> side 1 (the opposite face).
    Surface.orientation_angle("altitude", side) returns +altitude for side=0
    and -altitude for side=1, and Space._create_dist_vectors takes as FLOOR
    of a space the surface whose orientation_angle, seen from that space, is
    +90. Hence, for a horizontal slab between two floors::

        altitude = -90 (face 0 DOWNWARDS) -> spaces = [below, above]
        altitude = +90 (face 0 UPWARDS)   -> spaces = [above, below]

    so the space for which the slab is its FLOOR always sees +90 and its
    floor_area is detected. Otherwise the direct solar radiation is not
    concentrated on the floor but spread over the whole envelope.

    Which space is above is deduced from the GEOMETRY: the floor level of each
    space is estimated as the minimum Z of its surfaces, and the space whose
    floor is at the level of the slab is the upper one. The list is modified
    in place.

    Args:
        components (list[dict]): OpenSimula components.
    """
    floor_z = {}
    for c in components:
        if c.get("type") != "Building_surface":
            continue
        ref = c.get("ref_point")
        if not ref:
            continue
        z = ref[2]
        spaces = c.get("spaces")
        spaces = spaces if isinstance(spaces, list) else [spaces]
        for e in spaces:
            if e is None:
                continue
            floor_z[e] = min(floor_z.get(e, float("inf")), z)

    for c in components:
        if (c.get("type") != "Building_surface"
                or c.get("surface_type") != "INTERIOR"):
            continue
        alt = c.get("altitude")
        if alt not in (90.0, -90.0):
            continue                      # horizontal slabs only
        sp = c.get("spaces")
        if not isinstance(sp, list) or len(sp) != 2 or sp[0] == sp[1]:
            continue                      # adiabatic party walls: not applicable
        ref = c.get("ref_point")
        if not ref:
            continue
        slab_z = ref[2]
        a, b = sp
        if a not in floor_z or b not in floor_z:
            continue
        # The space whose FLOOR is at the level of the slab is the upper one.
        if abs(floor_z[a] - slab_z) <= abs(floor_z[b] - slab_z):
            above, below = a, b
        else:
            above, below = b, a
        c["spaces"] = [below, above] if alt == -90.0 else [above, below]


def _ceiling_thickness(space, floors, thicknesses):
    """Thickness (m) of the ceiling of a space, to get its net height as HULC.

    Its own horizontal surfaces on top (LOCATION = TOP or TILT 0), the interior
    ones (slabs) before the roofs; without them, the floors of other spaces whose
    NEXT-TO is this one. The thinnest of them; 0 if none is known.
    """
    if not thicknesses:
        return 0.0
    interior, roofs = [], []
    for s in space["superficies"]:
        top = s.get("location") == "TOP" or (
            s.get("localizacion") == "explicita" and s.get("tilt") is not None and s["tilt"] < 30)
        e = thicknesses.get(s.get("construccion", ""))
        if top and e:
            (interior if s["tipo_hulc"] == "INTERIOR-WALL" else roofs).append(e)
    if interior or roofs:
        return min(interior or roofs)
    above = []
    for floor in floors:
        for other in floor["espacios"]:
            for s in other["superficies"]:
                bottom = s.get("location") == "BOTTOM" or (
                    s.get("localizacion") == "explicita" and s.get("tilt") is not None
                    and s["tilt"] > 150)
                e = thicknesses.get(s.get("construccion", ""))
                if bottom and e and s.get("vecino") == space["nombre"]:
                    above.append(e)
    return min(above) if above else 0.0


def geometry_to_components(floors, building_name="Edificio",
                           include_hvac=False,
                           heating_setpoint="20", cooling_setpoint="25",
                           infiltration=None, internal_load_W_m2=4.4,
                           ventilation_ach=None,
                           supply_flow_m3h=None, inf_flow=None,
                           pct_air_changes=None,
                           n50_measured=None, heat_recovery=0.0,
                           use_cte_schedules=False,
                           flatten_roof=False,
                           vertical_underground_walls=True,
                           space_conditions=None,
                           schedule_map=None,
                           schedule_components=None,
                           system_conditions=None,
                           system_conditions_by_space=None,
                           include_unconditioned=False,
                           construction_thicknesses=None,
                           seasons=True,
                           cte_infiltration=None):
    """Translates the intermediate geometry structure into OpenSimula components.

    Produces a Building, the Space_type and Space components, the
    Building_surface components (with their Opening components at the end),
    optionally an HVAC_perfect_system per conditioned space and the schedule
    components.

    Infiltration and ventilation (air changes per hour): if left as None
    (default) they are derived from the .ctehexml data passed by the caller,
    reproducing the breakdown of the HULC HE-1 report:

    - ventilation = INF-FLOW weighted by PERCENTAGE-AIR-CHANGES over the
      volume, i.e. (p0*|INF-FLOW[0]| + p1*|INF-FLOW[1]|) / (p0+p1) / V, with
      (p0, p1) = pct_air_changes (hours/day at base and peak flow). Without
      INF-FLOW, supply_flow_m3h / V is used.
    - infiltration = n50_measured/20 if there is an airtightness test;
      otherwise the AIR-CHANGES/HR declared by the SPACE-CONDITIONS with
      INF-METHOD=CRACK is the n50 reference, so infiltration =
      AIR-CHANGES/HR / 20; otherwise 0.33 ach with a warning. Passing a number
      forces that value.

    This only affects the Space_type with INF-METHOD = CRACK (those HULC does
    not apply literally); for AIR-CHANGE / CRACK-AIR-CHANGE the AIR-CHANGES/HR
    of the file is used as is.

    Ref_point of implicit walls: for walls with explicit coordinates the HULC
    X, Y, Z is used; for implicit walls, the first vertex of the polygon side
    at the Z of the floor.

    Args:
        floors (list[dict]): Intermediate geometry (extract_geometry).
        building_name (str): Name of the Building component.
        include_hvac (bool): Add an HVAC_perfect_system to each conditioned
            space.
        heating_setpoint (str): Heating setpoint when there is no HULC
            schedule.
        cooling_setpoint (str): Cooling setpoint when there is no HULC
            schedule.
        infiltration (float | None): Forced infiltration (ach) for the CRACK
            Space_type and the generic fallback.
        internal_load_W_m2 (float): Internal load density (lighting + other)
            of the generic fallback Space_type.
        ventilation_ach (float | None): Forced ventilation (ach).
        supply_flow_m3h (float | None): Supply air flow (m³/h), used when
            there is no INF-FLOW.
        inf_flow (float | list[float] | None): BUILD-PARAMETERS.INF-FLOW (m³/h).
        pct_air_changes (list[float] | None):
            BUILD-PARAMETERS.PERCENTAGE-AIR-CHANGES (hours/day of each flow).
        n50_measured (float | None): Measured n50 (ach at 50 Pa).
        heat_recovery (float): Ventilation heat recovery effectiveness
            (SYSTEM-CONDITIONS.RECOV-EFF), limited to 0..0.95.
        use_cte_schedules (bool): Use the generic CTE profile when there are
            no HULC schedules (adds its schedule components at the start).
        flatten_roof (bool): DIAGNOSTIC ONLY, it falsifies the geometry:
            replaces the explicit roofs of each space by one flat roof at the
            eave level. Never use it in a normal conversion.
        vertical_underground_walls (bool): Keep vertical UNDERGROUND-WALL as
            UNDERGROUND (True, faithful to HULC) or turn them into EXTERIOR
            (False, diagnostic only).
        space_conditions (dict | None): extract_space_conditions output.
        schedule_map (dict | None): Map of HULC schedules to OpenSimula year
            schedules (translate_schedules).
        schedule_components (list[dict] | None): Schedule components
            (translate_schedules), added after the Building.
        system_conditions (dict | None): extract_system_conditions output.
        system_conditions_by_space (dict | None):
            extract_system_conditions_by_space output.
        include_unconditioned (bool): DIAGNOSTIC: also give a system to the
            UNCONDITIONED spaces.
        construction_thicknesses (dict | None): {construction: total
            thickness}, used to find the thickness of the buried perimeter
            wall of each space.
        seasons (bool): Heating only in the heating season and cooling only out of
            it (SEASON-SCH of the system conditions), as HULC in residential
            buildings; tertiary buildings have both all the year.
        cte_infiltration (dict | None): Infiltration of the habitable spaces as
            HULC computes it (see infiltration.py), with the keys ``altitude`` (m),
            ``permeability`` (m³/h·m² at 100 Pa), ``residential`` (bool) and
            ``extraction`` (residential ventilation, m³/h). None keeps the air
            changes derived from the SPACE-CONDITIONS.

    Returns:
        list[dict]: OpenSimula components.
    """
    components = []

    # --- Building ---
    components.append({
        "type": "Building",
        "name": building_name,
        "azimuth": 0,
        "ref_point": [0, 0, 0],
    })

    # --- Real HULC schedules ---
    # If the SCHEDULE-PD of the .ctehexml have been translated, they are added
    # here so that the Space_type can refer to them.
    if schedule_components:
        components.extend(schedule_components)

    # --- Volume per SPACE-CONDITIONS (to go from m3/h to ach) ---
    # Each SPACE-CONDITIONS applies to a set of spaces; the HULC
    # infiltration/ventilation flow in m3/h is spread over the volume of THOSE
    # spaces. Same formula (polygon area x height) as each Space later.
    _vol_by_cond = {}
    _vol_total = 0.0
    for _fl in floors:
        for _e in _fl["espacios"]:
            _v = (_polygon_area(_e["poligono"]) if _e["poligono"] else 1.0) * _e["altura"]
            _vol_total += _v
            _c = _e.get("space_conditions", "")
            _vol_by_cond[_c] = _vol_by_cond.get(_c, 0.0) + _v

    # Effective ventilation flow (m3/h): INF-FLOW weighted by
    # PERCENTAGE-AIR-CHANGES (hours/day at base and peak flow). With
    # INF-FLOW = (-129.6, -309.6) and (23, 1) it gives
    # (23*129.6 + 1*309.6)/24 = 137.1 m3/h, which divided by the habitable
    # volume reproduces EXACTLY the "Ventilación en renovaciones/hora" of the
    # HULC HE-1 report.
    _vent_m3h = None
    if inf_flow:
        _if = [abs(float(x)) for x in (inf_flow if isinstance(inf_flow, (list, tuple)) else [inf_flow])]
        _p = [float(x) for x in (pct_air_changes or [])] or [1.0] * len(_if)
        _p = (_p + [0.0] * len(_if))[:len(_if)]
        _sp = sum(_p) or 1.0
        _vent_m3h = sum(w * q for w, q in zip(_p, _if)) / _sp
    elif supply_flow_m3h:
        _vent_m3h = float(supply_flow_m3h)

    def _resolve_inf_vent(cond_name, ac_ref=None):
        """(infiltration, ventilation, origin) in ach for a SPACE-CONDITIONS.

        Uses the values forced by the caller if any; otherwise derives them
        from the .ctehexml reproducing the HE-1 breakdown. ac_ref is the
        AIR-CHANGES/HR declared by that SPACE-CONDITIONS (the n50 reference
        when INF-METHOD = CRACK).
        """
        V = _vol_by_cond.get(cond_name) or _vol_total or 1.0
        if ventilation_ach is not None:
            vent = float(ventilation_ach)
        elif _vent_m3h is not None:
            # The heat recovery (SYSTEM-CONDITIONS.RECOV-EFF) reduces the
            # sensible load of the ventilation air; infiltration does not go
            # through it.
            eta = max(0.0, min(float(heat_recovery or 0.0), 0.95))
            vent = round(_vent_m3h / V * (1.0 - eta), 4)
        else:
            vent = 0.0
        if infiltration is not None:
            inf = float(infiltration)
            origin = "valor forzado por el llamante"
        elif n50_measured and float(n50_measured) > 0:
            inf = round(float(n50_measured) / 20.0, 4)
            origin = f"n50 medido {n50_measured} / 20"
        elif ac_ref and float(ac_ref) > 0:
            inf = round(float(ac_ref) / 20.0, 4)
            origin = f"AIR-CHANGES/HR {ac_ref} / 20 (referencia n50 de INF-METHOD=CRACK)"
        else:
            inf = 0.33
            origin = ("0,33 ren/h (referencia CTE; sin ensayo ni AIR-CHANGES/HR: "
                      "confirmar con el informe HE-1 de HULC)")
        return inf, vent, origin

    # --- Space_type: internal loads ---
    # Each OpenSimula Space needs a Space_type defining its internal loads
    # (occupancy, lighting, equipment, infiltration). HULC brings them in the
    # .ctehexml: each SPACE refers to a SPACE-CONDITIONS object with the real
    # values; one Space_type is generated for each.
    #
    # FALLBACK (hardly ever used with real data): if the .ctehexml has no
    # SPACE-CONDITIONS, a generic Space_type driven by these parameters is
    # used:
    #  - infiltration: air changes per hour. NOT n50 (permeability at 50 Pa);
    #    the mean infiltration is estimated as n50/20.
    #  - ventilation_ach: hygienic ventilation (HS3) added as a loss.
    #  - internal_load_W_m2: internal load density (lighting + other), split
    #    between light_density and other_gains_density.
    space_type_name = "Tipo_residencial_generico"   # fallback
    half_load = round(internal_load_W_m2 / 2.0, 3)

    generated_space_types = {}     # conditions name -> Space_type name
    # Space_type of each conditions and its schedule variables, to make the variants
    # of a space (ventilation per m² of floor, lighting power of the space)
    type_factors = {}
    if space_conditions:
        for cond_name, c in space_conditions.items():
            st_name = _space_type_name(cond_name)
            # Infiltration. HULC declares AIR-CHANGES/HR along with INF-METHOD:
            #   - INF-METHOD = AIR-CHANGE       -> AIR-CHANGES/HR is the flow
            #     applied as is (the file value is used).
            #   - INF-METHOD = CRACK-AIR-CHANGE -> hybrid: cracks + an
            #     air-change flow. The file value is kept, but HULC modulates
            #     it by wind/stack and the annual effective value is usually
            #     lower (~0.6 instead of 1.0).
            #   - INF-METHOD = CRACK            -> AIR-CHANGES/HR is ONLY a
            #     reference at test pressure (n50-like) that the HULC engine
            #     reduces with the crack model. Taking it literally is a
            #     serious error (a dwelling with AIR-CHANGES/HR = 4 would be
            #     simulated at 4 ach). The infiltration + ventilation derived
            #     from <valorImpulsionAire>/INF-FLOW/n50 (or forced by the
            #     caller) are used instead -> _resolve_inf_vent().
            inf_method = str(c.get("inf_method", "")).upper().replace(" ", "")
            crack_reference = (inf_method == "CRACK")
            _ac_ref = c.get("infiltration") if c.get("tiene_air_changes") else None
            if c.get("tiene_air_changes") and not crack_reference:
                infil = c["infiltration"]
            elif crack_reference:
                inf_r, vent_r, origin_r = _resolve_inf_vent(cond_name, _ac_ref)
                infil = round(inf_r + vent_r, 4)
                if c.get("tiene_air_changes") and cte_infiltration is None:
                    _rec = (f" (with heat recovery η={float(heat_recovery):.2f})"
                            if heat_recovery else "")
                    print(f"HULC import, {cond_name}: INF-METHOD=CRACK, AIR-CHANGES/HR="
                          f"{c['infiltration']} is a reference (test pressure), not applied "
                          f"as such: infiltration {inf_r} ach [{origin_r}] + ventilation "
                          f"{vent_r} ach{_rec} = {infil} ach.")
            else:
                inf_r, _vent_r, _origin_r = _resolve_inf_vent(cond_name, _ac_ref)
                infil = inf_r
            comp_st = {
                "type": "Space_type",
                "name": st_name,
                "people_sensible": c["people_sensible"],
                "people_latent": c["people_latent"],
                "people_radiant_fraction": c["people_radiant_fraction"],
                "other_gains_radiant_fraction": c["other_gains_radiant_fraction"],
                "light_radiant_fraction": c["light_radiant_fraction"],
                "other_gains_latent_fraction": c["other_gains_latent_fraction"],
            }
            # REAL HULC schedules, one per load (occupancy, lighting,
            # equipment and infiltration may have different profiles).
            h_occ = schedule_map.get(c.get("people_schedule", "")) if schedule_map else None
            h_lig = schedule_map.get(c.get("lighting_schedule", "")) if schedule_map else None
            h_equ = schedule_map.get(c.get("equip_schedule", "")) if schedule_map else None
            h_inf = schedule_map.get(c.get("inf_schedule", "")) if schedule_map else None

            if h_occ or h_lig or h_equ or h_inf:
                # Each load is modulated by ITS profile; loads without a
                # schedule stay constant.
                variables, used = [], {}
                for label, hname in (("o", h_occ), ("l", h_lig),
                                     ("e", h_equ), ("i", h_inf)):
                    if hname:
                        if hname not in used:
                            used[hname] = label
                            variables.append(f"{label} = {hname}.values")
                        else:
                            # Two loads share a profile: reuse the variable.
                            used[hname] = used[hname]
                f_occ = used.get(h_occ, "") if h_occ else ""
                f_lig = used.get(h_lig, "") if h_lig else ""
                f_equ = used.get(h_equ, "") if h_equ else ""
                f_inf = used.get(h_inf, "") if h_inf else ""
                comp_st["input_variables"] = variables
                comp_st["people_density"] = (
                    f"{c['people_density']}*{f_occ}" if f_occ else str(c["people_density"]))
                comp_st["light_density"] = (
                    f"{c['light_density']}*{f_lig}" if f_lig else str(c["light_density"]))
                comp_st["other_gains_density"] = (
                    f"{c['other_gains_density']}*{f_equ}" if f_equ else str(c["other_gains_density"]))
                comp_st["infiltration"] = (
                    f"{infil}*{f_inf}" if f_inf else str(infil))
            elif use_cte_schedules:
                # No HULC schedules: generic CTE profile.
                comp_st["input_variables"] = ["f = anual_cargas.values"]
                comp_st["people_density"] = f"{c['people_density']}*f"
                comp_st["light_density"] = f"{c['light_density']}*f"
                comp_st["other_gains_density"] = f"{c['other_gains_density']}*f"
                # infil already includes the resolved ventilation (for CRACK).
                comp_st["infiltration"] = str(infil)
            else:
                comp_st["people_density"] = str(c["people_density"])
                comp_st["light_density"] = str(c["light_density"])
                comp_st["other_gains_density"] = str(c["other_gains_density"])
                comp_st["infiltration"] = str(infil)
            components.append(comp_st)
            generated_space_types[cond_name] = st_name
            scheduled = bool(h_occ or h_lig or h_equ or h_inf)
            type_factors[cond_name] = {
                "base": comp_st,
                "ventilation": (c.get("inf_flow_area", 0.0)
                                if inf_method == "CRACK-AIR-CHANGE" else 0.0),
                "lighting": c["light_density"] > 0,
                "f_inf": f_inf if scheduled else "",
                "f_occ": f_occ if scheduled else "",
                "f_lig": f_lig if scheduled else "",
            }

    if not generated_space_types:
        # Fallback: a single generic Space_type for the whole building (only
        # if the .ctehexml has no SPACE-CONDITIONS).
        _inf_g, _vent_g, _origin_g = _resolve_inf_vent(None)
        _infil_g = round(_inf_g + _vent_g, 4)
        if use_cte_schedules:
            components.append({
                "type": "Space_type",
                "name": space_type_name,
                "input_variables": ["f = anual_cargas.values"],
                "people_density": "0.03*f",
                "light_density": f"{half_load}*f",
                "other_gains_density": f"{half_load}*f",
                "infiltration": str(_infil_g),
            })
        else:
            components.append({
                "type": "Space_type",
                "name": space_type_name,
                "people_density": "0.03",
                "light_density": str(half_load),
                "other_gains_density": str(half_load),
                "infiltration": str(_infil_g),
            })

    # --- Ground material for UNDERGROUND surfaces ---
    # Surfaces in contact with the ground need a ground_material; a generic
    # one with typical soil values is used.
    ground_name = "Terreno_generico"
    components.append({
        "type": "Material",
        "name": ground_name,
        "conductivity": 2.0,
        "density": 2050.0,
        "specific_heat": 1840.0,
    })

    # air data of the spaces for the infiltration of the building (cte_infiltration)
    space_air = {}
    opening_coefficients = {}
    openings = []  # added at the end, after the surfaces
    shades = []  # overhangs and fins of the windows (Solar_surface)
    type_variants = {}  # Space_types of the spaces (see type_factors)
    space_names = []  # list of (name, type) for the HVAC systems

    for floor in floors:
        floor_z = floor["z"]

        for sp in floor["espacios"]:
            polygon = sp["poligono"]

            # --- Space ---
            # floor_area and volume from the polygon and the height.
            area = _polygon_area(polygon) if polygon else 1.0
            height = sp["altura"]
            # Space_type: the one of the SPACE-CONDITIONS declared by this
            # space in the .ctehexml; the generic one if not extracted.
            sp_type = generated_space_types.get(sp.get("space_conditions", ""),
                                                space_type_name)
            # Variants of the Space_type for this space, as HULC:
            #  - ventilation per m² of floor (INF-FLOW/AREA, tertiary uses with
            #    INF-METHOD = CRACK-AIR-CHANGE): INF-FLOW/AREA × floor area, as air
            #    changes INF-FLOW/AREA / height over the volume of the space, with
            #    the INF-SCHEDULE and only when the space is occupied;
            #  - tertiary buildings: lighting with the installed power of the space
            #    (POWER, W/m²) instead of the one of its conditions.
            factors = type_factors.get(sp.get("space_conditions", ""))
            vent = ""
            if factors is not None and height > 0:
                base = factors["base"]
                changes, suffix = {}, ""
                q = factors["ventilation"]
                if q > 0:
                    # the flow is INF-FLOW/AREA × floor area (as in the results of
                    # HULC), over the volume of the space (area × height)
                    vent = f"{q / height:.6g}"
                    if factors["f_inf"]:
                        vent += f"*{factors['f_inf']}"
                    if factors["f_occ"]:
                        vent += f"*({factors['f_occ']}>0)"
                    changes["infiltration"] = f"{base['infiltration']} + {vent}"
                    # marker of the ventilation term (removed by the importer, that
                    # takes it out of the spaces served by real systems)
                    changes["_ventilation"] = vent
                    space_air[sp["nombre"]] = {"vent": vent}
                    suffix += f"_h{height:.4g}"
                power = sp.get("potencia_iluminacion")
                if not seasons and power is not None and factors["lighting"]:
                    changes["light_density"] = (f"{power:g}*{factors['f_lig']}"
                                                if factors["f_lig"] else f"{power:g}")
                    suffix += f"_L{power:g}"
                if changes:
                    variant = base["name"] + suffix
                    if variant not in type_variants:
                        type_variants[variant] = dict(base, name=variant, **changes)
                        components.append(type_variants[variant])
                    sp_type = variant
            comp_space = {
                "type": "Space",
                "name": sp["nombre"],
                "building": building_name,
                # The parameter is "spaces_type" (with S), as in the example
                # of the OpenSimula documentation.
                "spaces_type": sp_type,
                "floor_area": round(area, 4),
                "volume": round(area * height, 4),
            }
            if sp.get("multiplicador", 1) != 1:
                comp_space["multiplier"] = sp["multiplicador"]
            # Real HULC furniture_weight, if there are SPACE-CONDITIONS for this
            # space: FURN-WEIGHT (kg/m² of furniture) x FURN-FRACTION (fraction
            # of the floor covered) = kg/m² of TOTAL floor, as
            # Space.furniture_weight requires. Otherwise the OpenSimula default
            # (10 kg/m²) is kept.
            sp_cond = (space_conditions or {}).get(sp.get("space_conditions", ""))
            if sp_cond is not None:
                furniture_mass = sp_cond.get("furn_weight", 0.0) * sp_cond.get("furn_fraction", 0.0)
                if furniture_mass > 0:
                    comp_space["furniture_weight"] = round(furniture_mass, 4)
            components.append(comp_space)
            space_names.append((sp["nombre"], sp.get("tipo", "")))
            if sp.get("tipo", "") in ("CONDITIONED", "UNCONDITIONED") and height > 0:
                net_height = height - _ceiling_thickness(sp, floors, construction_thicknesses)
                space_air.setdefault(sp["nombre"], {"vent": ""}).update({
                    "net_ratio": net_height / height if net_height > 0 else 1.0,
                    "net_volume": area * (net_height if net_height > 0 else height),
                    "multiplier": sp.get("multiplicador", 1),
                    "conditioned": sp.get("tipo", "") == "CONDITIONED",
                    "f_occ": factors["f_occ"] if factors else "",
                    "f_inf": factors["f_inf"] if factors else "",
                })

            # Roof flattening control: a roof with several pitches is SEVERAL
            # ROOF surfaces (one per pitch). When flattening, all of them
            # collapse into ONE flat roof; this flag avoids a duplicated roof
            # per pitch (stacking roofs over the same space).
            flat_roof_emitted = False

            # REAL thickness of the buried perimeter wall of this space (for
            # exterior_perimeter_wall_thickness of its UNDERGROUND slab),
            # searched among the space's own UNDERGROUND-WALL surfaces adding
            # the thicknesses of their construction ('construction_thicknesses').
            # Otherwise the OpenSimula default (0.3 m) is used.
            buried_wall_thickness = None
            if construction_thicknesses:
                for s_probe in sp["superficies"]:
                    probe_type = _SURFACE_TYPE.get(s_probe["tipo_hulc"], "EXTERIOR")
                    probe_tilt = s_probe.get("tilt", None)
                    probe_is_horizontal = (probe_tilt is not None
                                           and (probe_tilt < 30 or probe_tilt > 150))
                    if (probe_type == "UNDERGROUND" and not probe_is_horizontal
                            and s_probe.get("construccion")):
                        e = construction_thicknesses.get(s_probe["construccion"])
                        if e:
                            buried_wall_thickness = e
                            break

            # --- Building_surface for each wall ---
            for s in sp["superficies"]:
                surface_type = _SURFACE_TYPE.get(s["tipo_hulc"], "EXTERIOR")

                # BURIED VERTICAL WALLS (e.g. the low walls of a crawl space).
                # HULC declares them as UNDERGROUND-WALL (LOCATION = SPACE-Vn,
                # construction "MURO CAMARA SANITARIA" / "MURO CON TERRENO"),
                # i.e. in contact with the ground.
                #
                # vertical_underground_walls = True (default): the HULC
                # classification is kept and they go as UNDERGROUND (OpenSimula
                # applies ISO 13370, meant for horizontal slabs: not perfect
                # physics for a vertical wall, but it keeps the ground contact).
                # It is the most faithful option and the one validated as
                # closest to HULC on the ATECYR building.
                #
                # = False: DIAGNOSTIC ONLY. Turns those walls into EXTERIOR
                # (adding sun and outdoor air HULC never applies to them).
                # Horizontal slabs go as UNDERGROUND in both cases.
                if surface_type == "UNDERGROUND" and not vertical_underground_walls:
                    tilt = s.get("tilt", None)
                    is_horizontal = (tilt is not None and (tilt < 30 or tilt > 150))
                    if not is_horizontal:
                        surface_type = "EXTERIOR"

                comp = {
                    "type": "Building_surface",
                    "name": s["nombre"],
                    "surface_type": surface_type,
                }
                # "spaces" is ALWAYS a list (component list), also for
                # EXTERIOR/UNDERGROUND. For INTERIOR/VIRTUAL the list has two
                # elements [side0, side1].
                if surface_type in ("INTERIOR", "VIRTUAL"):
                    if s.get("vecino"):
                        # Normal partition between two spaces of the model.
                        comp["spaces"] = [sp["nombre"], s["vecino"]]
                    else:
                        # HULC INTERIOR-WALL with empty NEXT-TO: a party wall
                        # with another building or a wall to a non-habitable
                        # space that is not modelled (its construction may
                        # carry a "REST TERM NH CORREGIDA" layer, which HULC
                        # only uses for the U checks). HULC simulates all of
                        # them as ADIABATIC: checked with small test cases
                        # (a box with one wall without NEXT-TO) and the hourly
                        # balances of example IV of the DB-HE 2019 guide,
                        # which close with no term for these walls.
                        #
                        # OpenSimula requires two spaces for an INTERIOR
                        # surface, so the space is paired with itself ->
                        # spaces = [sp, sp]: both sides at the same
                        # temperature, no net heat flow.
                        comp["spaces"] = [sp["nombre"], sp["nombre"]]
                    # interior convective coefficient on both sides (as HULC, hci =
                    # 2 W/m²K); the default of side 0 is the exterior one
                    comp["h_cv"] = [2, 2]
                else:
                    comp["spaces"] = [sp["nombre"]]
                if s.get("construccion"):
                    comp["construction"] = s["construccion"]
                # Buried surfaces need the ground material. Moreover,
                # OpenSimula MODIFIES the construction of each underground
                # surface (adds a ground layer); if several surfaces shared the
                # same construction, that modification would break them. So
                # each underground surface uses its OWN COPY of its
                # construction, with a unique name. The copy is created by the
                # main importer function (which has the constructions).
                if surface_type == "UNDERGROUND":
                    comp["ground_material"] = ground_name
                    if s.get("construccion"):
                        copy_name = f"{s['construccion']}__{s['nombre']}"
                        comp["construction"] = copy_name
                    # ISO 13370 slab parameters, explicit (even with default
                    # values) so the buried construction is initialised
                    # correctly.
                    comp["exterior_perimeter_fraction"] = 1.0
                    # REVERTED: using the real thickness of the perimeter wall
                    # (0.205 m instead of the 0.3 m default) raises a
                    # ValueError inside OpenSimula (Construction._B_roots_ /
                    # _H_Matrix_Layer_: math.sqrt(tau*s) gets a negative value
                    # by numerical precision, -6.74e-19) when building the
                    # transfer function of the UNDERGROUND construction. It is
                    # an edge case of OpenSimula itself, not of the data (0.205
                    # is a perfectly normal input). Until it is investigated
                    # (or fixed in OpenSimula) the OpenSimula default (0.3 m)
                    # is used.
                    comp["exterior_perimeter_wall_thickness"] = 0.3
                    comp["groundwater_depth"] = 0.0

                # --- Roof flattening (DIAGNOSTIC ONLY, it falsifies the
                # geometry; see docstring) ---
                # With flatten_roof=True all the explicit ROOF surfaces of the
                # space (flat or pitched) are merged into a single horizontal
                # roof at the eave level, with the real shape of the space
                # polygon. Already flat roofs are included too: otherwise they
                # would overlap the flattened roof (two roof layers over the
                # same area), breaking the radiant closure of the space and
                # causing Shapely errors in the shading calculation.
                is_pitched_roof = (
                    s["tipo_hulc"] == "ROOF"
                    and s["localizacion"] == "explicita"
                )
                if flatten_roof and is_pitched_roof and polygon:
                    # If the flat roof of this space was already generated
                    # (first pitch), the other pitches are DISCARDED.
                    if flat_roof_emitted:
                        continue
                    clean_polygon = _remove_collinear_vertices(polygon)
                    xs = [v[0] for v in polygon]
                    ys = [v[1] for v in polygon]
                    xmin, xmax = min(xs), max(xs)
                    ymin, ymax = min(ys), max(ys)
                    # Level of the flat roof: the eave (local z + floor z),
                    # base of the pitches; it flattens the ridge down to it.
                    roof_z = round(s["z"] + floor_z, 4)
                    comp["azimuth"] = 0.0
                    # Horizontal ROOF: its EXTERIOR NORMAL faces UP, so
                    # altitude = +90 (OpenSimula convention, checked with
                    # ASHRAE case 200: roof_wall -> altitude=90).
                    comp["altitude"] = 90.0
                    # Real polygon: RECTANGLE only if the space is already
                    # rectangular, POLYGON otherwise. With the bounding
                    # rectangle an L-shaped space would get a roof ~20-25 %
                    # larger than the real floor.
                    is_rectangle = len(clean_polygon) == 4
                    if is_rectangle:
                        is_rectangle = all(
                            (abs(v[0] - xmin) < 1e-6 or abs(v[0] - xmax) < 1e-6)
                            and (abs(v[1] - ymin) < 1e-6 or abs(v[1] - ymax) < 1e-6)
                            for v in clean_polygon)
                    if is_rectangle:
                        comp["shape"] = "RECTANGLE"
                        comp["ref_point"] = [round(xmin, 4), round(ymin, 4), roof_z]
                        comp["width"] = round(xmax - xmin, 4)
                        comp["height"] = round(ymax - ymin, 4)
                    else:
                        comp["shape"] = "POLYGON"
                        # Same convention as the general ROOF case: origin at
                        # (xmin, ymin), Y axis not reversed (normal upwards,
                        # same winding as the polygon). The polygon without
                        # redundant collinear vertices avoids Shapely errors.
                        comp["ref_point"] = [round(xmin, 4), round(ymin, 4), roof_z]
                        comp["x_polygon"] = [round(v[0] - xmin, 4) for v in clean_polygon]
                        comp["y_polygon"] = [round(v[1] - ymin, 4) for v in clean_polygon]
                    components.append(comp)
                    flat_roof_emitted = True
                    # A roof has no openings; next wall.
                    continue

                if s["localizacion"] == "explicita":
                    # EXPLICIT surfaces (pitched roofs, walls and slabs HULC
                    # defines with their own local polygon + X,Y,Z + AZIMUTH +
                    # TILT). The HULC local polygon cannot be used directly as
                    # the OpenSimula polygon (different surface coordinate
                    # conventions -> pitches and slabs "flying" outside the
                    # building). Instead:
                    #   1) the 3D WORLD vertices are rebuilt with the HULC
                    #      convention (local Z + floor Z), and
                    #   2) they are expressed as an OpenSimula POLYGON surface
                    #      (azimuth, altitude, ref_point, x/y_polygon).
                    # Round trip checked with ~1e-2 m on walls and roofs.
                    poly_local = s.get("poligono_local", [])
                    z_world = s["z"] + floor_z
                    if poly_local:
                        az_os, alt_os, ref_pt, x_poly, y_poly = \
                            _explicit_surface_to_opensimula(
                                s["x"], s["y"], z_world,
                                s["azimuth"], s["tilt"], poly_local)
                        comp["shape"] = "POLYGON"
                        comp["ref_point"] = ref_pt
                        comp["azimuth"] = az_os
                        comp["altitude"] = alt_os
                        comp["x_polygon"] = x_poly
                        comp["y_polygon"] = y_poly
                    else:
                        # No local polygon: RECTANGLE with the direct
                        # conversion of angles (rare case).
                        comp["shape"] = "RECTANGLE"
                        comp["ref_point"] = [round(s["x"], 4),
                                             round(s["y"], 4),
                                             round(z_world, 4)]
                        comp["azimuth"] = _azimuth_to_opensimula(s["azimuth"])
                        comp["altitude"] = _tilt_to_altitude(s["tilt"])
                elif s["localizacion"] == "implicita" and "lado" in s:
                    p1, p2 = s["lado"]
                    comp["shape"] = "RECTANGLE"
                    # ref_point = first vertex of the side (p1), at the Z of the
                    # floor of the space. CONFIRMED against the explicit walls
                    # of the under-roof floor, where HULC gives X,Y directly:
                    # the ref_point always matches the FIRST vertex of the
                    # polygon side (p1). From p1, the X axis of the surface
                    # (width) runs along the side towards p2.
                    comp["ref_point"] = [round(p1[0], 4), round(p1[1], 4),
                                         round(floor_z, 4)]
                    comp["width"] = s["ancho_calc"]
                    comp["height"] = round(height, 4)
                    # azimuth_calc is already in the OpenSimula -180/180 range
                    # (from _side_azimuth), no conversion needed.
                    comp["azimuth"] = round(s["azimuth_calc"], 2)
                    comp["altitude"] = 0.0  # vertical wall
                else:
                    # Horizontal surfaces (floors and ceilings: BOTTOM/TOP).
                    #
                    # OpenSimula CONVENTION: "altitude" refers to the EXTERIOR
                    # NORMAL of the surface (Surface.py: "facing up: 90º,
                    # facing down: -90º").
                    #   - FLOOR (BOTTOM): exterior normal DOWNWARDS -> -90.
                    #   - CEILING (TOP):  exterior normal UPWARDS   -> +90.
                    # Checked with ASHRAE case 200 (BESTEST): floor_wall ->
                    # altitude=-90, roof_wall -> +90.
                    #
                    # Why NOT "the inner face": Space._create_surfaces_list
                    # gives side=1 to all the EXTERIOR/UNDERGROUND surfaces of
                    # a space, and Surface.orientation_angle("altitude",
                    # side=1) returns -altitude. Space._create_dist_vectors
                    # takes as FLOOR the surfaces whose orientation_angle is
                    # +90; for a floor with altitude=-90 that gives +90. With
                    # the opposite criterion (floor=+90) floor_area was 0 m²
                    # and the direct solar radiation was spread over the total
                    # area instead of the floor, inflating the demand.
                    if polygon:
                        clean_polygon = _remove_collinear_vertices(polygon)
                        xs = [v[0] for v in polygon]
                        ys = [v[1] for v in polygon]
                        xmin, xmax = min(xs), max(xs)
                        ymin, ymax = min(ys), max(ys)
                        loc = s.get("location", "")
                        is_floor = (loc == "BOTTOM")
                        # z of the surface: floor at the floor level; ceiling
                        # at the floor level + height of the space.
                        z_surf = floor_z if is_floor else floor_z + height
                        comp["azimuth"] = 0.0
                        if is_floor:
                            comp["altitude"] = -90.0   # exterior normal downwards
                            y_ref = ymax
                        else:
                            comp["altitude"] = 90.0    # exterior normal upwards
                            y_ref = ymin
                        comp["ref_point"] = [round(xmin, 4), round(y_ref, 4),
                                             round(z_surf, 4)]
                        # Floor/ceiling with the real shape of the space:
                        # RECTANGLE only if the polygon is a rectangle, POLYGON
                        # otherwise (the bounding rectangle of a non-rectangular
                        # space sticks out of the walls).
                        is_rectangle = len(clean_polygon) == 4
                        if is_rectangle:
                            # With 4 vertices, check it is really a rectangle
                            # (all x in {xmin, xmax} and all y in {ymin, ymax}).
                            is_rectangle = all(
                                (abs(v[0] - xmin) < 1e-6 or abs(v[0] - xmax) < 1e-6)
                                and (abs(v[1] - ymin) < 1e-6 or abs(v[1] - ymax) < 1e-6)
                                for v in clean_polygon)
                        if is_rectangle:
                            comp["shape"] = "RECTANGLE"
                            comp["width"] = round(xmax - xmin, 4)
                            comp["height"] = round(ymax - ymin, 4)
                        else:
                            comp["shape"] = "POLYGON"
                            # Same convention as the RECTANGLE above: origin at
                            # (xmin, y_ref); floor with the Y axis reversed
                            # (y_ref=ymax, growing towards -Y), ceiling not
                            # reversed (y_ref=ymin, growing towards +Y).
                            #
                            # WINDING: the ceiling only translates the polygon
                            # (y_polygon = v[1]-ymin) and keeps its winding
                            # (checked with ASHRAE 140). The floor reverses the
                            # Y axis (y_polygon = ymax-v[1]), and a reflection
                            # ALWAYS reverses the winding of a polygon; so the
                            # ORDER of the vertices is reversed too for the
                            # floor, the two reflections cancel and the final
                            # winding matches the ceiling's.
                            #
                            # The polygon without redundant collinear vertices
                            # is used: collinear points (corners of different
                            # walls along the same straight edge) do not change
                            # the shape but can make Shapely (used by
                            # OpenSimula for the shading) fail with
                            # "non-noded intersection" errors.
                            if is_floor:
                                ordered_polygon = list(reversed(clean_polygon))
                                comp["x_polygon"] = [round(v[0] - xmin, 4) for v in ordered_polygon]
                                comp["y_polygon"] = [round(ymax - v[1], 4) for v in ordered_polygon]
                            else:
                                comp["x_polygon"] = [round(v[0] - xmin, 4) for v in clean_polygon]
                                comp["y_polygon"] = [round(v[1] - ymin, 4) for v in clean_polygon]
                    else:
                        comp["shape"] = "RECTANGLE"
                        loc = s.get("location", "")
                        # Exterior normal: floor (BOTTOM) -> -90; ceiling (TOP) -> +90.
                        comp["altitude"] = -90.0 if loc == "BOTTOM" else 90.0

                # The "spaces" of horizontal INTERIOR slabs are built here as
                # [owner, neighbour] regardless of the orientation; they are
                # reordered after all the surfaces exist, when the levels of
                # all the spaces are known (see _fix_slab_spaces_order).

                components.append(comp)

                # --- Opening for each opening of the wall ---
                for h in s["huecos"]:
                    opening_coefficients[h["nombre"]] = h.get("inf_coef")
                    openings.append({
                        "type": "Opening",
                        "name": h["nombre"],
                        "surface": s["nombre"],
                        "opening_type": h["gap"],
                        "shape": "RECTANGLE",
                        "width": h["ancho"],
                        "height": h["alto"],
                        "ref_point": [round(h["x"], 4), round(h["y"], 4)],
                        "setback": h.get("setback", 0.0),
                    })
                    for k, vertices in enumerate(window_shade_vertices(comp, h)):
                        shade = shade_to_component(f"{h['nombre']}_shade{k + 1}", vertices,
                                                   building_name)
                        if shade is not None:
                            shades.append(shade)

    # The Opening components go at the end: they refer to Building_surface.
    components.extend(openings)
    components.extend(shades)

    # --- Order of "spaces" in horizontal INTERIOR slabs ---
    # Done in a later pass because it needs the levels of ALL the spaces,
    # known only once all the surfaces have been generated.
    _fix_slab_spaces_order(components)

    if cte_infiltration is not None:
        _apply_cte_infiltration(components, space_air, opening_coefficients,
                                cte_infiltration, heat_recovery)

    # HVAC systems (optional). Only CONDITIONED spaces (TYPE=CONDITIONED in
    # HULC) are conditioned. Unhabitable spaces (UNHABITED), such as the crawl
    # space, stay free-floating (no system), as in HULC. Conditioning them
    # would falsify the loads (heating/cooling large unhabitable volumes with
    # much exposed surface).
    if include_hvac:
        for sp_name, sp_type in space_names:
            # Which spaces get an HVAC_perfect_system (and so a demand). The
            # type comes from the TYPE field of the HULC SPACE object:
            #   - CONDITIONED   : conditioned space with equipment -> system,
            #                     demand.
            #   - UNCONDITIONED : habitable without equipment -> NO system,
            #                     free-floating (zero demand in HULC; checked
            #                     on P02_E05 of the ATECYR building: 0 h of
            #                     equipment operation, total load 0).
            #   - UNHABITED     : unhabitable (crawl space, under-roof,
            #                     P02_E06...) -> NO system, free-floating.
            # With include_unconditioned=True (diagnostic only) the
            # UNCONDITIONED spaces get a system too.
            types_with_system = ("CONDITIONED",)
            if include_unconditioned:
                types_with_system = ("CONDITIONED", "UNCONDITIONED")
            if sp_type not in types_with_system:
                continue  # UNCONDITIONED / UNHABITED / others: no system

            # REAL HULC system conditions of this space, if extracted from the
            # .ctehexml.
            sc_name = (system_conditions_by_space or {}).get(sp_name, "")
            sc = (system_conditions or {}).get(sc_name)

            if sc and schedule_map:
                # HULC defines, per space:
                #   HEATING/COOLING-SCHEDULE -> when the system runs
                #   HEAT-TEMP-SCH / COOL-TEMP-SCH -> setpoints
                #   SEASON-SCH -> season: 1 = heating, 0 = cooling
                #
                # OpenSimula has a single common "system_on_off", so the season
                # is applied to the SETPOINTS: in summer (season=0) the heating
                # setpoint becomes unreachable (-100 °C) so it does not heat,
                # and in winter (season=1) the cooling setpoint is raised to
                # 100 °C so it does not cool. This reproduces the seasonal
                # behaviour of HULC; without it the system keeps 20 °C in
                # summer too and the cooling demand is almost zero.
                variables, expr = [], {}
                h_run = schedule_map.get(sc.get("heating_schedule", ""))
                h_season = schedule_map.get(sc.get("season_sch", ""))
                h_heat = schedule_map.get(sc.get("heat_temp_sch", ""))
                h_cool = schedule_map.get(sc.get("cool_temp_sch", ""))

                if h_run:
                    variables.append(f"fun = {h_run}.values")
                    expr["on_off"] = "fun"
                else:
                    expr["on_off"] = "1"

                if h_heat:
                    variables.append(f"tc = {h_heat}.values")
                    base_heat = "tc"
                else:
                    base_heat = str(heating_setpoint)
                if h_cool:
                    variables.append(f"tr = {h_cool}.values")
                    base_cool = "tr"
                else:
                    base_cool = str(cooling_setpoint)

                if h_season and seasons:
                    variables.append(f"sea = {h_season}.values")
                    # season=1 (winter): heating at its setpoint, cooling at 100
                    # season=0 (summer): heating at -100, cooling at its setpoint
                    heat_sp = f"sea*({base_heat}) + (1-sea)*(-100)"
                    cool_sp = f"sea*100 + (1-sea)*({base_cool})"
                else:
                    heat_sp, cool_sp = base_heat, base_cool

                components.append({
                    "type": "HVAC_perfect_system",
                    "name": f"HVAC_{sp_name}",
                    "spaces": sp_name,
                    "input_variables": variables,
                    "outdoor_air_flow": str(sc.get("outside_air_flow", 0.0)),
                    "heating_setpoint": heat_sp,
                    "cooling_setpoint": cool_sp,
                    "system_on_off": expr["on_off"],
                })
            elif use_cte_schedules:
                # No HULC conditions: setpoints with the generic CTE profile.
                components.append({
                    "type": "HVAC_perfect_system",
                    "name": f"HVAC_{sp_name}",
                    "spaces": sp_name,
                    "input_variables": ["tc = anual_calef.values",
                                        "tr = anual_refrig.values"],
                    "outdoor_air_flow": "0",
                    "heating_setpoint": "tc",
                    "cooling_setpoint": "tr",
                    "system_on_off": "1",
                })
            else:
                components.append({
                    "type": "HVAC_perfect_system",
                    "name": f"HVAC_{sp_name}",
                    "spaces": sp_name,
                    "outdoor_air_flow": "0",
                    "heating_setpoint": str(heating_setpoint),
                    "cooling_setpoint": str(cooling_setpoint),
                    "system_on_off": "1",
                })

    # With CTE schedules, their components go at the start of the list (they
    # must exist before the Space_type and HVAC referring to them).
    if use_cte_schedules:
        components = _cte_schedule_components() + components

    return components


def _apply_cte_infiltration(components, space_air, opening_coefficients, data,
                            heat_recovery=0.0):
    """Gives the habitable spaces the infiltration HULC computes (infiltration.py).

    One constant flow for the building (pressure balance of the CTE, envelope of the
    conditioned spaces), spread over the habitable spaces by net volume: air changes over the gross volume of each space = Q / ΣV_net · h_net / h.
    The Space_type of each habitable space is replaced by a variant with them:

    - tertiary: only while the space is empty (occupancy schedule 0); the
      ventilation of INF-FLOW/AREA replaces it while occupied;
    - residential: all the year (the ventilation is in Q), with 4 ach of the net
      volume in the summer nights (INF-SCHEDULE above 1, 0-8 h). A heat recovery
      reduces the ventilation part of Q (η·qv).

    Args:
        components (list[dict]): Components (modified in place).
        space_air (dict): {space: net_ratio, net_volume, multiplier, vent, f_occ, f_inf}.
        opening_coefficients (dict): {opening: INF-COEF or None}.
        data (dict): altitude, permeability, residential, extraction.
        heat_recovery (float): Effectiveness of the ventilation heat recovery.
    """
    from . import infiltration as inf
    spaces = {k: v for k, v in space_air.items() if "net_volume" in v}
    if not spaces:
        return
    residential = bool(data.get("residential"))
    extraction = float(data.get("extraction") or 0.0) if residential else 0.0
    walls, roofs = inf.envelope_coefficients(
        components, {k: v["multiplier"] for k, v in spaces.items() if v["conditioned"]},
        opening_coefficients, float(data.get("permeability", inf.PERMEABILITY_NEW)))
    flow = inf.building_flow(walls, roofs, float(data.get("altitude") or 0.0), extraction)
    eta = max(0.0, min(float(heat_recovery or 0.0), 0.95))
    flow_eff = flow - eta * extraction
    net_volume = sum(v["net_volume"] * v["multiplier"] for v in spaces.values())
    print(f"HULC import: infiltration of the building (CTE, C={data.get('permeability')}, "
          f"walls {walls:.0f} + roofs {roofs:.0f} m³/h at 100 Pa"
          + (f", ventilation {extraction:.1f} m³/h" if extraction else "")
          + f") = {flow:.1f} m³/h over {net_volume:.0f} m³ of net volume.")
    types = {c["name"]: c for c in components if c.get("type") == "Space_type"}
    variants = {}
    for i, comp in enumerate(list(components)):
        if comp.get("type") != "Space" or comp["name"] not in spaces:
            continue
        a = spaces[comp["name"]]
        base = types.get(comp["spaces_type"])
        if base is None:
            continue
        ach = round(flow_eff / net_volume * a["net_ratio"], 4)
        if residential:
            night = round(inf.SUMMER_NIGHT_ACH * a["net_ratio"], 4)
            expr = (f"{ach} + {round(night - ach, 4)}*({a['f_inf']}>1)" if a["f_inf"]
                    else f"{ach}")
        else:
            expr = f"{ach}*({a['f_occ']}==0)" if a["f_occ"] else f"{ach}"
        if a["vent"]:
            expr += f" + {a['vent']}"
        name = f"{base['name']}_inf{ach:g}"
        if name not in variants:
            variants[name] = dict(base, name=name, infiltration=expr)
            components.insert(components.index(comp), variants[name])
        comp["spaces_type"] = name


def _polygon_area(poly):
    """(Positive) area of a polygon with the shoelace formula.

    Args:
        poly (list[tuple[float, float]]): Vertices of the polygon.

    Returns:
        float: Area.
    """
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _remove_collinear_vertices(poly, tol=1e-6):
    """Removes the redundant vertices of a closed polygon lying on a straight line.

    They appear when the polygon of the space is built from the corners of
    many different walls along the same facade. They do not change the shape,
    but geometric engines such as Shapely (used by OpenSimula for the shading)
    can fail with "non-noded intersection" errors on nearly coincident
    polygons.

    Args:
        poly (list[tuple[float, float]]): Vertices of the polygon.
        tol (float): Tolerance on twice the signed area of the triangle formed
            with the two neighbours.

    Returns:
        list[tuple[float, float]]: Vertices without the collinear ones (the
        original polygon if fewer than 3 would remain).
    """
    n = len(poly)
    if n < 4:
        return list(poly)
    result = []
    for i in range(n):
        p_prev = poly[(i - 1) % n]
        p_cur = poly[i]
        p_next = poly[(i + 1) % n]
        # Signed area of the triangle (p_prev, p_cur, p_next). If ~0, the
        # three points are aligned and p_cur is redundant.
        area2 = ((p_cur[0] - p_prev[0]) * (p_next[1] - p_prev[1])
                 - (p_next[0] - p_prev[0]) * (p_cur[1] - p_prev[1]))
        if abs(area2) > tol:
            result.append(p_cur)
    return result if len(result) >= 3 else list(poly)
