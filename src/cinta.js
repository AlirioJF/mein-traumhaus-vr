/**
 * Cinta métrica: dos pulsaciones sobre cualquier superficie dan la distancia real.
 * Sirve para comprobar en las gafas que la casa está a escala 1:1.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';
import { cartel } from './carteles.js';

const _q = new THREE.Quaternion(), _c = new THREE.Vector3();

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

    // Mira: punto y aro que muestran ANTES de pulsar dónde caerá la marca.
    this.mira = new THREE.Group();
    const luzMira = new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false });
    this.mira.add(new THREE.Mesh(new THREE.CircleGeometry(0.006, 20), luzMira),
      new THREE.Mesh(new THREE.RingGeometry(0.018, 0.024, 32), this.mat));
    this.mira.children.forEach((o) => { o.renderOrder = 36; });
    this.mira.visible = false;
    // Hilo provisional del primer punto a la mira, con la distancia en vivo.
    this.hilo = new THREE.Line(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3)),
      new THREE.LineBasicMaterial({ color: 0xffd27a, depthTest: false }));
    this.hilo.frustumCulled = false; this.hilo.renderOrder = 34; this.hilo.visible = false;
    this.lectura = this.#lectura();
    this.reloj = 0;
  }

  get objetos() { return [this.grupo, this.mira, this.hilo, this.lectura]; }

  /** Cartel que se repinta en el mismo lienzo: no crea texturas nuevas en cada fotograma. */
  #lectura() {
    const c = Object.assign(document.createElement('canvas'), { width: 256, height: 80 }), x = c.getContext('2d');
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, transparent: true }));
    s.renderOrder = 37; s.visible = false;
    s.escribir = (txt) => {
      if (txt === s.texto) return;
      s.texto = txt; x.clearRect(0, 0, 256, 80);
      x.fillStyle = 'rgba(42,23,16,.88)'; x.beginPath(); x.roundRect(0, 0, 256, 80, 20); x.fill();
      x.fillStyle = '#fbeedb'; x.font = '46px Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle';
      x.fillText(txt, 128, 42); t.needsUpdate = true;
    };
    return s;
  }

  /**
   * Actualiza la mira. Se llama en cada fotograma; el rayo se traza unas 30 veces por segundo.
   * @returns {number|null} distancia hasta la superficie, para estirar la línea del mando
   */
  apuntar(origen, camara, dt) {
    if (!this.activa || !origen) { this.ocultarMira(); return null; }
    this.reloj += dt;
    if (this.reloj >= 1 / 30 || !this.mira.visible) {
      this.reloj = 0;
      this.impacto = this.#lanzar(origen);
    }
    const h = this.impacto;
    this.mira.visible = !!h;
    const midiendo = !!h && this.puntos.length === 1;
    this.hilo.visible = this.lectura.visible = midiendo;
    if (!h) return null;
    camara.getWorldPosition(_c);
    // Mira de cara a la persona y de tamaño aparente constante.
    const k = Math.max(0.5, _c.distanceTo(h.point) * 0.6);
    this.mira.position.copy(h.point); this.mira.lookAt(_c); this.mira.scale.setScalar(k);
    if (midiendo) {
      const a = this.puntos[0], p = this.hilo.geometry.attributes.position;
      p.setXYZ(0, a.x, a.y, a.z); p.setXYZ(1, h.point.x, h.point.y, h.point.z); p.needsUpdate = true;
      this.lectura.escribir(`${a.distanceTo(h.point).toFixed(2).replace('.', ',')} m`);
      this.lectura.position.copy(h.point); this.lectura.position.y += 0.09 * k;
      this.lectura.scale.set(0.16 * k, 0.05 * k, 1);
    }
    return h.distance;
  }

  ocultarMira() { this.mira.visible = this.hilo.visible = this.lectura.visible = false; }

  #lanzar(origen) {
    if (origen.isRaycaster) this.rayo.ray.copy(origen.ray);
    else {
      origen.getWorldPosition(this.rayo.ray.origin);
      this.rayo.ray.direction.set(0, 0, -1).applyQuaternion(origen.getWorldQuaternion(_q));
    }
    return this.rayo.intersectObjects(this.solidos, false)[0] ?? null;
  }

  alternar() { this.activa = !this.activa; if (!this.activa) { this.borrar(); this.ocultarMira(); } return this.activa; }

  borrar() {
    this.puntos.length = 0;
    for (const o of [...this.grupo.children]) {
      this.grupo.remove(o);
      if (o.isSprite) { o.material.map.dispose(); o.material.dispose(); }
    }
  }

  /** Marca con un mando (Object3D) o con un Raycaster ya preparado (ratón o dedo). */
  marcar(origen) {
    const h = this.#lanzar(origen);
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
