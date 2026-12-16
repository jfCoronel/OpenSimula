"""Thermal bridges of a HULC building: UA (W/K) of each habitable space.

HULC simulates the linear thermal bridges in steady state (Σ ψ·L between the outdoor
and the indoor air). Their ψ (W/mK) are the TTL of the THERMAL-BRIDGE objects of the
file and HULC measures the lengths on the geometry: the edges shared by the surfaces
of the envelope. Found with test cases simulated in HULC (one space, a single ψ
different from 0) and the lengths HULC writes in its input file (newbdl_o.inp):

- the ψ·L of a junction is shared by the two elements that meet, and only the share
  of the exterior walls of the habitable spaces is simulated (half each):
    - exterior wall with a roof (UNION_CUBIERTA) or with a floor on the ground
      (UNION_SOLERA_PAREDEXT): half, for the wall;
    - exterior wall with a floor over the outdoor air (ESQUINA_CONVEXA_FORJADO):
      half, for the wall;
    - two exterior walls in the same plane, one over the other (FRENTE_FORJADO, slab
      front): half for each wall;
    - two exterior walls at an angle (ESQUINA_CONVEXA from 225° to 360° outside the
      space, ESQUINA_CONCAVA from 0° to 135°): half for each wall;
- openings: ψ of the lintel (HUECO_CAPIALZADO) and of the sill (HUECO_ALFEIZAR) along
  their width and ψ of the jambs (HUECO_JAMBA) along twice their height.

Pillars (PILAR) are not counted.
"""

import numpy as np

from opensimula.visual_3D.Polygon_3D import Polygon_3D

# ψ of each kind, by the name of its THERMAL-BRIDGE object in the files of HULC
BRIDGE_NAMES = {
    "roof": ("UNION_CUBIERTA",),
    "ground_floor": ("UNION_SOLERA_PAREDEXT",),
    "exterior_floor": ("ESQUINA_CONVEXA_FORJADO",),
    "slab_front": ("FRENTE_FORJADO",),
    "convex_corner": ("ESQUINA_CONVEXA", "ESQUINA_CONVEXA_CERRAMIENTO"),
    "concave_corner": ("ESQUINA_CONCAVA", "ESQUINA_CONCAVA_CERRAMIENTO"),
    "lintel": ("HUECO_CAPIALZADO",),
    "jamb": ("HUECO_JAMBA",),
    "sill": ("HUECO_ALFEIZAR",),
}
# Corners: angle between the two walls outside the space (HULC ANGLE-MIN / ANGLE-MAX)
CONVEX_MIN, CONCAVE_MAX = 225.0, 135.0
TOL = 0.02  # m


def bridge_psi(objects):
    """ψ (W/mK) of each kind of thermal bridge of the file.

    Args:
        objects (list[dict]): Flat BDL objects (type, name, props).

    Returns:
        dict: {kind: ψ}, kinds of BRIDGE_NAMES (0 when not defined).
    """
    by_name = {}
    for obj in objects:
        if obj["type"] == "THERMAL-BRIDGE":
            try:
                by_name[obj["name"]] = float(obj["props"].get("TTL", 0) or 0)
            except (TypeError, ValueError):
                pass
    return {kind: next((by_name[n] for n in names if n in by_name), 0.0)
            for kind, names in BRIDGE_NAMES.items()}


def _polygon(comp):
    if comp.get("shape") == "POLYGON":
        pol2D = [[x, y] for x, y in zip(comp["x_polygon"], comp["y_polygon"])]
    else:
        w, h = comp.get("width", 1), comp.get("height", 1)
        pol2D = [[0, 0], [w, 0], [w, h], [0, h]]
    p = Polygon_3D(comp["name"], comp.get("ref_point", [0, 0, 0]), comp.get("azimuth", 0),
                   comp.get("altitude", 0), pol2D)
    return np.array(p.polygon3D, dtype=float), np.array(p.normal_vector, dtype=float)


class _Surface:
    def __init__(self, comp, habitable):
        self.name = comp["name"]
        self.type = comp["surface_type"]
        spaces = comp.get("spaces") or []
        self.space = spaces[0] if isinstance(spaces, list) and spaces else spaces
        self.vertices, self.normal = _polygon(comp)
        altitude = comp.get("altitude", 0)
        self.vertical = abs(altitude) < 45
        self.up = altitude >= 45
        self.down = altitude <= -45
        # exterior wall of a habitable space: its share of the bridges is simulated
        self.envelope_wall = self.type == "EXTERIOR" and self.vertical and self.space in habitable
        self.centroid = self.vertices.mean(axis=0)
        n = len(self.vertices)
        self.edges = [(self.vertices[i], self.vertices[(i + 1) % n]) for i in range(n)]


