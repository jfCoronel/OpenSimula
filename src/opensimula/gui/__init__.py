"""Command line entry point: `opensimula gui [project.json]`, `opensimula examples` and
`opensimula import-hulc file.ctehexml`.

`gui` starts the OpenSimula app (gui/app.py, a marimo notebook) in the browser.
It needs marimo, installed with the "gui" extra: `pip install "opensimula[gui]"`.
`examples` copies the examples shipped with the package (opensimula/examples)
to a folder, where they can be opened with `gui`.
`import-hulc` converts a building of HULC (the Spanish CTE tool) to a project file.
"""

import argparse
import importlib.util
import pathlib
import shutil
import subprocess
import sys

APP = pathlib.Path(__file__).parent / "app.py"
EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


def main(argv=None):
    """Parse the command line and run the requested command."""
    parser = argparse.ArgumentParser(prog="opensimula", description="OpenSimula command line.")
    commands = parser.add_subparsers(dest="command", required=True)
    gui = commands.add_parser(
        "gui",
        help="open the app to edit, simulate and look at the results of a project",
        description="Open the OpenSimula app in the browser. Relative file names in the "
        "project (weather, data) are read from the folder the command is run from.",
    )
    gui.add_argument("project", nargs="?", help="project file (JSON) to open")
    gui.add_argument("-p", "--port", type=int, help="port of the app server")
    gui.add_argument("--headless", action="store_true", help="do not open a browser")
    examples = commands.add_parser(
        "examples",
        help="copy the examples (projects, weather and load files) to a folder",
        description="Copy the progressive examples of OpenSimula and the weather and load "
        "files they read to a folder. Files already there are kept.",
    )
    examples.add_argument(
        "folder", nargs="?", default="opensimula_examples",
        help="destination folder (default: opensimula_examples)",
    )
    hulc = commands.add_parser(
        "import-hulc",
        help="convert a HULC project (.ctehexml) to an OpenSimula project file (JSON)",
        description="Convert a building made with HULC (the Spanish CTE tool, .ctehexml file) "
        "to an OpenSimula project: materials, constructions, openings, geometry, schedules, "
        "space conditions and ideal loads systems. The HULC catalogue (BDCatalogo.bdc) "
        "gives the materials the file only names: on Windows it is looked for in the HULC "
        "installation, elsewhere give it with --catalogue.",
    )
    hulc.add_argument("file", help="HULC project file (.ctehexml)")
    hulc.add_argument("-o", "--output", help="project file to write (default: the .ctehexml "
                      "name with .json)")
    hulc.add_argument("-c", "--catalogue", help="HULC catalogue, BDCatalogo.bdc")
    hulc.add_argument("-w", "--weather", help="weather file (.met) of the project")
    hulc.add_argument("--no-hvac", action="store_true", help="without ideal loads systems")
    hulc.add_argument("--systems", choices=["IDEAL", "HULC"], default="IDEAL",
                      help="IDEAL: ideal loads systems in the conditioned spaces (default); "
                      "HULC: the systems of the project that can be converted")
    hulc.add_argument("--no-indicators", action="store_true",
                      help="without the indicators of the rating (energy, comfort, cte)")
    args = parser.parse_args(argv)

    if args.command == "gui":
        return run_gui(args.project, port=args.port, headless=args.headless)
    if args.command == "examples":
        return copy_examples(args.folder)
    if args.command == "import-hulc":
        return import_hulc(args.file, args.output, args.catalogue, args.weather,
                           include_hvac=not args.no_hvac, systems=args.systems,
                           indicators=not args.no_indicators)
    return 0


