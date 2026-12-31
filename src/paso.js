/**
 * Mapa de paso: rejilla de 5 cm calculada en Blender que dice dónde cabe una persona
 * y a qué altura está el suelo. Una celda puede tener varios suelos (escalera de caracol,
 * planta alta, observatorio): se elige siempre el más cercano a los pies.
 *
 * Ejes: Blender (x este, y norte, z arriba) -> three.js (x, y arriba, z = -norte).
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT
 */
const NADA = -32768;
const PELDANYO = 0.3; // m: mayor desnivel que se sube o baja de un paso

export class Paso {
  mapas = [];

  /** Añade el mapa de una zona. Donde dos zonas se solapan (torre y puertas) no pasa nada. */
  agregar(zona, { origen, celda, nx, ny, capas }) {
    this.mapas.push({ zona, origen, celda, nx, ny, capas: capas.map((t) => {
      const b = Uint8Array.from(atob(t), (c) => c.charCodeAt(0));
      return new Int16Array(b.buffer); // milímetros
    }) });
    this.celda = 0.05;
  }

  /** Altura del suelo en (x, z) más próxima a `y`, o null si no hay ninguna a menos de `tol`. */
  altura(x, z, y, tol = PELDANYO, zona = null) {
    let mejor = null, dm = tol;
    for (const m of this.mapas) {
      if (zona && m.zona !== zona) continue;
      const i = Math.round((x - m.origen[0]) / m.celda), j = Math.round((-z - m.origen[1]) / m.celda);
      if (i < 0 || j < 0 || i >= m.nx || j >= m.ny) continue;
      for (const c of m.capas) {
        const v = c[j * m.nx + i];
        if (v === NADA) continue;
        const d = Math.abs(v / 1000 - y);
        if (d <= dm) { dm = d; mejor = v / 1000; }
      }
    }
    return mejor;
  }

  /** Zona a la que pertenece un suelo. Se conserva la actual mientras también lo contenga. */
  zona(x, z, y, actual) {
    if (this.altura(x, z, y, PELDANYO, actual) !== null) return actual;
    return this.mapas.find((m) => this.altura(x, z, y, PELDANYO, m.zona) !== null)?.zona ?? actual;
  }

  /** ¿Se puede estar de pie en (x, z) con los pies a la altura y? */
  libre(x, z, y = 0) { return this.altura(x, z, y) !== null; }

  /** Avanza (dx, dz) deslizándose por las paredes y subiendo o bajando peldaños. Cambia p. */
  mover(p, dx, dz) {
    for (const [a, b] of [[dx, dz], [dx, 0], [0, dz]]) {
      if (!a && !b) continue;
      const h = this.altura(p.x + a, p.z + b, p.y);
      if (h !== null) { p.x += a; p.z += b; p.y = h; return true; }
    }
    return false;
  }

  /** Lugar libre más cercano a (x, y, z), o null si no hay ninguno a menos de `radio` metros. */
  cercana(x, z, radio = 0.6, y = 0, tol = PELDANYO) {
    const n = Math.ceil(radio / this.celda);
    let mejor = null, dm = radio;
    for (let a = -n; a <= n; a++) for (let b = -n; b <= n; b++) {
      const d = Math.hypot(a, b) * this.celda;
      if (d > dm) continue;
      const h = this.altura(x + a * this.celda, z + b * this.celda, y, tol);
      if (h !== null) { dm = d; mejor = { x: x + a * this.celda, y: h, z: z + b * this.celda }; }
    }
    return mejor;
  }
}
