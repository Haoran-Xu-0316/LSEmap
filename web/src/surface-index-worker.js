import { BufferAttribute, BufferGeometry } from 'three';
import { MeshBVH } from 'three-mesh-bvh';

self.onmessage = ({data: {positions, indices, normalized}}) => {
  try {
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(positions, 3, normalized));
    geometry.setIndex(new BufferAttribute(indices, 1));
    const tree = new MeshBVH(geometry, {indirect: true, setBoundingBox: false});
    const {version, roots, indirectBuffer} = MeshBVH.serialize(tree, {cloneBuffers: false});
    self.postMessage({version, roots, indirectBuffer, index: null}, [...roots, indirectBuffer.buffer]);
  } catch (error) {
    self.postMessage({error: error.message});
  }
};
