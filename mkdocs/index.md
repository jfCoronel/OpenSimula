
![Logo](img/logo_opensimula.png) 

This site contains the documentation for the
___opensimula___ project. Github site [![Github logo](img/github_logo.png)](https://github.com/jfCoronel/opensimula)

`opensimula` is a component-based time simulation environment in Python. 

The main objective is the thermal and energy simulation of different systems and installations, mainly in buildings, although it can be used to simulate any component that presents a temporal variation.

<img src="img/shadows_example.png" alt="Building shadows example" width="600"/>

![Plot variables example](img/plot_example.png)


### Structure

The general object structure provided by opensimula is composed of three main elements:

- Simulation: The global environment for simulation.
- Project: A set of components that define a problem that can be temporarily simulated.
- Component: These are the base elements on which the simulation is performed. The types of components currently available can be consulted in section [Component list](component_list.md).

![Global structure](img/global_structure.png)

### Parameters

**Parameters** are used to define the characteristics that make up the projects and components. 

![Paremeters](img/parameters.png)

Parameters can be of different types depending on the type of information they contain (strings, boolean, integer, float, options, ...). A list of all parameter types and their possibilities can be found in the [User guide](user_guide.md#parameters). :


### Variables

**Variables** are elements included in the components to store the temporal 
information generated during the simulation.

![Variables](img/variables.png)

## Documentation

1. [Getting started](getting_started.md)
2. [User guide](user_guide.md)
3. [Component list](component_list.md)
3. [Developer guide](developer_guide.md)

## Release notes

__Current Version 0.13.3__ (December 11, 2026): importer of HULC projects (`.ctehexml`, the Spanish CTE tool) with their systems (multisplit, single zone and ducted DX units, water plants for heating and DHW), multipliers, the operation of tertiary buildings, their shades and the indicators of the rating, movable shading of the openings, ducted DX units for several zones with heat recovery, zone multipliers, and the solar contribution of the DHW demands. Projects of 0.12 run unchanged.

The changes of every version, and how to upgrade from earlier ones, are in the [Release notes](release_notes.md).
