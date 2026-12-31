# -*- coding: utf-8 -*-
"""Paso 3 · Pasa la zona horneada a archivos intermedios (GLB sin comprimir + PNG + LUT).

Autor: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

  * Elimina el ruido del horneado con Open Image Denoise (`pip install oidn`, opcional).
  * Codifica la luz como sqrt(L / escala): 8 bits bastan sin bandas en las sombras.
  * Copia el tono AgX de Blender a una tabla 3D de 33 x 33 x 33.
  * Renderiza el paisaje exterior como panorama de 360°.
La compresión final (KTX2 + Meshopt) la hace herramientas/empaquetar.mjs.

Uso: blender -b trabajo/baja_luz.blend -P blender/03_exportar.py -- config/baja.json trabajo
"""
import json
import math
import os
import shutil
import struct
import sys

import bpy
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import argumentos, configurar_cycles, emision, principled  # noqa: E402

CFG, TRABAJO, EXTRA = argumentos()
if EXTRA and EXTRA[0].endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=EXTRA[0])
ESC, ZONA = bpy.context.scene, CFG["zona"]
SAL = os.path.join(TRABAJO, ZONA + "_intermedio")
os.makedirs(SAL, exist_ok=True)


# ---------------------------------------------------------------------------
# Imágenes
# ---------------------------------------------------------------------------
def leer(ruta):
    """EXR lineal -> matriz (alto, ancho, 4) con la fila 0 abajo, como en Blender."""
    im = bpy.data.images.load(ruta)
    im.colorspace_settings.name = "Non-Color"
    a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(im.size[1], im.size[0], 4)
    bpy.data.images.remove(im)
    return a


def guardar_png(a, nombre):
    """Guarda valores 0..1 ya codificados (sin gestión de color)."""
    h, w = a.shape[:2]
    if a.shape[2] == 3:
        a = np.dstack([a, np.ones((h, w), np.float32)])
    im = bpy.data.images.new("png", w, h, alpha=True, is_data=True)
    im.pixels.foreach_set(np.clip(a, 0, 1).astype(np.float32).ravel())
    im.filepath_raw, im.file_format = os.path.join(SAL, nombre + ".png"), "PNG"
    im.save()
    bpy.data.images.remove(im)


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-9), 1 / 2.4) - .055)


def rellenar(a, pasos=5):
    """Extiende el color a los huecos entre islas, para que los mipmaps no se manchen."""
    rgb, m = a[..., :3].copy(), (a[..., 3] > .5).astype(np.float32)
    pir = [(rgb * m[..., None], m)]
    while min(pir[-1][1].shape) > 4:
        c, k = pir[-1]
        f = lambda z: (z[::2, ::2] + z[1::2, ::2] + z[::2, 1::2] + z[1::2, 1::2]) / 4  # noqa: E731
        pir.append((f(c), f(k)))
    c = pir[-1][0] / np.maximum(pir[-1][1], 1e-6)[..., None]
    for col, k in reversed(pir[:-1]):
        sube = c.repeat(2, 0).repeat(2, 1)
        c = np.where((k > 1e-4)[..., None], col / np.maximum(k, 1e-4)[..., None], sube)
    return c.astype(np.float32)


try:
    import oidn
except (ImportError, OSError) as err:
    oidn = None
    print("AVISO: sin Open Image Denoise, el mapa de luz puede tener grano:", err)


def limpiar(rgb):
    """Quita el ruido de un mapa de luz HDR."""
    if oidn is None:
        return rgb
    ent, sal = np.ascontiguousarray(rgb, np.float32), np.zeros_like(rgb, np.float32)
    dev = oidn.NewDevice()
    oidn.CommitDevice(dev)
    f = oidn.NewFilter(dev, "RTLightmap")
    oidn.SetSharedFilterImage(f, "color", ent, oidn.FORMAT_FLOAT3, ent.shape[1], ent.shape[0])
    oidn.SetSharedFilterImage(f, "output", sal, oidn.FORMAT_FLOAT3, ent.shape[1], ent.shape[0])
    oidn.CommitFilter(f)
    oidn.ExecuteFilter(f)
    e = oidn.GetDeviceError(dev)
    if e[0] if isinstance(e, tuple) else e:
        print("AVISO OIDN", e)
    oidn.ReleaseFilter(f)
    oidn.ReleaseDevice(dev)
    return sal if sal.any() else rgb


