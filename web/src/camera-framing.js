// Pure camera math for the first screen. The poster can frame and select
// buildings before Three.js has been downloaded or a WebGL context exists.
export const homeFov = 38;
export const homeDirection = [-.7, .9, 1];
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

// Fit all eight corners, including their depths. In a narrow viewport the
// horizontal constraint wins, so cropping a fixed image gives a different lens.
export function cameraFrame({min, max}, width, height, {
  direction = homeDirection, fov = homeFov, corners, subject = false, fraction = 1,
} = {}) {
  const target = corners
    ? axes.map(i => corners.reduce((sum, p) => sum + p[i], 0) / corners.length)
    : axes.map(i => (min[i] + max[i]) / 2);
  const points = corners ?? [min[0], max[0]].flatMap(x => [min[1], max[1]].flatMap(y =>
    [min[2], max[2]].map(z => [x,y,z])));
  const back = unit(direction);
  const [x,y,z] = back;
  const right = x*x + z*z < 1e-8 ? [1,0,0] : unit([z,0,-x]);
  const up = unit([y*right[2], z*right[0] - x*right[2], -y*right[0]]);
  const tangent = Math.tan(fov * Math.PI / 360);
  const horizontal = tangent * (width / height) * (subject ? .86 : 1 / 1.2);
  const vertical = tangent * (subject ? .80 : 2 / 3) * fraction;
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
