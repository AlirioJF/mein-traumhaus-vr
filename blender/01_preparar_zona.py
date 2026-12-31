# -*- coding: utf-8 -*-
"""Paso 1 · Convierte una estancia del modelo completo en geometría ligera para VR.

Autor: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

Idea: la casa completa tiene ~14,6 millones de triángulos. En lugar de simplificar
a mano, se lanzan millones de rayos desde todos los puntos donde el visitante puede
estar y se conserva SOLO lo que algún rayo alcanza. El resto se queda en la escena
de horneado (bloquea y refleja luz) pero no se exporta.

Salida (en la carpeta de trabajo):
  <zona>_vr.blend  mallas por atlas con UV sin solapes, listas para hornear
  <zona>_paso.json mapa de celdas transitables + datos para la página

Uso: blender -b Earthship_V16.blend -P blender/01_preparar_zona.py -- config/baja.json trabajo
"""
import base64
import collections
import math
import os
import random
import sys

import bpy  # antes que bmesh/mathutils cuando se usa el módulo de pip
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import argumentos, coleccion, configurar_cycles, emision, es_vidrio, principled  # noqa: E402
import json  # noqa: E402

CFG, TRABAJO, EXTRA = argumentos()
if EXTRA:  # con `python` (módulo bpy) el .blend se pasa como argumento
    bpy.ops.wm.open_mainfile(filepath=EXTRA[0])
random.seed(7)
ESC = bpy.context.scene
Z0, Z1 = map(Vector, CFG["caja_zona"])
V0, V1 = map(Vector, CFG["caja_vecinos"])
dentro = lambda p, a, b: all(a[i] <= p[i] <= b[i] for i in range(3))  # noqa: E731


# ---------------------------------------------------------------------------
# 0. Reparaciones de la copia VR (el .blend original no se toca)
# ---------------------------------------------------------------------------
# Opcional: defectos que en una foto no se notan y al caminar sí (la V14 ya no los tiene):
#   * «bajar»  separa superficies que ocupan el mismo plano (parpadeo o z-fighting)
#   * «discos» añade suelos que faltan
#   * «abrir»  gira una hoja de puerta: [x, y] de la bisagra y grados
rep = CFG.get("reparaciones", {})
for nombre, (hx, hy, g) in rep.get("abrir", {}).items():
    q = bpy.data.objects[nombre]
    T = Matrix.Translation((hx, hy, 0))
    q.matrix_world = T @ Matrix.Rotation(math.radians(g), 4, "Z") @ T.inverted() @ q.matrix_world
for nombre, dz in rep.get("bajar", {}).items():
    bpy.data.objects[nombre].location.z -= dz
for d in rep.get("discos", []):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=d["radio"], depth=d["grosor"],
                                        location=(*d["centro"], d["z"] - d["grosor"] / 2))
    q = bpy.context.object
    q.name = d["nombre"]
    q.data.materials.append(bpy.data.materials[d["material"]])
bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 1. Candidatos: todo lo visible que toca la caja de vecinos, ya sin modificadores
# ---------------------------------------------------------------------------
def candidatos():
    """Genera (nombre, malla evaluada, matriz, objeto original, padre, es_planta)."""
    dg = bpy.context.evaluated_depsgraph_get()
    for inst in dg.object_instances:
        o = inst.object
        org = o.original
        if o.type not in ("MESH", "CURVE") or org.hide_render:
            continue
        padre = inst.parent.original if inst.is_instance and inst.parent else None
        # Una curva aparece también como "instancia" de sí misma: se toma una sola vez.
        if inst.is_instance and padre == org:
            continue
        nombres = org.name + " " + (padre.name if padre else "")
        if any(k in nombres for k in CFG["excluir"]):
            continue
        m = inst.matrix_world.copy()
        esq = [m @ Vector(c) for c in o.bound_box]
        lo = [min(v[i] for v in esq) for i in range(3)]
        hi = [max(v[i] for v in esq) for i in range(3)]
        if any(hi[i] < V0[i] or lo[i] > V1[i] for i in range(3)) or (
                max(hi[i] - lo[i] for i in range(3)) > 60 and org.name not in CFG.get("terreno", [])):
            continue
        malla = bpy.data.meshes.new_from_object(o, preserve_all_data_layers=True, depsgraph=dg)
        if malla and len(malla.polygons):
            # Árboles y hortalizas modelados aparte: también son hojas de dos caras.
            planta = bool(padre) or org.name.startswith(tuple(CFG.get("plantas_extra", [])) or "\0")
            yield org.name, malla, m, org, padre, planta


