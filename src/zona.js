/**
 * Carga de una zona horneada y sus materiales.
 *
 * No hay luces en tiempo real. Cada píxel es:
 *   color = albedo x (luz natural x peso + luz de lámparas x peso) x exposición
 * y pasa por una tabla 3D (LUT) sacada de Blender, de modo que los tonos coinciden con
 * los renders de Cycles (AgX, contraste medio-alto) al precio de una sola lectura de textura.
 *
 * @author Alirio Jiménez Franco (diseño y dirección) · código asistido por Claude (Anthropic)
 * @license MIT
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { AMBIENTES } from './config.js';

/** Uniformes compartidos por todos los materiales: cambiar el ambiente cuesta una asignación. */
export const luz = {
  uNatural:  { value: new THREE.Vector3(1, 1, 1) },
  uLamparas: { value: 1 },
  uExp:      { value: 1 },
  uLUT:      { value: null },
  uT:        { value: 0 }, // segundos, para las ondas del agua
};

const TONO = /* glsl */`
  uniform highp sampler3D uLUT;
  uniform float uExp;
  // Escena lineal -> pantalla sRGB. La LUT cubre 16,5 pasos: 2^-10 … 2^6,5.
  vec3 tono(vec3 c) {
    vec3 u = clamp((log2(max(c * uExp, 1e-6)) + 10.0) / 16.5, 0.0, 1.0);
    return texture(uLUT, u * (32.0 / 33.0) + 0.5 / 33.0).rgb;
  }`;

/** Acomodación del ojo: suaviza el sol directo para que la penumbra no se vea negra. */
const OJO = /* glsl */`
  vec3 ojo(vec3 n) { return n / (1.0 + 0.45 * max(n.r, max(n.g, n.b))); }`;

