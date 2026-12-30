/**
 * Cinta métrica: dos pulsaciones sobre cualquier superficie dan la distancia real.
 * Sirve para comprobar en las gafas que la casa está a escala 1:1.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';
import { cartel } from './carteles.js';

const _q = new THREE.Quaternion();

export class Cinta {
  constructor(solidos) {
    this.solidos = solidos;
    this.activa = false;
    this.grupo = new THREE.Group();
    this.puntos = [];
    this.rayo = new THREE.Raycaster();
    this.rayo.far = 25;
    this.bola = new THREE.SphereGeometry(0.012, 16, 12);
    this.mat = new THREE.MeshBasicMaterial({ color: 0xffd27a, depthTest: false });
    this.ultima = null; // última distancia en metros (la usan las pruebas)
  }

  alternar() { this.activa = !this.activa; if (!this.activa) this.borrar(); return this.activa; }

  borrar() {
    this.puntos.length = 0;
    for (const o of [...this.grupo.children]) {
      this.grupo.remove(o);
      if (o.isSprite) { o.material.map.dispose(); o.material.dispose(); }
    }
  }

  /** Marca con un mando (Object3D) o con un Raycaster ya preparado (ratón o dedo). */
  marcar(origen) {
    if (origen.isRaycaster) this.rayo.ray.copy(origen.ray);
    else {
      origen.getWorldPosition(this.rayo.ray.origin);
      this.rayo.ray.direction.set(0, 0, -1).applyQuaternion(origen.getWorldQuaternion(_q));
    }
    const h = this.rayo.intersectObjects(this.solidos, false)[0];
    if (h) this.agregar(h.point);
    return h?.point ?? null;
  }

  agregar(p) {
    if (this.puntos.length === 2) this.borrar();
    this.puntos.push(p.clone());
    const b = new THREE.Mesh(this.bola, this.mat);
    b.position.copy(p); b.renderOrder = 35;
    this.grupo.add(b);
    if (this.puntos.length < 2) return;
    const [a, c] = this.puntos;
    this.ultima = a.distanceTo(c);
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, c]),
      new THREE.LineBasicMaterial({ color: 0xffd27a, depthTest: false }));
    l.renderOrder = 34;
    const t = cartel([`${this.ultima.toFixed(2).replace('.', ',')} m`], 0.09);
    t.position.lerpVectors(a, c, 0.5); t.position.y += 0.1;
    this.grupo.add(l, t);
  }
}
