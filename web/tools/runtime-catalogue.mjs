const buildingFields = [
  'code', 'name', 'address', 'status', 'bounds', 'exteriorDirection', 'exteriorFramingCorners',
  'detailView', 'closeupImage', 'interior', 'defaultInteriorSpace',
];
const roomFields = ['id', 'label', 'gallery', 'scope'];
const interiorFields = [
  'interiorAsset', 'interiorBounds', 'interiorView', 'interiorDaylight',
  'interiorStudy', 'interiorSectionScope', 'interiorSections',
];

// Buildings and named rooms share the same lighting, camera and model loaders.
// Keep authored views and evidence intact, including distinct room and study scopes.
function runtimeRecord(record, fields) {
  const result = {};
  for (const key of [...fields, ...interiorFields]) {
    if (Object.hasOwn(record, key)) result[key] = record[key];
  }
  for (const key of ['detailedExterior', 'detailedInterior']) {
    if (!record[key]) continue;
    const {url, bytes, sha256} = record[key];
    result[key] = {url, bytes, sha256};
  }
  if (record.interiorSpaces) result.interiorSpaces = record.interiorSpaces.map(room => runtimeRecord(room, roomFields));
  return result;
}

/** Project the browser payload without changing the full catalogue used for publication checks. */
export function runtimeCatalogue({version, sourceModelSha256, buildings}) {
  return {version, sourceModelSha256, buildings: buildings.map(building => runtimeRecord(building, buildingFields))};
}
