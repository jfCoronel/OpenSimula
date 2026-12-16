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
`--systems HULC` converts the systems of the project (see below); `--no-indicators` leaves
out the indicators of the rating.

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

The operation follows the rules of the HULC simulation:

- **Ventilation of the tertiary uses** (conditions with `INF-METHOD = CRACK-AIR-CHANGE`):
  `INF-FLOW/AREA` is a flow of outdoor air in m³/h per m² of floor, with the `INF-SCHEDULE`
  and only while the space is occupied (its occupancy above 0). The flow is
  `INF-FLOW/AREA` × floor area, as in the hourly results of HULC (its input file gives it
  as air changes over the net volume of the space); it is converted to air changes of the
  volume of the space (`INF-FLOW/AREA` / height) and added to the infiltration of the space
  type, in a space type for each height (`<use>_h<height>`). It is the ventilation the
  demand engine of HULC puts in the loads; with the systems, ESTO2 takes the outdoor air of
  each system instead. So does the importer with `systems="HULC"`: the spaces served by a
  converted system get a variant of their space type without this term (`<type> (system
  air)`, listed in `report["systems"]["without_space_ventilation"]`) and their outdoor air
  is the `vVentilacion` of the system; the infiltration while the space is empty stays.
  The residential buildings keep their infiltration (with the extraction ventilation),
  as ESTO2 does. In a tertiary test case of 100 m² with a single zone unit of 443 m³/h of
  outdoor air, the heating electricity goes from 29.2 to 23.9 kWh/m² (HULC 23.85).
- **Infiltration** of the habitable spaces: as HULC, one constant flow for the whole
  building with the crack model of the CTE procedure (Tabla 14 of the *Condiciones
  técnicas de los procedimientos para la evaluación de la eficiencia energética*): constant
  wind of 2.8 m/s, q = C·A·(Δp/100)^0.67 through the envelope of the conditioned zone
  (opaque C = `PERMEABILIDAD`, 16 m³/h·m² at 100 Pa in new buildings and 29 in existing
  ones; windows and doors their `INF-COEF`), pressure coefficients +0.25 / −0.50 on the
  two halves of every wall and −0.60 on the roofs, the internal pressure from the balance
  and the air density at the altitude. In residential buildings the ventilation
  (`valorImpulsionAire`) is an extraction with admission openings sized for it (its flow
  at 6 Pa) and the outdoor air is all the inflow of the balance. The flow is spread over
  the habitable spaces by net volume (`<use>_inf<air changes>`); in tertiary uses it only
  enters while the space is empty (the ventilation replaces it), in residential ones all
  the year, with 4 air changes of the net volume in the summer nights (0 to 8 h). Checked
  with HULC runs of test boxes: within 2 % (4–6 % for a box twice as high or with an
  adiabatic roof). Passing `infiltration` or `ventilation_ach` replaces it with the air
  changes of the space conditions.
- **Lighting of the tertiary buildings**: the installed power of each space (`POWER`, W/m²)
  with the lighting schedule of its use (`<use>_L<power>`), except in the uses without
  lighting (unhabitable spaces).
- **Seasons**: in residential buildings heating only in the heating season and cooling only
  out of it (`SEASON-SCH`); tertiary buildings can heat and cool all the year.
- **Partitions**: interior convective coefficient of 2 W/m²K on both sides.
- **Movable shading** of the windows with automatic control (`HayConAutDisSomMov`, the
  irradiance on the window above which the device is on: 0, 200, 300 or 500 W/m², or
  "NO" = 0 and "SI" = 200; 300 W/m² when the file has not got it): a variant of the opening type of the window (`<type> (shading <value> above
  <irradiance>)`) whose `shading_factor` lets the fraction `transmisividadJulio` of the
  solar radiation through in the period of the shading elements of the general data
  (`MesIniPerSom` to `MesFinPerSom`, June to September by default) when the irradiance is
  above that value. Without control (`HayConAutDisSomMov` = 0 or "NO") `transmisividadJulio` is
  only the solar factor of the check of the solar control of HE1 (q_sol;jul) and there is
  no shading. OpenSimula always simulates the device dynamically: the fixed seasonal
  factors HULC applies in residential buildings (its option "factores fijos") are not
  reproduced.
- **Blinds of residential buildings** (`residential_blinds=True`): the blinds
  ("elementos de oscurecimiento") that the Condiciones técnicas of the evaluation
  procedures make mandatory in residential buildings (Tablas 6 and 13): actuated from 8 to
  24 h in the shading period of the general data (30 % of the window darkened) and from
  0 to 8 h the rest of the year (100 %); while actuated, without data of the device, the
  solar factor × 0.7 and U × (0.70 + 0.30/(1 + 0.165 U)), U of the window from its glazing
  and frame. Each window (opening type with glazing) gets the variant `<type> (blinds)`,
  with `shading_factor` (times the movable shading of the window, which acts
  independently) and `U_factor`; the hours are official time.