/** Material con luz en textura (suelo, obra, muebles, vecinos). */
function materialAtlas(albedo, natural, lamparas, escala, fondo = [0, 0], cesped = false) {
  return new THREE.ShaderMaterial({
    side: THREE.DoubleSide, // una pieza fina no debe desaparecer vista por detrás
    uniforms: { ...luz, tA: { value: albedo }, tN: { value: natural }, tL: { value: lamparas },
      uEsc: { value: new THREE.Vector2(...escala) }, uFondo: { value: new THREE.Vector2(...fondo) } },
    defines: cesped ? { CESPED: 1 } : {},
    vertexShader: /* glsl */`
      varying vec2 vUv; varying vec3 vP;
      void main() { vUv = uv; vec4 w = modelMatrix * vec4(position, 1.0); vP = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: /* glsl */`
      precision highp float;
      uniform sampler2D tA, tN, tL; uniform vec3 uNatural; uniform float uLamparas; uniform vec2 uEsc, uFondo;
      varying vec2 vUv; varying vec3 vP; ${TONO} ${OJO}
      #ifdef CESPED
      // La textura del terreno cubre 50 m: de cerca se le añade grano de hierba, que se
      // desvanece con la distancia para que no parpadee.
      float azar(vec2 p) { p = fract(p * vec2(0.1031, 0.1130)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
      float ruido(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(azar(i), azar(i + vec2(1, 0)), f.x), mix(azar(i + vec2(0, 1)), azar(i + vec2(1, 1)), f.x), f.y); }
      float hierba(vec3 p) {
        float d = distance(cameraPosition, p), c = 1.0 - smoothstep(3.0, 11.0, d), m = 1.0 - smoothstep(12.0, 34.0, d);
        float fino = ruido(p.xz * vec2(150.0, 46.0)) * 0.55 + ruido(p.zx * vec2(120.0, 38.0)) * 0.45;
        return 1.0 + (fino - 0.5) * 1.15 * c + (ruido(p.xz * 9.0) - 0.5) * 0.34 * m;
      }
      #endif
      void main() {
        // Los mapas guardan sqrt(luz / escala): más precisión en las sombras con 8 bits.
        vec3 n = texture2D(tN, vUv).rgb, l = texture2D(tL, vUv).rgb;
        vec3 e = ojo(n * n * uEsc.x) * uNatural + l * l * uEsc.y * uLamparas;
        // Texel sin ninguna luz: el reverso de una pared o una rendija. Se rellena con penumbra
        // para que no se vea como un agujero negro.
        e = mix(uNatural * uFondo.x + uFondo.y * uLamparas, e, smoothstep(0.0, 0.035, max(n.g, l.g)));
        #ifdef CESPED
        e *= hierba(vP);
        #endif
        gl_FragColor = vec4(tono(texture2D(tA, vUv).rgb * e), 1.0);
      }`,
  });
}

/** Material con luz por vértice (plantas): miles de hojas no caben bien en un atlas. */
function materialPlantas(albedo, escala) {
  return new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: { ...luz, tA: { value: albedo }, uEsc: { value: new THREE.Vector2(...escala) } },
    vertexShader: /* glsl */`
      attribute vec3 _natural, _lamparas;
      uniform vec3 uNatural; uniform float uLamparas; uniform vec2 uEsc;
      varying vec2 vUv; varying vec3 vLuz; ${OJO}
      void main() {
        vUv = uv;
        vLuz = ojo(_natural * _natural * uEsc.x) * uNatural + _lamparas * _lamparas * uEsc.y * uLamparas;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: /* glsl */`
      precision highp float; uniform sampler2D tA; varying vec2 vUv; varying vec3 vLuz; ${TONO}
      void main() {
        vec4 a = texture2D(tA, vUv);
        if (a.a < 0.5) discard;
        gl_FragColor = vec4(tono(a.rgb * vLuz), 1.0);
      }`,
  });
}

/** Bombillas y pantallas: color propio, atenuado con las lámparas. */
function materialLuminoso() {
  return new THREE.ShaderMaterial({
    uniforms: { ...luz },
    vertexShader: /* glsl */`
      attribute vec3 _color; varying vec3 vC;
      void main() { vC = _color; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: /* glsl */`
      precision highp float; uniform float uLamparas; varying vec3 vC; ${TONO}
      void main() { gl_FragColor = vec4(tono(vC * mix(0.9, 2.2, uLamparas)), 1.0); }`,
  });
}

/** Vidrio: un velo casi invisible que se nota más en ángulo rasante. Sin transmisión física. */
function materialVidrio() {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { ...luz },
    vertexShader: /* glsl */`
      varying vec3 vN, vV;
      void main() { vec4 p = modelViewMatrix * vec4(position, 1.0); vV = -p.xyz; vN = normalMatrix * normal;
        gl_Position = projectionMatrix * p; }`,
    fragmentShader: /* glsl */`
      precision highp float; uniform vec3 uNatural; varying vec3 vN, vV; ${TONO}
      void main() {
        float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 4.0);
        gl_FragColor = vec4(tono(vec3(0.55, 0.65, 0.70) * uNatural), 0.03 + 0.35 * f);
      }`,
  });
}

/** Agua: oscura al mirar hacia abajo y espejo del cielo en ángulo rasante, con ondas suaves. */
function materialAgua() {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { ...luz },
    vertexShader: /* glsl */`
      varying vec3 vP;
      void main() { vec4 w = modelMatrix * vec4(position, 1.0); vP = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: /* glsl */`
      precision highp float; uniform vec3 uNatural; uniform float uLamparas, uT; varying vec3 vP; ${TONO}
      void main() {
        vec2 q = vP.xz * 6.0;
        vec3 n = normalize(vec3(sin(q.x + 0.7 * q.y + uT) + sin(1.9 * q.y - 1.3 * uT), 60.0, sin(q.y - 0.6 * q.x + 0.8 * uT) + sin(1.7 * q.x + uT)));
        vec3 v = normalize(cameraPosition - vP);
        float f = 0.03 + 0.97 * pow(1.0 - max(dot(n, v), 0.0), 4.0);
        vec3 fondo = vec3(0.012, 0.045, 0.042) * (uNatural + 0.15 * uLamparas);
        vec3 cielo = mix(vec3(0.20, 0.26, 0.22), vec3(0.42, 0.52, 0.62), clamp(reflect(-v, n).y * 2.5, 0.0, 1.0)) * uNatural;
        gl_FragColor = vec4(tono(mix(fondo, cielo, f)), mix(0.62, 0.97, f));
      }`,
  });
}

/** Paisaje lejano: imagen de 360° que gira con la mirada pero no se acerca al andar. */
function paisaje(textura, escala) {
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { ...luz, tP: { value: textura }, uEsc: { value: escala } },
    vertexShader: /* glsl */`
      varying vec3 vD;
      void main() { vD = position; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0);
        gl_Position = p.xyww; /* siempre al fondo: se dibuja al final y no repinta píxeles */ }`,
    fragmentShader: /* glsl */`
      precision highp float; uniform sampler2D tP; uniform vec3 uNatural; uniform float uEsc; varying vec3 vD; ${TONO}
      void main() {
        vec3 d = normalize(vD);
        vec2 u = vec2(atan(d.x, -d.z) / 6.2831853 + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / 3.14159265); // KTX2: fila 0 = cielo
        vec3 c = textureLod(tP, u, 0.0).rgb; // LOD fijo: evita la costura en ±180°
        gl_FragColor = vec4(tono(c * c * uEsc * uNatural), 1.0);
      }`,
  });
  const e = new THREE.Mesh(new THREE.SphereGeometry(60, 48, 24), m);
  e.frustumCulled = false;
  e.renderOrder = 10;
  e.name = 'paisaje';
  return e;
}

async function cargarLUT(url) {
  const datos = new Uint8Array(await (await fetch(url)).arrayBuffer());
  const t = new THREE.Data3DTexture(datos, 33, 33, 33);
  t.format = THREE.RGBAFormat;
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.unpackAlignment = 1;
  t.needsUpdate = true;
  return t;
}

/**
 * Descarga la zona completa.
 * @param {THREE.WebGLRenderer} renderer
 * @param {string} ruta carpeta de la zona
 * @param {(f:number)=>void} progreso fracción 0…1
 * @returns {Promise<{grupo:THREE.Group, paso:object, solidos:THREE.Mesh[]}>}
 */