def normalizar(malla, matriz, org):
    """Guarda las coordenadas de textura originales como atributos y pasa a mundo.

    Los materiales procedurales usan coordenadas «Generated» y «Object». Al recortar
    y unir mallas esas coordenadas cambiarían y la veta de la madera saltaría de
    sitio; por eso se congelan aquí en los atributos vr_gen y vr_obj.
    """
    n = len(malla.vertices)
    co = np.empty(n * 3, np.float32)
    malla.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lo, hi = co.min(0), co.max(0)
    if org.type == "MESH":
        loc, tam = np.array(org.data.texspace_location), np.array(org.data.texspace_size)
    else:
        loc, tam = (lo + hi) / 2, (hi - lo) / 2
    gen = (co - loc) / np.maximum(2 * tam, 1e-6) + 0.5
    for nombre, dat in (("vr_gen", gen), ("vr_obj", co)):
        at = malla.attributes.new(nombre, "FLOAT_VECTOR", "POINT")
        at.data.foreach_set("vector", dat.astype(np.float32).ravel())
    # Primer canal UV con nombre común, para que sobreviva a la unión.
    if not malla.uv_layers:
        # Sin UV en el modelo: proyección en planta, 1 repetición cada 1,96 m como el pabellón.
        nuevo = malla.uv_layers.new(name="UV0")
        lv = np.empty(len(malla.loops), np.int32)
        malla.loops.foreach_get("vertex_index", lv)
        nuevo.uv.foreach_set("vector", (co[lv][:, :2] * 0.51).astype(np.float32).ravel())
        # Alfombras que en el modelo no tienen UV: allí salen de un color liso y aquí también.
        if org.name.startswith(tuple(CFG.get("sin_uv", [])) or "\0"):
            nuevo.uv.foreach_set("vector", np.zeros(len(malla.loops) * 2, np.float32))
    uv = malla.uv_layers.active or malla.uv_layers[0]
    activo = uv.name
    for u in [u.name for u in malla.uv_layers if u.name != activo]:
        malla.uv_layers.remove(malla.uv_layers[u])
    malla.uv_layers[0].name = "UV0"
    malla.transform(matriz)
    if matriz.to_3x3().determinant() < 0:
        malla.flip_normals()


def trocear(malla, paso):
    """Corta mallas grandes en una rejilla: un muro de 24 m se puede conservar a trozos."""
    bm = bmesh.new()
    bm.from_mesh(malla)
    # Un polígono cóncavo de muchos lados se corta mal y deja huecos: primero, triángulos.
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    for eje in (0, 1):
        lo = max(min(v.co[eje] for v in bm.verts), V0[eje])
        hi = min(max(v.co[eje] for v in bm.verts), V1[eje])
        k = math.ceil(lo / paso)
        while k * paso < hi:
            no = Vector((0, 0, 0))
            no[eje] = 1
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                   plane_co=no * (k * paso), plane_no=no)
            k += 1
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(malla)
    bm.free()


def reducir(malla, objetivo):
    """Reduce una planta de cientos de miles de triángulos a `objetivo`."""
    tri = len(malla.loops) - 2 * len(malla.polygons)
    if tri <= objetivo:
        return malla
    o = bpy.data.objects.new("tmp", malla)
    ESC.collection.objects.link(o)
    md = o.modifiers.new("d", "DECIMATE")
    md.ratio = objetivo / tri
    dg = bpy.context.evaluated_depsgraph_get()
    res = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    bpy.data.objects.remove(o)
    return res


def acotar(malla):
    """Recorta un terreno de cientos de metros a la caja de vecinos."""
    bm = bmesh.new()
    bm.from_mesh(malla)
    for eje in (0, 1):
        for lim, sg in ((V0[eje], -1), (V1[eje], 1)):
            no = Vector((0, 0, 0))
            no[eje] = sg
            co = Vector((0, 0, 0))
            co[eje] = lim
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, clear_outer=True)
    bm.to_mesh(malla)
    bm.free()