- **Thermal bridges** (`thermal_bridges=True`): `thermal_bridges` (W/K) of each habitable
  space, steady state between the outdoor air and the air of the space, as HULC. The ψ are
  the `TTL` of the `THERMAL-BRIDGE` objects of the file and the lengths are measured on the
  3D geometry: the edges shared by the exterior walls of habitable spaces with a roof
  (`UNION_CUBIERTA`), a floor on the ground (`UNION_SOLERA_PAREDEXT`) or over the outdoor
  air (`ESQUINA_CONVEXA_FORJADO`), another wall in the same plane above or below (slab
  front, `FRENTE_FORJADO`) or at an angle (`ESQUINA_CONVEXA` 225–360° outside,
  `ESQUINA_CONCAVA` 0–135°). As in HULC (found with test cases with a single ψ different
  from 0), the ψ·L of a junction is shared by the two elements and only the half of the
  walls is simulated; the openings count completely (lintel and sill along the width,
  jambs along twice the height). Pillars are not counted. In buildings of one space per
  floor the lengths are those HULC writes in its input file; in buildings of several
  spaces HULC measures some junctions differently (in a test building, 19.5 W/K against
  31.2 W/K with the lengths of HULC; in example III of the DB-HE guide 268 against 281).
- **Official time**: the project has `daylight_saving` (last Sunday of March to last
  Sunday of October), so the schedules move one hour in summer as in HULC; the weather and
  the sun stay in solar time.
- **Shades**: the `BUILDING-SHADE` of the project (neighbouring buildings, porches,
  canopies...), given by their vertices or as a rectangle, are `Solar_surface` that cast
  shadows on the building, turned with it (`BUILD-PARAMETERS AZIMUTH`). The overhang and
  the fins of each window (`OVERHANG-*`, `LEFT-FIN-*`, `RIGHT-FIN-*`, as in DOE-2: the
  overhang at `OVERHANG-B` above the window and `OVERHANG-A` to the left of it, tilted
  down below an `OVERHANG-ANGLE` of 90°; the fins at `FIN-A` from the sides, their top
  `FIN-B` below the top of the window) are `Solar_surface` named `<window>_shade<n>`,
  attached to the outer face of the wall; the setback of the window (`SETBACK`) is its
  `setback`.

### Systems

With `systems="HULC"` (`--systems HULC`) the systems of the HULC project are converted to
OpenSimula systems, with the curves of their equipment (the polynomials of the CALENER
catalogue, as expressions with their variables clipped to the limits of the curve):

| HULC system | OpenSimula |
|---|---|
| `SIS_Autonomo`, `SIS_Autonomo2` (multisplit: outdoor unit and indoor units) | `HVAC_MDX_system`, `MDX_outdoor_unit`, one `MDX_indoor_unit` per zone; `HEAT_RECOVERY` mode if the system recovers heat |
| `SIS_ClimatizacionUnizona` (air-to-air unit of one zone) | `HVAC_DX_system` and `DX_unit` |
| `SIS_Conductos`, `SIS_Conductos2` (ducted air-to-air unit, a supply outlet `UT_ImpulsionAire` per zone) | `HVAC_DX_system` for several zones and `DX_unit`; `Heat_recovery` if the system has one |
| `SIS_Acs` (domestic hot water) and `SIS_Mixto` (heating and domestic hot water) | `HVAC_water_system` with an `HVAC_water_generator` for each `Boiler` (`EQ_Caldera`) or `Chiller_heat_pump` (`EQ_ED_AireAgua_BDC`) and the `Water_tank` (`EQ_Acumulador_AC`); `DHW_demand` for each `DemandaACS`; for the terminal units `UT_AguaCaliente`, an `HVAC_water_circuit` and one `HVAC_radiator_system` with its `Radiator` per zone |

Details of the water systems:

- The tank is the water of the plant: its thermostat starts the generators at the low
  setpoint (`tConsignaBaja`) and stops them at the high one (`tConsignaAlta`): plant
  setpoint the high one, `dead_band` their difference. Without a tank the plant gives
  water at the supply temperature of the system, with priority to the DHW.
- Boilers: nominal efficiency times the curves of supply temperature and part load (of the
  power and of the time). Heat pumps: capacity and power with the supply water and outdoor
  wet bulb temperatures, power with the part load.
- The terminal units give their maximum capacity whatever the temperature of the water, as
  in HULC: they are radiators with that output at the heating supply temperature of the
  system (`tImpulsionCal`), the water of the circuit that feeds them (mixing valve), with a
  thermostatic valve and no radiant part. The circuit has a pump without power (HULC has
  none).
- DHW: the daily volume (`conACSDiario`) at the use temperature, with the hourly profile of
  the DB-HE (`cte.dhw_profile_schedules()`). Mains water: the monthly temperatures of the
  DB-HE (Anejo G) for the province of the project corrected with its altitude
  (`cte.mains_temperatures()`); HULC uses hourly values. The solar
  contribution (`porcentajeES`, by month if given) is the `solar_fraction` of the demand:
  it does not reach the plant and is renewable energy.

Details of the ducted units:

- The same supply air goes to all the zones of the unit, a part of the air flow to each one
  in proportion to the air flow of its outlets (`vImpulsionNom` times their `multiplicador`).