export async function cargarZona(renderer, ruta, progreso = () => {}) {
  const man = await (await fetch(ruta + 'zona.json')).json();
  const ktx = new KTX2Loader().setTranscoderPath('vendor/three/addons/libs/basis/').detectSupport(renderer);
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

  let hechos = 0;
  const total = man.archivos.length;
  const cuenta = (p) => p.then((r) => { progreso(++hechos / total); return r; });
  const textura = (n, color) => cuenta(ktx.loadAsync(ruta + n)).then((t) => {
    t.colorSpace = color ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.anisotropy = color ? 4 : 1; // el suelo visto en rasante necesita anisotropía
    t.onUpdate = () => { t.mipmaps = []; }; // ya está en la GPU: se libera la copia en memoria
    return t;
  });

  const [modelo, lut, ...tex] = await Promise.all([
    cuenta(gltf.loadAsync(ruta + 'zona.glb')),
    cuenta(cargarLUT(ruta + 'agx.lut')),
    ...man.archivos.filter((a) => a.endsWith('.ktx2')).map((a) =>
      textura(a, a.includes('albedo')).then((t) => [a, t])),
  ]);
  luz.uLUT.value = lut;
  const T = Object.fromEntries(tex);
  ktx.dispose();

  const grupo = new THREE.Group();
  const solidos = [];
  modelo.scene.updateMatrixWorld(true);
  modelo.scene.traverse((o) => {
    if (!o.isMesh) return;
    const g = o.name;
    if (man.atlas[g]) {
      o.material = materialAtlas(T[`${g}_albedo.ktx2`], T[`${g}_natural.ktx2`], T[`${g}_lamparas.ktx2`], man.atlas[g], man.fondo?.[g], g === 'terreno');
      solidos.push(o);
    } else if (g === 'plantas') o.material = materialPlantas(T['plantas_albedo.ktx2'], man.plantas);
    else if (g === 'arboles') o.material = materialPlantas(T['arboles_albedo.ktx2'], [man.arboles[0] * 0.45, man.arboles[1]]);
    else if (g === 'luminosos') { o.material = materialLuminoso(); }
    else if (g === 'agua') { o.material = materialAgua(); o.renderOrder = 15; }
    else if (g === 'vidrio') { o.material = materialVidrio(); o.renderOrder = 20; }
  });
  grupo.add(modelo.scene, paisaje(T['panorama.ktx2'], man.panorama.escala));
  // Nada se mueve: se evita recalcular matrices en cada fotograma.
  grupo.traverse((o) => { o.matrixAutoUpdate = false; o.updateMatrix(); });
  return { grupo, paso: man.paso, solidos, texturas: Object.values(T), bytes: man.bytes };
}

/**
 * Desde arriba se ve el jardín entero, que la planta alta solo trae a trozos. En cuanto está
 * cargado se le presta: misma geometría y texturas, sin gastar más memoria.
 */
export function prestar(alta, exterior) {
  const suyo = alta.solidos.find((o) => o.name.endsWith('terreno'));
  for (const o of exterior.solidos) {
    if (!/(terreno|piscina|quiosco|estancia|huerta)$/.test(o.name)) continue;
    const c = o.clone();
    c.matrixAutoUpdate = false; c.matrix.copy(o.matrix);
    alta.grupo.add(c);
  }
  if (suyo) suyo.visible = false;
  alta.grupo.updateMatrixWorld(true);
}

/** Cambia de ambiente con una transición corta. `instante` la omite. */
let meta = null;
let pupila = 1, ultimo = 'dia';
/** Adaptación del ojo: al salir al jardín la imagen se oscurece poco a poco, como una pupila que se cierra. */
export function adaptar(fuera, instante = false) { pupila = fuera ? 0.6 : 1; ambiente(ultimo, instante); }
export function ambiente(nombre, instante = false) {
  const a = AMBIENTES[nombre];
  ultimo = nombre;
  meta = { n: new THREE.Vector3(...a.tinte).multiplyScalar(a.natural), l: a.lamparas, e: a.exposicion * (nombre === 'dia' ? pupila : nombre === 'noche' && pupila < 1 ? 2.4 : 1) };
  if (instante) { luz.uNatural.value.copy(meta.n); luz.uLamparas.value = meta.l; luz.uExp.value = meta.e; meta = null; }
}
export function animarAmbiente(dt) {
  luz.uT.value = (luz.uT.value + dt) % 628.3185;
  if (!meta) return;
  const k = 1 - Math.exp(-dt * 3);
  luz.uNatural.value.lerp(meta.n, k);
  luz.uLamparas.value += (meta.l - luz.uLamparas.value) * k;
  luz.uExp.value += (meta.e - luz.uExp.value) * k;
  if (luz.uNatural.value.distanceTo(meta.n) < 1e-3 && Math.abs(meta.l - luz.uLamparas.value) + Math.abs(meta.e - luz.uExp.value) < 2e-3) meta = null;
}
