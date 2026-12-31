/**
 * Paso 4 · Comprime la zona para las gafas.
 *   PNG -> KTX2 (la GPU la usa comprimida: ~8 veces menos memoria que PNG o JPG)
 *   GLB -> cuantizado + Meshopt
 * Uso: node herramientas/empaquetar.mjs trabajo/baja_intermedio assets/baja
 *
 * @author Alirio Jiménez Franco · código asistido por Claude (Anthropic)
 * @license MIT
 */
import { copyFile, mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import sharp from 'sharp';
import { encodeToKTX2 } from 'ktx2-encoder';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { meshopt, reorder } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';

const [origen, destino, filtro = ''] = process.argv.slice(2); // filtro opcional: solo texturas que lo contengan
if (!destino) throw new Error('Uso: empaquetar.mjs <intermedio> <destino>');
await mkdir(destino, { recursive: true });
const man = JSON.parse(await readFile(join(origen, 'zona.json'), 'utf8'));

/** El codificador admite ~12 Mpx por imagen: 4096 x 4096 se reduce a 3456 x 3456 (múltiplo de 4). */
const MAX = 3456;
const imageDecoder = async (b) => {
  const { data, info } = await sharp(b).resize(MAX, MAX, { fit: 'inside', withoutEnlargement: true, kernel: 'lanczos3' }).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  return { data: new Uint8Array(data), width: info.width, height: info.height };
};
for (const n of man.archivos.filter((a) => a.endsWith('.ktx2') && a.includes(filtro))) {
  const color = n.includes('albedo');
  // Lo que nunca se ve de cerca: ETC1S, muy pequeño. El resto: UASTC, sin bloques ni bandas.
  const uastc = !/^(vecinos|cubierta)_albedo/.test(n);
  // En el césped y el paisaje, casi lisos, la compresión con pérdida dibuja cuadros visibles.
  const rdo = !/^(terreno_albedo|panorama)/.test(n);
  const png = await readFile(join(origen, n.replace('.ktx2', '.png')));
  const ktx = await encodeToKTX2(new Uint8Array(png), {
    isUASTC: uastc, generateMipmap: true, isPerceptual: color, isSetKTX2SRGBTransferFunc: color,
    qualityLevel: 235, compressionLevel: 2, uastcLDRQualityLevel: 1, needSupercompression: true,
    enableRDO: uastc && rdo, rdoQualityLevel: 0.45, imageDecoder,
  });
  await writeFile(join(destino, n), ktx);
  console.log(n, (ktx.length / 1e6).toFixed(2), 'MB');
}

await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
const doc = await io.read(join(origen, 'zona.glb'));
// 16 bits en una escena de ~18 m = 0,3 mm de precisión.
await doc.transform(reorder({ encoder: MeshoptEncoder }),
  meshopt({ encoder: MeshoptEncoder, level: 'medium', quantizePosition: 16, quantizeTexcoord: 16, quantizationVolume: 'scene' }));
await io.write(join(destino, 'zona.glb'), doc);
await copyFile(join(origen, 'agx.lut'), join(destino, 'agx.lut'));
let total = 0;
for (const a of man.archivos) total += (await stat(join(destino, a))).size;
man.bytes = total;
await writeFile(join(destino, 'zona.json'), JSON.stringify(man));
console.log('TOTAL', (total / 1e6).toFixed(1), 'MB');
