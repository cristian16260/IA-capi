import * as THREE from "three";

/**
 * Surface detail added on top of the Blender materials.
 *
 * Both effects are driven by the rest-pose position, so the pattern sticks to the character
 * while he moves and no UVs or image textures are needed.
 */

const NOISE = /* glsl */ `
  vec3 capiHash3(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.xxy + p.yxx) * p.zyx);
  }
  float capiNoise(vec3 p) {
    vec3 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = mix(mix(capiHash3(i).x, capiHash3(i + vec3(1,0,0)).x, f.x),
                  mix(capiHash3(i + vec3(0,1,0)).x, capiHash3(i + vec3(1,1,0)).x, f.x), f.y);
    float b = mix(mix(capiHash3(i + vec3(0,0,1)).x, capiHash3(i + vec3(1,0,1)).x, f.x),
                  mix(capiHash3(i + vec3(0,1,1)).x, capiHash3(i + vec3(1,1,1)).x, f.x), f.y);
    return mix(a, b, f.z);
  }
`;

const FUR_LENGTH = 0.021;
const STRANDS = 170;

/** One translucent layer of fur. `h` goes from 0 (skin) to 1 (tips). */
function furLayer(base: THREE.MeshStandardMaterial, h: number) {
  const mat = base.clone();
  mat.roughness = 0.85;
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uH = { value: h };
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nuniform float uH;\nvarying vec3 vRest;")
      .replace(
        "#include <begin_vertex>",
        /* glsl */ `#include <begin_vertex>
        vRest = position;
        {
          // Strands grow out and lie back and down, more so towards the tip
          vec3 lay = vec3(position.x * 0.5, -0.75, -0.35);
          lay -= objectNormal * dot(lay, objectNormal);
          transformed += (objectNormal * uH + lay * uH * uH * 0.75) * color.a * ${FUR_LENGTH.toFixed(3)};
        }`
      );
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nuniform float uH;\nvarying vec3 vRest;\n${NOISE}`)
      .replace(
        "#include <color_fragment>",
        /* glsl */ `#include <color_fragment>
        {
          vec3 q = vRest * ${STRANDS.toFixed(1)};
          vec3 cell = floor(q);
          vec3 rnd = capiHash3(cell);
          float len = (0.45 + 0.55 * rnd.x) * smoothstep(0.02, 0.25, vColor.a);
          float d = length(fract(q) - 0.5 - (rnd - 0.5) * 0.35);
          if (uH > len || d > 0.62 * (1.0 - 0.75 * uH / max(len, 0.001))) discard;
          float clump = capiNoise(vRest * 16.0);
          diffuseColor.rgb *= mix(0.72, 1.20, uH) * mix(0.86, 1.12, clump) * mix(0.88, 1.12, rnd.y);
        }`
      );
  };
  // The height is a uniform, so every layer shares one compiled program
  mat.customProgramCacheKey = () => "capi-fur";
  return mat;
}

/** Keeps only the triangles that actually grow fur, sharing every vertex buffer. */
function furGeometry(source: THREE.BufferGeometry) {
  const color = source.getAttribute("color");
  const index = source.getIndex();
  if (!color || !index || color.itemSize !== 4) return null;
  const kept: number[] = [];
  for (let i = 0; i < index.count; i += 3) {
    const [a, b, c] = [index.getX(i), index.getX(i + 1), index.getX(i + 2)];
    if (color.getW(a) + color.getW(b) + color.getW(c) > 0.05) kept.push(a, b, c);
  }
  if (!kept.length) return null;
  const geo = new THREE.BufferGeometry();
  for (const [name, attr] of Object.entries(source.attributes)) geo.setAttribute(name, attr);
  geo.morphAttributes = source.morphAttributes;
  geo.morphTargetsRelative = source.morphTargetsRelative;
  geo.setIndex(kept);
  return geo;
}

export function addFur(mesh: THREE.SkinnedMesh, layers: number) {
  const geo = layers > 0 ? furGeometry(mesh.geometry) : null;
  if (!geo) return;
  const base = mesh.material as THREE.MeshStandardMaterial;
  for (let i = 1; i <= layers; i++) {
    const shell = new THREE.SkinnedMesh(geo, furLayer(base, i / layers));
    shell.name = `Pelo${i}`;
    shell.bind(mesh.skeleton, mesh.bindMatrix);
    shell.morphTargetDictionary = mesh.morphTargetDictionary;
    shell.morphTargetInfluences = mesh.morphTargetInfluences; // same array: follows the face
    shell.frustumCulled = false;
    shell.receiveShadow = true;
    mesh.parent?.add(shell);
  }
}

/** Fine twill weave plus a soft heather, faded out before it can shimmer at a distance. */
export function weave(mat: THREE.MeshStandardMaterial, amount: number) {
  mat.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRest;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvRest = position;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nvarying vec3 vRest;\n${NOISE}`)
      .replace(
        "#include <color_fragment>",
        /* glsl */ `#include <color_fragment>
        {
          float s = (vRest.x + vRest.z + vRest.y * 1.4) * 95.0;
          float fade = 1.0 - smoothstep(0.25, 0.6, fwidth(s));
          float twill = (smoothstep(0.2, 0.8, abs(fract(s) * 2.0 - 1.0)) - 0.5) * fade;
          float heather = capiNoise(vRest * vec3(150.0, 60.0, 150.0)) - 0.5;
          diffuseColor.rgb *= 1.0 + ${amount.toFixed(2)} * (twill + heather);
        }`
      );
  };
  mat.customProgramCacheKey = () => `capi-weave-${amount}`;
  mat.needsUpdate = true;
}
