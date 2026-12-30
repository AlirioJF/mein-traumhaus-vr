# Mein Traumhaus VR

Camina a **escala 1:1** por el salón, el pabellón y los invernaderos de una casa Earthship con unas **Meta Quest 3**, sin cable y sin instalar nada. También funciona en móvil y PC.

**Autor: Alirio Jiménez Franco** · [autoría detallada](AUTHORS.md)

![Salón con kiva y pabellón con estanque](docs/salon.jpg)

> Etapa A: salón, pabellón, invernaderos y base de la torre. Siguen el resto de la planta baja, la planta alta y el exterior.

## Cómo entrar con las Quest 3

1. Abre el navegador de las gafas y entra en la dirección de la página.
2. Pulsa **Entrar en VR** y acepta el permiso.
3. Apunta al suelo, mantén el gatillo (o pellizca) y suelta para teletransportarte.
4. Mueve la palanca a los lados para girar 30°.
5. Pulsa **X** o **A** (con manos: pellizco izquierdo) para el menú: día o noche, puntos de vista, cinta métrica, ingeniería y rendimiento.

En PC: arrastra para mirar, haz clic en el suelo o usa WASD. La tecla P muestra el rendimiento.

## Resultados

| Medida | Casa completa | Esta estancia y lo que se ve desde ella |
|---|---|---|
| Triángulos | 14,6 millones | 529.702 |
| Draw calls por fotograma (dos ojos, con menú y mandos) | – | 34 |
| Triángulos por fotograma (dos ojos) | – | 1.059.896 |
| Luces en tiempo real | 63 | 0 |
| Descarga | – | 60 MB |
| Superficie para caminar | – | 54,7 m² |

El límite que recomienda [Meta para Quest 3](https://developers.meta.com/vr/resources/device-optimization-comparison/) es de 200 draw calls y 1,5 millones de triángulos por fotograma.

## Cómo está hecho

```
Blender (casa completa, 14,6 millones de triángulos)
  1  01_preparar_zona.py   5 millones de rayos deciden qué se ve; el resto no se exporta
  2  02_hornear.py         color + dos mapas de luz (natural y lámparas)
  3  03_exportar.py        limpieza de ruido, GLB, panorama y tono AgX de Blender
Node
  4  empaquetar.mjs        texturas KTX2 y geometría Meshopt
Navegador
  5  src/                  three.js + WebXR, sin luces en tiempo real
```

La luz es aditiva: la página suma los dos mapas con pesos distintos y pasa del día a la noche sin calcular luces en las gafas.

Correcciones del modelo descubiertas al recorrerlo: `blender/modelo/v14_raices.py` (tierra y raíces, suelo de la torre) y `v15_visita_vr.py` (cambios tras la primera visita con las gafas).

| Archivo | Función |
|---|---|
| `src/main.js` | Arranque, interfaz y bucle |
| `src/zona.js` | Carga y materiales con luz horneada |
| `src/vr.js` | Teletransporte, giro, avance suave y viñeta |
| `src/paso.js` | Colisiones con un mapa de celdas de 5 cm |
| `src/menu.js`, `src/cinta.js`, `src/carteles.js` | Menú de muñeca, cinta métrica y etiquetas |
| `src/pantalla.js` | Controles de móvil y PC |
| `config/salon.json` | Todo lo específico de la estancia |

## Reproducir

El archivo `.blend` (481 MB) no está en el repositorio. Con él:

```bash
blender -b Earthship_V15.blend -P blender/01_preparar_zona.py -- config/salon.json trabajo
blender -b trabajo/salon_vr.blend -P blender/02_hornear.py -- config/salon.json trabajo
blender -b trabajo/salon_luz.blend -P blender/03_exportar.py -- config/salon.json trabajo
npm install && npm run empaquetar
npm run servir      # http://localhost:8080
npm run probar      # emulador de Quest 3 en Chrome
```

WebXR exige HTTPS; `localhost` es la excepción.

## Límites

- Tiempo de preparación medido en 2 núcleos: 5 min de recorte, unos 65 min de horneado, 20 min de compresión.
- Las pruebas automáticas usan un emulador. Los fps reales, la comodidad y las manos solo se comprueban con las gafas.
- La luz está fijada: si se mueve un mueble hay que volver a hornear.
- Los brillos de metal y vidrio son aproximados.
- Los datos estructurales de las etiquetas son un predimensionado, no un cálculo oficial.

## Licencia

Código: [MIT](LICENSE). Diseño de la casa y archivos de `assets/`: [todos los derechos reservados](LICENSE-DISENO.md). Terceros: [TERCEROS.md](TERCEROS.md).
