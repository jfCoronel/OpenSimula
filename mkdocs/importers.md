# Importing projects

OpenSimula can read buildings made with other programs and turn them into a project (the
dictionary of `Project.read_dict()`, or a JSON file) that can be simulated, edited in the
app and completed with systems.

## HULC (.ctehexml)

[HULC](https://www.codigotecnico.org/Programas/HerramientaUnificadaLIDERCALENER.html) is
the official Spanish tool to verify the CTE DB-HE and certify the energy performance of
buildings. Its project files (`.ctehexml`) have an XML header with the general data
(climate zone, province...) and the building in BDL, the language of LIDER / DOE-2. The
importer converts:

- the materials, constructions, glazings, frames and opening types (with the effective
  frame conductance that HULC stores in each window);
- the geometry: floors, spaces, walls, roofs, floors and windows, with the rotation of the
  building to the north;
- the schedules and the conditions of each space (occupancy, lighting, equipment,
  infiltration and ventilation);
- an ideal loads system (`HVAC_perfect_system`) with the setpoints of the file in each
  conditioned space (the unconditioned ones float, as in HULC);
- the weather file of the climate zone, from a folder with the CTE weather files.

Many materials, glazings and frames are referred to in the `.ctehexml` only by their name:
their properties are in the catalogue of HULC, the file `BDCatalogo.bdc`. It is not
distributed with OpenSimula: on Windows the importer looks for it in the HULC installation;
on macOS and Linux (or anywhere) give it with `catalogue` (`--catalogue`), the file or its
folder, or with the `HULC_CATALOGUE` environment variable. The CTE weather files
(`zonaD3.met`...) can be downloaded from the
[Código Técnico de la Edificación](https://www.codigotecnico.org/) site.

In the app (`opensimula gui`), **Import a HULC project (.ctehexml)** does the same: choose in
file browsers the HULC file, the catalogue (if none is chosen, the one found is used) and a
weather file (`.met`); with **Use the climate zone of the project** (on by default) the
file of the climate zone of the project is taken from the folder of the file chosen (the
CTE weather files), otherwise the file chosen. **Import** opens the project in the editor,
ready to simulate; **Save** proposes the name of the project with `.json`.
The name of the project is that of the HULC project, or that of the file when HULC kept its
default text ("Nombre del Proyecto").

From the command line:

```bash
opensimula import-hulc building.ctehexml --catalogue BDCatalogo.bdc --weather CTEdatosMET/
opensimula gui building.json
```

`--weather` takes a `.met` file or the folder of the CTE weather files (the one of the
climate zone of the project is chosen); `-o` sets the project file to write (by default the
name of the `.ctehexml` with `.json`), `--no-hvac` leaves out the ideal loads systems and
`--systems HULC` converts the systems of the project (see below).

From Python:

```python
import opensimula as osm
from opensimula.importers.hulc import read_ctehexml

project, report = read_ctehexml("building.ctehexml", catalogue="BDCatalogo.bdc",
                                weather_file="CTEdatosMET/")
print(report["climate_zone"], report["geometry_components"])
sim = osm.Simulation()
pro = sim.new_project("building")
pro.read_dict(project)
pro.simulate()
```

`report` tells what was found: the climate zone and province, the number of components of
each kind and the elements taken from the catalogue. By default (`systems="IDEAL"`) the
conditioned spaces get ideal loads systems, so the result is the demand of the building.

### Systems

With `systems="HULC"` (`--systems HULC`) the systems of the HULC project are converted to
OpenSimula systems, with the curves of their equipment (the polynomials of the CALENER
catalogue, as expressions with their variables clipped to the limits of the curve):

| HULC system | OpenSimula |
|---|---|
| `SIS_Autonomo`, `SIS_Autonomo2` (multisplit: outdoor unit and indoor units) | `HVAC_MDX_system`, `MDX_outdoor_unit`, one `MDX_indoor_unit` per zone; `HEAT_RECOVERY` mode if the system recovers heat |
| `SIS_ClimatizacionUnizona` (air-to-air unit of one zone) | `HVAC_DX_system` and `DX_unit` |

The setpoints and the operation of each zone are those of its ideal loads system (the
conditions of the space in HULC). Not converted yet: water systems (`SIS_Mixto`,
`SIS_Acs`: boilers, heat pumps, radiators, tanks, domestic hot water) and ducted units
(`SIS_Conductos`, `SIS_Conductos2`). A system is converted only if all the systems that
serve its zones can be converted; otherwise those zones keep their ideal loads system and
`report["systems"]` lists them (`pending`) and the systems left out with the reason
(`skipped`).

Conditioned spaces without any system follow the rules of the CTE rating: in residential
buildings (`tipoUso` "Residencial") they get the ideal loads system (the reference
substitution system), and in other buildings they are left free floating.

With the test building of the importer (an office building in climate zone D3, Madrid) the
annual heating and cooling demand of OpenSimula is 15 % and 17 % above that of HULC; the
causes of the difference are being studied.

The importer is based on the one written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.

::: opensimula.importers.hulc.importer.read_ctehexml

::: opensimula.importers.hulc.importer.find_catalogue

::: opensimula.importers.hulc.importer.cte_weather_file
