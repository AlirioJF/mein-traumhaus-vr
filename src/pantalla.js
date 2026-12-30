/**
 * Controles fuera de VR: arrastrar para mirar, tocar el suelo para ir, WASD o flechas para andar.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';
import { ALTURA_OJOS_2D, VELOCIDAD } from './config.js';

const SUELO = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const TECLAS = { KeyW: [0, 1], ArrowUp: [0, 1], KeyS: [0, -1], ArrowDown: [0, -1],
  KeyA: [-1, 0], ArrowLeft: [-1, 0], KeyD: [1, 0], ArrowRight: [1, 0] };

export class ControlesPantalla {
  constructor(lienzo, camara, rig, paso, cinta) {
    Object.assign(this, { lienzo, camara, rig, paso, cinta });
    this.giro = 0; this.cabeceo = 0; this.teclas = new Set(); this.meta = null;
    this.rayo = new THREE.Raycaster();
    let ini = null;
    lienzo.addEventListener('pointerdown', (e) => { ini = [e.clientX, e.clientY, 0]; lienzo.setPointerCapture(e.pointerId); });
    lienzo.addEventListener('pointermove', (e) => {
      this.raton = e;
      if (!ini) return;
      const dx = e.clientX - ini[0], dy = e.clientY - ini[1];
      ini = [e.clientX, e.clientY, ini[2] + Math.abs(dx) + Math.abs(dy)];
      const k = (this.camara.fov * Math.PI / 180) / lienzo.clientHeight;
      this.giro += dx * k; this.cabeceo = THREE.MathUtils.clamp(this.cabeceo + dy * k, -1.3, 1.3);
    });
    const fin = (e) => { if (ini && ini[2] < 8 && e.type === 'pointerup') this.#tocar(e); ini = null; };
    lienzo.addEventListener('pointerup', fin);
    lienzo.addEventListener('pointercancel', fin);
    addEventListener('keydown', (e) => { if (TECLAS[e.code]) { this.teclas.add(e.code); this.meta = null; } });
    addEventListener('keyup', (e) => this.teclas.delete(e.code));
    addEventListener('blur', () => this.teclas.clear());
  }

  #apuntar(e) {
    const r = this.lienzo.getBoundingClientRect();
    this.rayo.setFromCamera(new THREE.Vector2(
      ((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), this.camara);
  }

  #tocar(e) {
    this.#apuntar(e);
    if (this.cinta.activa) { this.cinta.marcar(this.rayo); return; }
    const p = this.rayo.ray.intersectPlane(SUELO, new THREE.Vector3());
    this.meta = p && this.paso.cercana(p.x, p.z, 0.8);
  }

  /** Coloca la vista en (x, z) mirando hacia (hx, hz). */
  irA(x, z, hx, hz) {
    this.rig.position.set(x, 0, z); this.rig.rotation.set(0, 0, 0);
    if (hx !== undefined) this.giro = Math.atan2(x - hx, z - hz);
    this.cabeceo = -0.08; this.meta = null;
  }

  actualizar(dt) {
    const p = this.rig.position;
    let x = 0, y = 0;
    for (const t of this.teclas) { x += TECLAS[t][0]; y += TECLAS[t][1]; }
    const k = VELOCIDAD * dt, s = Math.sin(this.giro), c = Math.cos(this.giro);
    if (x || y) { const n = Math.hypot(x, y); this.paso.mover(p, ((-s * y + c * x) / n) * k, ((-c * y - s * x) / n) * k); }
    else if (this.meta) {
      const dx = this.meta.x - p.x, dz = this.meta.z - p.z, d = Math.hypot(dx, dz), q = Math.min(d, k * 1.6);
      if (d < 0.04 || !this.paso.mover(p, (dx / d) * q, (dz / d) * q)) this.meta = null;
    }
    this.camara.position.set(0, ALTURA_OJOS_2D, 0);
    this.camara.rotation.set(this.cabeceo, this.giro, 0, 'YXZ');
    if (this.cinta.activa && this.raton) {
      this.camara.updateMatrixWorld(true);
      this.#apuntar(this.raton);
      this.cinta.apuntar(this.rayo, this.camara, dt);
    }
  }
}
