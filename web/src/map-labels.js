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

// The gallery records the projected rooftops in the two cover images.
// Mirror object-fit:cover, including the portion cropped on narrow screens.
export function labelCover(layer, image, anchors, buildings, onPick) {
  const labels = buildings.filter(isOverviewBuilding)
    .map(building => ({code: building.code, button: mapLabel(layer, building, onPick)}));
  function update() {
    const w = image.naturalWidth, h = image.naturalHeight;
    const width = layer.clientWidth, height = layer.clientHeight;
    if (!w || !h || !width || !height) {
      for (const {button} of labels) button.hidden = true;
      return;
    }
    const points = w < h ? anchors.portrait : anchors.wide;
    const scale = Math.max(width / w, height / h);
    const place = labelLayout(width, height, {loading:true});
    for (const label of labels) {
      const [x,y] = points[label.code];
      place(label, width / 2 + (x - w / 2) * scale, height / 2 + (y - h / 2) * scale, true);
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