def reparar_caras(o, mapas, radio=.5):
    """Aclara los triángulos que salieron negros por tener la normal hacia dentro.

    Algunas piezas vienen de operaciones booleanas y mezclan caras del derecho y del revés: las del
    revés se hornean mirando al interior del muro y quedan sin ninguna luz. Reciben la de las caras
    iluminadas más próximas y de orientación parecida; si no hay, se quedan como están.
    """
    m = o.data
    m.calc_loop_triangles()
    n = len(m.loop_triangles)
    lt = np.empty(n * 3, np.int32)
    m.loop_triangles.foreach_get("loops", lt)
    lv = np.empty(len(m.loops), np.int32)
    m.loops.foreach_get("vertex_index", lv)
    co = matriz(m.vertices, "co", len(m.vertices), 3)[lv[lt]].reshape(-1, 3, 3)
    uv = matriz(m.uv_layers["UV_ATLAS"].uv, "vector", len(m.loops), 2)[lt].reshape(-1, 3, 2)
    nor = np.cross(co[:, 1] - co[:, 0], co[:, 2] - co[:, 0])
    nor /= np.maximum(np.linalg.norm(nor, axis=1), 1e-12)[:, None]
    cen, h, w = co.mean(1), *mapas[0].shape[:2]
    pes = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]], np.float32)
    pes /= pes.sum(1)[:, None]
    q = np.einsum("kv,tvc->tkc", pes, uv)  # cuatro muestras por triángulo
    fi, ci = np.clip((q[..., 1] * h).astype(int), 0, h - 1), np.clip((q[..., 0] * w).astype(int), 0, w - 1)
    luz = [a[fi, ci].mean(1) for a in mapas]
    negra = (luz[0].max(1) < 2e-3) & (luz[1].max(1) < 2e-2)
    clara = np.flatnonzero(luz[0].max(1) > 2e-2)
    if not negra.any() or not len(clara):
        return
    d, v = cKDTree(cen[clara]).query(cen[negra], k=32, distance_upper_bound=radio)
    ok = np.isfinite(d)
    v = clara[np.where(ok, v, 0)]
    peso = np.where(ok, np.abs(np.einsum("tkc,tc->tk", nor[v], nor[negra])) > (.8 if radio < 1 else 0 if o.name == "VR_terreno" else .6), 0) / (d + .02)
    peso = np.nan_to_num(peso, posinf=0)
    suma, caras = peso.sum(1), np.flatnonzero(negra)
    # Dentro de casa una vecina suelta puede engañar: se piden tres.
    sirve = (peso > 0).sum(1) >= (3 if radio < 1 else 1)
    mapa = Image.new("I", (w, h), 0)
    lapiz = ImageDraw.Draw(mapa)
    for k in np.flatnonzero(sirve):
        pts = [(float(x * w - .5), float(y * h - .5)) for x, y in uv[caras[k]]]
        lapiz.polygon(pts, fill=int(k) + 1, outline=int(k) + 1)
    mapa = np.asarray(mapa)
    donde = mapa > 0
    for a, l in zip(mapas, luz):
        nueva = np.einsum("tk,tkc->tc", peso, l[v]) / np.maximum(suma, 1e-9)[:, None]
        # Solo texeles sin luz, para no tocar a las caras vecinas del atlas.
        aqui = donde & (a.max(-1) < 2e-2)
        a[aqui] = nueva[mapa[aqui] - 1]
    area = np.linalg.norm(np.cross(co[:, 1] - co[:, 0], co[:, 2] - co[:, 0]), axis=1) / 2
    print("REPARADAS %s: %d caras, %.1f m2" % (o.name, sirve.sum(), area[caras[sirve]].sum()), flush=True)


def tapar_manchas(mapas, maximo=2500):
    """Rellena las manchas negras pequeñas dentro de una superficie iluminada.

    Aparecen donde dos piezas del modelo comparten el mismo plano: el rayo sale de dentro de la otra.
    """
    n = mapas[0].max(-1)
    m, k = ndimage.label((n < 6e-3) & (mapas[1].max(-1) < 3e-2))
    if not k:
        return
    borde = ndimage.grey_dilation(m, 5) * (m == 0)          # texeles claros que tocan cada mancha
    tam = np.bincount(m.ravel(), minlength=k + 1)
    claro = np.bincount(borde.ravel(), n.ravel(), minlength=k + 1) / np.maximum(np.bincount(borde.ravel(), minlength=k + 1), 1)
    vale = (tam < maximo) & (claro > 2e-2)
    vale[0] = False
    hueco = ndimage.binary_dilation(vale[m], iterations=2)   # el borde de la mancha también está oscurecido
    for a in mapas:
        a[hueco] = rellenar(np.dstack([a, ~hueco]))[hueco]
    print("MANCHAS", int(vale.sum()), "tapadas", flush=True)


