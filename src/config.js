/**
 * Ajustes generales del recorrido.
 * @author Alirio Jiménez Franco (diseño y dirección) · código asistido por Claude (Anthropic)
 * @license MIT
 */
export const ZONA = 'salon';
export const RUTA = `assets/${ZONA}/`;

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
 * Puntos de vista del menú. Coordenadas de Blender (x este, y norte), en metros.
 * La página las convierte a three.js con (x, 0, -y).
 */
export const PUNTOS = [
  { nombre: 'Entrada', pos: [0.0, 1.35], mirar: [1.6, 5.4] },
  { nombre: 'Sofá',    pos: [0.3, 4.6],  mirar: [2.5, 2.6] },
  { nombre: 'Kiva',    pos: [-0.3, 4.0], mirar: [2.1, 5.6] },
  { nombre: 'Torre',   pos: [-0.6, 3.4], mirar: [-2.0, 7.0] },
];

/** Etiquetas de ingeniería: resultados del predimensionado V12/V13 (no son cálculo oficial). */
export const ETIQUETAS = [
  { pos: [0.0, 0.95, 2.45],  texto: ['Arco del salón', 'HEB 260 oculta · η 0,61'] },
  { pos: [-0.68, 4.0, 2.85], texto: ['Viga norte-sur', 'HEB 240 en forjado · η 0,63'] },
  { pos: [0.3, 6.6, 1.95],   texto: ['Muro norte', 'Neumáticos + geomallas + corona'] },
  { pos: [2.1, 5.6, 1.95],   texto: ['Kiva', 'Masa térmica de adobe'] },
  { pos: [1.0, 3.0, 0.75],   texto: ['Forjado', 'Rollizos Ø 28 cm cada 65 cm'] },
];
