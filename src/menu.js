/**
 * Menú de muñeca: un lienzo 2D convertido en textura y sujeto a la mano izquierda.
 * Se pulsa con el rayo de la otra mano.
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import * as THREE from 'three';

const AN = 640, AL = 1048, FILA = 76, MX = 28, Y0 = 92;
const _r = new THREE.Raycaster(), _q = new THREE.Quaternion();

export class Menu {
  /** @param {{texto:()=>string, activo?:()=>boolean, accion:()=>void, ancho?:number}[][]} filas */
  constructor(filas) {
    this.filas = filas;
    this.lienzo = Object.assign(document.createElement('canvas'), { width: AN, height: AL });
    this.textura = new THREE.CanvasTexture(this.lienzo);
    this.textura.colorSpace = THREE.SRGBColorSpace;
    this.malla = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 0.24 * AL / AN),
      new THREE.MeshBasicMaterial({ map: this.textura, transparent: true, side: THREE.DoubleSide, toneMapped: false }));
    this.malla.renderOrder = 40;
    this.malla.name = 'menu';
    this.pintar();
  }

  /** Lo cuelga de la mano izquierda, inclinado hacia la cara. */
  sujetar(mano, rayo, esMano) {
    (esMano ? rayo : mano).add(this.malla);
    this.malla.position.set(0.05, 0.19, esMano ? 0.02 : -0.04);
    this.malla.rotation.set(-0.7, 0, 0);
  }

  alternar() { this.malla.visible = !this.malla.visible; }

  pintar() {
    const c = this.lienzo.getContext('2d');
    c.clearRect(0, 0, AN, AL);
    c.fillStyle = '#2a1710'; c.beginPath(); c.roundRect(0, 0, AN, AL, 34); c.fill();
    c.fillStyle = '#fbeedb'; c.font = 'italic 44px Georgia, serif'; c.textBaseline = 'middle';
    c.textAlign = 'left'; c.fillText('Mein Traumhaus', MX, 50);
    c.textAlign = 'center'; c.font = '29px Georgia, serif';
    this.zonas = [];
    this.filas.forEach((fila, j) => {
      const w = (AN - 2 * MX - 10 * (fila.length - 1)) / fila.length;
      fila.forEach((b, i) => {
        const x = MX + i * (w + 10), y = Y0 + j * (FILA + 10);
        c.fillStyle = b.activo?.() ? '#a4502f' : '#51382b';
        c.beginPath(); c.roundRect(x, y, w, FILA, 14); c.fill();
        c.fillStyle = '#fbeedb'; c.fillText(b.texto(), x + w / 2, y + FILA / 2 + 1, w - 14);
        this.zonas.push([x, y, w, FILA, b]);
      });
    });
    this.textura.needsUpdate = true;
  }

  /** Punto del menú que señala el mando, o null. */
  toca(rayo) {
    if (!this.malla.visible || !this.malla.parent) return null;
    // El rayo de la propia mano que sostiene el menú no cuenta.
    for (let p = this.malla.parent; p; p = p.parent) if (p === rayo) return null;
    rayo.getWorldPosition(_r.ray.origin);
    _r.ray.direction.set(0, 0, -1).applyQuaternion(rayo.getWorldQuaternion(_q));
    return _r.intersectObject(this.malla)[0] ?? null;
  }

  /** Lanza un rayo desde el mando. Devuelve true si tocó el menú (y consume la pulsación). */
  pulsar(rayo) {
    const h = this.toca(rayo);
    if (!h) return false;
    const x = h.uv.x * AN, y = (1 - h.uv.y) * AL;
    const z = this.zonas.find(([a, b, w, k]) => x >= a && x <= a + w && y >= b && y <= b + k);
    if (z) { z[4].accion(); this.pintar(); }
    return true;
  }
}
