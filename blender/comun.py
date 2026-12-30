# -*- coding: utf-8 -*-
"""Utilidades compartidas por los scripts de Blender.

Proyecto : Mein Traumhaus VR (casa Earthship V14)
Autor    : Alirio Jiménez Franco (diseño, concepto y dirección del proyecto)
Código   : escrito con la asistencia de Claude (Anthropic); véase AUTHORS.md
Licencia : MIT (solo el código; el diseño de la casa tiene otra licencia, véase LICENSE-DISENO.md)
"""
import json
import os
import sys

import bpy

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def argumentos():
    """Devuelve (config, carpeta_trabajo, resto) leyendo lo que sigue a `--`.

    Funciona igual con `blender -b -P script.py -- ...` y con `python script.py -- ...`
    (módulo bpy instalado con pip).
    """
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(a) < 2:
        raise SystemExit("Uso: ... -- config/<zona>.json <carpeta_trabajo> [opciones]")
    with open(a[0], encoding="utf-8") as f:
        cfg = json.load(f)
    os.makedirs(a[1], exist_ok=True)
    return cfg, os.path.abspath(a[1]), a[2:]


def principled(mat):
    """Primer nodo Principled BSDF del material (o None)."""
    if not mat or not mat.node_tree:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def es_vidrio(mat):
    """Vidrio liso: deja pasar los rayos de visibilidad y se exporta transparente."""
    p = principled(mat)
    return bool(p and p.inputs["Transmission Weight"].default_value > 0.5)


def emision(mat):
    """Color emitido (r, g, b) x intensidad, o None si el material no brilla."""
    p = principled(mat)
    if not p or p.inputs["Emission Color"].is_linked:
        return None
    e = p.inputs["Emission Strength"].default_value
    c = p.inputs["Emission Color"].default_value
    return tuple(e * x for x in c[:3]) if e > 0 and max(c[:3]) > 0 else None


def coleccion(nombre):
    """Crea (si falta) una colección enlazada a la escena."""
    c = bpy.data.collections.get(nombre) or bpy.data.collections.new(nombre)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


def configurar_cycles(muestras):
    """Cycles por CPU: es lo único estable en el PC de destino (8 GB, 940MX)."""
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    c = s.cycles
    c.device = "CPU"
    c.samples = muestras
    c.use_adaptive_sampling = False
    c.use_denoising = False
    c.max_bounces = 6
    c.diffuse_bounces = 4
    c.glossy_bounces = 2
    c.transmission_bounces = 8
    c.transparent_max_bounces = 8
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 1.0
    c.sample_clamp_indirect = 6.0
    s.render.use_simplify = True
    c.texture_limit_render = "2048"
