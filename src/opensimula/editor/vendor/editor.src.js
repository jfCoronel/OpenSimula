// `npm run build` (in this directory) bundles this file plus Ajv into
// static/editor.js, the single dependency-free module anywidget actually
// ships. It used to import Ajv straight from esm.sh, which works in
// JupyterLab but silently fails in VS Code: its notebook webview CSP blocks
// fetching third-party scripts, and modules loaded by anywidget from a blob
// URL can't resolve relative/bare imports either, so bundling is required.
import Ajv2020 from "ajv/dist/2020.js";
import {
  VIEW_LAYOUT,
  axisRanges,
  column,
  defaultCamera,
  highlightGeometry,
  modelBounds,
  plotlyLoaded,
  receivePlotly,
} from "./view3d.js";
import { createGraphView, familyLegend } from "./graph.js";

// How long to wait after the last keystroke before pushing the document to the
// kernel. Syncing on every keystroke would round-trip a whole building on each
// character.
const DEBOUNCE_MS = 400;

// ____________________ schema helpers ____________________

// A list parameter is {anyOf: [{type: array, items: ITEM}, ITEM], x-list: true}
// because every *_list setter also accepts a bare scalar.
const isList = (sch) => sch?.["x-list"] === true;
const itemSchema = (sch) => (isList(sch) ? sch.anyOf[1] : sch);

// Help of a field: its description as a tooltip of the label and a "?" that opens
// the documentation at the parameter (description and x-doc of the schema, written
// by opensimula.help from the component pages of the documentation).
function addHelp(element, text, url, unit) {
  if (!text && !url) return;
  const tip = text ? (unit ? `${text} [${unit}]` : text) : "";
  if (tip) element.title = tip;
  if (!url) return;
  const link = document.createElement("a");
  link.className = "osm-help";
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = "?";
  link.title = tip ? `${tip}\n\nOpen the documentation` : "Open the documentation";
  link.addEventListener("click", (event) => event.stopPropagation());
  element.appendChild(link);
}

function fieldKind(sch) {
  const item = itemSchema(sch);
  if (item["x-ref"]) return "ref";
  if (item.enum) return "enum";
  if (item.type === "boolean") return "boolean";
  if (item.type === "integer") return "integer";
  if (item.type === "number") return "number";
  if (item["x-format"] === "math-exp") return "math";
  return "string";
}

// A number needs room for a number, not for a sentence: keeping the numeric
// fields short is what leaves the unit on the same line as the value.
function widthClass(kind, sch) {
  // A checkbox has to keep its own size: giving it a width centres the box
  // inside it instead of putting it where the other fields start.
  if (kind === "boolean" && !isList(sch)) return "osm-w-auto";
  if (isList(sch)) return "osm-w-wide";
  if (kind === "integer" || kind === "number") return "osm-w-num";
  if (kind === "enum" || kind === "ref") return "osm-w-mid";
  return "osm-w-wide";
}

const sameValue = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ____________________ 3D view ____________________

// plotly (the gl3d bundle, static/plotly3d.js) is sent by Python the first
// time a 3D view is opened, as in the results viewer, so opening the editor
// does not pay for a view that may stay shut. It used to be imported from
// esm.sh, which needs internet and is blocked by VS Code's notebook CSP. Once
// received it is shared by every widget of the page (view3d.js).
let plotlyRequest = null;

function loadPlotly(model) {
  const loaded = plotlyLoaded();
  if (loaded) return loaded;
  if (!plotlyRequest) {
    let resolve, reject;
    const promise = new Promise((ok, fail) => ([resolve, reject] = [ok, fail]));
    plotlyRequest = { promise, resolve, reject };
    model.send({ type: "plotly" });
  }
  return plotlyRequest.promise;
}

function plotlyReceived(buffer) {
  const request = plotlyRequest;
  plotlyRequest = null; // a failed load can be asked for again
  const loading = receivePlotly(buffer);
  if (request) loading.then(request.resolve, request.reject);
}

// The selected component, so it can be picked out of a wall of white surfaces.
const HIGHLIGHT = "rgb(255, 127, 14)";

// The colour of the building around the space being looked at.
const GHOST = "rgb(176, 176, 176)";

function splitMeshes(geometry, filters) {
  // The space filter does not drop the rest of the building, it pushes it back
  // as a wireframe: the space keeps its place in a recognisable model, and the
  // scene bounds stay the same, so filtering cannot move the camera.
  const active = [];
  const ghost = [];
  for (const mesh of geometry.meshes || []) {
    if (!filters.openings && mesh.component_type === "Opening") continue;
    const inSpace = !filters.space || mesh.spaces.includes(filters.space);
    (inSpace ? active : ghost).push(mesh);
  }
  return { active, ghost };
}

