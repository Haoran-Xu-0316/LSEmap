// Pure camera math for the first screen. The poster can frame and select
// buildings before Three.js has been downloaded or a WebGL context exists.
export const homeFov = 38;
export const homeDirection = [-.7, .9, 1];
export const portraitDirection = [.3, 1.25, 1];
export const maxCameraDistance = 2400;

const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const unit = v => {
  const scale = 1 / Math.sqrt(dot(v, v));
  return v.map(value => value * scale);
};
const axes = [0, 1, 2];

export function campusBounds(buildings) {
  const boxes = buildings.map(b => b.bounds).filter(Boolean);
  return {
    min: axes.map(i => Math.min(...boxes.map(box => box.min[i]))),
    max: axes.map(i => Math.max(...boxes.map(box => box.max[i]))),
  };
}

export function roofPosition({min, max}) {
  return [(min[0] + max[0]) / 2, max[1] + 1, (min[2] + max[2]) / 2];
}

function boxCorners({min, max}) {
  return [min[0], max[0]].flatMap(x => [min[1], max[1]].flatMap(y =>
    [min[2], max[2]].map(z => [x,y,z])));
}

// The campus is diagonal. Fitting one bounding box would spend much of
// a phone screen on empty corners between distant buildings.
export function campusFrame(buildings, width, height, portrait = width <= height) {
  const boxes = buildings.map(b => b.bounds).filter(Boolean);
  return cameraFrame(campusBounds(buildings), width, height, {
    direction: portrait ? portraitDirection : homeDirection,
    corners: boxes.flatMap(boxCorners),
    layout: portrait ? "portrait" : "wide",
  });
}

// Centre the projected silhouette at a reference aspect for each cover.
// Keeping this pivot across aspect ratios lets the poster scale into the
// live camera without the street underneath the centre moving sideways.
function campusPivot(points, right, up, back, tangent, portrait) {
  function centre(axis, slope) {
    let low = Infinity, high = -Infinity;
    for (const point of points) {
      const screen = dot(point, axis), depth = slope * dot(point, back);
      low = Math.min(low, screen - depth);
      high = Math.max(high, screen + depth);
    }
    return (low + high) / 2;
  }
  const across = centre(right, tangent * (portrait ? .42 : 1.35));
  const above = centre(up, tangent * (portrait ? .69 : .6));
  const depth = (12 - above * up[1]) / back[1];
  return axes.map(i => right[i]*across + up[i]*above + back[i]*depth);
}

// Fit the corners in camera space, including their depths.
export function cameraFrame({min, max}, width, height, {
  direction = homeDirection, fov = homeFov, corners, subject = false, fraction = 1, layout,
} = {}) {
  const points = corners ?? boxCorners({min, max});
  const back = unit(direction);
  const [x,y,z] = back;
  const right = x*x + z*z < 1e-8 ? [1,0,0] : unit([z,0,-x]);
  const up = unit([y*right[2], z*right[0] - x*right[2], -y*right[0]]);
  const tangent = Math.tan(fov * Math.PI / 360);
  const portrait = layout === "portrait";
  const target = layout ? campusPivot(points, right, up, back, tangent, portrait)
    : corners ? axes.map(i => corners.reduce((sum, p) => sum + p[i], 0) / corners.length)
    : axes.map(i => (min[i] + max[i]) / 2);
  const horizontal = tangent * (width / height) * (subject ? .86 : portrait ? .88 : .8);
  const vertical = tangent * (subject ? .80 : portrait ? .69 : .60) * fraction;
  const relative = point => axes.map(i => point[i] - target[i]);
  let distance = subject ? .5 : 14;
  for (const point of points) {
    const corner = relative(point);
    distance = Math.max(distance, dot(corner, back) + Math.max(
      Math.abs(dot(corner, right)) / horizontal,
      Math.abs(dot(corner, up)) / vertical,
    ));
  }
  distance = Math.min(distance, maxCameraDistance);
  const position = axes.map(i => target[i] + distance * back[i]);
  const focalLength = height / (2 * tangent);
  function project(point) {
    const offset = relative(point);
    const scale = focalLength / (distance - dot(offset, back));
    return [width / 2 + dot(offset, right) * scale, height * fraction / 2 - dot(offset, up) * scale];
  }
  return {position, target, distance, project};
}
