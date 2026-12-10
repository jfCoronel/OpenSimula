"""OpenSimula app: open, edit, simulate and look at the results of a project.

A marimo notebook run as an app by `opensimula gui [project.json]`. It puts
together the widgets that also work in notebooks: the project editor (with its
3D and graph views) and the results viewer.

Each widget is shown by the cell that creates it, and no other cell names the
wrapped element: a cell that names a marimo UI element runs again whenever its
value changes, that is on every edit. The other cells use the plain widget
(`editor_widget`), which marimo does not follow.
"""

import marimo

__generated_with = "0.19.2"
app = marimo.App(width="full", app_title="OpenSimula")


@app.cell(hide_code=True)
def _():
    import json
    import os
    import pathlib
    import time

    import marimo as mo

    import opensimula as osm
    from opensimula.editor import format_errors

    return format_errors, json, mo, os, osm, pathlib, time


@app.cell(hide_code=True)
def _(mo, os, osm, pathlib):
    from opensimula.gui import project_folder

    def open_project(path=None):
        """A new simulation holding the project read from path, or an empty one.

        Relative file names inside the project (weather files, data files) are read
        from the folder of the project file when they are there, otherwise from the
        folder the app was started from (`project_folder`): the app moves to it.
        """
        sim = osm.Simulation()
        sim.console_print = False
        if path is None:
            project = sim.new_project("New project")
            return {"sim": sim, "project": project, "path": None, "problems": []}
        path = pathlib.Path(path).resolve()
        os.chdir(project_folder(path))
        project = sim.new_project(path.stem)
        problems = []
        try:
            project.read_json(str(path))
        except Exception as error:  # a file that is not a project
            problems.append(f"Could not read {path.name}: {error}")
        problems += [
            f"{m.level}: {m.text}" for m in sim.message_list() if m.level in ("ERROR", "WARNING")
        ]
        return {"sim": sim, "project": project, "path": path, "problems": problems}

    def import_hulc(path, catalogue=None, weather=None):
        """A new simulation holding the project imported from a HULC file (.ctehexml).

        It is not saved: the app proposes the name of the HULC file with .json.
        """
        from opensimula.importers.hulc import read_ctehexml

        path = pathlib.Path(path).resolve()
        if weather:  # absolute: the project is read from any folder
            weather = str(pathlib.Path(weather).expanduser().resolve())
        sim = osm.Simulation()
        sim.console_print = False
        try:
            data, report = read_ctehexml(str(path), catalogue=catalogue or None, weather_file=weather or None)
        except (OSError, ValueError) as error:
            return None, f"Could not import {path.name}: {error}"
        os.chdir(path.parent)
        project = sim.new_project(path.stem)
        project.read_dict(data)
        problems = [
            f"{m.level}: {m.text}" for m in sim.message_list() if m.level in ("ERROR", "WARNING")
        ]
        if not weather:
            problems.append("WARNING: no weather file: give one (or the folder of the CTE weather "
                            "files) to simulate.")
        session = {"sim": sim, "project": project, "path": None, "problems": problems,
                   "suggested": path.with_suffix(".json")}
        return session, (f"Imported {path.name}: climate zone {report['climate_zone']}, "
                         f"{report['province']}; {len(data['components'])} components.")

    def problem_list(lines, kind="warn"):
        """A callout with one line per problem."""
        items = "\n".join(f"- {line}" for line in lines)
        return mo.callout(mo.md(items), kind=kind)

    return import_hulc, open_project, problem_list


@app.cell(hide_code=True)
def _(mo, open_project, pathlib):
    _arg = mo.cli_args().get("project")
    get_session, set_session = mo.state(open_project(pathlib.Path(_arg) if _arg else None))
    return get_session, set_session