piezas, ocultar = [], set()
for nombre, malla, matriz, org, padre, planta in list(candidatos()):
    normalizar(malla, matriz, org)
    if planta:
        c = sum((v.co for v in malla.vertices), Vector()) / len(malla.vertices)
        lim = CFG.get("triangulos_planta", [7000, 2500, 7000])
        malla = reducir(malla, lim[2] if not padre else lim[0] if dentro(c, Z0, Z1) else lim[1])
    else:
        d = [max(v.co[i] for v in malla.vertices) - min(v.co[i] for v in malla.vertices) for i in range(2)]
        # Molduras y tubos con decenas de miles de caras: el atlas se llenaría de islas diminutas.
        if org.name not in CFG.get("terreno", []):
            malla = reducir(malla, CFG.get("max_triangulos", 3000))
        elif max(d) > 60:
            acotar(malla)
        if max(d) > 2.5 and org.name not in CFG.get("terreno", []):
            trocear(malla, CFG["corte_m"])
    piezas.append((nombre, malla, planta))
    ocultar.add(padre.name if padre else org.name)
print("CANDIDATOS", len(piezas), "triángulos", sum(len(m.loops) - 2 * len(m.polygons) for _, m, _ in piezas))

# ---------------------------------------------------------------------------
# 2. Árbol de rayos común (los vidrios se atraviesan)
# ---------------------------------------------------------------------------
verts, polis, duenyo = [], [], []
for ip, (_, m, _) in enumerate(piezas):
    base = len(verts)
    verts.extend(v.co[:] for v in m.vertices)
    vid = [es_vidrio(x) for x in m.materials] or [False]
    for p in m.polygons:
        if vid[min(p.material_index, len(vid) - 1)]:
            continue
        polis.append([base + i for i in p.vertices])
        duenyo.append((ip, p.index))
arbol = BVHTree.FromPolygons(verts, polis)

# ---------------------------------------------------------------------------
# 3. Mapa de paso: ¿dónde cabe una persona?
# ---------------------------------------------------------------------------
# Una celda puede tener varios suelos (planta baja, escalera, planta alta, observatorio).
# Se buscan todos los que dejan sitio para la cabeza y se conservan los que se alcanzan
# andando desde la semilla: 9 cm de desnivel como máximo, o un peldaño dentro de «escaleras».
CEL = CFG.get("celda", 0.05)  # m por celda
(px0, py0), (px1, py1) = CFG["caja_paseo"]
nx, ny = int((px1 - px0) / CEL) + 1, int((py1 - py0) / CEL) + 1
PASEOS = [(Vector(a), Vector(b)) for a, b in CFG["paseos"]]
ESCALERAS = [(Vector(a), Vector(b)) for a, b in CFG.get("escaleras", [])]
en = lambda p, cajas: any(dentro(p, a, b) for a, b in cajas)  # noqa: E731
ABAJO, ARRIBA = Vector((0, 0, -1)), Vector((0, 0, 1))
SUELOS = tuple(CFG["suelo"]["objetos"]) + ("Suelo_", "Losa_Suelo", "Quiosco_Suelo")


