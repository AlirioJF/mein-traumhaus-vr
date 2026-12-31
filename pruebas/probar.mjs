/**
 * Prueba automática con un emulador de Quest 3 (IWER) en Chrome sin pantalla.
 * Comprueba: carga, entrada en VR, los dos ojos, escala, teletransporte, colisión y presupuesto.
 * No sustituye a las gafas: los fps reales y la comodidad solo se ven en el visor.
 *
 * Uso: npm run probar      (variable CHROME = ruta de Chrome si no es la habitual)
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
import { createServer } from 'node:http';
import { mkdir, readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { chromium } from 'playwright-core';

const RAIZ = new URL('..', import.meta.url).pathname;
const CAPT = join(RAIZ, 'trabajo/capturas');
await mkdir(CAPT, { recursive: true });
const TIPOS = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm' };
const srv = createServer(async (q, r) => {
  try {
    const p = normalize(decodeURIComponent(new URL(q.url, 'http://x').pathname));
    const f = join(RAIZ, p === '/' ? 'index.html' : p);
    const d = await readFile(f);
    r.writeHead(200, { 'content-type': TIPOS[extname(f)] ?? 'application/octet-stream' }).end(d);
  } catch { r.writeHead(404).end(); }
}).listen(0);
const url = `http://localhost:${srv.address().port}/`;

const fallos = [];
const comprobar = (n, ok, extra = '') => { console.log(ok ? 'OK   ' : 'FALLO', n, extra); if (!ok) fallos.push(n); };
const nav = await chromium.launch({ executablePath: process.env.CHROME ?? '/usr/bin/google-chrome',
  args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const abrir = async (vista, vr) => {
  const ctx = await nav.newContext({ viewport: vista });
  const pg = await ctx.newPage();
  pg.setDefaultTimeout(300000); // el dibujado por software es lento
  pg.on('console', (m) => ['error', 'warning'].includes(m.type()) && !m.text().includes('GPU stall') && console.log('  consola:', m.text().slice(0, 300)));
  pg.on('pageerror', (e) => { console.log('  error:', e.message); fallos.push('error de página'); });
  if (vr) {
    await pg.addInitScript({ path: join(RAIZ, 'node_modules/iwer/build/iwer.min.js') });
    await pg.addInitScript(() => {
      const I = globalThis.IWER ?? globalThis.iwer;
      const d = new I.XRDevice(I.metaQuest3);
      d.installRuntime({ forceInstall: true }); d.stereoEnabled = true;
      d.position.set(0.25, 1.65, 0.15); // la persona no está en el centro del área: caso real
      globalThis.gafas = d;
    });
  }
  await pg.goto(url);
  await pg.waitForFunction(() => document.documentElement.dataset.listo === '1', null, { timeout: 240000 });
  return pg;
};

const solo = process.argv[2]; // «pantalla» o «vr»; sin argumento, las dos

// --- 1. Pantalla: PC y móvil ---
if (solo !== 'vr') {
  const pg = await abrir({ width: 640, height: 360 });
  await pg.evaluate(() => casa.renderer.setAnimationLoop(null)); // sin GPU cada fotograma tarda segundos: se dibuja a mano
  await pg.evaluate((s) => document.querySelector(s).click(), '#entrar-2d');
  for (const [i, amb] of [[0, 'dia'], [1, 'dia'], [2, 'dia'], [3, 'dia'], [0, 'atardecer'], [1, 'noche']]) {
    await pg.evaluate(([i, a]) => { casa.poner(a, true); casa.viajar(casa.PUNTOS[i]); casa.pantalla.actualizar(1); casa.rig.updateMatrixWorld(true); casa.renderer.info.reset(); casa.renderer.render(casa.escena, casa.camara); }, [i, amb]);
    await pg.screenshot({ path: join(CAPT, `pc_${i}_${amb}.png`) });
  }
  const r = await pg.evaluate(() => {
    const { cinta, THREE, paso, rig, pantalla } = casa;
    // Escala: ancho libre entre las jambas de la puerta de la torre a 1 m de altura.
    const rayo = new THREE.Raycaster();
    const tiro = (o, d) => { rayo.set(new THREE.Vector3(...o), new THREE.Vector3(...d)); return rayo.intersectObjects(cinta.solidos, false)[0]; };
    const techo = tiro([0, 1, -3.4], [0, 1, 0]), piso = tiro([-0.3, 1, -4.0], [0, -1, 0]);
    // Colisión: caminar 20 s contra la pared no debe sacar a nadie de la sala.
    pantalla.irA(0, -3.8); pantalla.teclas.add('KeyW');
    let siempre = true;
    for (let g = 0; g < 12; g++) { pantalla.giro = g * 0.53; for (let k = 0; k < 120; k++) { pantalla.actualizar(1 / 60); siempre &&= paso.libre(rig.position.x, rig.position.z, pantalla.piso); } }
    pantalla.teclas.clear();
    return { techo: techo?.point.y, piso: piso?.point.y, siempre, llam: casa.renderer.info.render.calls, tri: casa.renderer.info.render.triangles };
  });
  comprobar('altura del techo (modelo: 3,00 m)', Math.abs(r.techo - r.piso - 3.0) < 0.06, `${(r.techo - r.piso).toFixed(3)} m`);
  comprobar('colisión con paredes', r.siempre);
  comprobar('un ojo: draw calls < 100', r.llam < 100, r.llam);
  // --- Escalera: subir andando desde la planta baja hasta el observatorio y volver ---
  await pg.waitForFunction(() => document.documentElement.dataset.alta === '1' && document.documentElement.dataset.exterior === '1', null, { timeout: 400000, polling: 1000 });
  const e = await pg.evaluate(() => {
    const { paso, pantalla } = casa, cx = -2.04, cz = -8.79, rad = Math.PI / 180;
    const andar = (y0, a0, a1) => {
      const p = { x: cx + Math.cos(a0 * rad), y: y0, z: cz - Math.sin(a0 * rad) };
      let quieto = 0;
      for (let k = 1, n = Math.ceil(Math.abs(a1 - a0)); k <= n; k++) {
        const a = (a0 + ((a1 - a0) * k) / n) * rad;
        if (!paso.mover(p, cx + Math.cos(a) - p.x, cz - Math.sin(a) - p.z)) quieto++;
      }
      return [p.y, quieto];
    };
    const r = { sube1: andar(0, -75, 270), sube2: andar(3.386, -75, 262), baja: andar(3.386, 262, -75) };
    const v = (n) => { casa.viajar(casa.PUNTOS.find((p) => p.nombre === n)); return [n, pantalla.piso, casa.zona]; };
    r.viajes = casa.PUNTOS.map((p) => v(p.nombre));
    // Salir y entrar andando: de un punto a otro por el camino más corto de la rejilla.
    const ruta = (a, b) => {
      const g = 0.1, k = (n) => `${n[0]},${n[1]},${Math.round(n[2] * 5)}`, S = [Math.round(a[0] / g), Math.round(-a[1] / g), a[2]];
      const cola = [S], de = new Map([[k(S), null]]); let i = 0, z = 'baja', cambios = [];
      while (i < cola.length && i < 400000) {
        const n = cola[i++];
        if (Math.hypot(n[0] * g - b[0], n[1] * g + b[1]) < 0.3 && Math.abs(n[2] - b[2]) < 0.5) {
          const L = []; for (let q = n; q; q = de.get(k(q))) L.push(q);
          for (const q of L.reverse()) { const y = paso.zona(q[0] * g, q[1] * g, q[2], z); if (y !== z) { z = y; cambios.push(y); } }
          return { metros: Math.round(L.length * g), cambios };
        }
        for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const h = paso.altura((n[0] + x) * g, (n[1] + y) * g, n[2]);
          if (h === null) continue;
          const q = [n[0] + x, n[1] + y, h];
          if (!de.has(k(q))) { de.set(k(q), n); cola.push(q); }
        }
      }
      return null;
    };
    const en = (n) => { const p = casa.PUNTOS.find((q) => q.nombre === n), c = paso.cercana(p.pos[0], -p.pos[1], 1.5, p.z); return [c.x, -c.z, c.y]; };
    r.rutas = [['Salón', 'Patio este'], ['Salón', 'Quiosco'], ['Salón', 'Garaje'], ['Salón', 'Cocina'], ['Salón', 'Baño bajo'], ['Salón', 'Dormitorio'], ['Salón', 'Observatorio'],
      ['Salón', 'Balcón suite'], ['Salón', 'Balcón niño'], ['Salón', 'Huerta'], ['Salón', 'Estancia'], ['Salón', 'Horno']].map(([a, b]) => [b, ruta(en(a), en(b))]);
    return r;
  });
  const puntos = await pg.evaluate(() => Object.fromEntries(casa.PUNTOS.map((p) => [p.nombre, p.zona])));
  comprobar('escalera: de la planta baja a la alta', Math.abs(e.sube1[0] - 3.386) < 0.03, e.sube1.join(' · '));
  comprobar('escalera: de la planta alta al observatorio', Math.abs(e.sube2[0] - 6.6) < 0.03, e.sube2.join(' · '));
  comprobar('escalera: de vuelta a la planta baja', Math.abs(e.baja[0]) < 0.05, e.baja.join(' · '));
  comprobar('todos los puntos del menú', e.viajes.every(([n, , z]) => z === puntos[n]), e.viajes.map((v) => `${v[0]} ${v[1].toFixed(2)}`).join(', '));
  for (const [n, r] of e.rutas) comprobar(`se llega andando del salón a: ${n}`, !!r, r ? `${r.metros} m, zonas ${['baja', ...r.cambios].join(' > ')}` : 'NO');
  const t = await pg.evaluate(() => casa.PUNTOS.map((p) => {
    casa.viajar(p); casa.pantalla.actualizar(1); casa.rig.updateMatrixWorld(true); casa.renderer.info.reset(); casa.renderer.render(casa.escena, casa.camara);
    return [p.nombre, casa.renderer.info.render.calls, casa.renderer.info.render.triangles];
  }));
  const peor = t.sort((a, b) => b[2] - a[2])[0];
  comprobar('un ojo, el peor punto: triángulos < 750 mil', peor[2] < 7.5e5, peor.join(' · '));
  await pg.context().close();
  const m = await abrir({ width: 195, height: 422 });
  await m.screenshot({ path: join(CAPT, 'movil_portada.png') });
  await m.evaluate((s) => document.querySelector(s).click(), '#entrar-2d'); await m.evaluate((s) => document.querySelector(s).click(), '#b-datos'); await m.waitForTimeout(1500);
  await m.screenshot({ path: join(CAPT, 'movil.png') });
  await m.context().close();
}

// --- 2. VR emulada ---
if (solo !== 'pantalla') {
  const pg = await abrir({ width: 480, height: 240 }, true);
  // Se espera por fotogramas dibujados, no por segundos: sin GPU cada uno puede tardar un segundo.
  const cuadros = (n) => pg.evaluate((n) => new Promise((ok) => {
    const f = casa.renderer.info.render.frame + n;
    const t = setInterval(() => { if (casa.renderer.info.render.frame >= f) { clearInterval(t); ok(); } }, 30);
  }), n);
  comprobar('botón de VR visible', await pg.isVisible('#entrar-vr'));
  await pg.evaluate((s) => document.querySelector(s).click(), '#entrar-vr');
  await pg.waitForFunction(() => casa.renderer.xr.isPresenting && !casa.loco.alEntrar, null, { timeout: 300000 });
  await cuadros(4);
  const cabeza = () => pg.evaluate(() => { const v = new casa.THREE.Vector3(); casa.camara.getWorldPosition(v); return v.toArray(); });
  const c0 = await cabeza();
  comprobar('altura real de la cabeza (1,65 m)', Math.abs(c0[1] - 1.65) < 0.02, c0.map((x) => x.toFixed(2)).join(' '));
  await pg.screenshot({ path: join(CAPT, 'vr_dos_ojos.png') });
  const r = await pg.evaluate(() => ({ c: casa.renderer.info.render.calls, t: casa.renderer.info.render.triangles }));
  comprobar('dos ojos: draw calls < 200', r.c < 200, r.c);
  comprobar('dos ojos: triángulos < 1,5 millones', r.t < 1.5e6, r.t);
  // Teletransporte: apuntar al suelo con el mando derecho, pulsar y soltar el gatillo.
  // Primero al sofá (debe negarse) y después al suelo libre, a la izquierda.
  await pg.evaluate(() => { const m = gafas.controllers.right, q = new casa.THREE.Quaternion().setFromEuler(new casa.THREE.Euler(-0.52, 0, 0, 'YXZ'));
    m.position.set(0.45, 1.3, -0.1); m.quaternion.set(...q.toArray()); });
  await cuadros(4);
  await pg.evaluate(() => gafas.controllers.right.updateButtonValue('trigger', 1)); await cuadros(4);
  comprobar('no deja aterrizar sobre los muebles', await pg.evaluate(() => casa.loco.destino === null));
  await pg.evaluate(() => gafas.controllers.right.updateButtonValue('trigger', 0)); await cuadros(4);
  await pg.evaluate(() => { const m = gafas.controllers.right, q = new casa.THREE.Quaternion().setFromEuler(new casa.THREE.Euler(-0.45, 0.55, 0, 'YXZ'));
    m.position.set(0.45, 1.3, -0.1); m.quaternion.set(...q.toArray()); });
  await cuadros(4);
  await pg.evaluate(() => gafas.controllers.right.updateButtonValue('trigger', 1)); await cuadros(4);
  await pg.screenshot({ path: join(CAPT, 'vr_arco.png') });
  await pg.evaluate(() => gafas.controllers.right.updateButtonValue('trigger', 0)); await cuadros(4);
  const c1 = await cabeza();
  const d = Math.hypot(c1[0] - c0[0], c1[2] - c0[2]);
  comprobar('teletransporte', d > 0.4 && Math.abs(c1[1] - c0[1]) < 0.06, `${d.toFixed(2)} m`);
  comprobar('destino transitable', await pg.evaluate(([x, , z]) => !!casa.paso.cercana(x, z, 0.08), c1));
  // Giro por pasos: la cabeza no debe desplazarse.
  const ang = () => pg.evaluate(() => casa.rig.rotation.y);
  const a0 = await ang();
  await pg.evaluate(() => gafas.controllers.right.updateAxes('thumbstick', 1, 0)); await cuadros(4);
  await pg.evaluate(() => gafas.controllers.right.updateAxes('thumbstick', 0, 0)); await cuadros(4);
  const a1 = await ang(), c2 = await cabeza();
  comprobar('giro de 30° a la derecha, una sola vez', Math.abs(a1 - a0 + Math.PI / 6) < 1e-3, `${((a1 - a0) * 57.3).toFixed(1)}°`);
  comprobar('el giro no desplaza la cabeza', Math.hypot(c2[0] - c1[0], c2[2] - c1[2]) < 0.01);
  // Cinta: la mira debe verse antes de pulsar y la línea debe llegar a la superficie.
  await pg.evaluate(() => { casa.cinta.alternar(); const m = gafas.controllers.right; m.position.set(0.2, 1.4, -0.3); m.quaternion.set(0, 0, 0, 1); });
  await cuadros(6);
  const mira = await pg.evaluate(() => { const g = casa.loco.mandos.find((m) => m.lado === 'right');
    return { v: casa.cinta.mira.visible, l: g.linea.scale.z, h: casa.cinta.impacto?.distance }; });
  comprobar('cinta: mira visible sin pulsar', mira.v);
  comprobar('cinta: la línea llega a la superficie', Math.abs(mira.l - mira.h) < 0.02, `${mira.l.toFixed(2)} m`);
  await pg.screenshot({ path: join(CAPT, 'vr_mira.png') });
  await pg.evaluate(() => gafas.controllers.right.updateButtonValue('trigger', 1)); await cuadros(4);
  await pg.evaluate(() => { gafas.controllers.right.updateButtonValue('trigger', 0); gafas.controllers.right.quaternion.set(-0.12, 0.17, 0, 0.978); }); await cuadros(6);
  comprobar('cinta: distancia en vivo tras el primer punto', await pg.evaluate(() => casa.cinta.lectura.visible), await pg.evaluate(() => casa.cinta.lectura.texto));
  await pg.screenshot({ path: join(CAPT, 'vr_mira2.png') });
  await pg.evaluate(() => casa.cinta.alternar());
  // Menú de la muñeca.
  await pg.evaluate(() => { const m = gafas.controllers.left; m.position.set(0.1, 1.35, -0.3); m.quaternion.set(0, 0, 0, 1); });
  await cuadros(4);
  await pg.screenshot({ path: join(CAPT, 'vr_menu.png') });
  await pg.context().close();
}
await nav.close(); srv.close();
console.log(fallos.length ? `\n${fallos.length} fallo(s): ${fallos.join(', ')}` : '\nTodo correcto');
process.exit(fallos.length ? 1 : 0);
