# -*- coding: utf-8 -*-
"""Árboles ligeros para VR.

Autor: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

Un haya del modelo tiene 125.000 triángulos. Aquí se sustituye por unas 90 tarjetas con
ramas: por cada especie se fotografía un trozo de su copa con fondo transparente y esas
imágenes se reparten por los lugares donde el árbol tenía hojas. El tronco es el original.
"""
import math
import os
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

CEL, REJ = 512, 3
CORTEZA = {"Haya": (.36, .34, .31), "Roble": (.25, .20, .15), "Abedul": (.72, .70, .66), "Avellano": (.30, .24, .17), "Espino": (.26, .21, .16)}
TARJETAS = {"Haya": 105, "Roble": 105, "Abedul": 80, "Avellano": 46, "Espino": 34}


def _copa(nombre):
    return next(o for o in bpy.data.collections["V7_LIB_" + nombre].all_objects if o.name.endswith("_Copa"))


def _fotografiar(nombre, ruta):
    """Vista de un trozo de copa, con luz uniforme: queda el color de la hoja y algo de sombra."""
    copa = _copa(nombre)
    m = copa.data
    c = np.empty(len(m.polygons) * 3, np.float32)
    m.polygons.foreach_get("center", c)
    c = c.reshape(-1, 3)
    med, ext = c.mean(0), (c.max(0) - c.min(0)) / 2
    lado = float(max(ext) * .62)
    centro = med + ext * np.array([.35, 0, .15])
    dentro = np.nonzero((np.linalg.norm((c - centro) * np.array([1, .8, 1]), axis=1) < lado * .5))[0]
    nueva = m.copy()
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(nueva)
    bm.faces.ensure_lookup_table()
    ok = set(dentro.tolist())
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in ok], context="FACES")
    bm.to_mesh(nueva)
    bm.free()
    esc = bpy.data.scenes.new("foto")
    o = bpy.data.objects.new("foto", nueva)
    esc.collection.objects.link(o)
    w = bpy.data.worlds.new("foto")
    w.use_nodes = True
    f = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    f.inputs["Color"].default_value, f.inputs["Strength"].default_value = (1, 1, 1, 1), 1.15
    esc.world = w
    cam = bpy.data.cameras.new("foto")
    cam.type, cam.ortho_scale = "ORTHO", lado * 1.02
    q = bpy.data.objects.new("foto_cam", cam)
    esc.collection.objects.link(q)
    q.location = Vector(centro.tolist()) + Vector((0, -lado * 2, 0))
    q.rotation_euler = (math.pi / 2, 0, 0)
    cam.clip_end = lado * 6
    esc.camera = q
    r = esc.render
    r.engine = "CYCLES"
    esc.cycles.device, esc.cycles.samples, esc.cycles.use_denoising = "CPU", 48, False
    r.film_transparent = True
    r.resolution_x = r.resolution_y = CEL
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
    esc.view_settings.view_transform = "Standard"
    r.filepath = ruta
    bpy.ops.render.render(write_still=True, scene=esc.name)
    bpy.data.scenes.remove(esc)
    im = bpy.data.images.load(ruta)
    a = np.empty(CEL * CEL * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(CEL, CEL, 4).copy()
    bpy.data.images.remove(im)
    # Color de las hojas extendido bajo la transparencia, para que los bordes no salgan oscuros.
    med_c = a[..., :3][a[..., 3] > .6].mean(0)
    al = a[..., 3:4]
    a[..., :3] = np.where(al > .02, a[..., :3] / 1.0, med_c)
    a[..., :3] = a[..., :3] * np.clip(al * 1.5, 0, 1) + med_c * (1 - np.clip(al * 1.5, 0, 1))
    a[..., 3] = np.clip(a[..., 3] * 1.35, 0, 1)
    return a, lado


def plantar(cfg, trabajo):
    """Malla única con todos los árboles del entorno. Devuelve el objeto VR_arboles."""
    random.seed(21)
    rng = np.random.default_rng(21)
    esp = list(CORTEZA)
    hoja = np.ones((REJ * CEL, REJ * CEL, 4), np.float32)
    lados = {}
    for k, n in enumerate(esp):
        a, lados[n] = _fotografiar(n, os.path.join(trabajo, "copa_%s.png" % n))
        i, j = k % REJ, k // REJ
        hoja[j * CEL:(j + 1) * CEL, i * CEL:(i + 1) * CEL] = a
    for k, n in enumerate(esp):   # franja de cortezas: última casilla dividida en columnas
        x0 = 2 * CEL + k * (CEL // 5)
        c = np.array(CORTEZA[n]) ** (1 / 2.2)
        ruido = rng.normal(1, .10, (CEL, CEL // 5, 1)).repeat(3, 2)
        hoja[2 * CEL:, x0:x0 + CEL // 5, :3] = np.clip(c * ruido, 0, 1)
    im = bpy.data.images.new("arboles", REJ * CEL, REJ * CEL, alpha=True, is_data=True)
    im.pixels.foreach_set(hoja.ravel())
    im.filepath_raw, im.file_format = os.path.join(trabajo, "arboles_albedo.png"), "PNG"
    im.save()
    V, F, U, L = [], [], [], []
    (x0, y0, _), (x1, y1, _) = cfg["arboles"]
    for e in [e for e in bpy.context.scene.objects if e.type == "EMPTY"]:
        if e.type != "EMPTY" or not e.instance_collection or not e.instance_collection.name.startswith("V7_LIB_") or e.hide_render:
            continue
        p = e.matrix_world.translation
        if not (x0 < p.x < x1 and y0 < p.y < y1):
            continue
        n = e.instance_collection.name[7:]
        if n not in esp:
            continue
        M = e.matrix_world
        k = esp.index(n)
        copa = _copa(n)
        c = np.empty(len(copa.data.polygons) * 3, np.float32)
        copa.data.polygons.foreach_get("center", c)
        c = c.reshape(-1, 3)
        med, ext = c.mean(0), (c.max(0) - c.min(0)) / 2
        lej = max(0, math.hypot(p.x, p.y + 6) - 30) / 25      # los lejanos, con menos tarjetas
        cuantas = int(TARJETAS[n] * (1 - .45 * min(1, lej)))
        t = lados[n] * .60 * (TARJETAS[n] / cuantas) ** .5
        for q in c[rng.integers(len(c), size=cuantas)]:
            d = (q - med) / ext
            fuera = min(1.0, float(np.linalg.norm(d)))
            q = med + (q - med) * .90
            nor = (Vector(d.tolist()) + Vector(rng.normal(0, .55, 3).tolist())).normalized()
            R = nor.to_track_quat("Z", "Y").to_matrix() @ Matrix.Rotation(random.uniform(-.6, .6), 3, "Z")
            alt = float(np.clip((d[2] + 1) / 2, 0, 1))
            luz = (.55 + 1.55 * alt) * (.40 + .60 * fuera)
            b = len(V)
            for (a_, b_) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                V.append(M @ (Vector(q.tolist()) + R @ Vector((a_ * t / 2, b_ * t / 2, 0))))
                L.append(luz * (1 + .12 * b_))
            F.append((b, b + 1, b + 2, b + 3))
            i, j = k % REJ, k // REJ
            U += [((i + u) / REJ, (j + v) / REJ) for u, v in ((.004, .004), (.996, .004), (.996, .996), (.004, .996))]
        for o in e.instance_collection.all_objects:
            if o.type != "MESH" or o.name.endswith(("_Copa", "_Bayas")) or "Tierra" in o.name:
                continue
            me = o.data
            if len(me.polygons) > 300:
                tmp = bpy.data.objects.new("tmp", me)
                bpy.context.scene.collection.objects.link(tmp)
                md = tmp.modifiers.new("d", "DECIMATE")
                md.ratio = .16
                me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
                bpy.data.objects.remove(tmp)
            b = len(V)
            for v in me.vertices:
                w = M @ (o.matrix_world @ v.co)
                V.append(w)
                L.append(.9 + .5 * max(0, min(1, (w.z - p.z) / 6)))
            uc = (2 + (k + .5) / 5) / REJ
            for f in me.polygons:
                F.append(tuple(b + i for i in f.vertices))
                U += [(uc, (2 + .1 + .8 * ((V[b + i].z * .35) % 1)) / REJ) for i in f.vertices]
    me = bpy.data.meshes.new("VR_arboles")
    me.from_pydata([tuple(v) for v in V], [], F)
    uv = me.uv_layers.new(name="UV0")
    uv.uv.foreach_set("vector", np.array(U, np.float32).ravel())
    for pase, col in (("natural", np.array([1.0, .98, .92])), ("lamparas", np.array([.02, .015, .01]))):
        at = me.color_attributes.new("vr_" + pase, "FLOAT_COLOR", "POINT")
        a = np.ones((len(V), 4), np.float32)
        a[:, :3] = np.array(L)[:, None] * col
        at.data.foreach_set("color", a.ravel())
    o = bpy.data.objects.new("VR_arboles", me)
    o.hide_render = True          # en el horneado dan sombra los árboles originales
    print("ARBOLES", len(F), "caras,", sum(len(f) - 2 for f in F), "triángulos")
    return o
