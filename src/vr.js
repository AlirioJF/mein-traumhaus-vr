/**
 * Movimiento en VR con mandos o manos.
 *
 *  - Gatillo o pellizco derecho: teletransporte (arco) o pulsar el menú.
 *  - Palanca a los lados: giro de 30°.  Palanca adelante: también teletransporte.
 *  - Avance suave opcional con la palanca izquierda y viñeta contra el mareo.
 *  - X / A, o pellizco izquierdo: mostrar u ocultar el menú de la muñeca.
 * La cámara nunca se mueve sin una orden de la persona.
 *
 * @author Alirio Jiménez Franco (diseño y dirección) · código asistido por Claude (Anthropic)
 * @license MIT
 */
import * as THREE from 'three';
import { GIRO, VELOCIDAD } from './config.js';

const PASOS = 32; // segmentos del arco
const _p = new THREE.Vector3(), _v = new THREE.Vector3(), _q = new THREE.Quaternion(), _o = new THREE.Vector3();

export class LocomocionVR {
  /**
   * @param {THREE.WebGLRenderer} renderer
   * @param {THREE.Group} rig   grupo que contiene cámara y mandos: moverlo mueve a la persona
   * @param {THREE.Camera} camara
   * @param {import('./paso.js').Paso} paso
   * @param {{menu:object, cinta:object}} ui
   */
  constructor(renderer, rig, camara, paso, ui) {
    Object.assign(this, { renderer, rig, camara, paso, ui });
    this.suave = false;
    this.piso = 0; // altura del suelo que se pisa
    this.fuera = false; // en el jardín se avanza más deprisa y el arco llega más lejos
    this.apuntando = null;
    this.destino = null;
    this.giroListo = true;
    this.mandos = [0, 1].map((i) => this.#mando(i));
    this.#marcas();
    this.#vinyeta();
  }

  #mando(i) {
    const rayo = this.renderer.xr.getController(i);
    const mano = this.renderer.xr.getControllerGrip(i);
    const linea = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 0, -1)]),
      new THREE.LineBasicMaterial({ color: 0xfbeedb, transparent: true, opacity: 0.6 }));
    linea.scale.z = 0.25;
    rayo.add(linea);
    // Mango sencillo: un cilindro basta y ahorra descargar el modelo del mando.
    const mango = new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.018, 0.11, 12),
      new THREE.MeshBasicMaterial({ color: 0x5a3a28 }));
    mango.rotation.x = Math.PI / 2.6;
    mano.add(mango);
    const m = { rayo, mano, linea, mango, lado: 'none', fuente: null, botonPrevio: false };
    rayo.addEventListener('connected', (e) => {
      m.fuente = e.data; m.lado = e.data.handedness; mango.visible = !e.data.hand;
      if (m.lado === 'left') this.ui.menu.sujetar(mano, rayo, !!e.data.hand);
    });
    rayo.addEventListener('disconnected', () => { m.fuente = null; });
    rayo.addEventListener('selectstart', () => this.#pulsar(m));
    rayo.addEventListener('selectend', () => this.#soltar(m));
    this.rig.add(rayo, mano);
    return m;
  }

  #marcas() {
    this.arco = new THREE.Line(new THREE.BufferGeometry(),
      new THREE.LineBasicMaterial({ color: 0xa9b58c }));
    this.arco.geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(PASOS * 3), 3));
    this.arco.frustumCulled = false;
    this.aro = new THREE.Mesh(new THREE.RingGeometry(0.17, 0.23, 40).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: 0xa9b58c, transparent: true, opacity: 0.9, depthTest: false }));
    this.aro.renderOrder = 30;
    this.arco.visible = this.aro.visible = false;
  }

  /** Viñeta: oscurece la periferia solo durante el avance suave y el negro fuera de la sala. */
  #vinyeta() {
    this.velo = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
      transparent: true, depthTest: false, depthWrite: false,
      uniforms: { uV: { value: 0 }, uN: { value: 0 } },
      vertexShader: 'varying vec2 u; void main(){ u = position.xy; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: `precision highp float; varying vec2 u; uniform float uV, uN;
        void main(){ gl_FragColor = vec4(0.0, 0.0, 0.0, max(uN, uV * smoothstep(0.45, 0.95, length(u)))); }`,
    }));
    this.velo.frustumCulled = false;
    this.velo.renderOrder = 100;
    this.velo.visible = false;
  }

  get objetos() { return [this.arco, this.aro, this.velo]; }

  #pulsar(m) {
    if (m.fuente?.hand && m.lado === 'left') { this.ui.menu.alternar(); return; }
    m.rayo.updateWorldMatrix(true, false);
    if (this.ui.menu.pulsar(m.rayo)) return;
    if (this.ui.cinta.activa) { this.ui.cinta.marcar(m.rayo); return; }
    this.apuntando = m;
  }

  #soltar(m) {
    if (this.apuntando !== m) return;
    if (this.destino) this.irA(this.destino.x, this.destino.z, undefined, undefined, this.destino.y);
    this.apuntando = null; this.destino = null;
  }

  /** Coloca la CABEZA (no el centro del área de juego) sobre (x, z). */
  irA(x, z, haciaX, haciaZ, y = this.piso) {
    if (haciaX !== undefined) {
      this.camara.getWorldDirection(_v);
      this.#rotar(Math.atan2(_v.x, _v.z) * -1 + Math.atan2(haciaX - x, haciaZ - z));
    }
    this.camara.getWorldPosition(_p);
    this.rig.position.x += x - _p.x;
    this.rig.position.z += z - _p.z;
    this.rig.position.y = this.piso = y;
    this.rig.updateMatrixWorld(true);
  }

  /** Gira alrededor de la cabeza: sin desplazamiento aparente. */
  #rotar(a) {
    this.camara.getWorldPosition(_p);
    this.rig.position.sub(_p).applyAxisAngle(THREE.Object3D.DEFAULT_UP, a).add(_p);
    this.rig.rotation.y += a;
    this.rig.updateMatrixWorld(true);
  }

  /** Arco de teletransporte: cae en el primer suelo que cruza, sea de la planta que sea. */
  #trazar(m) {
    m.rayo.getWorldPosition(_o);
    _v.set(0, 0, -1).applyQuaternion(m.rayo.getWorldQuaternion(_q)).multiplyScalar(this.fuera ? 7.6 : 5.2);
    const pos = this.arco.geometry.attributes.position;
    let fin = null, c = null, ay = _o.y;
    for (let i = 0; i < PASOS; i++) {
      const t = i * 0.045;
      const x = _o.x + _v.x * t, y = _o.y + _v.y * t - 4.9 * t * t, z = _o.z + _v.z * t;
      if (!fin) {
        // Al bajar: ¿hay suelo entre la altura anterior y esta?
        const h = y < ay ? this.paso.altura(x, z, (ay + y) / 2, (ay - y) / 2 + 0.02) : null;
        if (h !== null) { fin = { x, y: h, z }; c = fin; }
        else if (y <= this.piso) {
          c = this.paso.cercana(x, z, 0.35, this.piso);
          // En el jardín el terreno puede estar más abajo: el arco sigue cayendo.
          if (c || !this.fuera || y < this.piso - 1.8) fin = { x, y: Math.max(y, this.piso - 1.8), z };
        }
        ay = y;
      }
      pos.setXYZ(i, fin ? fin.x : x, fin ? fin.y + 0.02 : y, fin ? fin.z : z);
    }
    pos.needsUpdate = true;
    this.destino = c;
    this.arco.visible = true;
    this.arco.material.color.set(c ? 0xa9b58c : 0xa4502f);
    this.aro.visible = !!c;
    if (c) this.aro.position.set(c.x, c.y + 0.03, c.z);
  }

  /** Se llama una vez por fotograma dentro de VR. */
  actualizar(dt) {
    // La primera colocación espera unos fotogramas: antes no se sabe dónde está la cabeza.
    if (this.alEntrar && (this.cuadros = (this.cuadros ?? 0) + 1) > 3) { this.alEntrar(); this.alEntrar = null; this.cuadros = 0; }
    this.arco.visible = this.aro.visible = false;
    let andando = 0;
    for (const m of this.mandos) {
      const g = m.fuente?.gamepad;
      if (!g || g.axes.length < 4) continue;
      const x = g.axes[2], y = g.axes[3];
      // Botón X o A (índice 4): menú.
      const b = !!g.buttons[4]?.pressed;
      if (b && !m.botonPrevio) this.ui.menu.alternar();
      m.botonPrevio = b;
      if (this.suave && m.lado === 'left') {
        const f = Math.hypot(x, y);
        if (f > 0.15) {
          this.camara.getWorldDirection(_v); _v.y = 0; _v.normalize();
          const k = VELOCIDAD * (this.fuera ? 1.7 : 1) * dt;
          const dx = (-_v.x * y - _v.z * x) * k, dz = (-_v.z * y + _v.x * x) * k;
          this.camara.getWorldPosition(_p);
          const antes = { x: _p.x, z: _p.z };
          _p.y = this.piso;
          if (this.paso.mover(_p, dx, dz)) this.piso = _p.y;
          this.rig.position.x += _p.x - antes.x; this.rig.position.z += _p.z - antes.z;
          andando = Math.min(1, f);
        }
        continue;
      }
      if (Math.abs(x) > 0.7 && Math.abs(y) < 0.6) {
        if (this.giroListo) { this.#rotar(-Math.sign(x) * GIRO); this.giroListo = false; this.girador = m; }
      } else if (Math.abs(x) < 0.3 && (!this.girador || this.girador === m)) this.giroListo = true;
      if (y < -0.7 && !this.apuntando) { this.apuntando = m; m.palanca = true; }
      else if (m.palanca && y > -0.3) { m.palanca = false; this.#soltar(m); }
    }
    if (this.apuntando) this.#trazar(this.apuntando);

    // Con la cinta activa, la línea del mando derecho llega hasta la superficie que señala.
    const libre = this.mandos.filter((m) => m.fuente);
    const guia = libre.find((m) => m.lado === 'right') ?? libre[0];
    for (const m of this.mandos) m.linea.scale.z = 0.25;
    if (this.ui.cinta.activa && guia) {
      const enMenu = this.ui.menu.toca(guia.rayo);
      const d = enMenu ? null : this.ui.cinta.apuntar(guia.rayo, this.camara, dt);
      if (enMenu) this.ui.cinta.ocultarMira();
      guia.linea.scale.z = d ?? (enMenu ? 0.25 : 3);
    }

    // Si alguien camina físicamente fuera de la sala, la imagen se funde a negro.
    this.camara.getWorldPosition(_p);
    // Los pies siguen al suelo que hay bajo la cabeza: también al subir la escalera andando de verdad.
    this.piso = this.paso.altura(_p.x, _p.z, this.piso) ?? this.piso;
    this.rig.position.y += (this.piso - this.rig.position.y) * (1 - Math.exp(-dt * 9));
    const fuera = this.paso.cercana(_p.x, _p.z, 1.1, this.piso) ? 0 : 0.85;
    const u = this.velo.material.uniforms, k = 1 - Math.exp(-dt * 8);
    u.uV.value += (andando - u.uV.value) * k;
    u.uN.value += (fuera - u.uN.value) * k;
    this.velo.visible = u.uV.value > 0.01 || u.uN.value > 0.01;
  }
}