def import_hulc(file, output=None, catalogue=None, weather=None, include_hvac=True,
                systems="IDEAL", indicators=True):
    """Convert a HULC project (.ctehexml) to an OpenSimula project file (JSON).

    Args:
        file (str): HULC project file.
        output (str, optional): JSON file to write; by default the name of the HULC
            file with the extension .json.
        catalogue (str, optional): HULC catalogue (BDCatalogo.bdc).
        weather (str, optional): weather file (.met) of the project.
        include_hvac (bool, optional): add ideal loads systems to the conditioned
            spaces. Defaults to True.
        systems (str, optional): "IDEAL" (ideal loads systems) or "HULC" (the systems
            of the project that can be converted). Defaults to "IDEAL".
        indicators (bool, optional): add the indicators of the rating (Energy_indicators,
            Comfort_indicators, CTE_compliance). Defaults to True.

    Returns:
        int: exit code (0 if the project was written).
    """
    import json
    from opensimula.importers.hulc import read_ctehexml

    source = pathlib.Path(file).expanduser()
    target = pathlib.Path(output).expanduser() if output else source.with_suffix(".json")
    if weather:  # absolute: the project can then be opened from any folder
        weather = str(pathlib.Path(weather).expanduser().resolve())
    try:
        project, report = read_ctehexml(
            str(source), catalogue=catalogue, include_geometry=True, weather_file=weather,
            weather_type="MET", include_hvac=include_hvac, use_cte_schedules=True,
            systems=systems, indicators=indicators)
    except (FileNotFoundError, ValueError) as error:
        print(f"opensimula import-hulc: {error}", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(project['components'])} components written to {target.resolve()}")
    for name, _, reason in (report.get("systems") or {}).get("skipped", []):
        print(f"system {name} not converted: {reason}")
    return 0


def copy_examples(folder="opensimula_examples"):
    """Copy the examples shipped with the package to a folder.

    Files that already exist in the folder are not overwritten, so edited
    examples are not lost by running it again.

    Args:
        folder (str, optional): destination folder, created if missing.
            Defaults to "opensimula_examples".

    Returns:
        int: 0, the exit code of the command.
    """
    target = pathlib.Path(folder).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    copied, kept = [], []
    for source in sorted(EXAMPLES.iterdir()):
        if source.suffix not in (".json", ".met", ".csv"):
            continue
        destination = target / source.name
        if destination.exists():
            kept.append(source.name)
        else:
            shutil.copyfile(source, destination)
            copied.append(source.name)
    print(f"Examples in {target.resolve()}:")
    for name in copied:
        print(f"  {name}")
    if kept:
        print(f"  ({len(kept)} already there, kept: {', '.join(kept)})")
    print(f"\nOpen one with:\n  opensimula gui {pathlib.Path(target) / '01_schedules.json'}")
    return 0


def project_folder(path, current=None):
    """Folder from which the relative file names of a project are read.

    The files a project reads (the ``file_name`` of its File_met and File_data
    components) are opened relative to the working folder. The folder of the project
    file is preferred when they are found from it (examples, projects next to their
    weather); otherwise the current folder when they are found from it (projects whose
    names are relative to another folder, such as the ASHRAE 140 cases, relative to
    their test folder); otherwise the folder of the project.

    Args:
        path (str or pathlib.Path): project file (JSON).
        current (str or pathlib.Path, optional): current folder. Defaults to the
            working folder.

    Returns:
        pathlib.Path: the folder.
    """
    import json

    path = pathlib.Path(path).resolve()
    current = pathlib.Path(current or pathlib.Path.cwd()).resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        names = [c["file_name"] for c in data.get("components", [])
                 if c.get("type") in ("File_met", "File_data") and c.get("file_name")]
    except (OSError, ValueError, AttributeError, TypeError):
        return path.parent

    def found(folder):
        return all((folder / name).is_file() for name in names)

    if found(path.parent):
        return path.parent
    if found(current):
        return current
    return path.parent


def run_gui(project=None, port=None, headless=False):
    """Run the app with marimo, until the server is stopped (Ctrl+C).

    Args:
        project (str, optional): project file (JSON) opened at the start.
        port (int, optional): port of the server; marimo picks a free one if None.
        headless (bool, optional): do not open a browser. Defaults to False.

    Returns:
        int: exit code of the marimo server.
    """
    if importlib.util.find_spec("marimo") is None:
        print('The app needs marimo: pip install "opensimula[gui]"', file=sys.stderr)
        return 1
    if project is not None:
        path = pathlib.Path(project).expanduser().resolve()
        if not path.is_file():
            print(f"No such file: {project}", file=sys.stderr)
            return 1
    command = [sys.executable, "-m", "marimo", "run", str(APP)]
    if port is not None:
        command += ["--port", str(port)]
    if headless:
        command.append("--headless")
    if project is not None:
        command += ["--", "--project", str(path)]
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
