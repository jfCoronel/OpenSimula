import json
import datetime as dt
import numpy as np
import pandas as pd
import psychrolib as sicro
from tqdm import trange
from opensimula.Component import Component
from opensimula.Message import Message
from opensimula.Parameter_container import Parameter_container
from opensimula.Parameters import (
    Parameter_component,
    Parameter_int,
    Parameter_string,
    Parameter_string_list,
    Parameter_boolean,
    Parameter_options,
    Parameter_float
)
from opensimula.components import *
from opensimula.visual_3D.Environment_3D import Environment_3D


class Project(Parameter_container):
    """Project has the following features:

    - It is included in the Simulation environment
    - Contain a list of components
    - Contains parameters for its definition
    - Contains Environment_3D for 3D representation of the project

    Projects are created with `Simulation.new_project()`, not directly. Their parameters
    (`time_step`, `n_time_steps`, `initial_time`, `simulation_file_met`,
    `shadow_calculation`...) are described in the user guide.
    """

    def __init__(self, name, sim):
        """Create new project

        Args:
            name (str): name of the project
            sim (Simulation): parent Simulation environment
        """
        Parameter_container.__init__(self, sim)
        self.parameter("name").value = name
        self.parameter("description").value = "Description of the project"
        self.add_parameter(Parameter_int("time_step", 3600, "s", min=1))
        self.add_parameter(Parameter_int("n_time_steps", 8760, min=1))
        self.add_parameter(Parameter_string("initial_time", "01/01/2001 00:00:00"))
        self.add_parameter(Parameter_int("warm_up_days", 0, "day", min=0))
        self.add_parameter(Parameter_boolean("daylight_saving", False))
        self.add_parameter(
            Parameter_string("daylight_saving_start_time", "25/03/2001 02:00:00")
        )
        self.add_parameter(
            Parameter_string("daylight_saving_end_time", "28/10/2001 02:00:00")
        )
        self.add_parameter(Parameter_int("n_max_iteration", 1000, min=1))
        self.add_parameter(
            Parameter_string_list("simulation_order", DEFAULT_COMPONENTS_ORDER)
        )
        self.add_parameter(
            Parameter_component("simulation_file_met", "not_defined", ["File_met"])
        )
        self.add_parameter(
            Parameter_options(
                "shadow_calculation", "INTERPOLATION", ["NO", "INSTANT", "INTERPOLATION"]
            )
        )
        self.add_parameter(Parameter_float("albedo", 0.2, "frac", min=0, max=1))

        self._sim_ = sim
        self._warm_up_steps_ = 0
        self._components_ = []
        self._components_dict_ = {}  # name -> component index, see component()
        sicro.SetUnitSystem(sicro.SI)
        atm_p = sicro.GetStandardAtmPressure(0)
        w_50 = sicro.GetHumRatioFromRelHum(22.5, 0.5, atm_p)

        def rhocp_water(T):
            """
            Returns: Liquid water rho*c_p at 1 atm (J/(m^3·K)), Cubic adjustment

            Parameters:
            T: water temperature (ºC)
            """
            return (
                -6.5515e-08 * T**3 + 7.6219e-06 * T**2 - 1.8564e-03 * T + 4.2125
            ) * 1e6

        # Set simulation properties
        self._sim_.props = {
            "C_PA": 1006,  # J/kg·K
            "C_P_FURNITURE": 1000,  # J/kg·K
            "LAMBDA": 2501,  # J/g Latent heat of water at 0ºC
            "ALTITUDE": 0,  # m
            "ATM_PRESSURE": atm_p,
            "W_50": w_50,
            "RHO_A": sicro.GetMoistAirDensity(22.5, w_50, atm_p),
            "RHOCP_W": rhocp_water,
        }

    def clear(self):
        """Remove every component from the Project

        The parameters of the project itself keep their values; only its
        components are dropped. Needed before reloading a definition into a
        project that already holds one, because read_dict() and read_json()
        add components, they do not replace them.
        """
        self._components_ = []
        self._components_dict_ = {}
        self._ordered_component_list_ = []

    def del_component(self, component):
        """Delete component from Project

        Args:
            component (Component): Component to be removed from the project
        """
        self._components_.remove(component)
        # Drop every index entry pointing at it, so a later component reusing
        # its name cannot resolve to the deleted one.
        self._components_dict_ = {
            key: comp
            for key, comp in self._components_dict_.items()
            if comp is not component
        }

    def component(self, name):
        """Find and return component with its name

        Args:
            name (str): name of the component

        Returns:
            Component: component found, None if not found.
        """
        # Components are looked up by name millions of times during a
        # simulation, so hits are served from an index. The cached component is
        # revalidated against its current name because components can be
        # renamed after being indexed; a stale entry falls back to the scan.
        comp = self._components_dict_.get(name)
        if comp is not None and comp.parameter("name").value == name:
            return comp
        for comp in self._components_:
            if comp.parameter("name").value == name:
                self._components_dict_[name] = comp
                return comp
        return None

    def component_list(self, comp_type="all"):
        """Components list in the project

        Args:
            comp_type (str, optional): Type of the components to include ("Space",
                "Building_surface"...), "all" for every component. Defaults to "all".

        Returns:
            list of Component: Components of the project, in definition order.
        """
        comp_list = []
        for comp in self._components_:
            if comp_type == "all":
                comp_list.append(comp)
            else:
                if comp.parameter("type").value == comp_type:
                    comp_list.append(comp)
        return comp_list

    def component_dataframe(self, comp_type="all", string_format=False):
        """Parameters of the components as a table

        Args:
            comp_type (str, optional): Type of the components to include; with "all" only
                name, type and description are shown, with a type every parameter of
                that type. Defaults to "all".
            string_format (bool, optional): Convert every value to string. Defaults to False.

        Returns:
            pandas.DataFrame: One row per component, one column per parameter.
        """
        data = pd.DataFrame()
        comp_list = self.component_list(comp_type)
        if len(comp_list) > 0:
            parameters = ["name", "type", "description"]
            if comp_type != "all":
                for key, par in comp_list[0]._parameters_.items():
                    if key != "name" and key != "type" and key != "description":
                        parameters.append(key)
            for param in parameters:
                param_array = []
                for comp in comp_list:
                    if string_format:
                        param_array.append(str(comp.parameter(param).value))
                    else:
                        param_array.append(comp.parameter(param).value)
                data[param] = param_array
        return data

    def new_component(self, comp_type, name):
        """Create a new component and add it to the project

        Args:
            comp_type (str): Type (class name) of the component, e.g. "Space".
            name (str): Name of the component.

        Returns:
            Component: The new component with its default parameters, None if the type
                does not exist.
        """
        # globals() also holds modules (e.g. the base class module Thermal_zone)
        clase = globals().get(comp_type)
        if not (isinstance(clase, type) and issubclass(clase, Component)) or clase is Component:
            return None
        comp = clase(name, self)
        self._components_.append(comp)
        return comp

    def duplicate_component(self, component_name, new_name):
        """Duplicate an existing component with a new name

        Args:
            component_name (str): name of the component to duplicate
            new_name (str): name for the new component

        Returns:
            Component: the new duplicated component, None if error
        """
        original = self.component(component_name)
        if original is None:
            msg = self._get_error_header_() + f"Component '{component_name}' not found."
            self._sim_.message(Message(msg, "ERROR"))
            return None

        # Get parameter dictionary from original component
        comp_dict = {}
        for key, param in original.parameter_dict().items():
            comp_dict[key] = param.value

        # Create new component of the same type
        new_comp = self.new_component(comp_dict["type"], new_name)
        if new_comp is None:
            msg = self._get_error_header_() + f"Could not create component of type '{comp_dict['type']}'."
            self._sim_.message(Message(msg, "ERROR"))
            return None

        # Copy parameters (except name and type)
        for key, value in comp_dict.items():
            if key != "name" and key != "type":
                new_comp.parameter(key).value = value

        return new_comp

    def _get_error_header_(self):
        return f'Project "{self.parameter("name").value}". '

    def _load_from_dict_(self, dic):
        for key, value in dic.items():
            if key == "components":  # Lista de componentes
                for component in value:
                    if "type" in component:
                        name = component["type"] + "_X"
                        if "name" in component:
                            name = component["name"]
                        comp = self.new_component(component["type"], name)
                        if comp is None:
                            msg = (
                                self._get_error_header_()
                                + f'Component type {component["type"]} does not exist.'
                            )
                            self._sim_.message(Message(msg, "ERROR"))
                        else:
                            comp.set_parameters(component)
                    else:
                        msg = (
                            self._get_error_header_()
                            + f'Component does not contain "type" parameter {component}'
                        )
                        self._sim_.message(Message(msg, "ERROR"))
            else:
                if key in self._parameters_:
                    self.parameter(key).value = value
                else:
                    msg = self._get_error_header_() + f"Parameter {key} does not exist."
                    self._sim_.message(Message(msg, "ERROR"))

    def read_dict(self, dict):
        """Load parameters and components from a dictionary, then check the project

        Components are added to the ones already in the project (see clear()).

        Args:
            dict (dict): dictionary with the parameters of the project and the list of
                its components in the key "components"
        """
        self._sim_.message(Message("Reading project data from dictonary", "CONSOLE"))
        self._load_from_dict_(dict)
        self._sim_.message(Message("Reading completed.", "CONSOLE"))
        self.check()

    def write_dict(self):
        """Write dictionary with the definition of the project

        Returns:
            dict: dictionary with the parameters and components that define the project,
                in the format read by read_dict()
        """
        dict = {"components": []}
        for key, param in self.parameter_dict().items():
            dict[key] = param.value
        for comp in self._components_:
            comp_dict = {}
            for key, param in comp.parameter_dict().items():
                comp_dict[key] = param.value
            dict["components"].append(comp_dict)

        return dict

    def read_json(self, json_file):
        """Load parameters and components from a json file, then check the project

        Args:
            json_file (str): file with the dictionary of the project (format of read_dict())
        """
        try:
            f = open(json_file, "r")
        except OSError:
            msg = self._get_error_header_() + f"Could not open/read file:  {json_file}."
            self._sim_.message(Message(msg, "ERROR"))
            return False
        with f:
            json_dict = json.load(f)
            self._sim_.message(
                Message("Reading project data from file: " + json_file, "CONSOLE")
            )
            self._load_from_dict_(json_dict)
            self._sim_.message(Message("Reading completed.", "CONSOLE"))
            self.check()

    def write_json(self, json_file):
        """Write project definition to json file

        Args:
            json_file (str): file name
        """
        try:
            f = open(json_file, "w")
        except OSError:
            msg = self._get_error_header_() + f"Could not write file:  {json_file}."
            self._sim_.message(Message(msg, "ERROR"))
            return False
        with f:
            self._sim_.message(
                Message("Writing project data to file: " + json_file, "CONSOLE")
            )
            dict = self.write_dict()
            json.dump(dict, f)
            self._sim_.message(Message("Writing completed.", "CONSOLE"))

    def _read_excel_(self, excel_file):
        """Read paramaters an components from excel file

        Args:
            excel_file (str): excel file path
        """
        try:
            xls_file = pd.ExcelFile(excel_file)
            self._sim_.message(
                Message("Reading project data from file: " + excel_file, "CONSOLE")
            )
            json_dict = self._excel_to_json_(xls_file)
            self._load_from_dict_(json_dict)
            self._sim_.message(Message("Reading completed.", "CONSOLE"))
            self.check()
        except Exception as e:
            msg = self._get_error_header_() + f"Reading file:  {excel_file} -> {e}."
            self._sim_.message(Message(msg, "ERROR"))
            return False

    def _excel_to_json_(self, xls_file):
        json = {"components": []}
        sheets = xls_file.sheet_names
        # project sheet
        project_df = xls_file.parse(sheet_name="project")
        for index, row in project_df.iterrows():
            json[row["key"]] = self._value_to_json_(row["value"])
        # rest of sheets
        for sheet in sheets:
            if sheet != "project":
                comp_df = xls_file.parse(sheet_name=sheet)
                column_names = comp_df.columns.values.tolist()
                for index, row in comp_df.iterrows():
                    j = 0
                    comp_json = {}
                    comp_json["type"] = sheet
                    for cell in row:
                        comp_json[column_names[j]] = self._value_to_json_(cell)
                        j += 1
                    json["components"].append(comp_json)
        return json

    def _value_to_json_(self, value):
        if isinstance(value, str):
            if value[0] == "[":
                return value[1:-1].split(",")
            else:
                return value
        else:
            return value

    # ____________________

    def _set_ordered_component_list_(self):
        all_comp_list = []
        # Add referenced components
        for comp in self.component_list():
            components = comp.get_all_referenced_components()
            for comp_i in components:
                if comp_i not in all_comp_list:
                    all_comp_list.append(comp_i)
        # order components
        self._ordered_component_list_ = all_comp_list.copy()
        # Remove components and at the end
        for comp_type in self.parameter("simulation_order").value:
            for comp in all_comp_list:
                if comp.parameter("type").value == comp_type:
                    self._ordered_component_list_.remove(comp)
            for comp in all_comp_list:
                if comp.parameter("type").value == comp_type:
                    self._ordered_component_list_.append(comp)

    def check(self):
        """Check if all is correct, for the project and all its components

        Prints all errors found

        Returns:
            list of Message: errors found
        """
        self._sim_.message(
            Message("Checking project: " + self.parameter("name").value, "CONSOLE")
        )
        errors = self.check_parameters()  # Parameters
        names = []
        # Check initial time
        try:
            dt.datetime.strptime(
                self.parameter("initial_time").value, "%d/%m/%Y %H:%M:%S"
            )
        except ValueError:
            msg = (
                self._get_error_header_()
                + f"Initial_time: {self.parameter('initial_time').value} does not match format (dd/mm/yyyy HH:MM:SS)"
            )
            errors.append(Message(msg, "ERROR"))
        # Check daylight saving dates
        if self.parameter("daylight_saving").value:
            try:
                dt.datetime.strptime(
                    self.parameter("daylight_saving_start_time").value,
                    "%d/%m/%Y %H:%M:%S",
                )
            except ValueError:
                msg = (
                    self._get_error_header_()
                    + f"Initial_time: {self.parameter('daylight_saving_start_time').value} does not match format (dd/mm/yyyy HH:MM:SS)"
                )
                errors.append(Message(msg, "ERROR"))
            try:
                dt.datetime.strptime(
                    self.parameter("daylight_saving_end_time").value,
                    "%d/%m/%Y %H:%M:%S",
                )
            except ValueError:
                error = (
                    self._get_error_header_()
                    + f"Initial_time: {self.parameter('daylight_saving_end_time').value} does not match format (dd/mm/yyyy HH:MM:SS)"
                )
                errors.append(Message(msg, "ERROR"))

        self._set_ordered_component_list_()
        list = self._ordered_component_list_
        for comp in list:
            error_comp = comp.check()
            if len(error_comp) > 0:
                for e in error_comp:
                    errors.append(e)
            if comp.parameter("name").value in names:
                msg = (
                    self._get_error_header_()
                    + f"'{comp.parameter('name').value}' is used by two or more components as name"
                )
                errors.append(Message(msg, "ERROR"))
            else:
                names.append(comp.parameter("name").value)

        if len(errors) == 0:
            self._sim_.message(Message("Checking completed.", "CONSOLE"))
        else:
            for error in errors:
                self._sim_.message(error)

        return errors

    def simulate(self, progress=None, shadow_progress=None):
        """Run the time simulation of the project

        Orders the components, runs pre_simulation() on them and then, for each of the
        `n_time_steps` time steps, the pre-iteration, the iterations until every component
        converges (at most `n_max_iteration`) and the post-iteration. Results are stored in
        the variables of the components.

        With `warm_up_days` > 0 the days before `initial_time` are simulated first
        (warm-up, to start from the thermal state of the building instead of the
        initial temperatures) and their results are dropped: the variables keep only
        the `n_time_steps` of the simulation period. The weather file wraps around the
        year (typical year), so a simulation starting on 1 January warms up with the
        end of December.

        The progress is printed with a tqdm bar; `progress` reports it elsewhere as well,
        such as a progress bar of a notebook or an app.

        Args:
            progress (callable, optional): called after each time step as
                `progress(step, total)`, with step from 1 to total, the number of time
                steps including the warm-up.
                Defaults to None.
            shadow_progress (callable, optional): called while the shadows are
                calculated before the time steps (with shadow_calculation other
                than "NO"), after each sun position, as `shadow_progress(done,
                total)`. Defaults to None.
        """
        n = self.parameter("n_time_steps").value
        date = dt.datetime.strptime(
            self.parameter("initial_time").value, "%d/%m/%Y %H:%M:%S"
        )
        delta_t = self.parameter("time_step").value
        n_warm = round(self.parameter("warm_up_days").value * 86400 / delta_t)
        self._warm_up_steps_ = n_warm
        n_total = n + n_warm
        date = date - dt.timedelta(0, n_warm * delta_t)  # start of the warm-up
        date = date + dt.timedelta(0, delta_t / 2)  # Centered in the interval
        if self.parameter("daylight_saving").value:
            date_dls_start = dt.datetime.strptime(
                self.parameter("daylight_saving_start_time").value, "%d/%m/%Y %H:%M:%S"
            )
            date_dls_end = dt.datetime.strptime(
                self.parameter("daylight_saving_end_time").value, "%d/%m/%Y %H:%M:%S"
            )

        # Update props
        if self.parameter("simulation_file_met").value != "not_defined":
            met_file = self.component(self.parameter("simulation_file_met").value)
        else:
            met_file = None
        try:
            if met_file is not None:
                altitude = met_file.altitude
                atm_p = sicro.GetStandardAtmPressure(altitude)
                w_50 = sicro.GetHumRatioFromRelHum(22.5, 0.5, atm_p)
                self._sim_.props["ATM_PRESSURE"] = atm_p
                self._sim_.props["ALTITUDE"] = altitude
                self._sim_.props["W_50"] = w_50
                self._sim_.props["RHO_A"] = sicro.GetMoistAirDensity(22.5, w_50, atm_p)
        except Exception as e:
            msg = (self._get_error_header_()
                + f"Error reading file: {self.parameter('simulation_file_met').value} -> {e}")
            self._sim_.message(Message(msg, "ERROR"))

        self._set_ordered_component_list_()
        
        # Initialize 3D environment
        self.env_3D = Environment_3D()
        if self.parameter("shadow_calculation").value != "NO":
            self.create_3D_environment(self.env_3D)
            self._sim_.message(Message("Calculating solar direct shadows ...", "CONSOLE"))
            self.env_3D.calculate_solar_tables(progress=shadow_progress)
        self._pre_simulation_(n_total, delta_t)
        dates = self.dates()
        if n_warm > 0:
            warm_dates = [dates[0] - dt.timedelta(0, k * delta_t) for k in range(n_warm, 0, -1)]
            dates = np.concatenate([np.array(warm_dates, dtype=object), dates])
        self._sim_df = pd.DataFrame({"dates": dates})
        self._sim_df["n_iterations"] = 0
        self._sim_df["last_component"] = "None"
        self._sim_df["converged"] = True

        warm_text = (f" (warm-up of {self.parameter('warm_up_days').value} days)"
                     if n_warm > 0 else "")
        self._sim_.message(
            Message(f"Simulating {self.parameter('name').value}{warm_text}: ...", "CONSOLE")
        )

        tq = trange(n_total, unit="step", colour="blue")
        for i in tq:
            daylight_saving = False
            if self.parameter("daylight_saving").value:
                if date > date_dls_start and date < date_dls_end:
                    daylight_saving = True

            # Update Shadows
            if self.parameter("shadow_calculation").value == "INSTANT" and met_file is not None:
                cos = met_file.sun_cosines(date)
                if len(cos) == 3:
                    self.env_3D.calculate_shadows(cos,create_polygons=False)
                else:
                    self.env_3D.delete_shadows()

            self._pre_iteration_(i, date, daylight_saving)
            converge = False
            n_iter = 0
            while not converge and n_iter < self.parameter("n_max_iteration").value:
                if self._iteration_(i, date, daylight_saving, n_iter):
                    converge = True
                n_iter += 1
            tq.set_postfix(n_iter=n_iter)
            self._sim_df.at[i, "n_iterations"] = n_iter
            self._sim_df.at[i, "converged"] = converge
            self._post_iteration_(i, date, daylight_saving, converge)
            date = date + dt.timedelta(0, delta_t)
            if progress is not None:
                progress(i + 1, n_total)

        if n_warm > 0:  # results of the warm-up dropped
            for comp in self._ordered_component_list_:
                comp._drop_warm_up_(n_warm)
            self._sim_df = self._sim_df.iloc[n_warm:].reset_index(drop=True)
        n_not_converged = (
            len(self._sim_df["converged"]) - self._sim_df["converged"].sum()
        )
        if n_not_converged > 0:
            self._sim_.message(
                Message(f"{n_not_converged} time steps did not converge.", "WARNING")
            )
        self._post_simulation_()

    def _pre_simulation_(self, n_time_steps, delta_t):
        for comp in self._ordered_component_list_:
            comp.pre_simulation(n_time_steps, delta_t)

    def _post_simulation_(self):
        for comp in self._ordered_component_list_:
            comp.post_simulation()

    def _pre_iteration_(self, time_index, date, dayligth_saving):
        for comp in self._ordered_component_list_:
            comp.pre_iteration(time_index, date, dayligth_saving)

    def _iteration_(self, time_index, date, dayligth_saving, n_iter):
        converge = True
        for comp in self._ordered_component_list_:
            if not comp.iteration(time_index, date, dayligth_saving, n_iter):
                self._sim_df.at[time_index, "last_component"] = comp.parameter(
                    "name"
                ).value
                converge = False
        return converge

    def _post_iteration_(self, time_index, date, dayligth_saving, converged):
        for comp in self._ordered_component_list_:
            comp.post_iteration(time_index, date, dayligth_saving, converged)

    def dates(self):
        """Dates of the simulation time steps

        Returns:
            numpy.ndarray of datetime: Date of each time step, centered in the interval
                (for hourly steps, 00:30, 01:30...).
        """
        n = self.parameter("n_time_steps").value
        date = dt.datetime.strptime(
            self.parameter("initial_time").value, "%d/%m/%Y %H:%M:%S"
        )
        delta_t = self.parameter("time_step").value
        date = date + +dt.timedelta(0, delta_t / 2)  # Centered in the interval
        array = np.empty(n, dtype=object)

        for i in range(n):
            array[i] = date
            date = date + dt.timedelta(0, delta_t)

        return array

    def _repr_html_(self):
        html = f"<h3>Project: {self.parameter('name').value}</h3><p>{self.parameter('description').value}</p>"
        html += "<strong>Parameters:</strong>"
        html += self.parameter_dataframe().to_html()
        html += "<br/><strong>Components list:</strong>"
        html += self.component_dataframe().to_html()
        return html

    def simulation_dataframe(self):
        """Information of the last simulation, one row per time step

        Returns:
            pandas.DataFrame: Date, number of iterations, convergence and last component
                that did not converge of each time step.
        """
        return self._sim_df

    def editor(self):
        """Interactive editor for the whole project definition.

        Returns an anywidget that works in Jupyter and, wrapped in
        mo.ui.anywidget(), in Marimo. The document is read with write_dict();
        the widget does not write back to this project.

        Returns:
            ProjectEditor: widget holding the project document in .value
        """
        # Imported here: opensimula.editor reaches Project through Simulation,
        # so a module level import would close the cycle.
        from opensimula.editor import ProjectEditor

        return ProjectEditor(self)

    def results(self, *variables, height=600, chart_height=300, show_3d=False):
        """Interactive viewer of the simulation results.

        Returns an anywidget that works in Jupyter and, wrapped in
        mo.ui.anywidget(), in Marimo: the variables of the components are listed
        on the left and the selected ones plotted on the right, one chart per
        unit, with the frequency, aggregation and interval chosen in its toolbar.

        Args:
            *variables (str): variables to show from the start, as
                "component.variable", e.g. "spaces_1.temperature".
            height (int, optional): height of the whole widget, in pixels. Defaults to 600.
            chart_height (int, optional): height of each chart, in pixels. Defaults to 300.
            show_3d (bool, optional): show the 3D view of the project above the
                charts; clicking a surface there opens its variables. Defaults to False.

        Returns:
            ResultsViewer: widget; its dataframe() method returns what it shows.
        """
        from opensimula.editor import ResultsViewer

        viewer = ResultsViewer(self, height=height, chart_height=chart_height, show_3d=show_3d)
        if variables:
            viewer.select(*variables)
        return viewer

    def create_3D_environment(self, env_3D):
        """Add the polygons of the project's surfaces and openings to a 3D environment

        Args:
            env_3D (Environment_3D): environment the polygons are added to
        """
        for component in self.component_list("all"):
            if not hasattr(component, "get_polygon_3D"):
                continue
            try:
                polygon = component.get_polygon_3D()
            except (AttributeError, IndexError, TypeError):
                # A surface whose space, or an opening whose surface, does not
                # resolve has no place to be. It is left out rather than
                # bringing the whole view down; check() names the reference.
                continue
            self._set_polygon_origin_(polygon, component)
            env_3D.add_polygon_3D(polygon)

    def _set_polygon_origin_(self, polygon, component):
        """Record which component a polygon came from, and which spaces it bounds.

        Polygon_3D is geometry and knows nothing of the model, so the link is
        made here, where the component is still at hand. It is what lets a
        viewer show one space at a time; an interior partition belongs to the
        two spaces on either side of it.
        """
        polygon.component = component.parameter("name").value
        polygon.component_type = component.parameter("type").value

        surface = component
        if polygon.component_type == "Opening":
            surface = component.get_surface()
        if surface is None:
            return

        parameters = surface.parameter_dict()
        if "surface_type" in parameters:
            polygon.surface_type = parameters["surface_type"].value
        if "spaces" in parameters:
            polygon.spaces = [
                name for name in parameters["spaces"].value if name != "not_defined"
            ]
           
    def geometry_dict(self, shadow_date=None):
        """Geometry of the project as plain data, for a 3D viewer

        Args:
            shadow_date (datetime, optional): with a date, the surfaces are split
                into their sunny and shaded parts for the sun of that date and
                time (with the weather file of the project, as show_3D_shadows).

        Returns:
            dict: {"meshes": [...], "spaces": [...]}, one mesh per polygon with
                its triangles and the component and spaces it belongs to; with
                a shadow_date also "sun": "day", "night" or "no weather"
        """
        env_3D = Environment_3D()
        self.create_3D_environment(env_3D)
        if shadow_date is None:
            return env_3D.geometry_dict()
        file_met = self.parameter("simulation_file_met").component
        if file_met is None:
            return {**env_3D.geometry_dict(), "sun": "no weather"}
        cosines = file_met.sun_cosines(shadow_date)
        if len(cosines) != 3:
            return {**env_3D.geometry_dict(), "sun": "night"}
        env_3D.calculate_shadows(cosines)
        return {**env_3D.geometry_dict(polygons_type="Building_shadows"), "sun": "day"}

    def show_3D(self):
        """Show the 3D geometry of the project (Plotly)"""
        env_3D = Environment_3D()
        self.create_3D_environment(env_3D)
        env_3D.show(polygons_type="initial")

    def plotly_figure_3D(self):
        """The Plotly figure of show_3D(), returned instead of shown, so it
        can be composed, saved, or otherwise reused."""
        env_3D = Environment_3D()
        self.create_3D_environment(env_3D)
        return env_3D.plotly_figure(polygons_type="initial")

    def show_3D_shadows(self, date):
        """Show the 3D geometry with the shadows of the sun at a date (Plotly)

        Args:
            date (datetime): date and time; at night a warning is shown instead
        """
        env_3D = Environment_3D()
        self.create_3D_environment(env_3D)
        file_met = self.parameter("simulation_file_met").component
        cos = file_met.sun_cosines(date)
        if len(cos) == 3:
            env_3D.calculate_shadows(cos)
            env_3D.show(polygons_type="Building_shadows")
        else:
            self._sim_.message(Message(date.strftime("%H:%M,  %d/%m/%Y") + " is night", "WARNING"))

    def show_3D_shadows_animation(self, date):
        """Show an hourly animation of the shadows of the sun along a day (Plotly)

        Args:
            date (datetime): day of the animation (the time is ignored)
        """
        env_3D = Environment_3D()
        self.create_3D_environment(env_3D)
        file_met = self.parameter("simulation_file_met").component
        texts = []
        cosines = []
        for hour in range(24):
            new_date = date.replace(hour=hour, minute=0, second=0)
            cos = file_met.sun_cosines(new_date)
            if len(cos) == 3:  # Day time
                texts.append(new_date.strftime("%H:%M,  %d/%m/%Y"))
                cosines.append(cos)
        env_3D.show_animation(texts, cosines, polygons_type="Building_shadows")

            