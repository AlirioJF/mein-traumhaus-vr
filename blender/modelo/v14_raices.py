# -*- coding: utf-8 -*-
"""V14 · Tierra y raíces coherentes. Se ejecuta con la V13 abierta (o su copia ligera).

Autor del diseño: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

1. Jardineras del pabellón: tierra real y arranque de raíces para mango y aguacate.
2. Invernaderos: la tierra sigue el muro ondulado y ninguna maceta lo atraviesa.
3. Árboles del jardín: base ensanchada con raíces que se hunden en el suelo.
4. Frutales: el acolchado se apoya en el caballón en vez de flotar.
5. Suelo de la torre en planta baja (faltaba) y losas coplanarias separadas.
Nada se borra: lo sustituido pasa a la colección V14_Retirado (excluida).
"""
import math
import random

import bpy
from mathutils import Vector

O, M = bpy.data.objects, bpy.data.materials
random.seed(14)


def col(n):
    c = bpy.data.collections.get(n) or bpy.data.collections.new(n)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


NUEVO, RET = col("V14_Raices"), col("V14_Retirado")
for lc in bpy.context.view_layer.layer_collection.children:
    if lc.collection == RET:
        lc.exclude = True


def retirar(o):
    for c in list(o.users_collection):
        c.objects.unlink(o)
    RET.objects.link(o)
    o.hide_render = True


def malla(nombre, filas, mat, destino, centro=None, suave=True):
    """Malla a partir de anillos cerrados de igual longitud; `centro` cierra el primero."""
    v = [p for f in filas for p in f]
    n, caras = len(filas[0]), []
    for k in range(len(filas) - 1):
        for i in range(n):
            j = (i + 1) % n
            caras.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
    if centro:
        v.append(centro)
        caras += [(len(v) - 1, i, (i + 1) % n) for i in range(n)]
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([tuple(p) for p in v], [], caras)
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = suave
    me.update()
    o = bpy.data.objects.new(nombre, me)
    destino.objects.link(o)
    return o


def rayo(o, x, y, z=6.0, d=(0, 0, -1)):
    """Punto de `o` alcanzado desde (x, y, z) en dirección d (mundo), o None."""
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    i = o.matrix_world.inverted()
    h = e.ray_cast(i @ Vector((x, y, z)), (i.to_3x3() @ Vector(d)).normalized())
    return o.matrix_world @ h[1] if h[0] else None


def onda(a, s):
    """Irregularidad suave y periódica para que la tierra no parezca un disco."""
    return math.sin(3 * a + s) * .5 + math.sin(7 * a + 2 * s) * .3 + math.sin(13 * a + 3 * s) * .2


def raices(nombre, r0, alto, n, mat, destino, cx=0, cy=0, z0=0.0, largo=3.2, hundir=.14):
    """Base ensanchada: entre raíces el tronco cae recto; sobre ellas se prolonga y se entierra."""
    A, filas = 72, []
    fases = [2 * math.pi * i / n + random.uniform(-.25, .25) for i in range(n)]
    fuerza = [random.uniform(.7, 1.15) for _ in range(n)]
    for k in range(13):
        t = k / 12
        f = []
        for i in range(A):
            a = 2 * math.pi * i / A
            raiz = max(w * math.exp(-(math.atan2(math.sin(a - p), math.cos(a - p)) / .23) ** 2) for p, w in zip(fases, fuerza))
            extra = r0 * (.22 + (largo - 1) * raiz) * t ** 1.5
            z = z0 + alto * (1 - t) ** (1.6 + 1.6 * raiz) - hundir * t ** 3 * (1.25 - .35 * raiz)
            r = r0 * (.90 + .085 * min(1, t * 4)) + extra  # arriba queda dentro del tronco: sin escalón
            f.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
        filas.append(f)
    return malla(nombre, filas, mat, destino)




def mat_tierra(nombre, oscuro, claro, grano):
    """Tierra húmeda: manchas grandes, grano fino y relieve. Sin imágenes externas."""
    m = M.get(nombre) or M.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    sal, p = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfPrincipled")
    co, n1, n2 = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeTexNoise")
    rampa, bump = nt.nodes.new("ShaderNodeValToRGB"), nt.nodes.new("ShaderNodeBump")
    n1.inputs["Scale"].default_value, n1.inputs["Detail"].default_value = grano, 12
    n1.inputs["Roughness"].default_value = .75
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = grano * 5, 6
    for n in (n1, n2):
        nt.links.new(co.outputs["Object"], n.inputs["Vector"])
    fac = next(o for o in n1.outputs if o.type == "VALUE")
    rampa.color_ramp.elements[0].position, rampa.color_ramp.elements[1].position = .36, .68
    rampa.color_ramp.elements[0].color, rampa.color_ramp.elements[1].color = (*oscuro, 1), (*claro, 1)
    nt.links.new(fac, rampa.inputs[0])
    nt.links.new(rampa.outputs[0], p.inputs["Base Color"])
    nt.links.new(next(o for o in n2.outputs if o.type == "VALUE"), bump.inputs["Height"])
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .7, .02
    nt.links.new(bump.outputs[0], p.inputs["Normal"])
    p.inputs["Roughness"].default_value = .95
    nt.links.new(p.outputs[0], sal.inputs[0])
    return m


