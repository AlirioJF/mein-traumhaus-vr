/**
 * Carteles de texto que siempre miran a la persona.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';
import { ETIQUETAS, HUMERO } from './config.js';

/** @param {string[]} lineas  @param {number} alto altura de cada línea en metros */
export function cartel(lineas, alto = 0.07) {
  const c = document.createElement('canvas'), x = c.getContext('2d');
  const fuente = (i) => `${i ? 34 : 44}px Georgia, serif`;
  const w = Math.max(...lineas.map((t, i) => { x.font = fuente(i); return x.measureText(t).width; })) + 48;
  c.width = Math.ceil(w); c.height = 58 * lineas.length + 26;
  x.fillStyle = '#2a1710e6'; x.beginPath(); x.roundRect(0, 0, c.width, c.height, 18); x.fill();
  x.fillStyle = '#fbeedb'; x.textBaseline = 'middle'; x.textAlign = 'center';
  lineas.forEach((t, i) => { x.font = fuente(i); x.fillText(t, c.width / 2, 42 + i * 56); });
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, transparent: true }));
  s.scale.set((alto * c.width) / 58, (alto * c.height) / 58, 1);
  s.renderOrder = 36;
  return s;
}

/** Etiquetas opcionales de ingeniería, apagadas al empezar. */
export function etiquetas() {
  const g = new THREE.Group();
  for (const { pos, texto } of ETIQUETAS) {
    const s = cartel(texto, 0.06);
    s.position.set(pos[0], pos[2], -pos[1]);
    g.add(s);
  }
  g.visible = false;
  // Los datos son de la planta baja: arriba se verían a través del suelo.
  g.planta = (n) => { for (const o of g.children) o.visible = n === 'baja'; };
  return g;
}

/** Circuito de humos de la kiva: naranja donde sale del fuego, azul donde ya cedió el calor. */
export function humero() {
  const c = new THREE.CatmullRomCurve3(HUMERO.map(([x, y, z]) => new THREE.Vector3(x, z, -y)), false, 'catmullrom', 0.3);
  const g = new THREE.TubeGeometry(c, 220, 0.035, 8), n = g.attributes.uv.count, col = new Float32Array(n * 3);
  const a = new THREE.Color(0xff7a2a), b = new THREE.Color(0x6fa8c9), t = new THREE.Color();
  for (let i = 0; i < n; i++) { t.lerpColors(a, b, g.attributes.uv.getX(i)); t.toArray(col, i * 3); }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, depthTest: false, transparent: true, opacity: 0.75 }));
  m.renderOrder = 28;
  return m;
}