@app.cell(hide_code=True)
def _(mo, osm, pathlib):
    browser = mo.ui.file_browser(
        initial_path=pathlib.Path.cwd(),
        filetypes=[".json"],
        multiple=False,
        label="Project file (JSON)",
    )
    open_button = mo.ui.run_button(label="Open")
    new_button = mo.ui.run_button(label="New project")
    from opensimula.importers.hulc.importer import find_catalogue
    try:
        found_catalogue = find_catalogue()
    except FileNotFoundError:
        found_catalogue = None
    hulc_browser = mo.ui.file_browser(
        initial_path=pathlib.Path.cwd(),
        filetypes=[".ctehexml"],
        multiple=False,
        label="HULC project (.ctehexml)",
    )
    hulc_catalogue = mo.ui.file_browser(
        initial_path=pathlib.Path(found_catalogue).parent if found_catalogue else pathlib.Path.cwd(),
        filetypes=[".bdc"],
        multiple=False,
        label="HULC catalogue (BDCatalogo.bdc)"
        + (f" — if none is chosen: {found_catalogue}" if found_catalogue else ""),
    )
    hulc_weather = mo.ui.file_browser(
        initial_path=pathlib.Path.cwd(),
        filetypes=[".met"],
        multiple=False,
        label="Weather file (.met)",
    )
    hulc_zone = mo.ui.checkbox(
        value=True,
        label="Use the weather file of the climate zone of the project (zonaD3.met...), "
        "from the folder of the file chosen",
    )
    import_button = mo.ui.run_button(label="Import")
    mo.vstack([
        mo.md(f"# OpenSimula <small>{osm.VERSION}</small>"),
        mo.accordion({
            "Open or create a project": mo.vstack([
                browser,
                mo.hstack([open_button, new_button], justify="start"),
            ]),
            "Import a HULC project (.ctehexml)": mo.vstack([
                hulc_browser,
                hulc_catalogue,
                hulc_weather,
                hulc_zone,
                mo.hstack([import_button], justify="start"),
                mo.md("<small>Materials, constructions, openings, geometry, schedules, space "
                      "conditions and ideal loads systems; the systems of HULC are not imported "
                      "yet. See *Importing projects* in the documentation.</small>"),
            ]),
        }),
    ])
    return (browser, found_catalogue, hulc_browser, hulc_catalogue, hulc_weather, hulc_zone,
            import_button, new_button, open_button)


@app.cell(hide_code=True)
def _(browser, mo, new_button, open_button, open_project, set_session):
    if open_button.value:
        if browser.value:
            set_session(open_project(browser.path(0)))
        else:
            mo.output.replace(mo.callout("Choose a project file first.", kind="warn"))
    elif new_button.value:
        set_session(open_project(None))
    return


@app.cell(hide_code=True)
def _(hulc_browser, hulc_weather, hulc_zone, mo, pathlib):
    # what Import will use as weather, as soon as the files are chosen
    from opensimula.importers.hulc.ctehexml import extract_general_data, read_file
    from opensimula.importers.hulc.importer import cte_weather_file

    _lines = []
    if hulc_browser.value:
        try:
            _data = extract_general_data(read_file(str(hulc_browser.path(0))))
            _zone, _province = _data.get("zonaClimatica", "?"), _data.get("provincia", "?")
            _lines.append(f"Climate zone of the project: **{_zone}** ({_province}).")
        except Exception as _error:  # not a HULC file
            _zone = _province = None
            _lines.append(f"Could not read the HULC file: {_error}")
        if hulc_weather.value:
            _chosen = pathlib.Path(hulc_weather.path(0))
            if hulc_zone.value and _zone:
                try:
                    _lines.append(f"Weather file: `{cte_weather_file(str(_chosen.parent), _zone, _province)}`")
                except FileNotFoundError as _error:
                    _lines.append(f"**No weather file for the zone:** {_error}")
            else:
                _lines.append(f"Weather file: `{_chosen}`")
        else:
            _lines.append("No weather file chosen yet (the project could not be simulated).")
    mo.md("<small>" + "<br>".join(_lines) + "</small>") if _lines else mo.md("")
    return