def en_poligono(x, y, P):
    r_ = False
    for (x0, y0), (x1, y1) in zip(P, P[1:] + P[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            r_ = not r_
    return r_


def permitido(x, y):
    """Reparte el terreno entre zonas: dentro o fuera de la casa, con solape en las puertas."""
    lado = CFG.get("lado")
    if not lado:
        return True
    if any(math.hypot(x - a, y - b) < r_ for a, b, r_ in CFG["puertas"]):
        return True
    return any(en_poligono(x, y, P) for P in CFG["interior"]) == (lado == "dentro")


suelos = {}  # (j, i) -> alturas utilizables
for j in range(ny):
    for i in range(nx):
        x, y = px0 + i * CEL, py0 + j * CEL
        columnas = [(a, b) for a, b in PASEOS if a.x <= x <= b.x and a.y <= y <= b.y]
        if not columnas or not permitido(x, y):
            continue
        zt, zb = max(b.z for _, b in columnas) + .02, min(a.z for a, _ in columnas)
        lista = []
        while zt > zb:
            h = arbol.ray_cast(Vector((x, y, zt)), ABAJO, zt - zb)
            if h[0] is None:
                break
            z = h[0].z
            zt = z - .02
            # Una cara que mira hacia abajo es la base de un muro macizo vista desde dentro,
            # salvo en los suelos declarados, que en algún modelo antiguo están del revés.
            piso = h[1].z > .6 or (h[1].z < -.6 and piezas[duenyo[h[2]][0]][0].startswith(SUELOS))
            if not piso or not any(a.z <= z <= b.z for a, b in columnas):
                continue
            t = arbol.ray_cast(Vector((x, y, z + .03)), ARRIBA, 3)
            if t[0] is None or t[3] + .03 >= CFG["altura_libre"]:
                lista.append(z)
                zt = z - .30  # tarima, alfombra y losa son el mismo suelo
        if lista:
            suelos[(j, i)] = lista


# Entre dos losas de jardín queda a veces una celda sin suelo válido (el rayo cae en la junta).
# Si casi todas sus vecinas están a la misma altura, se rellena.
for _ in range(2):
    nuevas = {}
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            vec = [suelos.get((j + b, i + a), ()) for b in (-1, 0, 1) for a in (-1, 0, 1) if a or b]
            if sum(1 for v in vec if v) < 6:
                continue
            for z in next(v for v in vec if v):
                cerca_ = [min(v, key=lambda q: abs(q - z)) for v in vec if v]
                cerca_ = [q for q in cerca_ if abs(q - z) < .15]
                if len(cerca_) >= 6 and not any(abs(q - z) < .25 for q in suelos.get((j, i), ())):
                    nuevas.setdefault((j, i), []).append(sum(cerca_) / len(cerca_))
    for k, v in nuevas.items():
        suelos[k] = sorted(list(suelos.get(k, ())) + v, reverse=True)


def cabe(j, i, z):
    """¿Hay suelo a una altura parecida bajo todo el cuerpo?"""
    p = Vector((px0 + i * CEL, py0 + j * CEL, z))
    esc = en(p, ESCALERAS)
    r, dz = (.12, .37) if esc else (CFG["radio_cuerpo"], CFG.get("desnivel", .09))
    n = int(round(r / CEL))
    return all(any(abs(q - z) <= dz for q in suelos.get((j + b, i + a), ()))
               for a in range(-n, n + 1) for b in range(-n, n + 1) if a * a + b * b <= n * n + 1)


libres = {(j, i): [z for z in zs if cabe(j, i, z)] for (j, i), zs in suelos.items()}
sx, sy, sz = CFG["semilla"]
inicio = min(((j, i, z) for (j, i), zs in libres.items() for z in zs),
             key=lambda c: math.hypot(px0 + c[1] * CEL - sx, py0 + c[0] * CEL - sy) + abs(c[2] - sz))
hecho, cola = {inicio}, collections.deque([inicio])
while cola:
    j, i, z = cola.popleft()
    paso = .24 if en(Vector((px0 + i * CEL, py0 + j * CEL, z)), ESCALERAS) else CFG.get("desnivel", .09)
    for b, a in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for q in libres.get((j + b, i + a), ()):
            if abs(q - z) <= paso and (j + b, i + a, q) not in hecho:
                hecho.add((j + b, i + a, q))
                cola.append((j + b, i + a, q))
# Capas: la primera guarda el suelo más bajo de cada celda; la segunda, el siguiente, etc.
porcelda = collections.defaultdict(list)
for j, i, z in hecho:
    porcelda[(j, i)].append(z)
capas = np.full((max(map(len, porcelda.values())), ny, nx), -32768, np.int16)
for (j, i), zs in porcelda.items():
    for k, z in enumerate(sorted(zs)):
        capas[k, j, i] = round(z * 1000)
celdas = np.array(sorted(hecho), np.float64)
ALT = np.round(celdas[:, 2], 1)
print("PASO %.1f m2, alturas de %.2f a %.2f m, %d capas" % (len(celdas) * CEL ** 2, celdas[:, 2].min(), celdas[:, 2].max(), len(capas)))
json.dump({"origen": [px0, py0], "celda": CEL, "nx": nx, "ny": ny,
           "capas": [base64.b64encode(c.astype("<i2").tobytes()).decode() for c in capas]},
          open(os.path.join(TRABAJO, CFG["zona"] + "_paso.json"), "w"))
if "--solo-paso" in EXTRA:
    import pickle
    with open(os.path.join(TRABAJO, CFG["zona"] + "_suelos.pkl"), "wb") as f:  # para auditar anchos de paso
        pickle.dump({"origen": (px0, py0), "celda": CEL, "suelos": suelos, "hecho": hecho}, f)
    sys.exit()

# ---------------------------------------------------------------------------
# 4. Visibilidad: rayos desde todos los puntos de vista posibles
# ---------------------------------------------------------------------------
visto = collections.Counter()
rng = np.random.default_rng(7)
N = CFG["rayos"]
for ini in range(0, N, 200000):
    k = min(200000, N - ini)
    c = celdas[rng.integers(len(celdas), size=k)]
    ox = px0 + (c[:, 1] + rng.random(k) - .5) * CEL
    oy = py0 + (c[:, 0] + rng.random(k) - .5) * CEL
    oz = c[:, 2] + rng.choice(CFG["alturas_ojo"], k)
    d = rng.normal(size=(k, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    for x, y, z, (a, b, e) in zip(ox.tolist(), oy.tolist(), oz.tolist(), d.tolist()):
        h = arbol.ray_cast((x, y, z), (a, b, e), 40)
        if h[2] is not None:
            # signo > 0: se ha visto la cara de delante
            visto[(h[2], h[1][0] * a + h[1][1] * b + h[1][2] * e < 0)] += 1

vistas = collections.defaultdict(dict)  # pieza -> {cara: voltear}
for (g, delante), n in visto.items():
    ip, f = duenyo[g]
    vistas[ip].setdefault(f, [0, 0])[0 if delante else 1] += n


# ---------------------------------------------------------------------------
# 5. Reparto en atlas
# ---------------------------------------------------------------------------
def clase(nombre, malla, planta, cara):
    """Decide a qué grupo de exportación pertenece una cara visible."""
    mat = malla.materials[min(cara.material_index, len(malla.materials) - 1)] if malla.materials else None
    if emision(mat) and not planta:
        return "luminosos"
    if planta:
        return "plantas"
    if nombre in CFG.get("terreno", []):
        return "terreno"
    if nombre in CFG["suelo"]["objetos"] and cara.normal.z * 1 and abs(cara.normal.z) > .9:
        return "suelo"
    # Reglas por orden: la primera que se cumple decide el atlas.
    if CFG.get("reglas"):
        for q in CFG["reglas"]:
            if ("caja" not in q or dentro(cara.center, *map(Vector, q["caja"]))) and (
                    "prefijos" not in q or nombre.startswith(tuple(q["prefijos"]))) and max(malla["vr_lado"]) > q.get("lado_min", 0):
                return q["atlas"]
        return "vecinos"
    if not dentro(cara.center, Z0, Z1):
        return "vecinos"
    if nombre.startswith(tuple(CFG.get("cerca", [])) or "\0") and cara.center.y > CFG["y_jardin"]:
        return "cerca"  # lo que se mira de cerca: atlas propio, con más resolución
    if "jardin" in CFG["atlas"] and cara.center.y < CFG["y_jardin"]:
        return "jardin"
    # Obra = piezas grandes (muros, techo, arco); muebles = el resto.
    lado = max(malla["vr_lado"])
    return "obra" if lado > 2.45 and not nombre.startswith(("V11_Sofa", "V11_Alf", "V12_Alf")) else "muebles"


destino = coleccion("VR_Exportar")
resto_col = coleccion("VR_Resto")
grupos = collections.defaultdict(list)
for ip, (nombre, malla, planta) in enumerate(piezas):
    mn = [min(v.co[i] for v in malla.vertices) for i in range(3)]
    mx = [max(v.co[i] for v in malla.vertices) for i in range(3)]
    malla["vr_lado"] = [mx[i] - mn[i] for i in range(3)]
    vid = [es_vidrio(x) for x in malla.materials] or [False]
    reparto, voltear = {}, set()
    vecinas = collections.defaultdict(set)
    for p in malla.polygons:
        for v in p.vertices:
            vecinas[v].add(p.index)
    v_ip = vistas.get(ip, {})
    # Un anillo de margen: evita agujeros en caras muy pequeñas que ningún rayo tocó.
    # (Para plantas no hace falta y ahorra triángulos.)
    marcadas = set(v_ip)
    if planta and v_ip and dentro(Vector(mn) * .5 + Vector(mx) * .5, Z0, Z1):
        marcadas = {p.index for p in malla.polygons}  # planta cercana: entera, sin hojas mordidas
    if not planta:
        for f in list(v_ip):
            p = malla.polygons[f]
            if p.area < .02:
                for v in p.vertices:
                    marcadas |= {q for q in vecinas[v] if malla.polygons[q].area < .02}
    # Muebles y objetos: se exportan enteros. Al agacharse o asomarse, quien visita la casa ve
    # caras que ningún rayo de muestra alcanzó, y el mueble parecería hueco.
    if (not planta and v_ip and max(malla["vr_lado"]) < 3.2 and len(malla.polygons) < 20000
            and dentro(Vector(mn), Z0, Z1) and dentro(Vector(mx), Z0, Z1)):
        marcadas = {p.index for p in malla.polygons}
    for p in malla.polygons:
        if vid[min(p.material_index, len(vid) - 1)]:
            if dentro(p.center, V0, V1):
                m_ = malla.materials[min(p.material_index, len(vid) - 1)]
                reparto[p.index] = "agua" if "agua" in m_.name.lower() else "vidrio"
        elif p.index in marcadas:
            reparto[p.index] = clase(nombre, malla, planta, p)
            a, b = v_ip.get(p.index, (1, 0))
            if b > a:
                voltear.add(p.index)
    for g in set(reparto.values()) | {"_resto"}:
        bm = bmesh.new()
        bm.from_mesh(malla)
        bm.faces.ensure_lookup_table()
        if voltear and g != "_resto":
            bmesh.ops.reverse_faces(bm, faces=[bm.faces[i] for i in voltear if reparto.get(i) == g])
            bm.faces.ensure_lookup_table()
        fuera = [f for f in bm.faces if reparto.get(f.index, "_resto") != g]
        bmesh.ops.delete(bm, geom=fuera, context="FACES")
        if len(bm.faces):
            nueva = malla.copy()
            bm.to_mesh(nueva)
            o = bpy.data.objects.new("VR_%s_%s" % (g, nombre), nueva)
            o["origen"] = nombre
            (resto_col if g == "_resto" else destino).objects.link(o)
            grupos[g].append(o)
        bm.free()

if CFG.get("arboles"):
    from arboles import plantar  # noqa: E402
    arb = plantar(CFG, TRABAJO)
    destino.objects.link(arb)

# Los originales ya están representados por sus copias recortadas.
for n in ocultar:
    bpy.data.objects[n].hide_render = True


# ---------------------------------------------------------------------------
# 6. Materiales: coordenadas congeladas y metales tratados como difusos
# ---------------------------------------------------------------------------
def material_vr(mat):
    """Copia del material que lee vr_gen / vr_obj en vez de coordenadas del objeto."""
    n = "VR_" + mat.name
    if n in bpy.data.materials:
        return bpy.data.materials[n]
    c = mat.copy()
    c.name = n
    nt = c.node_tree
    if not nt:
        return c

    def atributo(nombre):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = nombre
        return a.outputs["Vector"]

    for nodo in list(nt.nodes):
        if nodo.type == "TEX_COORD":
            for sal, at in (("Generated", "vr_gen"), ("Object", "vr_obj")):
                for en in [l.to_socket for l in nodo.outputs[sal].links]:
                    nt.links.new(atributo(at), en)
        elif nodo.type in ("TEX_NOISE", "TEX_VORONOI", "TEX_WAVE", "TEX_BRICK", "TEX_MAGIC", "TEX_CHECKER"):
            if not nodo.inputs["Vector"].is_linked:
                nt.links.new(atributo("vr_gen"), nodo.inputs["Vector"])
    # Sin desplazamiento real: con mallas gruesas levanta picos que atraviesan otros suelos.
    c.displacement_method = "BUMP"
    for nodo in nt.nodes:
        if nodo.type == "OUTPUT_MATERIAL":
            for l in list(nodo.inputs["Displacement"].links):
                nt.links.remove(l)
    p = principled(c)
    if p and not p.inputs["Metallic"].is_linked:
        # Un metal no tiene color difuso: sin esto el latón saldría negro en VR.
        p.inputs["Metallic"].default_value = 0.0
    return c


for g, objs in grupos.items():
    for o in objs:
        for s in o.material_slots:
            if s.material:
                s.material = material_vr(s.material)


def unir(objs, nombre):
    """Une los objetos de un atlas: cada atlas será un solo draw call."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = nombre
    return o


resumen = {}
for g in list(grupos):
    o = unir(grupos[g], "VR_" + g)
    tri = len(o.data.loops) - 2 * len(o.data.polygons)
    resumen[g] = tri
    if g in CFG["atlas"]:
        uv = o.data.uv_layers.new(name="UV_ATLAS")
        o.data.uv_layers.active = uv
        if g == "terreno":  # se ve desde arriba: una sola isla en planta, sin costuras
            n = len(o.data.loops)
            lv = np.empty(n, np.int32)
            o.data.loops.foreach_get("vertex_index", lv)
            co = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", co)
            xy = co.reshape(-1, 3)[:, :2]
            t = (xy - xy.min(0)) / np.maximum(xy.max(0) - xy.min(0), 1e-6) * .998 + .001
            uv.uv.foreach_set("vector", t[lv].astype(np.float32).ravel())
            o.data.uv_layers["UV0"].active_render = True
            continue
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(78), island_margin=0.0, area_weight=0.0,
                                 correct_aspect=True, scale_to_bounds=False)
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        # Margen de 4 px en el mapa de luz. Con miles de islas (vecinos) ese margen se comería
        # casi todo el atlas: ahí se mide sobre el albedo, que es el que se ve borroso.
        muchas = CFG["atlas"][g].get("margen_px")
        margen = muchas / CFG["atlas"][g]["albedo"] if muchas else CFG["atlas"][g].get("margen_luz", 4.0) / CFG["atlas"][g]["luz"]
        bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=margen, rotate=True)
        bpy.ops.object.mode_set(mode="OBJECT")
        # El primer canal sigue siendo el activo para las texturas de imagen originales.
        o.data.uv_layers["UV0"].active_render = True
print("TRIANGULOS", resumen, "exportados", sum(v for k, v in resumen.items() if k != "_resto"))

# Control de huecos: los mismos rayos deben encontrar la misma superficie que en el original.
vx, px = [], []
for g in grupos:
    if g in ("_resto", "vidrio", "agua"):
        continue
    m = bpy.data.objects["VR_" + g].data
    b0 = len(vx)
    vx.extend(v.co[:] for v in m.vertices)
    px.extend([b0 + i for i in p.vertices] for p in m.polygons)
nuevo = BVHTree.FromPolygons(vx, px)
N2, malos, ejemplos = 40000, 0, []
c = celdas[rng.integers(len(celdas), size=N2)]
d = rng.normal(size=(N2, 3))
d /= np.linalg.norm(d, axis=1)[:, None]
for (cj, ci, cz), e in zip(c.tolist(), d.tolist()):
    o3 = (px0 + ci * CEL, py0 + cj * CEL, cz + 1.6)
    a, b = arbol.ray_cast(o3, e, 40), nuevo.ray_cast(o3, e, 40)
    if a[3] is not None and (b[3] is None or b[3] - a[3] > .01):
        malos += 1
        if len(ejemplos) < 8:
            ejemplos.append([round(x, 2) for x in a[0]])
print("HUECOS %.2f %% de los rayos" % (100 * malos / N2), ejemplos)

configurar_cycles(CFG["muestras_luz"])
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TRABAJO, CFG["zona"] + "_vr.blend"), compress=False, copy=True)
print("PREPARADO", CFG["zona"])
