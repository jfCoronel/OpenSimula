"""Reading of HULC input files (.ctehexml) and parsing of their BDL objects.

A HULC .ctehexml file is not a homogeneous XML document. It has two parts:

1. A regular XML header, ``<DatosGenerales>...</DatosGenerales>``, with
   administrative and climatic data (climate zone, province, etc.).
2. A ``<EntradaGraficaLIDER>`` section whose content is a CDATA block that is
   not XML but the LIDER/DOE-2 BDL format (Building Description Language).
   It holds all the constructive and geometric information of the building.

BDL is made of "objects" with this form::

    "OBJECT_NAME" = OBJECT_TYPE
        KEY1   = value1
        KEY2   = ( value_a, value_b, value_c )
        ...
        ..

- The first line gives the name (in quotes) and the type of the object.
- The following lines are KEY = VALUE pairs; values may be simple or lists
  in parentheses.
- Each object ends with a line containing only "..".

Based on the HULC importer written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.
"""

import re
import xml.etree.ElementTree as ET


# ===========================================================================
# 1. READING THE FILE AND SPLITTING ITS TWO PARTS
# ===========================================================================

def read_file(path):
    """Read the whole .ctehexml file and return its content as text.

    HULC stores the file in UTF-8 with Windows line endings (\\r\\n); Python
    normalises the line endings.

    Args:
        path (str): Path of the .ctehexml file.

    Returns:
        str: Content of the file.
    """
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def extract_bdl_block(xml_text):
    """Extract the BDL text inside ``<EntradaGraficaLIDER>`` (CDATA).

    Args:
        xml_text (str): Content of the .ctehexml file.

    Returns:
        str: The BDL text only (without the XML tags or the CDATA wrapper).

    Raises:
        ValueError: If the ``<EntradaGraficaLIDER>`` section with CDATA is not found.
    """
    # Content between the opening and closing tags; re.DOTALL lets "." match
    # line breaks.
    pattern = re.compile(
        r"<EntradaGraficaLIDER>\s*<!\[CDATA\[(.*?)\]\]>\s*</EntradaGraficaLIDER>",
        re.DOTALL,
    )
    match = pattern.search(xml_text)
    if match is None:
        raise ValueError(
            "No se ha encontrado la sección <EntradaGraficaLIDER> con CDATA. "
            "¿Es realmente un archivo .ctehexml de HULC?"
        )
    return match.group(1)


def extract_general_data(xml_text):
    """Parse the XML header (``<DatosGenerales>``) of the file.

    Only the ``<DatosGenerales>`` fragment is parsed, so that the BDL block
    (which is not valid XML) does not break the ElementTree parser.

    Args:
        xml_text (str): Content of the .ctehexml file.

    Returns:
        dict: ``{tag: text}`` with the administrative and climatic data
        (empty if the header is not found).
    """
    pattern = re.compile(r"<DatosGenerales>.*?</DatosGenerales>", re.DOTALL)
    match = pattern.search(xml_text)
    if match is None:
        return {}

    root = ET.fromstring(match.group(0))
    data = {}
    for child in root:
        # Text of each tag (may be None if empty).
        data[child.tag] = (child.text or "").strip()
    return data


# ===========================================================================
# 2. GENERIC PARSING OF THE BDL FORMAT
# ===========================================================================

# Header of a BDL object:  "Name" = TYPE
# - Group 1: the name (between quotes).
# - Group 2: the type (upper case word, hyphens allowed).
_RE_OBJECT_HEADER = re.compile(r'^\s*"([^"]+)"\s*=\s*([A-Z][A-Z0-9\-]*)\s*$')

# A KEY = VALUE line
_RE_KEY_VALUE = re.compile(r'^\s*([A-Za-z0-9_\-]+)\s*=\s*(.*?)\s*$')


def _parse_value(value_text):
    """Convert the right-hand side of "KEY = VALUE" into a Python value.

    - A list in parentheses ``( a, b, c )`` -> list of values.
    - A quoted text ``"something"`` -> str without quotes.
    - A number -> int or float.
    - Anything else -> str as is (YES, NO, PROPERTIES, ...).

    Args:
        value_text (str): Text of the value.

    Returns:
        list | str | int | float: Parsed value.
    """
    value_text = value_text.strip()

    # List: starts with "(" and ends with ")"
    if value_text.startswith("(") and value_text.endswith(")"):
        inner = value_text[1:-1]
        items = [e.strip() for e in inner.split(",")]
        # Each item of the list is parsed recursively.
        return [_parse_value(e) for e in items if e != ""]

    # Quoted text
    if len(value_text) >= 2 and value_text.startswith('"') and value_text.endswith('"'):
        return value_text[1:-1]

    # Number (int first, then float)
    try:
        if re.fullmatch(r"[-+]?\d+", value_text):
            return int(value_text)
        return float(value_text)
    except ValueError:
        # Not a number: returned as text (YES, NO, etc.)
        return value_text


def parse_bdl_objects(bdl_text):
    """Go through the BDL text line by line and build a flat list of objects.

    Each object is returned as a dictionary::

        {
            "name":  "MURO EXTERIOR",
            "type":  "LAYERS",
            "props": {"MATERIAL": [...], "THICKNESS": [...], ...}
        }

    In BDL objects may be NESTED (e.g. a WINDOW inside an EXTERIOR-WALL
    inside a SPACE). This parser is "flat": each object header starts a new
    object, which is closed at "..". All objects, nested ones included, end up
    as independent entries of the list, which is enough because they are then
    filtered by type.

    Args:
        bdl_text (str): BDL text.

    Returns:
        list: List of objects (dict with "name", "type" and "props").
    """
    objects = []
    current_object = None
    pending_key = None  # for values split over several lines (not used)

    for line in bdl_text.splitlines():
        # End of an object?
        if line.strip() == "..":
            if current_object is not None:
                objects.append(current_object)
                current_object = None
                pending_key = None
            continue

        # Header of a new object?  "Name" = TYPE
        m_header = _RE_OBJECT_HEADER.match(line)
        if m_header:
            # If one was left open (rare), it is stored anyway.
            if current_object is not None:
                objects.append(current_object)
            current_object = {
                "name": m_header.group(1),
                "type": m_header.group(2),
                "props": {},
            }
            pending_key = None
            continue

        # Lines outside an object are ignored (file header, "$ ..."
        # comments, loose lines of general data, etc.).
        if current_object is None:
            continue

        # KEY = VALUE pair inside the object?
        m_pair = _RE_KEY_VALUE.match(line)
        if m_pair:
            key = m_pair.group(1)
            value = _parse_value(m_pair.group(2))
            current_object["props"][key] = value
            pending_key = None

    # In case the text ends without a final "..".
    if current_object is not None:
        objects.append(current_object)

    return objects