@app.cell(hide_code=True)
def _(
    found_catalogue,
    hulc_browser,
    hulc_catalogue,
    hulc_weather,
    hulc_zone,
    import_button,
    import_hulc,
    mo,
    pathlib,
    set_session,
):
    mo.stop(not import_button.value)
    if not hulc_browser.value:
        mo.output.replace(mo.callout("Choose a HULC file (.ctehexml) first.", kind="warn"))
    else:
        _catalogue = hulc_catalogue.path(0) if hulc_catalogue.value else found_catalogue
        _weather = hulc_weather.path(0) if hulc_weather.value else None
        if _weather is not None and hulc_zone.value:
            _weather = pathlib.Path(_weather).parent  # the folder: the file of the zone
        _session, _message = import_hulc(hulc_browser.path(0), _catalogue, _weather)
        if _session is None:
            mo.output.replace(mo.callout(_message, kind="danger"))
        else:
            set_session(_session)
            mo.output.replace(mo.callout(_message, kind="success"))
    return


@app.cell(hide_code=True)
def _(mo):
    # the name of the project as it is being edited, for the file name of Save
    get_project_name, set_project_name = mo.state("")
    return get_project_name, set_project_name


@app.cell(hide_code=True)
def _(
    editor_ui,
    editor_widget,
    get_project_name,
    mo,
    pathlib,
    session,
    set_project_name,
):
    # the name of the project as it is being edited (this cell runs on every edit)
    editor_ui
    _name = editor_widget.value.get("name", "")
    if _name != get_project_name():
        set_project_name(_name)
    _where = f"`{session['path']}`" if session["path"] else "not saved yet"
    mo.md(f"## {_name}\n<small>{_where}</small>\n\n<small>Relative file names "
          f"(weather, data) are read from `{pathlib.Path.cwd()}`.</small>")
    return


@app.cell(hide_code=True)
def _(get_session, mo, problem_list):
    session = get_session()
    editor_widget = session["project"].editor()
    editor_ui = mo.ui.anywidget(editor_widget)
    mo.vstack([
        problem_list(session["problems"]) if session["problems"] else mo.md(""),
        editor_ui,
    ])
    return editor_ui, editor_widget, session


@app.cell(hide_code=True)
def _(mo, pathlib, session):
    _known = session["path"] or session.get("suggested")
    save_default_folder = pathlib.Path(_known).parent if _known else pathlib.Path.cwd()
    save_folder = mo.ui.file_browser(
        initial_path=save_default_folder,
        selection_mode="directory",
        multiple=False,
        label=f"Folder (if none is chosen: {save_default_folder})",
    )
    save_button = mo.ui.run_button(label="Save")
    simulate_button = mo.ui.run_button(label="Simulate", kind="success")
    return save_button, save_default_folder, save_folder, simulate_button


@app.cell(hide_code=True)
def _(get_project_name, mo, pathlib, session):
    # the file opened, or the name of the project with .json (it follows the name)
    _name = str(get_project_name() or "project").replace("/", "_").replace("\\", "_")
    save_name = mo.ui.text(
        value=pathlib.Path(session["path"]).name if session["path"] else f"{_name}.json",
        label="File name",
        full_width=True,
    )
    return (save_name,)


@app.cell(hide_code=True)
def _(mo, pathlib, save_default_folder, save_folder, save_name):
    def save_target():
        """The file Save writes: the folder chosen (or that of the project) and the
        file name given."""
        folder = pathlib.Path(save_folder.path(0)) if save_folder.value else save_default_folder
        name = save_name.value.strip() or "project.json"
        if not name.lower().endswith(".json"):
            name += ".json"
        return folder / name

    return (save_target,)


@app.cell(hide_code=True)
def _(mo, save_button, save_folder, save_name, save_target, simulate_button):
    mo.vstack([
        mo.hstack([simulate_button, save_button], justify="start"),
        mo.md(f"<small>Save writes `{save_target()}`.</small>"),
        mo.accordion({"Save as (folder and file name)": mo.vstack([save_folder, save_name])}),
    ])
    return