def penumbra(rgb):
    """Luz de relleno para lo que quedó sin hornear: la mitad de la mediana de lo iluminado."""
    v = rgb.mean(-1)[::4, ::4]
    v = v[v > 2e-3]
    return round(float(np.median(v)) * .5, 5) if len(v) else 0.0


def codificar_luz(rgb, mascara):
    # Tope de 6: junto a una bombilla la luz llega a 50 y ya se ve blanca; reservar rango
    # para ella dejaría bandas en las zonas en penumbra.
    esc = float(np.clip(np.percentile(rgb[mascara].max(-1), 99.7), .05, 6.0))
    return np.sqrt(np.clip(rgb / esc, 0, 1)), round(esc, 5)


# ---------------------------------------------------------------------------
# GLB mínimo: solo lo que la página necesita
# ---------------------------------------------------------------------------
class GLB:
    def __init__(self):
        self.bin, self.vistas, self.acc, self.mallas, self.nodos = bytearray(), [], [], [], []

    def _acc(self, a, tipo, comp, destino, limites=False):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.vistas.append({"buffer": 0, "byteOffset": len(self.bin), "byteLength": a.nbytes, "target": destino})
        self.bin.extend(a.tobytes())
        d = {"bufferView": len(self.vistas) - 1, "componentType": comp, "count": len(a), "type": tipo}
        if limites:
            d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
        self.acc.append(d)
        return len(self.acc) - 1

    def malla(self, nombre, atributos, indices):
        at = {k: self._acc(v.astype(np.float32), {2: "VEC2", 3: "VEC3"}[v.shape[1]], 5126, 34962, k == "POSITION")
              for k, v in atributos.items()}
        self.mallas.append({"name": nombre, "primitives": [
            {"attributes": at, "indices": self._acc(indices.astype(np.uint32), "SCALAR", 5125, 34963)}]})
        self.nodos.append({"name": nombre, "mesh": len(self.mallas) - 1})

    def escribir(self, ruta):
        j = json.dumps({"asset": {"version": "2.0", "generator": "mein-traumhaus-vr",
                                  "copyright": "Diseño (c) 2026 Alirio Jiménez Franco"},
                        "scene": 0, "scenes": [{"nodes": list(range(len(self.nodos)))}], "nodes": self.nodos,
                        "meshes": self.mallas, "accessors": self.acc, "bufferViews": self.vistas,
                        "buffers": [{"byteLength": len(self.bin)}]}, ensure_ascii=False).encode()
        j += b" " * (-len(j) % 4)
        b = bytes(self.bin) + b"\0" * (-len(self.bin) % 4)
        with open(ruta, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(b)))
            f.write(struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + b)


def matriz(col, attr, n, k):
    a = np.empty(n * k, np.float32)
    col.foreach_get(attr, a)
    return a.reshape(n, k)


def triangulos(o, uv=None, normales=False, por_vertice=()):
    """Devuelve atributos sin repetir vértices idénticos. Ejes: (x, y, z) -> (x, z, -y)."""
    m = o.data
    m.calc_loop_triangles()
    lt = np.empty(len(m.loop_triangles) * 3, np.int32)
    m.loop_triangles.foreach_get("loops", lt)
    lv = np.empty(len(m.loops), np.int32)
    m.loops.foreach_get("vertex_index", lv)
    co = matriz(m.vertices, "co", len(m.vertices), 3)
    v = lv[lt]
    d = {"POSITION": co[v][:, [0, 2, 1]] * (1, 1, -1)}
    if normales:
        d["NORMAL"] = matriz(m.corner_normals, "vector", len(m.loops), 3)[lt][:, [0, 2, 1]] * (1, 1, -1)
    if uv:
        t = matriz(m.uv_layers[uv].uv, "vector", len(m.loops), 2)[lt]
        d["TEXCOORD_0"] = np.column_stack([t[:, 0], 1 - t[:, 1]])  # glTF: origen arriba
    for nombre, dat in por_vertice:
        d[nombre] = dat[v] if len(dat) == len(m.vertices) else dat[lt]
    junto = np.ascontiguousarray(np.hstack([np.round(x, 5) for x in d.values()]).astype(np.float32))
    _, prim, inv = np.unique(junto.view(np.dtype((np.void, junto.shape[1] * 4))).ravel(), return_index=True, return_inverse=True)
    return {k: x[prim] for k, x in d.items()}, inv.ravel()


