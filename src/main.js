/**
 * Mein Traumhaus VR · punto de entrada.
 *
 * Carga la zona horneada, conecta los controles de pantalla y de VR y dibuja.
 * @author Alirio Jiménez Franco (diseño, concepto y dirección) · código asistido por Claude (Anthropic)
 * @license MIT
 */
import * as THREE from 'three';
import { AMBIENTES, HERCIOS, PUNTOS, ZONAS } from './config.js';
import { adaptar, ambiente, animarAmbiente, cargarZona, prestar } from './zona.js';
import { Paso } from './paso.js';
import { ControlesPantalla } from './pantalla.js';
import { LocomocionVR } from './vr.js';
import { Menu } from './menu.js';
import { Cinta } from './cinta.js';
import { etiquetas, humero } from './carteles.js';

const $ = (id) => document.getElementById(id);
const avisar = (t, ms = 5000) => { $('aviso').textContent = t; clearTimeout(avisar.t); if (ms) avisar.t = setTimeout(() => { $('aviso').textContent = ''; }, ms); };

// --- Motor -----------------------------------------------------------------
const renderer = new THREE.WebGLRenderer({ canvas: $('lienzo'), antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.NoToneMapping;          // el tono sale de la LUT de Blender
renderer.xr.enabled = true;
renderer.xr.setReferenceSpaceType('local-floor');    // suelo real = suelo de la casa
renderer.xr.setFoveation(0.6);                       // menos resolución solo en la periferia
renderer.info.autoReset = false;                     // para sumar los dos ojos en el panel

const escena = new THREE.Scene();
const camara = new THREE.PerspectiveCamera(70, 1, 0.05, 90);
const rig = new THREE.Group();
rig.add(camara);
escena.add(rig);
const medir = () => {
  if (renderer.xr.isPresenting) return;
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  camara.aspect = w / h;
  camara.fov = w < h ? 82 : 66; // en vertical hace falta más ángulo para no sentirse encerrado
  camara.updateProjectionMatrix();
};
addEventListener('resize', medir);
medir();

// --- Arranque ----------------------------------------------------------------
async function iniciar() {
  const baja = await cargarZona(renderer, ZONAS.baja, (f) => {
    $('carga').firstElementChild.style.width = `${f * 100}%`;
    $('carga').setAttribute('aria-valuenow', Math.round(f * 100));
  });
  escena.add(baja.grupo);
  const zonas = { baja };
  let zona = 'baja';
  const paso = new Paso();
  paso.agregar('baja', baja.paso);
  const solidos = [...baja.solidos]; // superficies de la zona visible: cinta métrica y toques
  const cinta = new Cinta(solidos);
  const carteles = etiquetas();
  carteles.add(humero());
  let actual = 'dia', loco = null;

  const poner = (n, ya) => {
    actual = n; ambiente(n, ya);
    document.querySelectorAll('[data-ambiente]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.ambiente === n));
  };
  const alternarCinta = () => {
    const a = cinta.alternar();
    $('b-cinta').setAttribute('aria-pressed', a);
    if (a) avisar('Apunta: el aro muestra dónde caerá la marca. Marca dos puntos.');
  };
  const alternarCarteles = () => { carteles.visible = !carteles.visible; $('b-datos').setAttribute('aria-pressed', carteles.visible); };
  /** Muestra la zona a la que pertenece el suelo que se pisa y oculta las demás. */
  const mostrar = (n) => {
    if (n === zona || !zonas[n]) return;
    zonas[zona].grupo.visible = false; zonas[n].grupo.visible = true;
    zona = n;
    solidos.splice(0, solidos.length, ...zonas[n].solidos);
    carteles.planta(n);
    loco.fuera = pantalla.fuera = n === 'exterior';
    adaptar(n === 'exterior');
    $('lugar').value = '';
  };
  const viajar = (p) => {
    const alto = p.z ?? 0;
    if (!zonas[p.zona]) { avisar('Esa parte aún se está cargando.'); return; }
    const [x, y] = p.pos, [hx, hy] = p.mirar, c = paso.cercana(x, -y, 1.5, alto) ?? { x, y: alto, z: -y };
    (renderer.xr.isPresenting ? loco : pantalla).irA(c.x, c.z, hx, -hy, c.y);
    mostrar(p.zona);
  };

  const panelVR = crearPanel();
  camara.add(panelVR);
  const menu = new Menu([
    Object.keys(AMBIENTES).map((n) => ({ texto: () => ({ dia: 'Día', atardecer: 'Atardecer', noche: 'Noche' })[n],
      activo: () => actual === n, accion: () => poner(n) })),
    ...[0, 3, 6, 9, 12, 15, 18].map((i) => PUNTOS.slice(i, i + 3).map((p) => ({ texto: () => p.nombre, accion: () => viajar(p) }))),
    [{ texto: () => 'Cinta métrica', activo: () => cinta.activa, accion: alternarCinta },
      { texto: () => 'Ingeniería', activo: () => carteles.visible, accion: alternarCarteles }],
    [{ texto: () => 'Avance suave', activo: () => !!loco?.suave, accion: () => { loco.suave = !loco.suave; } },
      { texto: () => 'Rendimiento', activo: () => panelVR.visible, accion: () => { panelVR.visible = !panelVR.visible; } }],
    [{ texto: () => 'Salir de VR', accion: () => renderer.xr.getSession()?.end() }],
  ]);
  const pantalla = new ControlesPantalla($('lienzo'), camara, rig, paso, cinta);
  loco = new LocomocionVR(renderer, rig, camara, paso, { menu, cinta });
  escena.add(...cinta.objetos, carteles, ...loco.objetos);

  poner('dia', true);
  viajar(PUNTOS[0]);

  // --- Interfaz ---
  document.querySelectorAll('[data-ambiente]').forEach((b) => b.addEventListener('click', () => { poner(b.dataset.ambiente); menu.pintar(); }));
  $('b-cinta').addEventListener('click', alternarCinta);
  $('b-datos').addEventListener('click', alternarCarteles);
  const ROTULOS = { baja: 'Planta baja', alta: 'Planta alta', exterior: 'Jardín' };
  for (const [z, rotulo] of Object.entries(ROTULOS)) {
    const g = Object.assign(document.createElement('optgroup'), { label: rotulo, id: `lugar-${z}`, disabled: z !== 'baja' });
    PUNTOS.forEach((p, i) => { if (p.zona === z) g.append(new Option(p.nombre, i)); });
    $('lugar').append(g);
  }
  $('lugar').addEventListener('change', (e) => { if (e.target.value !== '') viajar(PUNTOS[+e.target.value]); e.target.blur(); });
  const explorar = () => { $('portada').hidden = true; $('barra').hidden = false; avisar('Arrastra para mirar. Toca el suelo para caminar.'); };
  $('entrar-2d').addEventListener('click', explorar);
  addEventListener('keydown', (e) => { if (e.code === 'KeyP') $('panel').hidden = !$('panel').hidden; });

  $('estado').textContent = await prepararVR(explorar);
  $('carga').hidden = true;
  $('acciones').hidden = false;

  // --- Bucle ---
  const reloj = new THREE.Timer(), pies = new THREE.Vector3();
  const med = { n: 0, t: 0, peor: 0 };
  renderer.setAnimationLoop((t) => {
    reloj.update(t);
    const crudo = reloj.getDelta(), dt = Math.min(crudo, 0.1);
    animarAmbiente(dt);
    const quien = renderer.xr.isPresenting ? loco : pantalla;
    quien.actualizar(dt);
    if (renderer.xr.isPresenting) camara.getWorldPosition(pies); else pies.copy(rig.position);
    mostrar(paso.zona(pies.x, pies.z, quien.piso, zona));
    renderer.info.reset();
    renderer.render(escena, camara);
    med.n++; med.t += crudo; med.peor = Math.max(med.peor, crudo);
    if (med.t > 0.5) {
      const r = renderer.info.render;
      const txt = [`${Math.round(med.n / med.t)} fps (peor ${(med.peor * 1000).toFixed(0)} ms)`,
        `${r.calls} draw calls`, `${Math.round(r.triangles / 1000)} mil triángulos`];
      if (!$('panel').hidden) $('panel').textContent = txt.join('\n');
      if (panelVR.visible) panelVR.escribir(txt);
      med.n = med.t = med.peor = 0;
    }
  });
  // Acceso para las pruebas automáticas (carpeta pruebas/).
  window.casa = { get zona() { return zona; }, zonas, renderer, escena, camara, rig, paso, cinta, loco, menu, pantalla, poner, viajar, adaptar, carteles, PUNTOS, THREE };
  document.documentElement.dataset.listo = '1';

  // --- Las demás zonas se descargan con la visita ya empezada ---
  for (const n of Object.keys(ZONAS).slice(1)) {
    try {
      const z = await cargarZona(renderer, ZONAS[n]);
      z.grupo.visible = false;
      // Las texturas se suben de una en una para no provocar un tirón al cambiar de zona.
      for (const t of z.texturas) { renderer.initTexture(t); await new Promise((ok) => setTimeout(ok, 60)); }
      await renderer.compileAsync(z.grupo, camara, escena);
      escena.add(z.grupo);
      zonas[n] = z;
      if (zonas.alta && zonas.exterior) prestar(zonas.alta, zonas.exterior);
      paso.agregar(n, z.paso);
      $(`lugar-${n}`).disabled = false;
      avisar(n === 'alta' ? 'La planta alta está lista: sube por la torre.' : 'El jardín está listo: ya puedes salir.');
      document.documentElement.dataset[n] = '1';
    } catch (e) { console.error(e); avisar(`No se pudo cargar una parte de la casa (${n}). El resto sigue disponible.`, 8000); }
  }
}

/** Comprueba el soporte de VR y conecta los botones. Devuelve el texto de estado. */
async function prepararVR(explorar) {
  let hay = false;
  try { hay = await navigator.xr?.isSessionSupported('immersive-vr'); } catch { /* marco sin permiso xr-spatial-tracking */ }
  if (!hay) return 'Vista en pantalla. Para VR, abre esta página en el navegador de las Quest 3.';
  const entrar = async () => {
    try {
      const s = await navigator.xr.requestSession('immersive-vr', {
        requiredFeatures: ['local-floor'], optionalFeatures: ['hand-tracking', 'bounded-floor'] });
      explorar();
      s.addEventListener('end', () => { rig.rotation.set(0, 0, 0); medir(); window.casa.viajar(PUNTOS[0]); });
      await renderer.xr.setSession(s);
      window.casa.loco.alEntrar = () => window.casa.viajar(PUNTOS[0]); // cuando ya se conoce la pose de la cabeza
      if (s.supportedFrameRates?.includes?.(HERCIOS)) s.updateTargetFrameRate(HERCIOS).catch(() => {});
    } catch (e) { avisar(`No se pudo entrar en VR: ${e.message}`, 0); }
  };
  for (const id of ['entrar-vr', 'b-vr']) { $(id).hidden = false; $(id).addEventListener('click', entrar); }
  return 'Gafas detectadas. Despeja unos 2 × 2 m a tu alrededor.';
}

/** Panel de rendimiento flotante para VR (oculto al empezar). */
function crearPanel() {
  const c = Object.assign(document.createElement('canvas'), { width: 420, height: 150 }), x = c.getContext('2d');
  const m = new THREE.Mesh(new THREE.PlaneGeometry(0.28, 0.1), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
  m.position.set(0, -0.22, -0.8); m.renderOrder = 50; m.visible = false;
  m.escribir = (l) => { x.fillStyle = '#000'; x.fillRect(0, 0, 420, 150); x.fillStyle = '#fff'; x.font = '32px monospace'; l.forEach((t, i) => x.fillText(t, 12, 42 + i * 42)); m.material.map.needsUpdate = true; };
  return m;
}

iniciar().catch((e) => { console.error(e); $('estado').textContent = `No se pudo cargar la casa: ${e.message}`; });