@app.cell(hide_code=True)
def _(editor_widget, json, mo, save_button, save_target, session):
    mo.stop(not save_button.value)
    _path = save_target()
    try:
        with open(_path, "w", encoding="utf-8") as _file:
            json.dump(editor_widget.value, _file, indent=4, ensure_ascii=False)
    except OSError as _error:
        mo.output.replace(mo.callout(f"Could not save {_path}: {_error}", kind="danger"))
    else:
        session["path"] = _path
        _errors = editor_widget.validate()
        _note = f" It has {len(_errors)} problems, marked in the editor." if _errors else ""
        mo.output.replace(mo.callout(f"Saved to `{_path}`.{_note}", kind="warn" if _errors else "success"))
    return


@app.cell(hide_code=True)
def _(
    editor_widget,
    format_errors,
    mo,
    problem_list,
    results_widget,
    session,
    simulate_button,
    time,
):
    mo.stop(not simulate_button.value)
    _project = session["project"]
    _sim = session["sim"]
    _first = len(_sim.message_list())
    # the project is rebuilt from the document, with every edit in it
    _errors = editor_widget.apply()
    if _errors and isinstance(_errors[0], dict):
        _out = problem_list(format_errors(_errors), kind="danger")
    elif _errors:
        _out = problem_list([m.text for m in _errors], kind="danger")
    else:
        _n = _project.parameter("n_time_steps").value
        _start = time.perf_counter()
        # a hundred updates at most: each one is a message to the browser
        _every = max(1, _n // 100)
        _shadows = _project.parameter("shadow_calculation").value != "NO" and any(
            c.parameter("type").value in ("Building_surface", "Solar_surface", "Opening")
            for c in _project.component_list())
        # the shadows of the sun are calculated first, before the time steps: their
        # own bar, so that the app does not look stopped (minutes in a large building)
        with mo.status.progress_bar(
            total=100,
            title="Calculating the shadows of the sun",
            subtitle="before the time steps",
            remove_on_exit=True,
            disabled=not _shadows,
        ) as _shadow_bar, mo.status.progress_bar(
            total=_n,
            title=f"Simulating {_project.parameter('name').value}",
            subtitle=f"{_n} time steps",
            remove_on_exit=True,
        ) as _bar:

            def _shadow_progress(done, total):
                if not _shadows:
                    return
                _percent = int(100 * done / total)
                if _percent > _shadow_bar.current:
                    _shadow_bar.update(increment=_percent - _shadow_bar.current)

            def _progress(step, n):
                if step % _every == 0 or step == n:
                    _bar.update(increment=step - _bar.current)

            _project.simulate(progress=_progress, shadow_progress=_shadow_progress)
        _elapsed = time.perf_counter() - _start
        # same viewer, same variables and settings: the new values are drawn
        results_widget.refresh()
        _notes = [
            f"{m.level}: {m.text}" for m in _sim.message_list()[_first:] if m.level in ("ERROR", "WARNING")
        ]
        _done = mo.callout(f"Simulated {_n} time steps in {_elapsed:.1f} s.", kind="success")
        _out = mo.vstack([_done, problem_list(_notes)]) if _notes else _done
        # the report of each Energy_indicators (default hypotheses) and Comfort_indicators
        _reports = {
            f"{_kind} report: {_c.parameter('name').value}": mo.Html(_c.report().to_html())
            for _kind, _type in (("Energy", "Energy_indicators"), ("Comfort", "Comfort_indicators"),
                                 ("CTE", "CTE_compliance"))
            for _c in _project.component_list(_type)
        }
        if _reports:
            _out = mo.vstack([_out, mo.accordion(_reports)])
    _out
    return


@app.cell(hide_code=True)
def _(mo, session):
    # one viewer per project, kept across simulations: Simulate refreshes it,
    # so the variables plotted, the frequency and the interval stay as they are
    results_widget = session["project"].results(height=700)
    mo.vstack([mo.md("## Results"), mo.ui.anywidget(results_widget)])
    return (results_widget,)


if __name__ == "__main__":
    app.run()
