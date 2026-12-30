# -*- coding: utf-8 -*-
"""Paso 2 · Hornea color y luz de una zona preparada con 01_preparar_zona.py.

Autor: Alirio Jiménez Franco · código asistido por Claude (Anthropic) · MIT

La luz se separa en dos mapas porque la luz es aditiva:
  natural  = sol + cielo (lámparas apagadas)
  lamparas = lámparas (sin sol ni cielo)
La página los suma con pesos distintos: así se pasa del día al atardecer sin
duplicar geometría y sin calcular ninguna luz en las gafas.

Salida (EXR lineales, 32 bit): <zona>_<atlas>_{albedo,natural,lamparas}.exr
        <zona>_luz.blend con la luz de las plantas guardada por vértice

Uso: blender -b trabajo/salon_vr.blend -P blender/02_hornear.py -- config/salon.json trabajo
"""
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import argumentos, configurar_cycles, emision, es_vidrio, principled  # noqa: E402

CFG, TRABAJO, EXTRA = argumentos()
if EXTRA and EXTRA[0].endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=EXTRA[0])
ESC, ZONA = bpy.context.scene, CFG["zona"]
configurar_cycles(CFG["muestras_luz"])
bk = ESC.render.bake
bk.margin, bk.margin_type, bk.use_clear = 16, "EXTEND", True

# El vidrio no debe tapar el sol: Cycles sin cáusticas lo trata como opaco para la luz
# directa. Se vuelve invisible para sombras y rebotes difusos (sigue viéndose en cámara).
for o in ESC.objects:
    if o.type == "MESH" and o.material_slots and all(es_vidrio(s.material) for s in o.material_slots if s.material):
        o.visible_shadow = o.visible_diffuse = False

# --- Clasificación de luces -------------------------------------------------
# Las áreas V8_Luz_* simulan la claridad del invernadero: cuentan como luz natural.
luces = [o for o in ESC.objects if o.type == "LIGHT" and not o.hide_render]
naturales = [o for o in luces if o.data.type == "SUN" or o.name.startswith("V8_Luz")]
artificiales = [o for o in luces if o not in naturales]
fondo = next(n for n in ESC.world.node_tree.nodes if n.type == "BACKGROUND")
fuerza_cielo = fondo.inputs["Strength"].default_value
brillantes = [(m, principled(m).inputs["Emission Strength"].default_value) for m in bpy.data.materials if emision(m)]


def ambiente(modo):
    """Enciende solo las fuentes de `modo` ('natural' o 'lamparas')."""
    for o in naturales:
        o.hide_render = modo != "natural"
    for o in artificiales:
        o.hide_render = modo == "natural"
    fondo.inputs["Strength"].default_value = fuerza_cielo if modo == "natural" else 0.0
    for m, e in brillantes:
        principled(m).inputs["Emission Strength"].default_value = 0.0 if modo == "natural" else e


def destino(obj, img):
    """Pone `img` como textura de destino en todos los materiales del objeto."""
    for s in obj.material_slots:
        if not s.material:  # piezas sin material en el modelo original
            s.material = bpy.data.materials.get("VR_Neutro") or bpy.data.materials.new("VR_Neutro")
        s.material.use_nodes = True
        nt = s.material.node_tree
        n = nt.nodes.get("VR_BAKE") or nt.nodes.new("ShaderNodeTexImage")
        n.name = "VR_BAKE"
        n.image = img
        nt.nodes.active = n


def hornear(obj, filtro, muestras, objetivo="IMAGE_TEXTURES"):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    ESC.cycles.samples = muestras
    bpy.ops.object.bake(type="DIFFUSE", pass_filter=filtro, target=objetivo, margin=16, use_clear=True)


LUZ = {"DIRECT", "INDIRECT"}
t_total = time.time()
for g, lado in CFG["atlas"].items():
    o = bpy.data.objects.get("VR_" + g)
    if not o:
        continue
    for pase in ("albedo", "natural", "lamparas"):
        ruta = os.path.join(TRABAJO, "%s_%s_%s.exr" % (ZONA, g, pase))
        if os.path.exists(ruta):  # permite reanudar si se interrumpe
            continue
        t = time.time()
        n = lado["albedo"] if pase == "albedo" else lado["luz"]
        img = bpy.data.images.new("bake", n, n, alpha=True, float_buffer=True, is_data=True)
        destino(o, img)
        if pase == "albedo":
            hornear(o, {"COLOR"}, 4)
        else:
            ambiente(pase)
            hornear(o, LUZ, lado.get("muestras", CFG["muestras_luz"]))
        img.filepath_raw, img.file_format = ruta + ".tmp.exr", "OPEN_EXR"
        img.save()
        os.replace(ruta + ".tmp.exr", ruta)
        bpy.data.images.remove(img)
        print("HORNEADO %s %s %d px en %.1f min" % (g, pase, n, (time.time() - t) / 60), flush=True)

# --- Plantas: la luz se guarda en los vértices (miles de hojas no caben en un atlas)
p = bpy.data.objects.get("VR_plantas")
if p and not p.data.color_attributes.get("vr_lamparas"):  # si ya están, no se repiten
    # Los vértices de una hoja suelen caer en la parte transparente de su textura y darían
    # negro: se hornea con un material blanco. Se promedian las dos caras porque una hoja
    # deja pasar parte de la luz que le llega por detrás.
    blanco = bpy.data.materials.new("VR_Blanco")
    blanco.use_nodes = True
    guardados = [s.material for s in p.material_slots]
    for s in p.material_slots:
        s.material = blanco
    for pase in ("natural", "lamparas"):
        t = time.time()
        ambiente(pase)
        suma = np.zeros(len(p.data.vertices) * 4, np.float32)
        at = p.data.color_attributes.new("vr_" + pase, "FLOAT_COLOR", "POINT")
        p.data.color_attributes.active_color = at
        for _ in range(2):
            hornear(p, LUZ, CFG["muestras_luz"], "VERTEX_COLORS")
            a = np.empty_like(suma)
            p.data.color_attributes["vr_" + pase].data.foreach_get("color", a)
            suma += a / 2
            p.data.flip_normals()
        p.data.color_attributes["vr_" + pase].data.foreach_set("color", suma)
        print("HORNEADO plantas %s en %.1f min" % (pase, (time.time() - t) / 60), flush=True)
    for s, m in zip(p.material_slots, guardados):
        s.material = m
ambiente("natural")
for o in artificiales:
    o.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TRABAJO, ZONA + "_luz.blend"), copy=True)
print("HORNEADO_TOTAL %.1f min" % ((time.time() - t_total) / 60), flush=True)