tierra = mat_tierra("V14_Tierra", (.020, .011, .006), (.105, .060, .032), 14)
acolchado = mat_tierra("V14_Acolchado", (.045, .024, .012), (.20, .115, .06), 22)


def corteza_continua(nombre, tronco):
    """La corteza usa coordenadas del árbol y no de cada pieza: tronco y raíces comparten dibujo."""
    m, t = M[nombre], O[tronco]
    nt = m.node_tree
    sueltos = [n for n in nt.nodes if n.type.startswith("TEX_") and n.type not in ("TEX_COORD", "TEX_IMAGE") and not n.inputs["Vector"].is_linked]
    if not sueltos:
        return
    co, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = [1 / max(d, .1) for d in t.dimensions]
    nt.links.new(co.outputs["Object"], mp.inputs["Vector"])
    for n in sueltos:
        nt.links.new(mp.outputs[0], n.inputs["Vector"])


for m_, t_ in (("V7_Corteza_Haya", "V7_LIB_Haya_Tronco"), ("V7_Corteza_Roble", "V7_LIB_Roble_Tronco"), ("V7_Corteza_Abedul", "V7_LIB_Abedul_Tronco")):
    corteza_continua(m_, t_)

# --- 1. Jardineras del pabellón ----------------------------------------------
for jard, arbol, cx, cy in (("Jardinera_Pab_E", "V11_Mango", 1.96, -.70), ("Jardinera_Pab_O", "V11_Aguacate", -1.76, -1.12)):
    j, A = O[jard], 72
    borde = []
    for i in range(A):
        a = 2 * math.pi * i / A
        p = rayo(j, cx, cy, .40, (math.cos(a), math.sin(a), 0))
        borde.append(((p - Vector((cx, cy, .40))).length if p else .55) + .05)
    filas = []
    for k in range(9):
        t = (k + 1) / 9
        filas.append([(cx + borde[i] * t * math.cos(2 * math.pi * i / A), cy + borde[i] * t * math.sin(2 * math.pi * i / A),
                       .505 - .10 * t ** 1.6 + .012 * onda(2 * math.pi * i / A, k) * t) for i in range(A)])
    malla("V14_Tierra_" + jard, filas, tierra, NUEVO, (cx, cy, .515))
    raices("V14_Raices_" + arbol, .066, .20, 5, M["V11_Corteza"], NUEVO, cx, cy, .50, 4.0, .05)

# --- 2. Invernaderos -----------------------------------------------------------
Yc = -14.0  # centro de los arcos de la casa


def muro_interior(o, ang):
    """Radio de la cara del muro ondulado que mira a la tierra."""
    d = Vector((math.sin(ang), math.cos(ang), 0))
    p = rayo(o, d.x * 12.45, Yc + d.y * 12.45, .70, d)
    return math.hypot(p.x, p.y - Yc) if p else 13.15


for lado in (-1, 1):
    muro, vieja = O["Jardinera_Ondulada_%d" % lado], O["Jardinera_Tierra_%d" % lado]
    vs = [vieja.matrix_world @ v.co for v in vieja.data.vertices]
    an = [math.atan2(v.x, v.y - Yc) for v in vs]
    a0, a1, N = min(an), max(an), 90
    filas = []
    rad = [muro_interior(muro, a0 + (a1 - a0) * i / N) + .05 for i in range(N + 1)]
    v, c = [], []
    for i in range(N + 1):
        a = a0 + (a1 - a0) * i / N
        for k in range(8):
            r = 12.48 + (rad[i] - 12.48) * k / 7
            v.append((r * math.sin(a), Yc + r * math.cos(a), .755 + .018 * onda(a * 9 + k, k) - (.03 if k in (0, 7) else 0)))
    for i in range(N):
        for k in range(7):
            q = i * 8 + k
            c.append((q, q + 1, q + 9, q + 8))
    me = bpy.data.meshes.new("V14_Tierra_Inv_%d" % lado)
    me.from_pydata(v, [], c)
    me.materials.append(tierra)
    me.update()
    if me.polygons[0].normal.z < 0:
        me.flip_normals()
    for p in me.polygons:
        p.use_smooth = True
    NUEVO.objects.link(bpy.data.objects.new(me.name, me))
    movidas = 0
    for o in [o for o in bpy.context.scene.objects if o.name.startswith("Inv_") and "_%d_" % lado in o.name and o.instance_collection]:
        x, y = o.location.x, o.location.y - Yc
        r, a = math.hypot(x, y), math.atan2(x, y)
        lim = min(muro_interior(muro, a + d / r) for d in (-.2, -.1, 0, .1, .2)) - (.19 if "Planta" in o.name else .10) * o.scale[0]
        n = max(12.62, min(r, lim))
        if n < r - .005:
            o.location.x, o.location.y = n * math.sin(a), Yc + n * math.cos(a)
            movidas += 1
        if "Planta" not in o.name:
            o.location.z = .745  # sin maceta: nace de la superficie, antes estaba enterrada 20 cm
    # Los helechos (partículas) crecían de la tierra vieja: se retira solo si no los lleva.
    if len(vieja.particle_systems):
        im = vieja.matrix_world.inverted()
        for q in vieja.data.vertices:  # se estrecha hasta quedar dentro del muro
            w = vieja.matrix_world @ q.co
            r, a = math.hypot(w.x, w.y - Yc), math.atan2(w.x, w.y - Yc)
            if r > 12.7:
                n = min(muro_interior(muro, max(a0, min(a1, a + d))) for d in (-.03, -.015, 0, .015, .03)) - .06
                q.co = im @ Vector((n * math.sin(a), Yc + n * math.cos(a), w.z - .02))
            else:
                q.co = im @ Vector((w.x, w.y, w.z - .02))
        vieja.data.update()
    else:
        retirar(vieja)
    print("INVERNADERO", lado, "plantas recolocadas", movidas)