def _overlap(e1, e2):
    """Length of the common part of two segments on the same line (0 if not)."""
    a, b = e1
    d = b - a
    length = np.linalg.norm(d)
    if length < TOL:
        return 0.0, None
    u = d / length
    c, e = e2
    for p in (c, e):  # both points on the line of e1
        v = p - a
        if np.linalg.norm(v - np.dot(v, u) * u) > TOL:
            return 0.0, None
    t1, t2 = sorted((np.dot(c - a, u), np.dot(e - a, u)))
    common = min(length, t2) - max(0.0, t1)
    return (common, u) if common > TOL else (0.0, None)


def _kind(s1, s2, direction):
    """Kind of the junction of two surfaces along an edge, or None."""
    if not (s1.envelope_wall or s2.envelope_wall):
        return None
    wall, other = (s1, s2) if s1.envelope_wall else (s2, s1)
    if other.type == "EXTERIOR" and other.vertical:
        coplanar = (abs(np.dot(wall.normal, other.normal)) > 0.999
                    and abs(np.dot(other.centroid - wall.centroid, wall.normal)) < TOL)
        horizontal = abs(direction[2]) < 0.01
        if coplanar:
            return "slab_front" if horizontal else None
        if horizontal:
            return None
        # the other wall behind the outer face of this one: convex corner
        cos = np.clip(np.dot(wall.normal, other.normal), -1, 1)
        between = np.degrees(np.arccos(cos))  # angle between the outward normals
        behind = np.dot(other.centroid - wall.centroid, wall.normal) < 0
        outside = 180 + between if behind else 180 - between
        if outside >= CONVEX_MIN:
            return "convex_corner"
        if outside <= CONCAVE_MAX:
            return "concave_corner"
        return None
    if other.type == "EXTERIOR" and other.up:
        return "roof"
    if other.type == "EXTERIOR" and other.down:
        return "exterior_floor"
    if other.type == "UNDERGROUND" and other.down:
        return "ground_floor"
    return None


def junctions(components, habitable):
    """Edges shared by the surfaces of the envelope and the kind of each junction.

    Args:
        components (list[dict]): Components of the project (Building_surface).
        habitable (set): Names of the habitable spaces.

    Returns:
        list[tuple]: (kind, length in m, surface 1, surface 2) of each junction.
    """
    surfaces = [_Surface(c, habitable) for c in components
                if c.get("type") == "Building_surface"
                and c.get("surface_type") in ("EXTERIOR", "UNDERGROUND")]
    result = []
    for i, s1 in enumerate(surfaces):
        for s2 in surfaces[i + 1:]:
            if not (s1.envelope_wall or s2.envelope_wall):
                continue
            if np.linalg.norm(s1.centroid - s2.centroid) > (
                    np.ptp(s1.vertices, axis=0).max() + np.ptp(s2.vertices, axis=0).max()):
                continue
            for e1 in s1.edges:
                for e2 in s2.edges:
                    length, direction = _overlap(e1, e2)
                    if length:
                        kind = _kind(s1, s2, direction)
                        if kind:
                            result.append((kind, length, s1, s2))
    return result


def space_ua(components, psi, habitable):
    """UA of the thermal bridges of each habitable space (W/K) and the lengths.

    Args:
        components (list[dict]): Components of the project (Building_surface, Opening).
        psi (dict): ψ of each kind (bridge_psi()).
        habitable (set): Names of the habitable spaces.

    Returns:
        dict: {space name: (UA, {kind: length in m})}; a junction shared by two spaces
            counts half of its length in each.
    """
    result = {}

    def add(space, kind, length, share, counted):
        ua, lengths = result.setdefault(space, [0.0, {k: 0.0 for k in BRIDGE_NAMES}])
        result[space][0] = ua + share * psi.get(kind, 0.0) * length
        lengths[kind] += counted * length

    for kind, length, s1, s2 in junctions(components, habitable):
        walls = [s for s in (s1, s2) if s.envelope_wall]
        for s in walls:
            # half of the junction for each wall; for a roof or floor junction the
            # other half belongs to the horizontal element and is not simulated
            add(s.space, kind, length, 0.5, 1 / len(walls))
    walls = {c["name"]: c for c in components if c.get("type") == "Building_surface"}
    for c in components:
        if c.get("type") != "Opening":
            continue
        wall = walls.get(c.get("surface"))
        if wall is None or wall.get("surface_type") != "EXTERIOR":
            continue
        spaces = wall.get("spaces") or []
        space = spaces[0] if isinstance(spaces, list) and spaces else spaces
        if space not in habitable:
            continue
        w, h = c.get("width", 0), c.get("height", 0)
        add(space, "lintel", w, 1.0, 1.0)
        add(space, "sill", w, 1.0, 1.0)
        add(space, "jamb", 2 * h, 1.0, 1.0)
    return {k: (v[0], v[1]) for k, v in result.items()}
