/**
 * Ajustes generales del recorrido.
 * @author Alirio Jiménez Franco (diseño y dirección) · código asistido por Claude (Anthropic)
 * @license MIT
 */
/**
 * Zonas horneadas. Solo se dibuja una a la vez: la que contiene el suelo que se pisa.
 * En las puertas y en la torre los mapas se solapan y el cambio no se nota.
 * La primera se carga antes de empezar; las demás, con la visita ya en marcha.
 */
export const ZONAS = { baja: 'assets/baja/', alta: 'assets/alta/', exterior: 'assets/exterior/' };

/** Peso de cada mapa de luz y tinte de la luz natural. La luz es aditiva: basta sumar. */
export const AMBIENTES = {
  dia:       { natural: 2.0,   lamparas: 0.35, tinte: [1.0, 1.0, 1.0],    exposicion: 2.3 },
  atardecer: { natural: 0.45,  lamparas: 1.0,  tinte: [1.0, 0.78, 0.60],  exposicion: 2.0 },
  noche:     { natural: 0.012, lamparas: 1.0,  tinte: [0.55, 0.70, 1.0],  exposicion: 2.0 },
};

export const GIRO = Math.PI / 6;        // giro por pasos: 30°
export const VELOCIDAD = 1.3;           // m/s en avance suave (paso tranquilo)
export const ALTURA_OJOS_2D = 1.62;     // m, solo fuera de VR
export const HERCIOS = 72;              // frecuencia pedida a las gafas

/**
 * Puntos de vista del menú. Coordenadas de Blender (x este, y norte, z altura), en metros.
 * La página las convierte a three.js con (x, z, -y).
 */
const p = (nombre, zona, x, y, z, hx, hy) => ({ nombre, zona, pos: [x, y], z, mirar: [hx, hy] });
export const PUNTOS = [
  p('Salón', 'baja', 0.0, 1.35, 0, 1.6, 5.4),
  p('Kiva', 'baja', 0.2, 4.4, 0, 2.5, 6.2),
  p('Pabellón', 'baja', 0.0, 0.3, 0, 0.0, -4.0),
  p('Cocina', 'baja', -3.2, 3.9, 0, -6.0, 2.6),
  p('Dormitorio', 'baja', 4.7, 1.9, 0, 5.4, 5.0),
  p('Baño bajo', 'baja', 8.7, 1.2, 0, 8.2, 4.0),
  p('Lavandería', 'baja', -8.2, 2.6, 0, -9.6, 4.0),
  p('Garaje', 'baja', -11.2, 0.9, 0, -14.5, -1.5),
  p('Escalera', 'baja', -2.4, 7.6, 0, -1.0, 9.4),
  p('Suite', 'alta', 1.4, 4.9, 3.386, 5.2, 4.4),
  p('Baño alto', 'alta', -1.2, 3.8, 3.386, -4.2, 3.2),
  p('Niño', 'alta', -6.6, 4.3, 3.386, -9.0, 3.2),
  p('Balcón suite', 'alta', 3.6, 1.4, 3.4, 1.0, -6.0),
  p('Balcón niño', 'alta', -7.6, 1.3, 3.4, -9.0, -8.0),
  p('Observatorio', 'alta', -1.7, 7.7, 6.6, -1.2, 10.4),
  p('Piscina', 'exterior', 0.6, -15.2, -1.1, 0.0, -4.0),
  p('Quiosco', 'exterior', -11.4, -6.4, 0, -18.0, -11.5),
  p('Horno', 'exterior', -9.4, -12.6, 0, -12.4, -15.2),
  p('Huerta', 'exterior', -15.6, -20.6, -1.4, -20.0, -18.0),
  p('Estancia', 'exterior', 14.4, -7.6, -0.4, 18.5, -11.0),
  p('Patio este', 'exterior', 11.4, -2.4, 0, 12.8, 0.5),
];

/** Etiquetas de ingeniería: resultados del predimensionado V12/V13 (no son cálculo oficial). */
export const ETIQUETAS = [
  { pos: [0.0, 0.95, 2.45],  texto: ['Arco del salón', 'HEB 260 oculta · η 0,61'] },
  { pos: [-0.68, 4.0, 2.85], texto: ['Viga norte-sur', 'HEB 240 en forjado · η 0,63'] },
  { pos: [-0.6, 6.4, 2.45],  texto: ['Muro norte', 'Neumáticos + geomallas + corona'] },
  { pos: [2.1, 5.7, 2.05],   texto: ['Kiva', 'Humos: hogar → bancos → chimenea'] },
  { pos: [0.4, 6.1, 1.12],   texto: ['Banco caliente', 'Esquema · tiro por calcular'] },
  { pos: [1.0, 3.0, 0.75],   texto: ['Forjado', 'Rollizos Ø 28 cm cada 65 cm'] },
  { pos: [0.0, -4.4, 1.35],  texto: ['Franja de plantas', 'Tierra a 60 cm del suelo'] },
];

/** Recorrido de los humos por la kiva y los bancos (esquema de la V15, en metros). */
export const HUMERO = [
  [2.33, 6.03, 0.85], [1.98, 6.18, 0.30], [1.56, 6.18, 0.17], [0.78, 6.22, 0.17], [0.0, 6.24, 0.17], [-0.59, 6.23, 0.17],
  [-0.70, 6.36, 0.24], [-0.59, 6.49, 0.30], [0.0, 6.50, 0.30], [0.79, 6.48, 0.30], [1.58, 6.44, 0.30], [2.30, 6.38, 0.30],
  [3.04, 5.87, 0.30], [2.95, 5.27, 0.30], [2.85, 4.68, 0.30], [2.77, 4.32, 0.27], [2.64, 4.26, 0.20], [2.55, 4.40, 0.17],
  [2.63, 4.92, 0.17], [2.72, 5.51, 0.17], [2.60, 6.05, 0.35], [2.52, 6.20, 1.2], [2.50, 6.20, 2.95],
];