def aclarar(d, idx, maximo):
    """Reduce las plantas a `maximo` triángulos: quita hojas al azar y agranda las que quedan."""
    I = idx.reshape(-1, 3)
    if len(I) <= maximo:
        return d, idx
    P = d["POSITION"]
    _, w = np.unique(np.round(P, 4), axis=0, return_inverse=True)
    w = w.ravel()
    t = w[I]
    k, comp = connected_components(coo_matrix((np.ones(2 * len(t)), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])),
                                              shape=(w.max() + 1,) * 2), directed=False)
    cv, ct = comp[w], comp[t[:, 0]]
    n = np.bincount(ct, minlength=k)
    fijo = n >= 200                                     # troncos y piezas grandes
    q = (maximo - n[fijo].sum()) / max(1, n[~fijo].sum())
    queda = fijo | (np.random.default_rng(16).random(k) < q)
    m = np.bincount(cv, minlength=k)
    cen = np.stack([np.bincount(cv, P[:, i], minlength=k) for i in range(3)], 1) / np.maximum(m, 1)[:, None]
    e = np.where(fijo, 1, min(1.45, q ** -.5 * .85))[cv][:, None]
    d = dict(d, POSITION=(cen[cv] + (P - cen[cv]) * e).astype(np.float32))
    I = I[queda[ct]]
    usados, I = np.unique(I, return_inverse=True)
    print("PLANTAS de %d a %d triángulos" % (len(t), len(I.ravel()) // 3), flush=True)
    return {a: x[usados] for a, x in d.items()}, I.ravel()


def color_medio(entrada, nivel=0):
    """Color representativo de una entrada: si es procedural, la media de sus rampas o mezclas."""
    if not entrada.is_linked or nivel > 6:
        v = entrada.default_value
        return [v[0], v[1], v[2]] if hasattr(v, "__len__") else [v] * 3
    n = entrada.links[0].from_node
    if n.type == "VALTORGB":
        return np.mean([list(e.color[:3]) for e in n.color_ramp.elements], 0).tolist()
    if n.type == "RGB":
        return list(n.outputs[0].default_value[:3])
    cs = [color_medio(e, nivel + 1) for e in n.inputs if e.type == "RGBA" and e.enabled]
    return np.mean(cs, 0).tolist() if cs else [.3, .3, .3]


glb = GLB()
man = {"zona": ZONA, "titulo": CFG["titulo"], "autor": "Alirio Jiménez Franco", "atlas": {}, "fondo": {}, "archivos": ["zona.glb", "agx.lut"]}

for g in CFG["atlas"]:
    o = bpy.data.objects.get("VR_" + g)
    if not o:
        continue
    base = os.path.join(TRABAJO, "%s_%s_" % (ZONA, g))
    alb = leer(base + "albedo.exr")
    guardar_png(srgb(rellenar(alb)), g + "_albedo")
    escalas, luces_ = [], []
    for pase in ("natural", "lamparas"):
        a = leer(base + pase + ".exr")
        luces_.append((pase, np.array(limpiar(rellenar(a))), a[..., 3] > .5))
    reparar_caras(o, [x[1] for x in luces_], 1.5 if g in ("vecinos", "cubierta", "fachada", "piscina", "huerta", "quiosco", "estancia", "terreno") else .5)
    tapar_manchas([x[1] for x in luces_])
    for pase, a, mascara in luces_:
        cod, esc = codificar_luz(a, mascara)
        guardar_png(cod, "%s_%s" % (g, pase))
        escalas.append(esc)
    man["atlas"][g] = escalas
    man["fondo"][g] = [penumbra(x[1]) for x in luces_]
    man["archivos"] += ["%s_%s.ktx2" % (g, p) for p in ("albedo", "natural", "lamparas")]
    at, idx = triangulos(o, "UV_ATLAS")
    glb.malla(g, at, idx)
    print("ATLAS", g, len(idx) // 3, "tri", escalas, flush=True)

# --- Plantas: las fotos de hojas originales se reúnen en una rejilla --------
p = bpy.data.objects.get("VR_plantas")
if p and p.data.color_attributes.get("vr_natural"):
    # Una casilla por material: 4 x 4 si caben, o más si hay muchas especies.
    REJ, CEL = max(4, math.ceil(math.sqrt(len(p.material_slots)))), 512
    LADO = REJ * CEL
    hoja = np.zeros((LADO, LADO, 4), np.float32)
    hoja[..., 3] = 1
    m = p.data
    celda = {}
    for k, s in enumerate(p.material_slots):
        pr = principled(s.material)
        img = alfa = None
        for n in (s.material.node_tree.nodes if s.material and s.material.node_tree else []):
            if n.type == "TEX_IMAGE" and n.image and n.name != "VR_BAKE":
                t = n.image.name.lower()
                if "alpha" in t or "mask" in t or "opacity" in t:
                    alfa = n.image
                elif "diff" in t or "col" in t or "albedo" in t:
                    img = n.image
        i, j = k % REJ, k // REJ
        celda[k] = (i, j)
        trozo = np.ones((CEL, CEL, 4), np.float32)

        def reducida(im):
            c = im.copy()
            c.scale(CEL, CEL)
            a = np.empty(CEL * CEL * 4, np.float32)
            c.pixels.foreach_get(a)
            bpy.data.images.remove(c)
            return a.reshape(CEL, CEL, 4)

        if img:
            trozo[..., :3] = reducida(img)[..., :3]  # ya está en sRGB
            if alfa:  # hojas: compensa la luz que en Cycles atraviesa la hoja; las muy oscuras, más
                verde = trozo[..., :3][reducida(alfa)[..., 0] > .5]
                trozo[..., :3] = np.clip(trozo[..., :3] * np.clip(.42 / max(verde.max(1).mean(), .01), 1.5, 3.2), 0, 1)
        elif pr:
            trozo[..., :3] = srgb(np.array(color_medio(pr.inputs["Base Color"])))
        if alfa:
            trozo[..., 3] = reducida(alfa)[..., 0]
        hoja[j * CEL:(j + 1) * CEL, i * CEL:(i + 1) * CEL] = trozo
        print("PLANTA", s.material.name if s.material else None, img and img.name, alfa and alfa.name)
    guardar_png(hoja, "plantas_albedo")
    man["archivos"].append("plantas_albedo.ktx2")
    uv = matriz(m.uv_layers["UV0"].uv, "vector", len(m.loops), 2)
    mi = np.empty(len(m.polygons), np.int32)
    m.polygons.foreach_get("material_index", mi)
    tot = np.empty(len(m.polygons), np.int32)
    m.polygons.foreach_get("loop_total", tot)
    ij = np.array([celda.get(k, (0, 0)) for k in range(max(len(celda), 1))])[np.repeat(np.minimum(mi, len(celda) - 1), tot)]
    f = np.where((uv >= 0) & (uv <= 1), uv, uv - np.floor(uv))
    uv = (ij + np.clip(f, .01, .99)) / REJ
    m.uv_layers["UV0"].uv.foreach_set("vector", uv.astype(np.float32).ravel())
    luces, esc = [], []
    for pase in ("natural", "lamparas"):
        c = matriz(m.color_attributes["vr_" + pase].data, "color", len(m.vertices), 4)[:, :3]
        e = float(np.clip(np.percentile(c.max(1), 99), .05, 6.0))
        luces.append(("_" + pase.upper(), np.sqrt(np.clip(c / e, 0, 1))))
        esc.append(round(e, 5))
    man["plantas"] = esc
    glb.malla("plantas", *aclarar(*triangulos(p, "UV0", por_vertice=luces), CFG.get("max_plantas", 250000)))

# --- Árboles: tarjetas con ramas dibujadas (ver arboles.py); su luz ya viene calculada ----
o = bpy.data.objects.get("VR_arboles")
if o:
    shutil.copy(os.path.join(TRABAJO, "arboles_albedo.png"), os.path.join(SAL, "arboles_albedo.png"))
    man["archivos"].append("arboles_albedo.ktx2")
    luces, esc = [], []
    for pase in ("natural", "lamparas"):
        c = matriz(o.data.color_attributes["vr_" + pase].data, "color", len(o.data.vertices), 4)[:, :3]
        e = max(float(c.max()), .05)
        luces.append(("_" + pase.upper(), np.sqrt(np.clip(c / e, 0, 1))))
        esc.append(round(e, 5))
    man["arboles"] = esc
    glb.malla("arboles", *triangulos(o, "UV0", por_vertice=luces))

o = bpy.data.objects.get("VR_luminosos")
if o:
    m = o.data
    c = np.zeros((len(m.loops), 3), np.float32)
    for pol in m.polygons:
        e = emision(o.material_slots[pol.material_index].material) or (1, .8, .55)
        for li in pol.loop_indices:
            c[li] = e
    glb.malla("luminosos", *triangulos(o, por_vertice=[("_COLOR", c)]))
for g in ("vidrio", "agua"):
    o = bpy.data.objects.get("VR_" + g)
    if o:
        glb.malla(g, *triangulos(o, normales=True))
glb.escribir(os.path.join(SAL, "zona.glb"))

# ---------------------------------------------------------------------------
# LUT del tono de Blender
# ---------------------------------------------------------------------------
N = 33
eje = 2.0 ** (np.linspace(0, 1, N) * 16.5 - 10.0)
b, g_, r = np.meshgrid(eje, eje, eje, indexing="ij")
lut = np.stack([r, g_, b, np.ones_like(r)], -1).reshape(N * N, N, 4).astype(np.float32)
im = bpy.data.images.new("lut", N, N * N, float_buffer=True, is_data=False)
im.colorspace_settings.name = "Linear Rec.709"
im.pixels.foreach_set(lut.ravel())
vs = ESC.view_settings
vs.exposure, vs.gamma = 0.0, 1.0
aj = ESC.render.image_settings
if hasattr(aj, "media_type"):
    aj.media_type = "IMAGE"
aj.file_format, aj.color_mode, aj.color_depth = "PNG", "RGBA", "8"
ruta = os.path.join(SAL, "lut.png")
im.save_render(ruta, scene=ESC)
x = bpy.data.images.load(ruta)
x.colorspace_settings.name = "Non-Color"
a = np.empty(N * N * N * 4, np.float32)
x.pixels.foreach_get(a)
(np.clip(a, 0, 1) * 255 + .5).astype(np.uint8).tofile(os.path.join(SAL, "agx.lut"))
print("LUT", vs.view_transform, vs.look, "gris 18 % ->", a.reshape(N, N, N, 4)[15, 15, 15])

# ---------------------------------------------------------------------------
# Panorama del exterior (sin la casa que ya se exporta)
# ---------------------------------------------------------------------------
pan = os.path.join(TRABAJO, ZONA + "_panorama.exr")
if not os.path.exists(pan):
    for n in ("VR_Exportar", "VR_Resto"):
        for q in bpy.data.collections[n].objects:
            q.hide_render = True
    # Piezas de la casa que no se exportan y que en el paisaje quedarían flotando.
    for q in ESC.objects:
        if (q.type == "LIGHT" and q.data.type != "SUN") or any(k in q.name for k in CFG.get("ocultar_panorama", [])):
            q.hide_render = True
    configurar_cycles(24)
    ESC.cycles.use_denoising = True
    cam = bpy.data.cameras.new("pan")
    cam.type = "PANO"
    for d in (cam, getattr(cam, "cycles", None)):
        if d is not None and hasattr(d, "panorama_type"):
            d.panorama_type = "EQUIRECTANGULAR"
    q = bpy.data.objects.new("pan", cam)
    ESC.collection.objects.link(q)
    q.location = CFG["panorama"]["centro"]
    q.rotation_euler = (math.pi / 2, 0, 0)  # el centro de la imagen mira al norte (+y)
    ESC.camera = q
    ESC.render.resolution_x, ESC.render.resolution_y = CFG["panorama"]["ancho"], CFG["panorama"]["ancho"] // 2
    ESC.render.resolution_percentage = 100
    aj.file_format, aj.color_depth = "OPEN_EXR", "32"
    ESC.render.filepath = pan
    bpy.ops.render.render(write_still=True)
a = leer(pan)[..., :3]
cod, esc = codificar_luz(a, np.ones(a.shape[:2], bool))
guardar_png(cod, "panorama")
man["panorama"] = {"escala": esc, "centro": CFG["panorama"]["centro"]}
man["archivos"].append("panorama.ktx2")
with open(os.path.join(TRABAJO, ZONA + "_paso.json"), encoding="utf-8") as f:
    man["paso"] = json.load(f)
with open(os.path.join(SAL, "zona.json"), "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False)
print("EXPORTADO", ZONA)