function ghostTrace(mesh) {
  const outline = mesh.outline || [];
  if (!outline.length) return null;
  const closed = [...outline, outline[0]];
  return {
    type: "scatter3d",
    mode: "lines",
    x: column(closed, 0),
    y: column(closed, 1),
    z: column(closed, 2),
    line: { color: GHOST, width: 1 },
    // What makes it scenery: no hover, and so no click either. Only the
    // surfaces of the filtered space answer the mouse.
    hoverinfo: "skip",
    showlegend: false,
  };
}

function geometryTraces(active, ghost, selected) {
  const traces = [];
  // What each trace is, so a click can say which component was hit and so the
  // highlight can be moved without rebuilding the scene.
  const infos = [];
  for (const mesh of active) {
    traces.push({
      type: "mesh3d",
      x: column(mesh.points, 0),
      y: column(mesh.points, 1),
      z: column(mesh.points, 2),
      i: column(mesh.faces, 0),
      j: column(mesh.faces, 1),
      k: column(mesh.faces, 2),
      color: mesh.color,
      opacity: mesh.opacity,
      name: mesh.name,
      hovertemplate: `<b>${mesh.name}</b><extra></extra>`,
      flatshading: true,
      lighting: { ambient: 0.85, diffuse: 0.5, specular: 0.05 },
    });
    infos.push({ kind: "mesh", owner: mesh.component, mesh });
    const outline = mesh.outline || [];
    if (outline.length) {
      const closed = [...outline, outline[0]];
      traces.push({
        type: "scatter3d",
        mode: "lines",
        x: column(closed, 0),
        y: column(closed, 1),
        z: column(closed, 2),
        line: { color: "black", width: 2 },
        hoverinfo: "skip",
        showlegend: false,
      });
      infos.push({ kind: "outline", owner: mesh.component, mesh });
    }
  }
  for (const mesh of ghost) {
    const trace = ghostTrace(mesh);
    if (!trace) continue;
    traces.push(trace);
    infos.push({ kind: "ghost", owner: null, mesh });
  }
  // One trace for the highlight, always last. Moving it is a single call, so
  // the camera can travel in the same call and no intermediate frame is drawn.
  traces.push({
    type: "mesh3d",
    ...highlightGeometry(active.find((mesh) => mesh.component === selected)),
    color: HIGHLIGHT,
    opacity: 1,
    flatshading: true,
    lighting: { ambient: 0.85, diffuse: 0.5, specular: 0.05 },
    hoverinfo: "skip",
    showlegend: false,
  });
  infos.push({ kind: "highlight", owner: null, mesh: null });
  return { traces, infos };
}

// "Was this written in the file?" cannot be answered: write_dict() emits every
// parameter, so the document always carries them all. What is well defined,
// and what the form can show, is whether the value still equals the default
// declared by the component class.
const isDefault = (sch, value) =>
  value === undefined || sameValue(value, sch.default);

function buildValidator(schema) {
  if (!schema || Object.keys(schema).length === 0) return {};
  try {
    // discriminator:true makes Ajv pick the branch matching "type" instead of
    // reporting one failure per component type, which turns
    // "must NOT have additional properties" into "conductivity must be >= 0".
    const ajv = new Ajv2020({ strict: false, allErrors: true, discriminator: true });
    return { validate: ajv.compile(schema) };
  } catch (err) {
    return { schemaError: String(err.message || err) };
  }
}

// ____________________ value coercion ____________________

function parseScalar(kind, raw) {
  if (kind === "integer") {
    const n = parseInt(raw, 10);
    return Number.isNaN(n) ? raw : n;
  }
  if (kind === "number" || kind === "math") {
    if (raw.trim() === "") return raw;
    const n = Number(raw);
    // A math expression stays a string unless it is a plain constant.
    return Number.isNaN(n) ? raw : n;
  }
  return raw;
}

const parseList = (kind, raw) =>
  raw.split(",").map((part) => parseScalar(kind, part.trim())).filter(
    (v) => v !== "",
  );

const formatList = (value) => (Array.isArray(value) ? value.join(", ") : String(value ?? ""));

