/**
 * Carteles de texto que siempre miran a la persona.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';
import { ETIQUETAS } from './config.js';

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
  return g;
}
