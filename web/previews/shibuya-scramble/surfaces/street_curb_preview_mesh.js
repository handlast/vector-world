import * as THREE from "three";

export function createStreetCurbPreviewMesh(data,walkwayMaterial,curbMaterial) {
  if (data.schema !== "shibuya-street-curb-preview/1") throw new Error("Unknown curb preview geometry");
  const group = new THREE.Group();
  group.name="shibuya-catalogued-curbs-and-ramp-mouths";
  for (const [field,name,material] of [
    ["flat_walkway_vertices","raised-walkway",walkwayMaterial],
    ["ramp_vertices","approach-ramps",walkwayMaterial],
    ["curb_face_vertices","curb-vertical-faces",curbMaterial],
  ]) {
    const source=data[field];
    if (!Array.isArray(source) || !source.length || source.length%9 || !source.every(Number.isFinite)) {
      throw new Error("Invalid curb geometry: "+field);
    }
    const geom=new THREE.BufferGeometry();
    geom.setAttribute("position",new THREE.Float32BufferAttribute(source,3));
    geom.computeVertexNormals();
    const mesh=new THREE.Mesh(geom,material);
    mesh.name=name;
    group.add(mesh);
  }
  return group;
}
