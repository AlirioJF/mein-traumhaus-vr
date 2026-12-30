/**
 * Mapa de paso: rejilla de 5 cm calculada en Blender que dice dónde cabe una persona.
 * Sustituye a un motor de física: comprobar una colisión es leer una celda.
 *
 * Ejes: Blender (x este, y norte, z arriba) -> three.js (x, y arriba, z = -norte).
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
export class Paso {
  constructor({ origen, celda, nx, ny, filas }) {
    Object.assign(this, { origen, celda, nx, ny, filas });
  }

  /** ¿Se puede estar de pie en el punto (x, z) de three.js? */
  libre(x, z) {
    const i = Math.round((x - this.origen[0]) / this.celda);
    const j = Math.round((-z - this.origen[1]) / this.celda);
    return i >= 0 && j >= 0 && i < this.nx && j < this.ny && this.filas[j][i] === '1';
  }

  /** Avanza (dx, dz) deslizándose por las paredes en vez de quedarse pegado. */
  mover(p, dx, dz) {
    if (this.libre(p.x + dx, p.z + dz)) { p.x += dx; p.z += dz; return true; }
    if (this.libre(p.x + dx, p.z)) { p.x += dx; return true; }
    if (this.libre(p.x, p.z + dz)) { p.z += dz; return true; }
    return false;
  }

  /** Celda libre más cercana a (x, z), o null si no hay ninguna a menos de `radio` metros. */
  cercana(x, z, radio = 0.6) {
    const n = Math.ceil(radio / this.celda);
    let mejor = null, dm = radio;
    for (let a = -n; a <= n; a++) for (let b = -n; b <= n; b++) {
      const d = Math.hypot(a, b) * this.celda;
      if (d <= dm && this.libre(x + a * this.celda, z + b * this.celda)) {
        dm = d; mejor = { x: x + a * this.celda, z: z + b * this.celda };
      }
    }
    return mejor;
  }
}
