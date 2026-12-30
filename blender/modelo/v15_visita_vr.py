# -*- coding: utf-8 -*-
"""V15 · Correcciones tras la primera visita en VR. Se ejecuta con la V14 abierta (o su copia).

Autor del diseño: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

A. Invernaderos: tierra a 60 cm, murete a 65 cm, pasillo libre y plantas sin maceta.
B. Pabellón (la cúpula no cambia): franja de plantas continua pegada al vidrio y estanque adosado.
C. Torre: escalera nueva con las dos puertas libres y salida real al observatorio.
D. Kiva de esquina con bancos de adobe calentados por los humos.
E. Estancia del jardín, al suroriente.
Lo sustituido pasa a V15_Retirado (excluida). Nada se borra.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

O, M = bpy.data.objects, bpy.data.materials
random.seed(15)
rad, sen, cos = math.radians, math.sin, math.cos


def col(n, excluir=False):
    c = bpy.data.collections.get(n) or bpy.data.collections.new(n)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    for lc in bpy.context.view_layer.layer_collection.children:
        if lc.collection == c:
            lc.exclude = excluir
    return c


INV, PAB, TOR, KIV, EST = (col("V15_" + n) for n in ("Invernadero", "Pabellon", "Torre", "Kiva", "Estancia_SE"))
RET = col("V15_Retirado", True)
retirados, faltan = [], []


def retirar(*nombres):
    for n in nombres:
        o = O.get(n)
        if not o:
            faltan.append(n)
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        RET.objects.link(o)
        o.hide_render = True
        retirados.append(n)


def con(prefijo):
    """Objetos activos cuyo nombre empieza por el prefijo."""
    return [o for o in O if o.name.startswith(prefijo) and RET not in o.users_collection and not o.hide_render]


def mover(o, dx=0, dy=0, dz=0):
    o.matrix_world = Matrix.Translation((dx, dy, dz)) @ o.matrix_world


def obj(nombre, v, caras, mats, destino, suave=False, indices=None):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([tuple(p) for p in v], [], caras)
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(M[m] if isinstance(m, str) else m)
    if indices:
        me.polygons.foreach_set("material_index", indices)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    if suave:
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=rad(50))
    o = bpy.data.objects.new(nombre, me)
    destino.objects.link(o)
    return o


def barrido(nombre, filas, mat, destino, cerrado_perfil=True, tapas=True, suave=True, anillo=False):
    """Superficie entre secciones consecutivas (listas de puntos de igual longitud)."""
    v = [p for f in filas for p in f]
    n, k, c = len(filas[0]), len(filas), []
    for i in range(k if anillo else k - 1):
        for j in range(n if cerrado_perfil else n - 1):
            a, b, i2 = j, (j + 1) % n, (i + 1) % k
            c.append((i * n + a, i * n + b, i2 * n + b, i2 * n + a))
    if tapas and not anillo:
        c += [tuple(range(n)), tuple((k - 1) * n + j for j in range(n))]
    return obj(nombre, v, c, mat, destino, suave)


def caja(nombre, centro, medidas, mat, destino, giro=0.0, bisel=0.0):
    a, b, h = (m / 2 for m in medidas)
    v = [Vector((x, y, z)) for x in (-a, a) for y in (-b, b) for z in (-h, h)]
    R = Matrix.Translation(centro) @ Matrix.Rotation(giro, 4, "Z")
    o = obj(nombre, [R @ p for p in v], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat, destino)
    if bisel:
        md = o.modifiers.new("Bisel", "BEVEL")
        md.width, md.segments = bisel, 3
    return o


def tubo(nombre, puntos, r, mat, destino, n=10, cerrado=False):
    """Tubo de sección circular a lo largo de una línea."""
    P = [Vector(p) for p in puntos]
    filas = []
    for i, p in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        u = t.cross(Vector((0, 0, 1)))
        u = u.normalized() if u.length > .05 else Vector((1, 0, 0))
        w = u.cross(t).normalized()
        filas.append([p + (u * cos(2 * math.pi * k / n) + w * sen(2 * math.pi * k / n)) * r for k in range(n)])
    return barrido(nombre, filas, mat, destino)


def sector(nombre, c, r0, r1, a0, a1, z0, z1, mat, destino, paso=6.0):
    """Sector de corona circular macizo (ángulos en grados)."""
    n = max(1, int(math.ceil((a1 - a0) / paso)))
    filas = []
    for i in range(n + 1):
        a = rad(a0 + (a1 - a0) * i / n)
        filas.append([(c[0] + r * cos(a), c[1] + r * sen(a), z) for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1))])
    if a1 - a0 >= 359.9:
        return barrido(nombre, filas[:-1], mat, destino, suave=False, anillo=True)
    return barrido(nombre, filas, mat, destino, suave=False)


def planta(nombre, lib, x, y, z, esc, destino):
    e = bpy.data.objects.new(nombre, None)
    e.empty_display_size = .1
    e.instance_type, e.instance_collection = "COLLECTION", bpy.data.collections[lib]
    e.location, e.scale, e.rotation_euler = (x, y, z), (esc,) * 3, (0, 0, random.uniform(0, 6.28))
    destino.objects.link(e)
    return e


def ondas(a, s):
    return sen(3 * a + s) * .5 + sen(7 * a + 2 * s) * .3 + sen(13 * a + 3 * s) * .2


# =============================================================================
# A. INVERNADEROS
# =============================================================================
# Pasillo libre: fuera macetas grandes, repisas, sillones y mesitas ante las puertas.
for p in ("V11_Banano_-1_Mac", "V11_Banano_1_Mac", "V11_Papaya_-1_Mac", "V11_Papaya_1_Mac", "V11_Repisa", "V11_Orquidea",
          "Azulejo_-1_", "Azulejo_1_",   # azulejos sueltos que ya no seguían la jardinera
          "V9_Sillon_Rincon", "V9_Mesita_Rincon", "V9_Cojin_Rincon", "Inv_Planta_"):
    retirar(*[o.name for o in con(p)])
BAJA = .15
for s in (-1, 1):
    O["Jardinera_Ondulada_%d" % s].scale.z *= .65 / .83
    O["Murete_%d" % s].scale.z *= .65 / .95
    for n in ("V14_Tierra_Inv_%d", "Jardinera_Tierra_%d"):
        mover(O[n % s], dz=-BAJA)
    mover(O["Base_Vidrio_%d" % s], dz=-.30)
    t = O["Travesano_Inv_%d" % s]
    for v in t.data.vertices:  # sigue el nuevo plano del vidrio
        w = t.matrix_world @ v.co
        r = math.hypot(w.x, w.y + 14)
        f = (r + .07) / r
        v.co = t.matrix_world.inverted() @ Vector((w.x * f, (w.y + 14) * f - 14, w.z))
for o in con("V9_Montante_Inv_") + con("V9_Vidrio_Inv_"):
    im = o.matrix_world.inverted()
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        if w.z < 1.3:
            v.co = im @ (w - Vector((0, 0, .30)))
for p in ("Inv_Anthurium_", "Inv_Pachira_", "V10_Tomate_", "V11_Tabaco_"):
    for o in con(p):
        mover(o, dz=-BAJA)
# La bomba y el filtro de aguas grises estaban en el paso: a la celda botánica, bajo la tierra.
for n in ("Bomba_Gris_Tratada", "Filtro_Gris_Tratada"):
    o = O[n]
    w = o.matrix_world.translation
    r = math.hypot(w.x, w.y + 14)
    mover(o, w.x * (12.95 / r - 1), (w.y + 14) * (12.95 / r - 1), .04)
# Helechos sin maceta en lugar de las plantas en tiesto.
for s in (-1, 1):
    for i, g in enumerate((16.2, 18.2, 20.4, 22.5, 24.7, 26.6, 28.4)):
        r = 12.86 + .10 * sen(i * 2.1)
        planta("V15_Inv_Helecho_%d_%d" % (s, i), "LIB_fern_02", s * r * sen(rad(g)), -14 + r * cos(rad(g)), .585, .62, INV)

# =============================================================================
# B. PABELLÓN: franja de plantas + estanque adosado  (centro (0, -2), vidrio r 3,0)
# =============================================================================
CP = Vector((0, -2, 0))
RI, RE, ZT = 2.20, 2.90, .60          # franja: borde interior, exterior y cota de tierra
A0, A1 = 170.0, 370.0                 # de un invernadero al otro, por el sur
E0, E1 = 207.0, 333.0                 # tramo ocupado por el estanque
en = lambda r, a, z: Vector((CP.x + r * cos(rad(a)), CP.y + r * sen(rad(a)), z))  # noqa: E731

for p in ("Estanque_Int_", "Jardinera_Pab_", "V14_Tierra_Jardinera_Pab_", "Pab_Pachira", "Pab_Maceta", "Pab_Anthurium"):
    retirar(*[o.name for o in con(p)])
for n in ("Pabellon_Zocalo_O", "Pabellon_Zocalo_E"):
    O[n].scale.z *= .65 / .50


def franja_ext(a):
    """Borde exterior: en los extremos se abre hasta tocar la jardinera del invernadero."""
    d = max(0.0, 184 - a, a - 356)
    return RE + min(1, d / 6) * .52


angs = [A0 + (A1 - A0) * i / 200 for i in range(201)]
# Muro interior: 12 cm de cob, coronación redondeada a 65 cm; sobre el canal deja pasar el agua.
filas = []
for a in angs:
    paso = abs(a - 270) < 8.6
    z0 = .46 if paso else 0.0
    perfil = [(RI, z0), (RI, .61), (RI - .02, .64), (RI - .06, .655), (RI - .10, .64), (RI - .12, .61), (RI - .12, z0)]
    filas.append([en(r, a, z) for r, z in perfil])
barrido("V15_Franja_Muro", filas, "beige_wall_002", PAB)
# Testeros de la franja.
for k, a in (("O", A0), ("E", A1)):
    s = 1 if k == "O" else -1
    filas = []
    for i in range(13):
        r = RI - .12 + (franja_ext(a) + .02 - RI + .12) * i / 12
        filas.append([en(r, a + s * d / r * 57.3, z) for d, z in ((0, 0), (0, .61), (.02, .64), (.06, .655), (.10, .64), (.12, .61), (.12, 0))])
    barrido("V15_Franja_Testero_" + k, filas, "beige_wall_002", PAB)
# Tierra, con relieve suave y 4 cm por debajo de la coronación.
filas = []
for a in angs[1:-1]:
    f = []
    for j in range(11):
        t = j / 10
        r = RI - .01 + (franja_ext(a) + .03 - RI + .01) * t
        z = ZT - .02 + .035 * sen(math.pi * t) + .008 * ondas(rad(a) * 6 + t * 5, 1.7)
        f.append(en(r, a, z))
    filas.append(f)
barrido("V15_Franja_Tierra", filas, "V14_Tierra", PAB, cerrado_perfil=False, tapas=False)

# --- Estanque en media luna, pegado al muro de la franja ---
RA = RI - .12                         # cara de la franja que toca el agua


def orilla(a):
    t = (a - E0) / (E1 - E0)
    return RA - 1.05 * max(0.0, sen(math.pi * t)) ** .55


ea = [E0 + (E1 - E0) * (.5 - .5 * cos(math.pi * i / 90)) for i in range(91)]
curva = [en(orilla(a), a, 0) for a in ea]
normales = []
for i, p in enumerate(curva):
    t = (curva[min(i + 1, 90)] - curva[max(i - 1, 0)]).normalized()
    normales.append(Vector((-t.y, t.x, 0)))   # hacia el centro del pabellón


def franja_agua(d, z0, z1=None):
    """Punto a distancia d de la orilla hacia el salón, sin meterse en el muro de la franja."""
    out = []
    for p, n in zip(curva, normales):
        q = p + n * d
        v = q - CP
        if v.length > RA + .03:
            q = CP + v.normalized() * (RA + .03)
        out.append(Vector((q.x, q.y, z0)))
    return out


def tiras(nombre, defs, mat, suave=True, cerrar=False):
    lin = [franja_agua(d, z) for d, z in defs]
    return barrido(nombre, [list(f) for f in zip(*lin)], mat, PAB, cerrado_perfil=cerrar, tapas=cerrar, suave=suave)


tiras("V15_Estanque_Vaso", [(.24, 0), (.24, .43), (0, .43), (0, .03)], "V2_Azulejo", False)
tiras("V15_Estanque_Corona", [(.27, .43), (.29, .46), (.27, .495), (.22, .51), (.03, .51), (-.02, .495), (-.03, .46), (-.02, .43)], "beige_wall_002", True, True)
for nombre, z, mat in (("V15_Estanque_Agua", .37, "V2_Agua"), ("V15_Estanque_Fondo", .035, "gravel_floor")):
    filas = [[Vector((p.x, p.y, z)).lerp(en(RA + .01, a, z), t / 6) for t in range(7)] for p, a in zip(curva, ea)]
    barrido(nombre, filas, mat, PAB, cerrado_perfil=False, tapas=False)
# Azulejo del lado de la franja, bajo la coronación; abierto donde sale el canal.
for k, (b0, b1) in (("O", (E0, 261.4)), ("E", (278.6, E1))):
    filas = [[en(RA - .006, b0 + (b1 - b0) * i / 30, z) for z in (.03, .50)] for i in range(31)]
    barrido("V15_Estanque_Azulejo_" + k, filas, "V2_Azulejo", PAB, cerrado_perfil=False, tapas=False, suave=False)
# El canal hacia la piscina pasa por debajo de las plantas.
for n in ("V7_Canal_Lecho", "V7_Canal_Muro_-1", "V7_Canal_Muro_1", "V7_Canal_Agua"):
    o = O[n]
    im = o.matrix_world.inverted()
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        if w.y > -4.7:
            v.co = im @ Vector((w.x, -4.03, w.z))
caja("V15_Canal_Tapa", (0, -4.52, .485), (1.0, .82, .05), "V11_Piedra_Losa", PAB)
o = O["V7_Canal_Dintel_Fachada"]
mover(o, dz=-o.matrix_world.translation.z)
o.scale.z *= 4
mover(o, dz=.55)


def recolocar_islas(nombre, sitios):
    """Reparte los peces u hojas de una malla en posiciones nuevas del estanque."""
    o = O[nombre]
    bm = bmesh.new()
    bm.from_mesh(o.data)
    vistos, islas = set(), []
    for v0 in bm.verts:
        if v0 in vistos:
            continue
        pila, isla = [v0], []
        vistos.add(v0)
        while pila:
            v = pila.pop()
            isla.append(v)
            for e in v.link_edges:
                q = e.other_vert(v)
                if q not in vistos:
                    vistos.add(q)
                    pila.append(q)
        islas.append(isla)
    im = o.matrix_world.inverted()
    # Piezas sueltas de un mismo pez comparten centro: se agrupan por cercanía.
    grupos = []
    for isla in islas:
        c = sum((o.matrix_world @ v.co for v in isla), Vector()) / len(isla)
        g = next((g for g in grupos if (g[0] - c).xy.length < .22), None)
        if g:
            g[1].extend(isla)
        else:
            grupos.append([c, list(isla)])
    for i, (c, vs) in enumerate(grupos):
        r, a = sitios[i % len(sitios)]
        d = en(r, a, 0) - c
        for v in vs:
            w = o.matrix_world @ v.co
            v.co = im @ (w + Vector((d.x, d.y, 0)))
    bm.to_mesh(o.data)
    bm.free()
    return len(grupos)


recolocar_islas("Peces_Koi", [(1.55, 262), (1.75, 285), (1.45, 298), (1.8, 240), (1.35, 275), (1.7, 310), (1.85, 268), (1.6, 228)])
# Nenúfares nuevos: los antiguos estaban superpuestos y salían con manchas negras.
mat_nen = O["Nenufares"].data.materials[0]
retirar("Nenufares")
for k, (r, a, t) in enumerate([(1.80, 250, .17), (1.66, 243, .12), (1.74, 291, .18), (1.86, 304, .13), (1.88, 224, .12), (1.42, 256, .13), (1.55, 300, .11)]):
    c, giro_ = en(r, a, .379 + .001 * k), 40 * k
    b0 = [c + Vector((t * cos(rad(giro_ + g)), t * sen(rad(giro_ + g)), .004)) for g in range(14, 347, 12)]
    obj("V15_Nenufar_%d" % k, [c] + b0, [(0, n + 1, n + 2) for n in range(len(b0) - 1)], mat_nen, PAB)

# --- Árboles y plantas en la tierra de la franja, sin macetas ---


def trasplantar(nombre, a, r, x0, y0, z0, partes=()):
    """Lleva un árbol a la franja; las hojas se pliegan al llegar al vidrio."""
    d = en(r, a, ZT + .01) - Vector((x0, y0, z0))
    for n in (nombre, *partes):
        o = O[n]
        o.data = o.data.copy()
        im = o.matrix_world.inverted()
        for v in o.data.vertices:
            w = o.matrix_world @ v.co + d
            u = Vector((w.x, w.y + 2, 0))
            q = u.length
            if q > 2.62:
                u *= (2.62 + .28 * math.tanh((q - 2.62) / .28)) / q
            v.co = im @ Vector((u.x, u.y - 2, w.z))


trasplantar("V11_Mango", 341, 2.50, 1.96, -.70, .50, ["V14_Raices_V11_Mango"])
trasplantar("V11_Aguacate", 199, 2.50, -1.76, -1.12, .50, ["V14_Raices_V11_Aguacate"])
trasplantar("V11_Banano_-1", 222, 2.50, -5.015, -.66, .36)
trasplantar("V11_Banano_1", 318, 2.50, 5.015, -.66, .36)
trasplantar("V11_Papaya_-1", 244, 2.52, -5.66, -.87, .34)
trasplantar("V11_Papaya_1", 296, 2.52, 5.66, -.87, .34)
troncos = (199, 222, 244, 296, 318, 341)
i = 0
a = 174.0
while a < 367:
    if min(abs(a - t) for t in troncos) > 4.0:
        lib, esc = (("LIB_fern_02", .62), ("LIB_anthurium_botany_01", .80), ("LIB_fern_02", .50), ("LIB_pachira_b", .75))[i % 4]
        if 256 < a < 284 and lib == "LIB_pachira_b":
            lib, esc = "LIB_fern_02", .55   # en el eje del salón, plantas bajas: se ve la piscina
        p = en(2.54 + .09 * (-1) ** i, a, ZT + .005)
        planta("V15_Franja_Planta_%02d" % i, lib, p.x, p.y, p.z, esc, PAB)
        i += 1
    a += 5.2

# =============================================================================
# C. TORRE: escalera con las dos puertas libres
# =============================================================================
CT, RF = Vector((-2.04, 8.79, 0)), 1.62   # radio interior medido con el revoque
retirar("Escalera_Peldanos", "Escalera_Pasamanos", "Torre_Forjado_Obs")
et = lambda r, a, z: Vector((CT.x + r * cos(rad(a)), CT.y + r * sen(rad(a)), z))  # noqa: E731
H1, H2 = 3.386, 6.60
AI, AF = -58.0, 238.0                 # del canto este al canto oeste de la puerta: 296° de giro


def tramo(nombre, z0, z1, n):
    """n huellas entre dos rellanos; devuelve contrahuella y huella en la línea de paso."""
    ch, g = (z1 - z0) / (n + 1), (AF - AI) / n
    for i in range(n):
        z = z0 + ch * (i + 1)
        sector("%s_%02d" % (nombre, i + 1), CT, .10, RF + .03, AI + g * i - 1.0, AI + g * (i + 1), z - .055, z, "ES_Madera", TOR, 4)
    # Pasamanos en el muro: empieza y acaba fuera del vano de las puertas.
    p = []
    for k in range(61):
        a = AI + 6 + (AF - AI - 12) * k / 60
        p.append(et(RF - .075, a, z0 + ch * ((a - AI) / g + 1) + .88))
    tubo(nombre + "_Pasamanos", p, .021, "ES_Madera", TOR)
    for k in range(4, 60, 13):
        tubo(nombre + "_Soporte_%02d" % k, [p[k] - Vector((0, 0, .02)), et(RF + .02, AI + 6 + (AF - AI - 12) * k / 60, p[k].z - .07)], .009, "V11_Laton", TOR, 6)
    return ch, g


c1, g1 = tramo("V15_Esc_PB", 0.0, H1, 18)
c2, g2 = tramo("V15_Esc_PA", H1, H2, 17)
print("ESCALERA contrahuella %.3f / %.3f, giro %.1f / %.1f, huella a r=1,00: %.3f / %.3f, 2c+h %.3f" % (c1, c2, g1, g2, rad(g1), rad(g2), 2 * c1 + rad(g1)))
# El faldón exterior era un bloque macizo que tapaba el hueco entre las dos plantas.
bpy.ops.mesh.primitive_cylinder_add(vertices=72, radius=RF + .12, depth=3.0, location=(CT.x, CT.y, 3.85))
corte = bpy.context.object
corte.name = "V15_Corte_Faldon"
md = O["Torre_Faldon"].modifiers.new("V15_Hueco_Escalera", "BOOLEAN")
md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", corte
corte.hide_render = True
corte.display_type = "BOUNDS"
for c in list(corte.users_collection):
    c.objects.unlink(corte)
TOR.objects.link(corte)
# Rellano de planta alta, justo en la puerta.
sector("V15_Esc_Rellano_PA", CT, .10, RF + .03, AF - .5, AI + 360 + .5, H1 - .09, H1, "ES_Madera", TOR, 4)
# Telares de madera en las dos puertas: forran el grueso de muro y torre, que se veía negro.
for piso, z in (("PB", 0.0), ("PA", H1)):
    for lado, x in (("O", -2.585), ("E", -1.495)):
        caja("V15_Telar_%s_%s" % (piso, lado), (x, 6.90, z + 1.06), (.16, .74, 2.12), "ES_Madera", TOR)
    caja("V15_Telar_%s_D" % piso, (-2.04, 6.90, z + 2.16), (1.25, .74, .13), "ES_Madera", TOR)
# Observatorio: hueco de escalera donde no habría altura para la cabeza; el resto es suelo.
i_hueco = int((H2 - .15 - 2.05 - H1) / c2)     # primera huella con menos de 2,05 m libres
AH = AI + g2 * i_hueco
sector("V15_Obs_Suelo", CT, .10, RF + .03, AF - 360 - .5, AH, H2 - .15, H2, "ES_Madera", TOR, 4)
print("OBSERVATORIO suelo de %.0f a %.0f grados" % (AF - 360, AH))
tubo("V15_Obs_Baranda", [et(.34, AH - 1, H2 + 1.0), et(RF - .02, AH - 1, H2 + 1.0)], .024, "ES_Madera", TOR)
for k in range(9):
    r = .36 + 1.18 * k / 8
    tubo("V15_Obs_Barrote_%d" % k, [et(r, AH - 1, H2 - .02), et(r, AH - 1, H2 + 1.0)], .010, "ES_Madera", TOR, 6)

# =============================================================================
# D. KIVA DE ESQUINA CON BANCOS CALIENTES
# =============================================================================
CK, DK = Vector((2.50, 6.20, 0)), Vector((.40, .56, 0))   # eje nuevo y desplazamiento del humero
retirar("Kiva_Cuerpo", "Kiva_Interior_Hollin", "Kiva_Banco_Hogar", "Kiva_Chimenea",
        "V11_MesaAux", "V11_MesaAux_P", "V11_Pl_Salon2", "V11_Pl_Salon", "Salon_Planta")
for n in ("V5_Kiva_Conducto_Adobe", "Kiva_Conducto_Cubierta", "Kiva_Sombrerete"):
    mover(O[n], DK.x, DK.y)

n_mur = lambda x: math.sqrt(20.70 ** 2 - x * x) - 14                 # muro norte (arco)  # noqa: E731
E_P, E_D = Vector((2.43, .90, 0)), Vector((3.34 - 2.43, 6.43 - .90, 0)).normalized()  # muro este (recta)
E_N = Vector((-E_D.y, E_D.x, 0))                                       # hacia el salón


def al_muro(p, d):
    """Distancia desde p, en dirección d, al primero de los dos muros."""
    best = 9.0
    den = d.dot(E_N)
    if den < -1e-4:
        best = min(best, (E_P - p).dot(E_N) / den)
    q = p + Vector((0, 14, 0))
    b, c = q.dot(d), q.dot(q) - 20.70 ** 2
    t = -b + math.sqrt(max(0, b * b - c))
    return min(best, t) if t > 0 else best


def suave(x, a, b):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


NK = 120
muro_k = [al_muro(CK, Vector((cos(2 * math.pi * i / NK), sen(2 * math.pi * i / NK), 0))) for i in range(NK)]


def radio(i, rf, tope=None):
    """Sección de la kiva: redonda hacia el salón y fundida con las dos paredes en la esquina."""
    g = (360.0 * i / NK + 180) % 360 - 180
    s = suave(g, -78, -14) * (1 - suave(g, 104, 168))
    d = muro_k[i] + .06
    r = rf + max(0.0, d - rf) * s
    return min(r, d) if tope else r


perfil_k = [(.40, .93), (.60, .935), (.85, .925), (1.05, .88), (1.25, .79), (1.45, .67), (1.65, .545), (1.85, .45), (2.05, .395), (2.30, .365), (2.65, .35), (3.03, .345)]
filas = [[CK + Vector((cos(2 * math.pi * i / NK), sen(2 * math.pi * i / NK), 0)) * radio(i, r) + Vector((0, 0, z)) for i in range(NK)] for z, r in perfil_k]
cuerpo = barrido("V15_Kiva_Cuerpo", filas, ["beige_wall_002", "V3R_Hollin"], KIV)
# Hogar hueco y boca en arco, hacia el centro del salón (225°).
DB = Vector((cos(rad(225)), sen(rad(225)), 0))
LB = Vector((-DB.y, DB.x, 0))
CH = CK + DB * .24
ZH = .47
boca = [(-.29, ZH), (.29, ZH), (.29, .76)] + [(.29 * cos(rad(t)), .76 + .29 * sen(rad(t))) for t in range(10, 180, 10)] + [(-.29, .76)]
cb = barrido("V15_Corte_Boca", [[CK + DB * f + LB * x + Vector((0, 0, z)) for x, z in boca] for f in (.35, 1.4)], "V3R_Hollin", KIV, suave=False)
hf = [[CH + Vector((cos(2 * math.pi * i / 40), sen(2 * math.pi * i / 40), 0)) * (.46 * k) + Vector((0, 0, ZH + h)) for i in range(40)]
      for h, k in ((0, 1), (.18, 1), (.36, .93), (.52, .75), (.62, .48), (.66, .15))]
ch_ = barrido("V15_Corte_Hogar", hf, "V3R_Hollin", KIV, suave=False)
bpy.context.view_layer.update()
for corte in (ch_, cb):
    md = cuerpo.modifiers.new("Corte", "BOOLEAN")
    md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", corte
bpy.context.view_layer.update()
nueva = bpy.data.meshes.new_from_object(cuerpo.evaluated_get(bpy.context.evaluated_depsgraph_get()))
cuerpo.modifiers.clear()
cuerpo.data = nueva
nueva.materials.clear()
nueva.materials.append(M["beige_wall_002"])
nueva.materials.append(M["V3R_Hollin"])
for p in nueva.polygons:
    q = p.center - CH
    p.material_index = 1 if (q.xy.length < .47 and ZH - .01 < p.center.z < ZH + .67) else 0
    p.use_smooth = p.material_index == 0
nueva.set_sharp_from_angle(angle=rad(40))
for c in (ch_, cb):
    bpy.data.objects.remove(c)
# Dovela de barro que remarca la boca.
r_ = CK + DB * .90
filas = []
for t in range(-1, 20):
    a = rad(t * 10)
    x, z = (.29 * cos(a), .76 + .29 * sen(a)) if 0 <= t <= 18 else ((.29 if t < 0 else -.29), ZH)
    n = Vector((cos(a), sen(a))) if 0 <= t <= 18 else Vector((1 if t < 0 else -1, 0))
    fila = []
    for d, f in ((-.005, -.06), (.055, -.06), (.065, .0), (.055, .045), (.0, .05), (-.005, .03)):
        xx, zz = x + n[0] * d, z + n[1] * d
        # la profundidad sigue la curva del cuerpo a esa altura
        prof = .92 if zz < .9 else .92 - (zz - .9) * .22
        fila.append(CK + DB * (math.sqrt(max(.01, prof ** 2 - xx * xx)) + f) + LB * xx + Vector((0, 0, zz)))
    filas.append(fila)
barrido("V15_Kiva_Dovela", filas, "V9_Terracota", KIV)

# --- Base del hogar y bancos: mismo canto redondeado, asiento a 45 cm ---
NARIZ = [(-.03, 0), (0, .05), (0, .37), (-.012, .415), (-.045, .443), (-.09, .452)]
filas = []
for i in range(NK):
    d = Vector((cos(2 * math.pi * i / NK), sen(2 * math.pi * i / NK), 0))
    r = min(1.30, muro_k[i] + .06)
    filas.append([CK + d * (r + e) + Vector((0, 0, z)) for e, z in NARIZ] + [CK + d * .2 + Vector((0, 0, .452))])
barrido("V15_Kiva_Hogar", filas, "beige_wall_002", KIV, cerrado_perfil=False, anillo=True)

FONDO = .62
PERFIL_B = [(FONDO + e, z) for e, z in NARIZ] + [(.22, .455), (.175, .50), (.145, .80), (.125, .90), (.09, .935), (.04, .945), (-.06, .945), (-.06, 0)]


def banco(nombre, punto, u0, u1, extremo):
    """Banco adosado: punto(u, d) = lugar a distancia d del muro. El extremo libre se redondea."""
    n, filas = 48, []
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        e = abs(u - extremo)
        k = 1.0 if e > .30 else math.sqrt(max(0.0, 1 - (1 - e / .30) ** 2))
        filas.append([punto(u, d if d <= 0 else max(-.02, d - (1 - k) * .30 - (.06 if e < 1e-6 else 0))) + Vector((0, 0, z if e > .001 else min(z, .93))) for d, z in PERFIL_B])
    return barrido(nombre, filas, "beige_wall_002", KIV)


pn = lambda u, d: Vector(((20.70 - d) * sen(u / 20.70), (20.70 - d) * cos(u / 20.70) - 14, 0))  # noqa: E731
pe = lambda u, d: E_P + E_D * u + E_N * d  # noqa: E731
N0, E0b = -.92, 3.22
banco("V15_Banco_Norte", pn, N0, 2.3, N0)
banco("V15_Banco_Este", pe, E0b, 5.0, E0b)


def colchoneta(nombre, punto, u0, u1, mat):
    n, filas = 24, []
    for i in range(n + 1):
        t = i / n
        k = min(1, min(t, 1 - t) / .06)
        k = math.sqrt(max(0, 1 - (1 - k) ** 2))
        u = u0 + (u1 - u0) * t
        m, h = .385, .19 * (.75 + .25 * k)
        filas.append([punto(u, m + x * h) + Vector((0, 0, .455 + z * (.35 + .65 * k))) for x, z in
                      ((-1, 0), (-1.03, .025), (-1, .052), (-.9, .066), (0, .072), (.9, .066), (1, .052), (1.03, .025), (1, 0))])
    return barrido(nombre, filas, mat, KIV)


colchoneta("V15_Colchoneta_N0", pn, -.55, .28, "V11_Oliva")
colchoneta("V15_Colchoneta_N1", pn, .33, 1.16, "V11_Oliva")


def cojin(nombre, pos, rumbo, mat, lado=.44):
    """Cojín apoyado en el respaldo; rumbo = ángulo hacia el que mira."""
    n, filas = 16, []
    for i in range(n + 1):
        v = -1 + 2 * i / n
        f = []
        for j in range(2 * n):
            t = 2 * math.pi * j / (2 * n)
            x = cos(t)
            g = .075 * (1 - abs(v) ** 3.5) ** .6 * (1 - abs(x) ** 3.5) ** .6
            f.append(Vector((x * lado / 2 * (1 - .05 * (1 - abs(v))), g * (1 if sen(t) > 0 else -1), v * lado / 2)))
        filas.append(f)
    R = Matrix.Translation(pos) @ Matrix.Rotation(rumbo - math.pi / 2, 4, "Z") @ Matrix.Rotation(rad(-16), 4, "X")
    return barrido(nombre, [[R @ p for p in f] for f in filas], mat, KIV)


def en_banco(p, u, d, z):
    q = p(u, d)
    return Vector((q.x, q.y, z))


cojin("V15_Cojin_0", en_banco(pn, -.42, .27, .745), rad(-90), "V11_Textil_Terracota")
cojin("V15_Cojin_1", en_banco(pn, 1.0, .27, .745), rad(-90), "V11_Lino_Crema")
cojin("V15_Cojin_2", en_banco(pe, 3.95, .27, .70), rad(171), "V11_Textil_Mostaza")
# Lámpara: del velador retirado al extremo del banco este.
for n in ("V11_Lampara_Salon_Pie", "V11_Lampara_Salon_Pantalla", "V11_Lampara_Salon_Luz"):
    mover(O[n], dx=-.05, dz=-.085)

# --- Técnica: registros de limpieza, compuerta, toma de aire y circuito de humos ---


def disco(nombre, p, d, r, g, mat):
    return tubo(nombre, [p - d * .01, p + d * g], r, mat, KIV, 24)


disco("V15_Registro_Limpieza_N", en_banco(pn, -.30, FONDO, .20), Vector((0, -1, 0)), .065, .012, "V11_Laton")
disco("V15_Registro_Limpieza_N2", en_banco(pn, 1.05, FONDO, .20), Vector((0, -1, 0)), .065, .012, "V11_Laton")
disco("V15_Registro_Limpieza_E", en_banco(pe, 3.75, FONDO, .20), E_N, .065, .012, "V11_Laton")
q = CK + Vector((cos(rad(200)), sen(rad(200)), 0)) * .50 + Vector((0, 0, 1.62))
tubo("V15_Kiva_Compuerta", [q, q + Vector((cos(rad(200)), sen(rad(200)), 0)) * .17], .011, "V11_Laton", KIV, 8)
disco("V15_Kiva_Compuerta_Pomo", q + Vector((cos(rad(200)), sen(rad(200)), 0)) * .16, Vector((cos(rad(200)), sen(rad(200)), 0)), .028, .035, "ES_Madera")
caja("V15_Kiva_Toma_Aire", CK + DB * 1.302 + Vector((0, 0, .16)), (.22, .012, .08), "V11_Laton", KIV, giro=rad(135))
ruta = [CH + Vector((0, 0, .60)), CK + DB * .1 + Vector((-.45, .05, .30))]
ruta += [en_banco(pn, u / 10, .46, .17) for u in range(16, -7, -2)] + [en_banco(pn, u / 10, .20, .30) for u in range(-6, 21, 2)]
ruta += [en_banco(pe, u / 10, .20, .30) for u in range(50, 33, -2)] + [en_banco(pe, u / 10, .46, .17) for u in range(34, 47, 2)]
ruta += [CK + Vector((.12, -.1, .35)), CK + Vector((.05, .02, 1.2)), CK + Vector((0, 0, 3.0))]
hum = tubo("V15_Esquema_Humero", ruta, .05, "V11_Textil_Terracota", KIV, 8)
hum.hide_render = hum.hide_viewport = True
print("HUMERO longitud %.1f m" % sum((ruta[i + 1] - ruta[i]).length for i in range(len(ruta) - 1)))
print("RUTA", [[round(c, 2) for c in p] for p in ruta])
# Fuego dentro del hogar nuevo.
d = CH + Vector((0, 0, ZH + .01)) - Vector((2.09, 5.645, .33))
for n in ("Kiva_Lena", "Point.016"):
    mover(O[n], *d)

# --- Alrededores: librería al muro oeste, rincón de lectura y cuadro ---
an = rad(90 + 9.2)
giro = Matrix.Translation((-3.215, 5.72, 0)) @ Matrix.Rotation(an, 4, "Z") @ Matrix.Diagonal((.76, 1, 1, 1)) @ Matrix.Translation((-.05, -6.84, 0))
for o in con("V12_Libr") + con("V12_Lamp_Sal") + con("V12_Pl_Sal"):
    o.matrix_world = giro @ o.matrix_world
for o in con("V12_Butaca_B") + con("V12_Aux2") + con("V12_Alf_Sal2") + con("V12_Colg_Sal2"):
    mover(o, dx=-.05, dy=-.45)
for o in con("V12_Cuadro_Sal_"):
    mover(o, dy=-.20)      # estaba embebido en el muro
# Muebles que se veían huecos: el casco de las butacas era un cuenco abierto y los cojines
# tenían las esquinas mal cerradas.
for n in ("V11_Butaca_A_Cuerpo", "V12_Butaca_B_Cuerpo", "V11_ButacaH_Cuerpo"):
    bm = bmesh.new()
    bm.from_mesh(O[n].data)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(O[n].data)
    bm.free()
for o in con("V11_") + con("V12_"):
    if o.type == "MESH" and ("_Coj" in o.name or "_Almohada" in o.name or o.name[:12] == "V11_Sofa_C" + o.name[10:12] and o.name[10:11].isdigit()):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        h = bmesh.ops.convex_hull(bm, input=bm.verts)   # un cojín es convexo: la envolvente lo cierra
        sobra = {e for e in h["geom_interior"] + h["geom_unused"] if isinstance(e, bmesh.types.BMVert)}
        nuevas = {f for f in h["geom"] if isinstance(f, bmesh.types.BMFace)}
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in nuevas], context="FACES_ONLY")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v in sobra or not v.link_faces], context="VERTS")
        bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
        for p in o.data.polygons:
            p.use_smooth = True
        o.data.set_sharp_from_angle(angle=rad(60))
# Plantas que salían del suelo en otras estancias: ahora en maceta de barro.
for pl, mac in (("V11_Pl_Huesp", "V11_Papaya_1_Mac"), ("V12_Pl_BPB", "V11_Papaya_-1_Mac")):
    p = O[pl].matrix_world.translation.copy()
    c0 = O[mac].matrix_world.translation.copy()
    for suf in ("", "_T"):
        s_ = O[mac + suf]
        c = bpy.data.objects.new("V15_Maceta_%s%s" % (pl, suf), s_.data)
        c.matrix_world = Matrix.Translation((p.x, p.y, .02)) @ Matrix.Diagonal((.72, .72, .72, 1)) @ Matrix.Translation((-c0.x, -c0.y, 0)) @ s_.matrix_world
        KIV.objects.link(c)
    mover(O[pl], dz=.24)

# =============================================================================
# E. ESTANCIA DEL JARDÍN (suroriente)
# =============================================================================
R0, R1 = 2.00, 2.38
dg = bpy.context.evaluated_depsgraph_get()
terr = O["V2_Terreno_Talud"]


def suelo(x, y):
    im = terr.matrix_world.inverted()
    h = terr.evaluated_get(dg).ray_cast(im @ Vector((x, y, 30)), im.to_3x3() @ Vector((0, 0, -1)))
    return (terr.matrix_world @ h[1]).z if h[0] else -.5


def relieve(x, y):
    c = [suelo(x + q * cos(rad(a)), y + q * sen(rad(a))) for q in (1.3, 2.6) for a in range(0, 360, 20)]
    return max(c) - min(c)


# Sitio más llano del suroriente, lejos del borde de la piscina y del camino.
CE = min((Vector((x / 2, y / 2, 0)) for x in range(32, 43) for y in range(-34, -18)), key=lambda p: relieve(p.x, p.y))
print("SITIO", tuple(CE), "desnivel %.2f" % relieve(CE.x, CE.y))
cotas = [suelo(CE.x + 2.6 * cos(rad(a)), CE.y + 2.6 * sen(rad(a))) for a in range(0, 360, 15)]
ZE, ZB = max(cotas) + .08, min(cotas) - .35
print("ESTANCIA suelo %.2f, terreno %.2f a %.2f" % (ZE, min(cotas), max(cotas)))
sector("V15_Est_Zocalo", CE, 0.02, R1 + .10, 0, 360, ZB, ZE - .02, "V4_Canto_Rodado", EST, 7.5)
sector("V15_Est_Suelo", CE, 0.02, R1, 0, 360, ZE - .02, ZE, "V11_Suelo_Barro", EST, 7.5)
HM = 2.35
PUERTA, VENT_S, VENT_O, VENT_E = (134, 162), (238, 302), (190, 216), (342, 12 + 360)
huecos = [(PUERTA, 0, 2.05), (VENT_S, .48, 1.95), (VENT_O, .95, 1.75), (VENT_E, .95, 1.75)]
cortes = sorted({0, 360} | {b % 360 for (a, _, _) in huecos for b in a})
for i in range(len(cortes) - 1):
    a, b = cortes[i], cortes[i + 1]
    m = (a + b) / 2
    h = next((h for h in huecos if h[0][0] < m < h[0][1] or h[0][0] < m + 360 < h[0][1]), None)
    if not h:
        sector("V15_Est_Muro_%d" % i, CE, R0, R1, a, b, ZE - .02, ZE + HM, "PH_Revoque_Tierra", EST, 4)
        continue
    if h[1]:
        sector("V15_Est_Antepecho_%d" % i, CE, R0, R1, a, b, ZE - .02, ZE + h[1], "PH_Revoque_Tierra", EST, 4)
    sector("V15_Est_Dintel_%d" % i, CE, R0, R1, a, b, ZE + h[2], ZE + HM, "PH_Revoque_Tierra", EST, 4)
ee = lambda r, a, z: Vector((CE.x + r * cos(rad(a)), CE.y + r * sen(rad(a)), ZE + z))  # noqa: E731
for k, ((a, b), z0, z1) in enumerate(huecos):
    for j, x in enumerate((a, b)):
        sector("V15_Est_Jamba_%d%d" % (k, j), CE, R0 + .10, R1 - .06, x - (0 if j == 0 else 1.6), x + (1.6 if j == 0 else 0), ZE + z0, ZE + z1, "ES_Madera", EST)
    sector("V15_Est_Cabezal_%d" % k, CE, R0 - .03, R1 + .03, a - 3, b + 3, ZE + z1, ZE + z1 + .09, "ES_Madera", EST)
    if z0:
        sector("V15_Est_Alfeizar_%d" % k, CE, R0 - .04, R1 + .05, a - 1, b + 1, ZE + z0 - .035, ZE + z0, "ES_Madera", EST)
        sector("V15_Est_Vidrio_%d" % k, CE, R0 + .19, R0 + .205, a, b, ZE + z0, ZE + z1, "ES_Vidrio", EST, 4)
        for x in ([254, 270, 286] if k == 1 else []):
            sector("V15_Est_Montante_%d" % x, CE, R0 + .15, R0 + .24, x - .7, x + .7, ZE + z0, ZE + z1, "ES_Madera", EST)
# Puerta abierta hacia dentro, pegada al muro.
b0 = ee(R0 + .06, PUERTA[0] + 1.6, 0)
dirp = Vector((cos(rad(PUERTA[0] + 200)), sen(rad(PUERTA[0] + 200)), 0))
caja("V15_Est_Puerta", b0 + dirp * .43 + Vector((0, 0, 1.01)), (.86, .045, 2.0), "ES_Madera", EST, giro=rad(PUERTA[0] + 200))
# Cubierta recíproca de rollizos con anillo de luz y manto de sedum.
NR = 14
for k in range(NR):
    a = 360 * k / NR
    tubo("V15_Est_Rollizo_%02d" % k, [ee(R1 + .42, a, HM + .02), ee(.34, a + 14, HM + .86)], .062, "ES_Madera", EST, 10)
niv = [(R1 + .50, HM + .09), (1.7, HM + .42), (1.0, HM + .74), (.40, HM + .98)]
barrido("V15_Est_Entablado", [[ee(r, a, z) for a in range(0, 360, 6)] for r, z in niv], "V11_Techo_Madera", EST, tapas=False)
barrido("V15_Est_Sedum", [[ee(r, a, z + d) for a in range(0, 360, 6)] for r, z, d in [(R1 + .50, HM + .09, .02), (R1 + .52, HM + .09, .14)] + [(r, z, .19) for r, z in niv[1:]] + [(.40, HM + .98, .01)]], "V2_Sedum", EST, tapas=False)
sector("V15_Est_Aro_Luz", CE, .36, .44, 0, 360, ZE + HM + .92, ZE + HM + 1.24, "ES_Madera", EST, 9)
sector("V15_Est_Lucernario", CE, .01, .46, 0, 360, ZE + HM + 1.24, ZE + HM + 1.26, "ES_Vidrio", EST, 9)
# Interior: banco-cama ante la ventana sur, mesa, alfombra y luz.
sector("V15_Est_Banco", CE, R0 - .80, R0 + .02, 226, 314, ZE, ZE + .40, "PH_Revoque_Tierra", EST, 4)
sector("V15_Est_Colchon", CE, R0 - .77, R0 - .04, 228, 312, ZE + .40, ZE + .50, "V11_Lino_Crema", EST, 4)
for k, (a, m) in enumerate(((233, "V11_Oliva"), (307, "V11_Textil_Terracota"))):
    p = ee(R0 - .22, a, .73)
    c = cojin("V15_Est_Cojin_%d" % k, p, rad(a + 180), m)
    KIV.objects.unlink(c)
    EST.objects.link(c)
sector("V15_Est_Alfombra", CE + Vector((0, .1, 0)), .01, .95, 0, 360, ZE, ZE + .015, "V11_Yute", EST, 9)
sector("V15_Est_Mesa", CE + Vector((.35, .55, 0)), .01, .30, 0, 360, ZE + .42, ZE + .45, "V9_Madera_Clara", EST, 9)
for k in range(3):
    a = rad(120 * k + 20)
    q = Vector((CE.x + .35, CE.y + .55, ZE))
    tubo("V15_Est_Mesa_Pata_%d" % k, [q + Vector((.22 * cos(a), .22 * sen(a), .015)), q + Vector((.14 * cos(a), .14 * sen(a), .42))], .016, "V9_Madera_Clara", EST, 8)
l = bpy.data.lights.new("V15_Est_Luz", "POINT")
l.energy, l.color, l.shadow_soft_size = 70, (1, .74, .48), .12
lo = bpy.data.objects.new("V15_Est_Luz", l)
lo.location = ee(0, 0, 2.15)
EST.objects.link(lo)
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=.13)
me = bpy.data.meshes.new("V15_Est_Farol")
bm.to_mesh(me)
bm.free()
me.materials.append(O["V12_Colg_Sal2_Bombilla"].data.materials[0])
f_ = bpy.data.objects.new("V15_Est_Farol", me)
f_.location = ee(0, 0, 2.15)
EST.objects.link(f_)
f_.visible_shadow = False
tubo("V15_Est_Farol_Cable", [ee(0, 0, 2.27), ee(0, 0, HM + 1.0)], .005, "ES_Madera", EST, 6)
sector("V15_Est_Farol_Cruceta", CE, .0, .40, 40, 44, ZE + HM + .985, ZE + HM + 1.02, "ES_Madera", EST)
# Sendero de losas desde el camino de entrada.
p0, p1 = Vector((11.4, -7.4, 0)), ee(R1 + .55, 148, 0)
largo = (p1 - p0).to_2d().length
for k in range(int(largo / .62) + 1):
    t = k * .62 / largo
    x = p0.x + (p1.x - p0.x) * t + .22 * sen(t * math.pi * 2)
    y = p0.y + (p1.y - p0.y) * t + .22 * sen(t * math.pi)
    z = suelo(x, y)
    n = 9
    base = [(x + (.27 + .05 * sen(j * 2.3 + k)) * cos(2 * math.pi * j / n), y + (.27 + .05 * cos(j * 1.7 + k)) * sen(2 * math.pi * j / n)) for j in range(n)]
    barrido("V15_Est_Losa_%02d" % k, [[(a, b, z - .08) for a, b in base], [(a, b, z + .025) for a, b in base]], "V11_Piedra_Losa", EST, suave=False)
sector("V15_Est_Umbral", CE, R1 + .08, R1 + .62, 132, 164, ZB, ZE - .10, "V11_Piedra_Losa", EST)

bpy.context.view_layer.update()
print("V15 LISTA. Retirados:", len(retirados), "faltan:", faltan)