export default {
  render({ model, el }) {
    let doc = structuredClone(model.get("value"));
    let schema = model.get("schema");
    let { validate, schemaError } = buildValidator(schema);
    let selection = { kind: "project" };
    let timer = null;
    let errorsByPath = new Map();

    const defs = () => schema.$defs || {};
    const components = () => (Array.isArray(doc.components) ? doc.components : []);

    const root = document.createElement("div");
    root.className = "osm-editor";
    root.innerHTML = `
      <div class="osm-list">
        <div class="osm-tree"></div>
        <div class="osm-list-actions">
          <select class="osm-new-type"></select>
          <button class="osm-new" type="button">Add</button>
          <button class="osm-delete" type="button">Delete</button>
        </div>
      </div>
      <div class="osm-right">
        <div class="osm-detail"></div>
        <div class="osm-view" hidden>
          <div class="osm-view-bar">
            <label>Space
              <select class="osm-space-filter"></select>
            </label>
            <label><input type="checkbox" class="osm-openings" checked> Openings</label>
            <label title="Sunny and shaded parts of the surfaces for the sun of a date and time (weather file of the project)"><input type="checkbox" class="osm-shadows"> Shadows</label>
            <input type="datetime-local" class="osm-shadow-date" step="3600" hidden>
            <span class="osm-sun-note"></span>
            <span class="osm-view-count"></span>
          </div>
          <div class="osm-plot"></div>
        </div>
        <div class="osm-graph" hidden>
          <div class="osm-view-bar">
            <label>Show
              <select class="osm-graph-filter">
                <option value="all">all</option>
                <option value="focus">selected and what it uses</option>
              </select>
            </label>
            <span class="osm-graph-buttons">
              <button type="button" class="osm-graph-out" title="Zoom out (or Ctrl/⌘ + wheel)">−</button>
              <button type="button" class="osm-graph-in" title="Zoom in (or Ctrl/⌘ + wheel)">+</button>
              <button type="button" class="osm-graph-fit" title="Fit the graph in the panel">Fit</button>
              <button type="button" class="osm-graph-fold" title="Fold again the types with many components">Fold</button>
            </span>
            <span class="osm-graph-legend"></span>
          </div>
          <div class="osm-graph-canvas"></div>
        </div>
      </div>`;
    el.appendChild(root);

    const bar = document.createElement("div");
    bar.className = "osm-bar";
    bar.innerHTML = `
      <div class="osm-status"></div>
      <button class="osm-toggle osm-apply" type="button" disabled>Apply</button>
      <button class="osm-toggle osm-form-toggle" type="button">Hide parameters</button>
      <button class="osm-toggle osm-view-toggle" type="button">Show 3D</button>
      <button class="osm-toggle osm-graph-toggle" type="button">Show graph</button>`;
    el.appendChild(bar);

    const status = bar.querySelector(".osm-status");
    const view = root.querySelector(".osm-view");
    const viewToggle = bar.querySelector(".osm-view-toggle");
    const formToggle = bar.querySelector(".osm-form-toggle");
    const applyButton = bar.querySelector(".osm-apply");
    const plot = view.querySelector(".osm-plot");
    const spaceFilter = view.querySelector(".osm-space-filter");
    const openingsToggle = view.querySelector(".osm-openings");
    const viewCount = view.querySelector(".osm-view-count");
    const shadowsToggle = view.querySelector(".osm-shadows");
    const shadowDate = view.querySelector(".osm-shadow-date");
    const sunNote = view.querySelector(".osm-sun-note");
    const graphPanel = root.querySelector(".osm-graph");
    const graphToggle = bar.querySelector(".osm-graph-toggle");
    const graphFilter = graphPanel.querySelector(".osm-graph-filter");
    const legend = graphPanel.querySelector(".osm-graph-legend");
    // the families of the legend are switches: a family switched off is left
    // out of the graph
    const hiddenFamilies = new Set();
    for (const family of familyLegend()) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "osm-graph-family";
      item.title = `Show or hide ${family.label.toLowerCase()} in the graph`;
      item.setAttribute("aria-pressed", "true");
      item.innerHTML = `<i style="background:${family.colour}"></i>`;
      item.append(family.label);
      item.onclick = () => {
        const off = !hiddenFamilies.has(family.key);
        if (off) hiddenFamilies.add(family.key);
        else hiddenFamilies.delete(family.key);
        item.classList.toggle("off", off);
        item.setAttribute("aria-pressed", String(!off));
        renderGraph();
      };
      legend.appendChild(item);
    }

    const tree = root.querySelector(".osm-tree");
    const detail = root.querySelector(".osm-detail");
    const newType = root.querySelector(".osm-new-type");
    const collapsed = new Set();

    // ____________________ sync ____________________

    const publish = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        // Traitlets compares by identity, so this has to be a new object.
        model.set("value", structuredClone(doc));
        model.set("errors", collectErrors());
        model.save_changes();
      }, DEBOUNCE_MS);
    };

    // ____________________ validation ____________________

    function danglingReferences() {
      // The schema cannot check this: references are component names, and
      // whether a name exists is a property of the document, not of the type.
      const byName = new Map(components().map((c) => [c.name, c]));
      const found = [];
      const scan = (container, sch, basePath) => {
        for (const [key, propSchema] of Object.entries(sch.properties || {})) {
          const item = itemSchema(propSchema);
          if (!item["x-ref"]) continue;
          const raw = container[key];
          if (raw === undefined) continue;
          const values = Array.isArray(raw) ? raw : [raw];
          values.forEach((name, i) => {
            if (name === "not_defined" || name === "" || String(name).includes("->")) return;
            const target = byName.get(name);
            const allowed = item["x-ref"].allowed_types || [];
            const path = isList(propSchema) ? `${basePath}/${key}/${i}` : `${basePath}/${key}`;
            if (!target) {
              found.push({ path, message: `no component named "${name}"`, severity: "warning" });
            } else if (allowed.length && !allowed.includes(target.type)) {
              found.push({
                path,
                message: `"${name}" is a ${target.type}, expected ${allowed.join(" or ")}`,
                severity: "warning",
              });
            }
          });
        }
      };
      scan(doc, schema, "");
      components().forEach((comp, i) => {
        const def = defs()[comp.type];
        if (def) scan(comp, def, `/components/${i}`);
      });
      return found;
    }

    function collectErrors() {
      const found = [];
      if (validate && !validate(doc)) {
        for (const err of validate.errors || []) {
          found.push({
            path: (err.instancePath || "").split("/").filter((p) => p !== ""),
            message: err.message,
            severity: "error",
          });
        }
      }
      for (const warn of danglingReferences()) {
        found.push({
          path: warn.path.split("/").filter((p) => p !== ""),
          message: warn.message,
          severity: warn.severity,
        });
      }
      return found;
    }

    function pendingChanges() {
      const pending = model.get("pending") || [];
      return Array.isArray(pending) ? pending : [];
    }

    function refreshApply() {
      const pending = pendingChanges();
      // Nothing to apply, or a document apply() would refuse anyway.
      const blocked = errorsByPath.size > 0
        && [...errorsByPath.values()].some((e) => e.severity === "error");
      applyButton.disabled = pending.length === 0 || blocked;
      applyButton.title = pending.length === 0
        ? "Every change is already in the project"
        : pending.join("\n");
    }

    function refreshErrors() {
      const found = collectErrors();
      errorsByPath = new Map();
      for (const e of found) {
        const key = "/" + e.path.join("/");
        if (!errorsByPath.has(key)) errorsByPath.set(key, e);
      }
      refreshApply();
      const errors = found.filter((e) => e.severity === "error");
      const warnings = found.filter((e) => e.severity === "warning");
      if (schemaError) {
        status.textContent = `Schema could not be compiled: ${schemaError}`;
        status.dataset.state = "error";
      } else if (pendingChanges().length > 0 && errors.length === 0) {
        // Adding, removing or renaming needs the project rebuilt, and that
        // waits for Apply. A plain change of value is already in.
        const pending = pendingChanges();
        const what = pending.length === 1 ? pending[0] : `${pending.length} changes`;
        status.textContent = `${what} — not in the project until you Apply`;
        status.dataset.state = "warn";
      } else if (errors.length === 0 && warnings.length === 0) {
        status.textContent = "No problems";
        status.dataset.state = "ok";
      } else {
        const parts = [];
        if (errors.length) parts.push(`${errors.length} error${errors.length > 1 ? "s" : ""}`);
        if (warnings.length) parts.push(`${warnings.length} warning${warnings.length > 1 ? "s" : ""}`);
        const first = errors[0] || warnings[0];
        status.textContent = `${parts.join(", ")} — /${first.path.join("/")} ${first.message}`;
        status.dataset.state = errors.length ? "error" : "warn";
      }
      return found;
    }

    // ____________________ left panel ____________________

    function pathOf(index, key) {
      return index === null ? `/${key}` : `/components/${index}/${key}`;
    }

    function countsByType() {
      const grouped = new Map();
      components().forEach((comp, index) => {
        if (!grouped.has(comp.type)) grouped.set(comp.type, []);
        grouped.get(comp.type).push({ comp, index });
      });
      return grouped;
    }

    function renderTree() {
      tree.innerHTML = "";
      const projectRow = document.createElement("div");
      projectRow.className = "osm-item osm-project";
      projectRow.textContent = doc.name ? `Project: ${doc.name}` : "Project";
      projectRow.classList.toggle("selected", selection.kind === "project");
      projectRow.onclick = () => {
        selection = { kind: "project" };
        render();
      };
      tree.appendChild(projectRow);

      const withErrors = new Set();
      for (const key of errorsByPath.keys()) {
        const match = key.match(/^\/components\/(\d+)/);
        if (match) withErrors.add(Number(match[1]));
      }

      for (const [type, entries] of [...countsByType()].sort()) {
        const header = document.createElement("div");
        header.className = "osm-group";
        header.textContent = `${collapsed.has(type) ? "▸" : "▾"} ${type} (${entries.length})`;
        header.onclick = () => {
          collapsed.has(type) ? collapsed.delete(type) : collapsed.add(type);
          renderTree();
        };
        tree.appendChild(header);
        if (collapsed.has(type)) continue;

        for (const { comp, index } of entries) {
          const row = document.createElement("div");
          row.className = "osm-item";
          row.textContent = comp.name ?? `(${type})`;
          row.classList.toggle("selected", selection.kind === "component" && selection.index === index);
          row.classList.toggle("has-error", withErrors.has(index));
          row.onclick = () => {
            selection = { kind: "component", index };
            render();
          };
          tree.appendChild(row);
        }
      }
    }

    // ____________________ fields ____________________

    function makeInput(kind, sch, value, onCommit) {
      const item = itemSchema(sch);
      let input;

      if (kind === "boolean" && !isList(sch)) {
        input = document.createElement("input");
        input.type = "checkbox";
        input.checked = value === true;
        input.onchange = () => onCommit(input.checked);
        return input;
      }

      if (kind === "enum" && !isList(sch)) {
        input = document.createElement("select");
        for (const option of item.enum) {
          const el = document.createElement("option");
          el.value = el.textContent = option;
          input.appendChild(el);
        }
        input.value = value ?? "";
        input.onchange = () => onCommit(input.value);
        return input;
      }

      if (kind === "ref" && !isList(sch)) {
        input = document.createElement("select");
        const allowed = item["x-ref"].allowed_types || [];
        const names = components()
          .filter((c) => allowed.length === 0 || allowed.includes(c.type))
          .map((c) => c.name);
        // Keep whatever is stored even if it points nowhere, so opening the
        // form never silently rewrites a dangling reference.
        if (value !== undefined && !names.includes(value)) names.unshift(value);
        for (const name of names) {
          const el = document.createElement("option");
          el.value = el.textContent = name;
          input.appendChild(el);
        }
        input.value = value ?? "";
        input.onchange = () => onCommit(input.value);
        return input;
      }

      input = document.createElement("input");
      if (isList(sch)) {
        input.type = "text";
        input.value = formatList(value);
        input.placeholder = "comma separated";
        input.onchange = () => onCommit(parseList(kind, input.value));
      } else if (kind === "integer" || kind === "number") {
        // A text field, not type="number": the browser would show the decimal
        // separator of its language (a comma in Spanish), while expressions use
        // the point and lists the comma. Anything that is not a number is kept as
        // typed and reported by the validation.
        input.type = "text";
        input.inputMode = kind === "integer" ? "numeric" : "decimal";
        input.spellcheck = false;
        input.value = value ?? "";
        input.onchange = () => onCommit(parseScalar(kind, input.value));
      } else {
        input.type = "text";
        if (kind === "math") input.classList.add("osm-mono");
        input.value = value ?? "";
        input.onchange = () => onCommit(parseScalar(kind, input.value));
      }
      return input;
    }

    function renderForm(container, sch, index) {
      const title = document.createElement("div");
      title.className = "osm-detail-title";
      title.textContent =
        index === null ? "Project parameters" : `${container.type}: ${container.name ?? ""}`;
      if (sch["x-doc"]) addHelp(title, `Documentation of ${container.type}`, sch["x-doc"]);
      detail.appendChild(title);

      const grid = document.createElement("div");
      grid.className = "osm-form";
      detail.appendChild(grid);

      for (const [key, propSchema] of Object.entries(sch.properties || {})) {
        // "type" is the discriminator and "components" is the list itself.
        if (key === "type" || key === "components") continue;

        const kind = fieldKind(propSchema);
        const item = itemSchema(propSchema);

        const label = document.createElement("label");
        label.className = "osm-label";
        label.textContent = key;
        addHelp(label, propSchema.description, propSchema["x-doc"], item["x-unit"]);
        grid.appendChild(label);

        const cell = document.createElement("div");
        cell.className = "osm-cell";
        const control = document.createElement("div");
        control.className = "osm-control";
        cell.appendChild(control);

        const commit = (next) => {
          container[key] = next;
          publish();
          refreshErrors();
          markField(cell, pathOf(index, key));
          markModified(cell, propSchema, container[key]);
          // A rename changes the left panel and every reference dropdown.
          if (key === "name") render();
        };

        const input = makeInput(kind, propSchema, container[key], commit);
        input.classList.add(widthClass(kind, propSchema));
        control.appendChild(input);

        if (item["x-unit"]) {
          const unit = document.createElement("span");
          unit.className = "osm-unit";
          unit.textContent = item["x-unit"];
          control.appendChild(unit);
        }

        if (propSchema.default !== undefined) {
          const revert = document.createElement("button");
          revert.type = "button";
          revert.className = "osm-revert";
          revert.textContent = "↺";
          revert.title = `Reset to default (${JSON.stringify(propSchema.default)})`;
          revert.onclick = () => {
            commit(structuredClone(propSchema.default));
            renderDetail();
          };
          control.appendChild(revert);
        }

        const note = document.createElement("div");
        note.className = "osm-note";
        cell.appendChild(note);
        grid.appendChild(cell);
        markField(cell, pathOf(index, key));
        markModified(cell, propSchema, container[key]);
      }
    }

    function markModified(cell, sch, value) {
      // Bold, and the reset button only where there is something to reset.
      const modified = !isDefault(sch, value);
      cell.classList.toggle("modified", modified);
    }

    function markField(cell, path) {
      const note = cell.querySelector(".osm-note");
      if (!note) return;
      // A list reports errors on /path/<i>; show the first one on the field.
      let problem = errorsByPath.get(path);
      if (!problem) {
        for (const [key, value] of errorsByPath) {
          if (key.startsWith(path + "/")) { problem = value; break; }
        }
      }
      cell.classList.toggle("has-error", problem?.severity === "error");
      cell.classList.toggle("has-warning", problem?.severity === "warning");
      note.textContent = problem ? problem.message : "";
    }

    function renderDetail() {
      detail.innerHTML = "";
      if (selection.kind === "project") {
        renderForm(doc, schema, null);
        return;
      }
      const comp = components()[selection.index];
      if (!comp) {
        selection = { kind: "project" };
        renderDetail();
        return;
      }
      const def = defs()[comp.type];
      if (!def) {
        detail.textContent = `Unknown component type: ${comp.type}`;
        return;
      }
      renderForm(comp, def, selection.index);
    }

    // ____________________ add / delete ____________________

    function fillTypes() {
      newType.innerHTML = "";
      for (const type of Object.keys(defs()).sort()) {
        const option = document.createElement("option");
        option.value = option.textContent = type;
        newType.appendChild(option);
      }
    }

    root.querySelector(".osm-new").onclick = () => {
      const type = newType.value;
      const def = defs()[type];
      if (!def) return;
      const created = { type };
      for (const [key, propSchema] of Object.entries(def.properties || {})) {
        if (key === "type") continue;
        if (propSchema.default !== undefined) created[key] = structuredClone(propSchema.default);
      }
      const taken = new Set(components().map((c) => c.name));
      let n = 1;
      while (taken.has(`${type}_${n}`)) n += 1;
      created.name = `${type}_${n}`;

      if (!Array.isArray(doc.components)) doc.components = [];
      doc.components.push(created);
      selection = { kind: "component", index: doc.components.length - 1 };
      publish();
      render();
    };

    root.querySelector(".osm-delete").onclick = () => {
      if (selection.kind !== "component") return;
      doc.components.splice(selection.index, 1);
      selection = { kind: "project" };
      publish();
      render();
    };

    // ____________________ render ____________________

    // ____________________ 3D view ____________________

    // Where the user has turned the model to. react() does not preserve it: a
    // layout without a camera makes plotly put back its own, so it has to be
    // captured and handed back on every redraw.
    let viewCamera = null;
    let wheelTimer = null;
    let viewInfos = [];
    let viewBound = false;
    const filters = { space: "", openings: true };

    function selectedComponentName() {
      if (selection.kind !== "component") return null;
      const comp = components()[selection.index];
      return comp ? comp.name : null;
    }

    function fillSpaceFilter(geometry) {
      const spaces = geometry.spaces || [];
      const previous = filters.space;
      spaceFilter.innerHTML = "";
      for (const [value, label] of [["", "all"], ...spaces.map((s) => [s, s])]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        spaceFilter.appendChild(option);
      }
      // A space that no longer exists cannot stay selected, or the view would
      // silently show nothing.
      filters.space = spaces.includes(previous) ? previous : "";
      spaceFilter.value = filters.space;
    }

    async function renderView() {
      if (view.hidden) return;
      const geometry = model.get("geometry") || {};
      if ((geometry.meshes || []).length === 0) {
        plot.textContent = "This project has no geometry to show.";
        plot.classList.add("osm-view-empty");
        viewCount.textContent = "";
        return;
      }
      plot.classList.remove("osm-view-empty");
      sunNote.textContent = {
        night: "the sun is below the horizon",
        "no weather": "no weather file in the project (simulation_file_met)",
      }[geometry.sun] || "";

      const { active, ghost } = splitMeshes(geometry, filters);
      const { traces, infos } = geometryTraces(active, ghost, selectedComponentName());
      viewInfos = infos;
      viewCount.textContent = ghost.length
        ? `${active.length} of ${geometry.meshes.length}`
        : `${active.length} surfaces`;

      try {
        const plotly = await loadPlotly(model);
        const layout = { ...VIEW_LAYOUT, scene: { ...VIEW_LAYOUT.scene } };
        const bounds = modelBounds(geometry);
        if (bounds) {
          const [x, y, z] = axisRanges(bounds);
          layout.scene.xaxis = { ...layout.scene.xaxis, range: x };
          layout.scene.yaxis = { ...layout.scene.yaxis, range: y };
          layout.scene.zaxis = { ...layout.scene.zaxis, range: z };
          layout.scene.camera = viewCamera || defaultCamera(bounds);
          viewCamera = layout.scene.camera;
        }
        // react(), not newPlot(): it keeps the camera, so the view does not
        // jump back to its default angle every time the geometry is reloaded.
        await plotly.react(plot, traces, layout, {
          responsive: true,
          displaylogo: false,
        });
        await restoreCamera(plotly);
        if (!viewBound) {
          // pointerup covers a touch drag, where there is no mouseup.
          plot.addEventListener("mouseup", rememberCamera);
          plot.addEventListener("pointerup", rememberCamera);
          plot.addEventListener(
            "wheel",
            () => {
              clearTimeout(wheelTimer);
              wheelTimer = setTimeout(rememberCamera, 200);
            },
            { passive: true },
          );
          plot.on("plotly_click", (event) => {
            const point = event.points && event.points[0];
            if (!point) return;
            const info = viewInfos[point.curveNumber];
            if (!info) return;
            const index = components().findIndex((c) => c.name === info.owner);
            if (index < 0) return;
            // Out of plotly's own event dispatch. Touching the plot from
            // inside it tears the WebGL scene down while it is still being
            // used, and the tab locks up.
            setTimeout(() => {
              // One click arrives several times, once per trace under the
              // pointer; only the first has anything to do.
              if (selection.kind === "component" && selection.index === index) return;
              selection = { kind: "component", index };
              render();
            }, 0);
          });
          viewBound = true;
        }
      } catch (err) {
        plot.textContent = `Could not load the 3D view: ${err.message || err}`;
        plot.classList.add("osm-view-empty");
      }
    }

    function readCamera() {
      // The live camera, the one a drag moves. plotly keeps it on the scene
      // object; _fullLayout.scene.camera is only what was last set into the
      // layout, so reading that gives back our own angle, never the user's.
      const scene = plot._fullLayout && plot._fullLayout.scene;
      if (!scene) return null;
      const live =
        scene._scene && typeof scene._scene.getCamera === "function"
          ? scene._scene.getCamera()
          : scene.camera;
      return live && live.eye ? JSON.parse(JSON.stringify(live)) : null;
    }

    function rememberCamera() {
      // Only on real input. Listening to plotly instead means a redraw that
      // resets the scene reports its own camera as if the user had moved
      // there, and the angle to go back to is lost.
      const camera = readCamera();
      if (camera) viewCamera = camera;
    }

    async function restoreCamera(plotly) {
      // Whatever plotly decided to rebuild, the model goes back to the angle
      // the user left it at. Unconditionally: comparing first would trust a
      // reading that a rebuild may already have replaced.
      if (!viewCamera) return;
      await plotly.relayout(plot, { "scene.camera": viewCamera });
    }

    async function highlightSelection() {
      if (view.hidden || !plotlyLoaded() || viewInfos.length === 0) return;
      const index = viewInfos.findIndex((info) => info.kind === "highlight");
      if (index < 0) return;
      const selected = selectedComponentName();
      const mesh = viewInfos.find(
        (info) => info.kind === "mesh" && info.owner === selected,
      );
      const shape = highlightGeometry(mesh ? mesh.mesh : null);
      try {
        const plotly = await loadPlotly(model);
        // plotly decides what to apply by diffing against gd.layout, so handing
        // it the camera already recorded there counts as no change and it is
        // skipped, leaving whatever a rebuild put in its place. Forgetting the
        // recorded one makes the camera part of the update take effect.
        if (plot.layout && plot.layout.scene) delete plot.layout.scene.camera;
        // update(), not restyle() then relayout(): moving the highlight can
        // make plotly rebuild the gl scene, which brings the camera back to
        // its opening angle. Two calls draw that angle before the second one
        // corrects it, and the jump is plainly visible. One call does not.
        await plotly.update(
          plot,
          {
            x: [shape.x],
            y: [shape.y],
            z: [shape.z],
            i: [shape.i],
            j: [shape.j],
            k: [shape.k],
          },
          viewCamera ? { "scene.camera": viewCamera } : {},
          [index],
        );
      } catch (err) {
        /* the view will catch up on its next full redraw */
      }
    }

    spaceFilter.onchange = () => {
      filters.space = spaceFilter.value;
      renderView();
    };

    openingsToggle.onchange = () => {
      filters.openings = openingsToggle.checked;
      renderView();
    };

    // Shadows: Python splits the surfaces into their sunny and shaded parts for
    // the sun of the date (shadow_date) and sends the geometry again.
    function defaultShadowDate() {
      // 21 June at noon, of the year of the simulation
      const start = String((model.get("value") || {}).initial_time || "");
      const year = (start.match(/\d{4}/) || ["2001"])[0];
      return `${year}-06-21T12:00`;
    }

    function sendShadowDate() {
      const date = shadowsToggle.checked ? shadowDate.value : "";
      sunNote.textContent = shadowsToggle.checked ? "calculating shadows…" : "";
      model.set("shadow_date", date);
      model.save_changes();
    }

    shadowsToggle.onchange = () => {
      shadowDate.hidden = !shadowsToggle.checked;
      if (shadowsToggle.checked && !shadowDate.value) shadowDate.value = defaultShadowDate();
      sendShadowDate();
    };

    shadowDate.onchange = () => {
      if (shadowsToggle.checked && shadowDate.value) sendShadowDate();
    };

    function resizeView() {
      // The view keeps its plot when the panel changes size; only plotly has
      // to be told. Never load it just to resize a plot that is not there.
      const plotly = plotlyLoaded();
      if (view.hidden || !plotly) return;
      plotly.then((P) => P.Plots.resize(plot)).catch(() => {});
    }

    function updatePanels() {
      // The classes drive the sizing: the widget only grows when both panels
      // are up, and the view takes the whole column when it is alone. The 3D
      // view and the graph share the lower panel: one at a time.
      const lower = !view.hidden || !graphPanel.hidden;
      root.classList.toggle("show-form", !detail.hidden);
      root.classList.toggle("show-view", lower);
      formToggle.textContent = detail.hidden ? "Show parameters" : "Hide parameters";
      viewToggle.textContent = view.hidden ? "Show 3D" : "Hide 3D";
      graphToggle.textContent = graphPanel.hidden ? "Show graph" : "Hide graph";
      // Closing the last open panel would leave an empty half, so whichever is
      // on its own cannot be closed.
      formToggle.disabled = !detail.hidden && !lower;
      viewToggle.disabled = !view.hidden && detail.hidden;
      graphToggle.disabled = !graphPanel.hidden && detail.hidden;
    }

    formToggle.onclick = () => {
      detail.hidden = !detail.hidden;
      updatePanels();
      resizeView();
    };

    viewToggle.onclick = () => {
      view.hidden = !view.hidden;
      if (!view.hidden) graphPanel.hidden = true;
      updatePanels();
      renderView();
    };

    // ____________________ graph view ____________________

    const graphView = createGraphView(graphPanel.querySelector(".osm-graph-canvas"), {
      onSelect(index) {
        if (index === null) {
          if (selection.kind !== "component") return;
          selection = { kind: "project" };
        } else {
          if (selection.kind === "component" && selection.index === index) return;
          selection = { kind: "component", index };
        }
        render();
      },
    });

    function renderGraph() {
      if (graphPanel.hidden) return;
      graphView.update({
        components: components(),
        defs: defs(),
        selected: selectedComponentName(),
        focus: graphFilter.value === "focus",
        hidden: new Set(hiddenFamilies),
      });
    }

    graphToggle.onclick = () => {
      graphPanel.hidden = !graphPanel.hidden;
      if (!graphPanel.hidden) view.hidden = true;
      updatePanels();
      // drawn once the panel has its size, so that the first fit is right
      requestAnimationFrame(renderGraph);
    };
    graphFilter.onchange = renderGraph;
    graphPanel.querySelector(".osm-graph-fit").onclick = () => graphView.fit();
    graphPanel.querySelector(".osm-graph-in").onclick = () => graphView.zoom(1.25);
    graphPanel.querySelector(".osm-graph-out").onclick = () => graphView.zoom(0.8);
    graphPanel.querySelector(".osm-graph-fold").onclick = () => graphView.collapseAll();

    function render() {
      refreshErrors();
      renderTree();
      renderDetail();
      // The highlighted surface follows whatever is selected in the tree.
      highlightSelection();
      renderGraph();
    }

    fillTypes();
    fillSpaceFilter(model.get("geometry") || {});
    updatePanels();
    render();

    const onValueChange = () => {
      const incoming = model.get("value");
      // Skip the echo of the value we just published ourselves.
      if (JSON.stringify(incoming) === JSON.stringify(doc)) return;
      doc = structuredClone(incoming);
      render();
    };

    const onSchemaChange = () => {
      schema = model.get("schema");
      ({ validate, schemaError } = buildValidator(schema));
      fillTypes();
      render();
    };

    // The 3D view follows the project, which changes when apply() reloads it.
    const onGeometryChange = () => {
      fillSpaceFilter(model.get("geometry") || {});
      renderView();
    };

    applyButton.onclick = () => {
      // The frontend cannot call a method on the widget, only send to it.
      model.send({ type: "apply" });
    };

    const onPendingChange = () => {
      refreshErrors();
      renderTree();
    };

    model.on("change:pending", onPendingChange);
    model.on("change:value", onValueChange);
    model.on("change:schema", onSchemaChange);
    model.on("change:geometry", onGeometryChange);
    const onCustom = (msg, buffers) => {
      if (msg && msg.type === "plotly" && buffers && buffers.length) plotlyReceived(buffers[0]);
    };
    model.on("msg:custom", onCustom);

    return () => {
      clearTimeout(timer);
      clearTimeout(wheelTimer);
      model.off("change:pending", onPendingChange);
      model.off("change:value", onValueChange);
      model.off("change:schema", onSchemaChange);
      model.off("change:geometry", onGeometryChange);
      model.off("msg:custom", onCustom);
      graphView.destroy();
      // Only if it was ever loaded: purging must not pull in 1.7MB to do it.
      const plotly = plotlyLoaded();
      if (plotly) plotly.then((P) => P.purge(plot)).catch(() => {});
    };
  },
};