- The thermostat is in the control zone (`zonaControl`, control "SPACE"): it gets the
  conditions of its ideal system and the other zones receive the air without their own
  control. Without a control zone among the zones of the outlets, the mixed return air is
  controlled (control "RETURN_AIR"), with a warning.
- Outdoor air (`vVentilacion`) as a fraction of the supply air; free cooling
  (`enfriamientoGratuito`) as the economizer by temperature or enthalpy; the heat recovery
  (`recuperacionCalor`, `eficienciaRecuperador`) as a `Heat_recovery` of that sensible
  effectiveness with partial bypass towards the setpoint.
- The equipment is a `DX_unit` as that of the single zone units.
- A unit with terminal units of other types is not converted.

Air-to-air units (single zone and ducted): the part load factor is that of the sensible
load, and the latent load of the `DX_unit` grows with it (the total load is proportional
to it), as the default curve `capTotRef_FCP` = FCP of HULC; another curve is not applied
(warning).

**Multipliers.** The multiplier of a space is that of its floor (`MULTIPLIER` of the FLOOR)
times its own: the `multiplier` of the `Space`, simulated once for its N equal spaces. The
multiplier m of a system (`multiplicador`) stands for m equal systems, each one serving its
zones, whose multipliers should be multiples of m (warning otherwise): it becomes one
system m times bigger (capacities, powers and air flows of its units, its generators,
tank, terminal units and DHW demands), the same at the same part load. For example, a
system ×2 for spaces ×4: one system twice as big for spaces with multiplier 4 (two systems
with two equal spaces each).

**Indicators of the rating.** With the systems (ideal or of HULC), the project gets the
indicators of the rating of HULC (`indicators=True`, the default):

- `Energy_indicators` "energy": the area of the habitable spaces (TYPE CONDITIONED or
  UNCONDITIONED, with their multipliers), the conversion factors of the region of the
  province (peninsula, Baleares, Canarias, Ceuta and Melilla).
- `Comfort_indicators` "comfort": the hours outside setpoint of the conditioned spaces,
  1 K beyond the setpoints.
- `CTE_compliance` "cte": C_ep,nren, C_ep,tot, hours outside setpoint and, with DHW, the
  renewable share (HE4), with the limits of the climate zone and the use of the building
  (residencial privado or other uses): `pro.component("cte").report()` after a simulation
  of the whole year.

**Not imported: systems of CALENER-GT.** Large tertiary buildings, usually with water
systems, are simulated by HULC through CALENER-GT (eQuest with the DOE-2.2 engine): HULC
exports the geometry to the INP format of DOE-2 and keeps the systems defined in DOE-2 in
a section of its own of the `.ctehexml` (the rating is always issued from HULC). The
importer does not read those systems yet: only the systems of HULC listed above.

A system is converted only if all the systems that serve its zones can be converted; otherwise those zones keep
their ideal loads system and `report["systems"]` lists them (`pending`) and the systems
left out with the reason (`skipped`).

Conditioned spaces without any system follow the rules of the CTE rating: in residential
buildings (`tipoUso` "Residencial") they get the ideal loads system (the reference
substitution system), and in other buildings they are left free floating. In residential
buildings a zone with systems for one service only (e.g. radiators) keeps the ideal system
for the other one (`report["systems"]["substitution"]`).

### Known limitations

- **Declared renewable energy**: the electricity produced on site
  (`panelFotoVoltaicoAutoConsumido`, `valoresMensualesELE`) and the contribution to DHW
  (`contribucionResACS`, `valoresMensualesACS`) that the general data of the file declare,
  and HULC deducts in the primary energy and the CO₂, are not imported: the importer warns
  and lists them in `report["declared_renewables"]` (annual and monthly kWh by source).
  With them, the primary energy, the CO₂ and the C_ep of OpenSimula are higher than those
  of HULC.
- **Systems of CALENER-GT**: not imported (see above).
- **Thermal bridges in buildings of several spaces**: some junctions are measured
  differently from HULC (see the thermal bridges above).
- **Demand against HULC**: in test cases simulated in HULC (zone of a single space,
  10×10×3 m) the heating demand of OpenSimula is 7–12 % above that of HULC in tertiary
  uses (41.1 against 38.4 kWh/m²) and 11–17 % in residential ones; the cooling of the
  residential cases is about 30 % below (8.7 against 12.1 kWh/m²). Part of it comes from
  the methods, which OpenSimula does not change to imitate HULC (ground of ISO 13370
  instead of a constant temperature, dynamic movable shading, diffuse radiation on the
  windows); the causes are being studied.
- **Compare like with like**: the demand of HULC (`ResultadosHorarios`, `NewBDL_O.res`)
  comes from its demand engine, with the ventilation of the spaces; its final energy,
  primary energy and CO₂ come from ESTO2, with the outdoor air of the systems. Compare the
  demand of OpenSimula with ideal systems (`systems="IDEAL"`) with the former and the
  energy with real systems (`systems="HULC"`) with the latter.

The importer is based on the one written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.

::: opensimula.importers.hulc.importer.read_ctehexml

::: opensimula.importers.hulc.importer.find_catalogue

::: opensimula.importers.hulc.importer.cte_weather_file
