import {cameraFrame, campusBounds, roofPosition} from "./camera-framing.js";

const landscapeLayout = matchMedia("(min-width: 520px) and (max-height: 480px)");

export function isOverviewBuilding(building) {
  return building.bounds && (building.status === "detailed" || building.code === "CON");
}

// Both the startup image and the 3D view use the same keyboard targets.
// Reuse the button at handoff so a tap or focus survives the first frame.
export function mapLabel(layer, building, onPick) {
  const existing = layer.querySelector(`button[data-code="${CSS.escape(building.code)}"]`);
  if (existing) return existing;
  const button = document.createElement("button");
  button.className = "map-label";
  button.dataset.code = building.code;
  button.setAttribute("aria-label", `${building.code} ${building.name}`);
  const code = document.createElement("b");
  code.textContent = building.code;
  const name = document.createElement("span");
  name.className = "label-name";
  name.textContent = building.name;
  button.append(code, name);
  button.hidden = true;
  button.addEventListener("click", () => onPick(building.code));
  layer.append(button);
  return button;
}

// Test positions in CSS pixels. Never measure a button or read layout inside
// the orbit loop, including the final stationary refinement frames.
export function labelLayout(width, height, {expanded, sheetTop, loading = false} = {}) {
  const landscape = landscapeLayout.matches;
  const compassInset = landscape ? 52 : 72;
  const compassBottom = landscape ? 84 : 150;
  const minY = landscape ? 36 : 105;
  const maxY = sheetTop != null ? sheetTop - 16 : height - (landscape ? 16 : 115);
  const occupied = [];
  return (label, x, y, candidate) => {
    const wide = label.code === expanded && !landscape && width >= 320;
    const half = wide ? 105 : 25;
    const visible = Boolean(candidate && x > half && x < width - half && y > minY && y < maxY &&
      !(x + half > width - compassInset && y < compassBottom) &&
      !(loading && Math.abs(x - width / 2) < 104 && y > maxY - 46) &&
      !occupied.some(other => Math.abs(x - other.x) < half + other.half && Math.abs(y - other.y) < 33));
    if (label.button.hidden === visible) label.button.hidden = !visible;
    if (!visible) return;
    occupied.push({x, y, half});
    const transform = `translate(${x}px,${y}px) translate(-50%,-100%)`;
    if (label.transform !== transform) {
      label.button.style.transform = transform;
      label.transform = transform;
    }
  };
}

// Project the same world-space points as the first live frame. Even a
// subpixel crop difference can change which of two nearby labels fits.
export function labelCover(layer, image, buildings, onPick) {
  const bounds = campusBounds(buildings);
  const labels = buildings.filter(isOverviewBuilding).map(building => ({
    code: building.code, point: roofPosition(building.bounds),
    button: mapLabel(layer, building, onPick),
  }));
  function update() {
    const w = image.naturalWidth, h = image.naturalHeight;
    const width = layer.clientWidth, height = layer.clientHeight;
    if (!w || !h || !width || !height) {
      for (const {button} of labels) button.hidden = true;
      return;
    }
    const frame = cameraFrame(bounds, width, height);
    // Match scale at the orbit pivot. Leave the skyline and peripheral
    // buildings to the static photo until the real perspective arrives.
    const scale = height / h * cameraFrame(bounds, w, h).distance / frame.distance;
    image.style.width = w * scale + "px";
    image.style.height = h * scale + "px";
    image.classList.toggle("inset-width", w * scale < width - .5);
    image.classList.toggle("inset-height", h * scale < height - .5);
    const place = labelLayout(width, height, {loading:true});
    for (const label of labels) {
      const [x,y] = frame.project(label.point);
      place(label, x, y, true);
    }
  }
  const observer = new ResizeObserver(update);
  observer.observe(layer);
  image.addEventListener("load", update);
  image.addEventListener("error", update);
  update();
  return (keepButtons) => {
    observer.disconnect();
    image.removeEventListener("load", update);
    image.removeEventListener("error", update);
    if (!keepButtons) for (const {button} of labels) button.remove();
  };
}