# --- 3. Árboles del jardín -------------------------------------------------------
# Se añade una vez a cada especie: todas sus copias la heredan sin coste de memoria.
SUELO = .055  # el origen de cada árbol está ~5 cm bajo la superficie
for esp, tronco, r0, n, mat in (("Haya", "V7_LIB_Haya_Tronco", .40, 7, "V7_Corteza_Haya"), ("Roble", "V7_LIB_Roble_Tronco", .53, 6, "V7_Corteza_Roble"),
                                ("Abedul", "V7_LIB_Abedul_Tronco", .195, 5, "V7_Corteza_Abedul"), ("Espino", "V7_LIB_Espino_Tronco", .115, 5, "V7_Corteza_Roble"),
                                ("Avellano", None, .16, 6, "V7_Corteza_Roble")):
    lib = bpy.data.collections["V7_LIB_" + esp]
    raices("V14_LIB_Raices_" + esp, r0, r0 * (1.9 if esp != "Avellano" else .9), n, M[mat], lib, z0=SUELO,
           largo=3.4 if r0 > .3 else 4.0, hundir=.10 + r0 * .35)
    R, s = r0 * 3.0 + .45, random.random() * 6
    filas = [[(R * t * (1 + .16 * onda(2 * math.pi * i / 48, s)) * math.cos(2 * math.pi * i / 48),
               R * t * (1 + .16 * onda(2 * math.pi * i / 48, s)) * math.sin(2 * math.pi * i / 48),
               SUELO + .035 - .16 * t ** 2.2) for i in range(48)] for t in (.25, .5, .7, .85, 1.0)]
    malla("V14_LIB_Tierra_" + esp, filas, tierra, lib, (0, 0, SUELO + .035))

# --- 4. Frutales sobre el caballón --------------------------------------------------
apoyos = [O[n] for n in ("V6_Swale_Caballon", "V6_Swale_Zanja_Acolchada", "V2_Terreno_Talud", "V3R_Terreno_Lejano") if n in O]
bpy.context.view_layer.update()


def suelo(x, y):
    z = [p.z for p in (rayo(o, x, y, 30) for o in apoyos) if p]
    return max(z) if z else None


for i in range(3):
    f, viejo = O["V6_Frutal_%d" % i], O.get("V6_Frutal_%d_Acolchado" % i)
    x, y = f.location.x, f.location.y
    f.location.z = suelo(x, y) - .02
    filas, s = [], i * 2.1
    for t in (.2, .4, .6, .8, 1.0):
        fila = []
        for k in range(48):
            a = 2 * math.pi * k / 48
            r = .85 * t * (1 + .13 * onda(a, s))
            px, py = x + r * math.cos(a), y + r * math.sin(a)
            fila.append((px, py, suelo(px, py) + (.06 if t < 1 else .0)))
        filas.append(fila)
    malla("V14_Acolchado_Frutal_%d" % i, filas, acolchado, NUEVO, (x, y, suelo(x, y) + .07))
    if viejo:
        retirar(viejo)
for o in [o for o in bpy.context.scene.objects if "_Gremio_" in o.name]:
    o.location.z = suelo(o.location.x, o.location.y) - .01

# --- 5. Defectos descubiertos al preparar la versión VR -------------------------------
# La torre se quedó sin suelo en planta baja al desplazarla en la V12.
if "V14_Suelo_Torre_PB" not in O:
    filas = [[(-2.04 + r * math.cos(2 * math.pi * i / 64), 8.79 + r * math.sin(2 * math.pi * i / 64), z) for i in range(64)]
             for r, z in ((1.0, 0.0), (1.95, 0.0), (1.95, -.20))]
    malla("V14_Suelo_Torre_PB", filas, M["rock_tile_floor"], NUEVO, (-2.04, 8.79, 0.0), suave=False)
# Dos losas ocupaban exactamente el mismo plano (parpadeo): se separan 4 mm.
if not O["Losa_Suelo"].get("v14"):
    O["Losa_Suelo"].location.z -= .004
    O["Losa_Suelo"]["v14"] = 1
bpy.context.view_layer.update()
print("V14 OK", len(NUEVO.objects))
