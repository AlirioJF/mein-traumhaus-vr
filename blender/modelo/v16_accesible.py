# -*- coding: utf-8 -*-
"""V16 · Casa accesible: se recorre entera, se entra y se sale andando. Requiere la V15 abierta (o su copia).

Autor del diseño: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

A. Jardineras: un solo bancal continuo de extremo a extremo, con curvas suaves; tierra de
   80 cm o más y paso libre de 1,20 m o más.
B. Balcones nuevos: delante de su puerta, sin chocar con las alcobas, el peto ni los colectores.
C. Puertas de paso abiertas y umbrales despejados (zócalo, terreno y contrafuerte que los tapaban).
D. Anchos de paso interiores: pasillo alto y cocina.
Lo sustituido pasa a V16_Retirado (excluida). Nada se borra.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

O, M = bpy.data.objects, bpy.data.materials
random.seed(16)
rad, sen, cos = math.radians, math.sin, math.cos


def col(n, excluir=False):
    c = bpy.data.collections.get(n) or bpy.data.collections.new(n)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    for lc in bpy.context.view_layer.layer_collection.children:
        if lc.collection == c:
            lc.exclude = excluir
    return c


JAR, BAL, PAS = (col("V16_" + n) for n in ("Jardin_Interior", "Balcones", "Pasos"))
RET = col("V16_Retirado", True)
faltan = []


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


def con(prefijo):
    """Objetos activos cuyo nombre empieza por el prefijo."""
    vivos = {o.name for o in bpy.context.view_layer.objects}
    return [o for o in O if o.name.startswith(prefijo) and o.name in vivos and not o.hide_render]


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
# A. BANCAL CONTINUO: invernadero oeste + pabellón + invernadero este
# =============================================================================
# Murete interior a r 12,45 y fachada a r 14,95 del centro de la casa (0, -14): 2,50 m.
# Reparto: 95 cm de tierra + 12 cm de muro + 1,42 m de paso.
CP = Vector((0, -2, 0))
R_MUR, R_TIERRA, MURO, ZT = 12.46, 13.41, .12, .60
RI, RE = 2.06, 2.90                    # pabellón: 84 cm de tierra hasta el zócalo del vidrio
TH_FIN = 27.0                          # grados; deja más de 1,3 m ante las puertas de los extremos
E0, E1 = 207.0, 333.0
casa = lambda r, g, z=0.0: Vector((r * sen(rad(g)), -14 + r * cos(rad(g)), z))  # noqa: E731
en = lambda r, a, z=0.0: Vector((CP.x + r * cos(rad(a)), CP.y + r * sen(rad(a)), z))  # noqa: E731

for p in ("V15_Franja_", "V15_Estanque_", "V15_Canal_Tapa", "V15_Inv_Helecho", "Jardinera_Ondulada_", "V14_Tierra_Inv_", "Jardinera_Tierra_"):
    retirar(*[o.name for o in con(p)])


# Esquina donde el murete del invernadero toca el vidrio del pabellón. El borde del bancal
# la rodea en arco: así la tierra no se estrecha y la curva no tiene quiebros.
ESQ = next(casa(R_MUR, -g / 100) for g in range(1600, 1000, -1) if (casa(R_MUR, -g / 100) - CP).length < RE + .02)
u0 = math.atan2(ESQ.y + 14, ESQ.x)            # dirección radial de la casa
u1 = math.atan2(CP.y - ESQ.y, CP.x - ESQ.x)   # hacia el centro del pabellón
G1 = -math.degrees(math.atan2(ESQ.x, ESQ.y + 14))


def espejar(mitad, medio):
    return mitad + medio + [Vector((-p.x, p.y, 0)) for p in reversed(mitad)]


def linea_interior():
    """Borde de la tierra hacia el paso, de oeste a este (z = 0)."""
    oeste = [casa(R_TIERRA, -TH_FIN + (TH_FIN - G1) * i / 40) for i in range(40)]
    codo = []
    for i in range(41):
        t = i / 40
        s_ = t * t * (3 - 2 * t)
        r = (R_TIERRA - R_MUR) * (1 - s_) + (RE + .02 - RI) * s_
        a = u0 + (u1 - u0) * t
        codo.append(ESQ + Vector((cos(a), sen(a), 0)) * r)
    q = codo[-1] - CP
    a1 = (math.degrees(math.atan2(q.y, q.x)) + 360) % 360
    medio = [en(RI, a1 + (540 - 2 * a1) * i / 121) for i in range(1, 121)]
    L = espejar(oeste + codo, medio)
    for _ in range(6):   # suaviza la unión de los tramos
        L = [L[0]] + [(L[k - 1] + L[k] * 2 + L[k + 1]) / 4 for k in range(1, len(L) - 1)] + [L[-1]]
    return L, a1


def linea_exterior(a1):
    """Borde contra el murete y el vidrio, con el mismo número de puntos."""
    oeste = [casa(R_MUR, -TH_FIN + (TH_FIN - G1) * i / 40) for i in range(40)]
    return espejar(oeste + [ESQ.copy() for _ in range(41)], [en(RE, a1 + (540 - 2 * a1) * i / 121) for i in range(1, 121)])


INT, a1_ = linea_interior()
EXT = linea_exterior(a1_)


def a_segmento(p, a, b):
    d = b - a
    t = max(0, min(1, (p - a).dot(d) / max(d.length_squared, 1e-9)))
    return (p - a - d * t).length


BORDE = [EXT[0]] + [q for i, q in enumerate(EXT[1:], 1) if (q - EXT[i - 1]).length > 1e-4]
ancho = [min(a_segmento(p, BORDE[i], BORDE[i + 1]) for i in range(len(BORDE) - 1)) for p in INT]
print("TIERRA ancho mínimo %.2f m, máximo %.2f m" % (min(ancho), max(ancho)))


def normal(L, i):
    t = (L[min(i + 1, len(L) - 1)] - L[max(i - 1, 0)]).normalized()
    return Vector((-t.y, t.x, 0))       # a la izquierda del avance oeste-este: hacia el paso


# Contorno del muro: testero oeste, borde del paso y testero este, con esquinas redondeadas.
RE_ = .34


def testero(s):
    """Del murete al borde de la tierra en un extremo, con esquina de 34 cm de radio."""
    g = TH_FIN * s
    dg = math.degrees(RE_ / R_TIERRA) * (1 if s < 0 else -1)
    c = casa(R_TIERRA - RE_, g + dg)
    u, v = (casa(1, g, 0) + Vector((0, 14, 0))).normalized(), Vector((cos(rad(g)), -sen(rad(g)), 0)) * (1 if s < 0 else -1)
    P = [casa(R_MUR - .02 + (R_TIERRA - RE_ - R_MUR + .02) * i / 8, g) for i in range(8)]
    P += [c - v * (RE_ * cos(rad(q))) + u * (RE_ * sen(rad(q))) for q in range(0, 91, 9)]
    return P


CONT = testero(-1) + INT[7:-7] + list(reversed(testero(1)))
filas = []
for i, p in enumerate(CONT):
    n = normal(CONT, i)
    q = p - CP
    a = (math.degrees(math.atan2(q.y, q.x)) + 360) % 360
    z0 = .46 if abs(a - 270) < 9.2 and q.length < 2.3 else 0.0   # el agua pasa por debajo
    filas.append([p + n * d + Vector((0, 0, z)) for d, z in ((0, z0), (0, .61), (.02, .64), (.06, .655), (.10, .64), (MURO, .61), (MURO, z0))])
barrido("V16_Bancal_Muro", filas, "beige_wall_002", JAR)
filas = []
for i, (p, q) in enumerate(zip(INT, EXT)):
    f = []
    for j in range(13):
        t = j / 12
        w = p.lerp(q, -.02 + 1.05 * t)
        w.z = ZT - .02 + .035 * sen(math.pi * t) + .008 * ondas(i * .16 + t * 5, 1.7)
        f.append(w)
    filas.append(f)
barrido("V16_Bancal_Tierra", filas, "V14_Tierra", JAR, cerrado_perfil=False, tapas=False)

# --- Estanque, adosado al bancal ---
RA = RI - MURO


def orilla(a):
    t = (a - E0) / (E1 - E0)
    return RA - 1.0 * max(0.0, sen(math.pi * t)) ** .55


ea = [E0 + (E1 - E0) * (.5 - .5 * cos(math.pi * i / 90)) for i in range(91)]
curva = [en(orilla(a), a) for a in ea]
nor = [normal(curva, i) for i in range(91)]


def tiras(nombre, defs, mat, suave=True, cerrar=False):
    lin = []
    for d, z in defs:
        fila = []
        for p, n in zip(curva, nor):
            v = p + n * d - CP
            if v.length > RA + .03:
                v = v.normalized() * (RA + .03)
            fila.append(Vector((CP.x + v.x, CP.y + v.y, z)))
        lin.append(fila)
    return barrido(nombre, [list(f) for f in zip(*lin)], mat, JAR, cerrado_perfil=cerrar, tapas=cerrar, suave=suave)


tiras("V16_Estanque_Vaso", [(.24, 0), (.24, .43), (0, .43), (0, .03)], "V2_Azulejo", False)
tiras("V16_Estanque_Corona", [(.27, .43), (.29, .46), (.27, .495), (.22, .51), (.03, .51), (-.02, .495), (-.03, .46), (-.02, .43)], "beige_wall_002", True, True)
for nombre, z, mat in (("V16_Estanque_Agua", .37, "V2_Agua"), ("V16_Estanque_Fondo", .035, "gravel_floor")):
    barrido(nombre, [[Vector((p.x, p.y, z)).lerp(en(RA + .01, a, z), t / 6) for t in range(7)] for p, a in zip(curva, ea)], mat, JAR, cerrado_perfil=False, tapas=False)
for k, (b0, b1) in (("O", (E0, 260.8)), ("E", (279.2, E1))):
    barrido("V16_Estanque_Azulejo_" + k, [[en(RA - .006, b0 + (b1 - b0) * i / 30, z) for z in (.03, .50)] for i in range(31)], "V2_Azulejo", JAR, cerrado_perfil=False, tapas=False, suave=False)
for n in ("V7_Canal_Lecho", "V7_Canal_Muro_-1", "V7_Canal_Muro_1", "V7_Canal_Agua"):
    im = O[n].matrix_world.inverted()
    for v in O[n].data.vertices:
        w = O[n].matrix_world @ v.co
        if w.y > -4.7:
            v.co = im @ Vector((w.x, -3.91, w.z))
caja("V16_Canal_Tapa", (0, -4.46, .485), (1.0, .94, .05), "V11_Piedra_Losa", JAR)
for o in con("V15_Nenufar_") + con("Peces_Koi"):
    im = o.matrix_world.inverted()
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    if o.name.startswith("V15"):
        c = sum(vs, Vector()) / len(vs)
        d = (CP - c)
        d.z = 0
        mover(o, *(d.normalized() * .13))
    else:
        for v, w in zip(o.data.vertices, vs):
            v.co = im @ Vector((CP.x + (w.x - CP.x) * .93, CP.y + (w.y - CP.y) * .93, w.z))

# --- Plantas: lo que quedaba fuera del bancal se retira; se añade una segunda fila ---
for p in ("Inv_Anthurium_", "Inv_Pachira_", "V10_Tomate_", "V11_Tabaco_"):
    for o in con(p):
        pts = [o.matrix_world @ v.co for v in o.data.vertices] if o.type == "MESH" else [o.matrix_world.translation]
        c = sum(pts, Vector()) / len(pts)
        if abs(math.degrees(math.atan2(c.x, c.y + 14))) > TH_FIN - .9:
            retirar(o.name)
troncos = (199, 222, 244, 296, 318, 341)
i, a = 0, 190.0
while a < 351:
    if min(abs(a - t) for t in troncos) > 4.0:
        lib, esc = (("LIB_fern_02", .62), ("LIB_anthurium_botany_01", .80), ("LIB_fern_02", .50), ("LIB_pachira_b", .75))[i % 4]
        if 256 < a < 284 and lib == "LIB_pachira_b":
            lib, esc = "LIB_fern_02", .55
        q = en(2.50 + .10 * (-1) ** i, a, ZT + .005)
        planta("V16_Bancal_Planta_%02d" % i, lib, q.x, q.y, q.z, esc, JAR)
        i += 1
    a += 5.2
for s in (-1, 1):
    for k in range(9):
        q = casa(13.12 + .06 * sen(k * 2.3), s * (14.6 + k * 1.38), ZT - .01)
        lib, esc = (("LIB_fern_02", .55), ("LIB_anthurium_botany_01", .62), ("LIB_fern_02", .46))[k % 3]
        planta("V16_Inv_Fila2_%d_%d" % (s, k), lib, q.x, q.y, q.z, esc, JAR)

# =============================================================================
# B. BALCONES
# =============================================================================
for p in ("V9_Balcon_Principal_", "V9_Balcon_Nino_"):
    retirar(*[o.name for o in con(p)])
bpy.context.view_layer.update()
ZB = 3.405


def fachada(muro, r0, g):
    """Radio al que está la cara exterior del muro en la dirección g."""
    o = O[muro]
    im = o.matrix_world.inverted()
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    d = Vector((sen(rad(g)), cos(rad(g)), 0))
    h = e.ray_cast(im @ casa(r0, g, 5.75), (im.to_3x3() @ d).normalized())
    return (o.matrix_world @ h[1] - Vector((0, -14, 5.75))).length if h[0] else None


def balcon(nombre, muro, g0, g1, r0, chapas):
    """Suelo entre la fachada y un arco de radio r0; barandilla de 1 m con huecos de 11 cm."""
    N = 28
    G = [g0 + (g1 - g0) * i / N for i in range(N + 1)]
    F = [fachada(muro, r0, g) for g in G]
    buenos = sorted(f for f in F if f)
    med = buenos[len(buenos) // 2]
    F = [f if f and abs(f - med) < .6 else med for f in F]
    filas = [[casa(r, g, z) for r, z in ((r0, ZB - .055), (r0, ZB), (f + .05, ZB), (f + .05, ZB - .055))] for g, f in zip(G, F)]
    barrido("V16_Balcon_%s_Tarima" % nombre, filas, "ES_Madera", BAL, suave=False)
    # Recorte de la cubierta que quedaba por encima del suelo del balcón.
    borde = [casa(r0 - .04, g) for g in G] + [casa(f + .60, g) for g, f in reversed(list(zip(G, F)))]
    barr = barrido("V16_Corte_%s" % nombre, [[Vector((p.x, p.y, z)) for p in borde] for z in (3.352, 4.1)], "ES_Madera", BAL, suave=False)
    barr.hide_render, barr.display_type = True, "BOUNDS"
    for c in chapas:
        md = O[c].modifiers.new("V16_Balcon", "BOOLEAN")
        md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", barr
    # Barandilla: lado oeste, frente y lado este.
    L = [casa(F[0] - (F[0] - r0 - .05) * i / 14, g0 + .16) for i in range(15)]
    L += [casa(r0 + .05, g) for g in [g0 + .16 + (g1 - g0 - .32) * i / 30 for i in range(1, 30)]]
    L += [casa(r0 + .05 + (F[-1] - r0 - .05) * i / 14, g1 - .16) for i in range(15)]
    for z, r in ((1.0, .024), (.10, .015)):
        tubo("V16_Balcon_%s_Liston_%.2f" % (nombre, z), [p + Vector((0, 0, ZB + z)) for p in L], r, "ES_Madera", BAL, 10)
    largo, prox, k = 0.0, .05, 0
    total = sum((L[i + 1] - L[i]).length for i in range(len(L) - 1))
    v, caras = [], []
    for i in range(len(L) - 1):
        s_ = (L[i + 1] - L[i]).length
        while prox <= largo + s_:
            p = L[i].lerp(L[i + 1], (prox - largo) / s_)
            m = .024 if k % 10 == 0 else .008
            z0, z1 = (ZB - .02, ZB + 1.0) if k % 10 == 0 else (ZB + .10, ZB + 1.0)
            b = len(v)
            v += [(p.x + x, p.y + y, z) for z in (z0, z1) for x, y in ((-m, -m), (m, -m), (m, m), (-m, m))]
            caras += [(b, b + 1, b + 5, b + 4), (b + 1, b + 2, b + 6, b + 5), (b + 2, b + 3, b + 7, b + 6), (b + 3, b, b + 4, b + 7)]
            prox += .118
            k += 1
        largo += s_
    obj("V16_Balcon_%s_Barrotes" % nombre, v, caras, "ES_Madera", BAL)
    f = sum(F) / len(F)
    print("BALCON %s: fondo %.2f m, ancho %.2f m (borde) a %.2f m (fachada), %.1f m2, barandilla %.1f m" % (
        nombre, f - r0, rad(g1 - g0) * r0, rad(g1 - g0) * f, rad(g1 - g0) * (f * f - r0 * r0) / 2, total))


balcon("Suite", "PA_Muro_Organico", 8.6, 18.0, 14.95, [])
balcon("Nino", "V9N_PA_Muro_Organico", -29.6, -22.3, 15.85, ["V9_Cubierta_Chapa_O"])

# =============================================================================
# C. PUERTAS Y UMBRALES
# =============================================================================


def abrir(nombre, x, y, grados):
    q = O[nombre]
    T = Matrix.Translation((x, y, 0))
    q.matrix_world = T @ Matrix.Rotation(rad(grados), 4, "Z") @ T.inverted() @ q.matrix_world


def colocar(nombre, a, b, extra=()):
    """Coloca una hoja de puerta: bisagra en a, canto libre hacia b (mide lo que mida)."""
    o = O[nombre]
    w = [o.matrix_world @ v.co for v in o.data.vertices]
    c = sum(w, Vector()) / len(w)
    xx = sum((p.x - c.x) ** 2 for p in w)
    yy = sum((p.y - c.y) ** 2 for p in w)
    xy = sum((p.x - c.x) * (p.y - c.y) for p in w)
    a0 = .5 * math.atan2(2 * xy, xx - yy)
    d0 = Vector((cos(a0), sen(a0), 0))
    t = [(p - c).dot(d0) for p in w]
    a, b = Vector((*a, 0)), Vector((*b, 0))
    d1 = (b - a).normalized()
    T = Matrix.Translation(a) @ Matrix.Rotation(math.atan2(d1.y, d1.x) - a0, 4, "Z") @ Matrix.Translation(-(Vector((c.x, c.y, 0)) + d0 * min(t)))
    for n in (nombre, *extra):
        O[n].matrix_world = T @ O[n].matrix_world


abrir("PA_Puerta_Terraza", 3.44, 2.42, 92)       # hacia dentro
abrir("V9N_Puerta_Balcon", -7.44, 2.42, -92)     # hacia dentro, contra la jamba este
# Planta baja: bisagra y sentido elegidos por barrido, el giro que menos objetos toca.
colocar("Puerta_Arco_Hoja", (7.36, -2.66), (6.60, -2.28), ["Cylinder.009"])   # con su medio punto, plegada al fondo
colocar("Puerta_Cocina", (3.80, .74), (4.72, .48))        # plegada ante el antepecho: deja libre todo el hueco
abrir("Puerta_Nicho", 7.80, -1.13, -80)
colocar("V6_Puerta_Aseo", (-5.76, .06), (-6.09, .90))    # estaba atravesada en el paso
abrir("V6_Puerta_Garaje_Lavanderia", -9.93, 1.55, -95)
abrir("V6_Puerta_Lavanderia_Cocina", -7.10, 3.05, 95)
abrir("V5_WC_Puerta", 7.21, .95, -80)
for n in ("Vest_Puerta_Exterior", "Vest_Tirador"):
    abrir(n, -10.78, -5.02, 112)                         # hasta tocar la jamba
# Contrafuerte duplicado al reflejar la fachada: ocupaba el paso del zaguán al invernadero.
retirar("V10_Espejo_Contrafuerte_1_13", "Contrafuerte_1_13", "Vest_Puerta_Botellas")   # el del este estrechaba el vestíbulo a 63 cm
# Piedras del zócalo que cruzaban los huecos de paso.
PASOS = [((-7.40, -2.62), .80), ((-10.42, 1.66), .75), ((7.72, -2.26), .75), ((-10.41, -5.33), .75)]
z = O["Zocalo_Piedra"]
bm = bmesh.new()
bm.from_mesh(z.data)
vistos, fuera = set(), []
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
    c = z.matrix_world @ (sum((v.co for v in isla), Vector()) / len(isla))
    if any(math.hypot(c.x - x, c.y - y) < r for (x, y), r in PASOS):
        fuera += isla
bmesh.ops.delete(bm, geom=fuera, context="VERTS")
bm.to_mesh(z.data)
bm.free()
print("ZOCALO vértices retirados", len(fuera))
# El césped asomaba dentro del vestíbulo este.
t = O["V2_Terreno_Talud"]
im = t.matrix_world.inverted()
for v in t.data.vertices:
    w = t.matrix_world @ v.co
    rc, gc = math.hypot(w.x, w.y + 14), abs(math.degrees(math.atan2(w.x, w.y + 14)))
    if w.z > -.10 and (math.hypot(w.x - 8.75, w.y + 2.65) < 2.1 or (12.45 < rc < 15 and gc < 34)):
        v.co = im @ Vector((w.x, w.y, -.10))
# Portón del garaje: corredero, abierto.
for n in ("Garaje_Porton_Tablas", "Garaje_Porton_Travesanos", "Garaje_Porton_Bisagras"):
    mover(O[n], -2.19, 1.515)
# Suelo entre el final del bancal y las puertas de los extremos (se veía césped).
for s_, k in ((-1, "O"), (1, "E")):
    G = [s_ * (TH_FIN - .8 + i * .75) for i in range(9)]
    barrido("V16_Suelo_Extremo_" + k, [[casa(r_, g, z_) for r_, z_ in ((12.42, -.03), (12.42, .012), (13.75, .012), (13.75, -.03))] for g in G],
            O["Pasillo_Grava_%d" % s_].data.materials[0], PAS, suave=False)
# Umbrales de los balcones: madera a ras de los dos suelos.
for nombre, x, y, g in (("Suite", 3.86, 2.33, 13.2), ("Nino", -7.86, 2.33, -25.7)):
    caja("V16_Umbral_Balcon_" + nombre, (x, y, 3.382), (.98, .62, .05), "ES_Madera", BAL, giro=rad(-g))

# =============================================================================
# D. ANCHOS INTERIORES
# =============================================================================
# Pasillo alto: la consola lo estrechaba.
for p in ("V12_Cons", "V12_Lamp_Cons", "V12_Pl_Cons"):
    retirar(*[o.name for o in con(p)])

# Garaje: 10 cm más de paso junto al coche.
for o in con("Garaje_Coche"):
    mover(o, -.04, -.12)
# Dormitorio de abajo: planta fuera del paso y armario separado de la cama.
retirar("V11_Pl_Huesp", "V15_Maceta_V11_Pl_Huesp", "V15_Maceta_V11_Pl_Huesp_T")
for o in con("V11_ArmH"):
    mover(o, -.06, -.35)
for o in con("V11_CamaH"):
    mover(o, .10, .02)
# Habitación del niño: la puerta del baño abre hacia el baño; juguetes y mesa fuera del paso.
for n in ("V12_P_Nino_Bano_Hoja", "V12_P_Nino_Bano_Man-1", "V12_P_Nino_Bano_Man1"):
    abrir(n, -5.64, 4.92, 168)
for p in ("V11_AlfN", "V11_MesaN", "V11_TabN_"):
    for o in con(p):
        mover(o, -.38, -.12)
for o in con("V11_Cubo_"):
    mover(o, -1.75, -.95)
for o in con("V12_SilN"):
    mover(o, -.10, .22)
for o in con("V12_Tipi"):
    mover(o, .02, -.16)
# Plantas sin maceta sobre el suelo del baño y del cuarto del niño.
retirar("V11_Pl_Bano1", "V11_Pl_Bano3", "V12_Pl_Ban0", "V12_Pl_Ban5")

# El camino de losas del vestíbulo este chocaba con el muro-ala: paso de 1,40 m.
corte = caja("V16_Corte_Muro_Ala", (9.05, -4.66, .85), (1.40, 1.9, 2.4), "ES_Madera", PAS, giro=rad(-42))
corte.hide_render, corte.display_type = True, "BOUNDS"
md = O["Muro_Ala_E.001"].modifiers.new("V16_Paso", "BOOLEAN")
md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", corte
# Lo mismo en la salida oeste: el murete invadía el eje de la puerta y dejaba 59 cm.
corte = caja("V16_Corte_Muro_Ala_O", (-9.72, -4.56, .85), (1.45, 1.12, 2.4), "ES_Madera", PAS, giro=rad(51))
corte.hide_render, corte.display_type = True, "BOUNDS"
md = O["V10_Espejo_Muro_Ala_E"].modifiers.new("V16_Paso", "BOOLEAN")
md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", corte
# La basa de la columna estrechaba a 72 cm el paso al dormitorio.
b_ = O["V10_Columna_Reforzada_E_Basa"]
c_ = Vector((2.68, .815, 0))
b_.matrix_world = Matrix.Translation(c_) @ Matrix.Diagonal((.82, .82, 1, 1)) @ Matrix.Translation(-c_) @ b_.matrix_world
# En la salida este faltaban losas: quedaba un escalón de 13 cm hacia el césped en mitad del paso.
caja("V16_Umbral_Este", (9.50, -3.22, -.05), (1.30, .95, .15), "V11_Piedra_Losa", PAS, giro=rad(-32), bisel=.012)
# Dos hamacas cerraban las entradas del quiosco: pasan a los lados libres.
for k, g in ((0, 60), (2, -60)):
    T = Matrix.Translation((-18, -11.5, 0))
    for n in ("Hamaca_%d" % k, "Hamaca_%d_Cuerdas" % k):
        O[n].matrix_world = T @ Matrix.Rotation(rad(g), 4, "Z") @ T.inverted() @ O[n].matrix_world
# Rampa del 6 % al quiosco desde la salida oeste, y un peldaño más en su escalera.
a_, b_ = Vector((-15.78, -9.38, 0)), Vector((-12.0, -5.6, 0))
u_ = (b_ - a_).normalized()
w_ = Vector((-u_.y, u_.x, 0))
L_ = (b_ - a_).length


def tramo_rampa(nombre, w0, w1, alto, mat):
    filas = []
    for i in range(13):
        t = i / 12
        z_ = .352 + (.02 - .352) * t
        filas.append([a_ + u_ * (L_ * t) + w_ * w + Vector((0, 0, q)) for w, q in ((w0, -.35), (w0, z_ + alto), (w1, z_ + alto), (w1, -.35))])
    barrido(nombre, filas, mat, PAS, suave=False)


tramo_rampa("V16_Rampa_Quiosco", -.62, .62, 0, "ES_Madera")
tramo_rampa("V16_Rampa_Quiosco_Borde_0", -.70, -.62, .09, "V11_Piedra_Losa")
tramo_rampa("V16_Rampa_Quiosco_Borde_1", .62, .70, .09, "V11_Piedra_Losa")
print("RAMPA %.2f m, pendiente %.1f %%" % (L_, 100 * .332 / L_))
e = O["Quiosco_Escalon_1"]
c = e.copy()
c.name = "V16_Quiosco_Escalon_2"
PAS.objects.link(c)
mover(c, .08, -.31, -.15)

bpy.context.view_layer.update()
print("V16 LISTA, faltan:", faltan)
