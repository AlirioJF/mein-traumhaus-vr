# Mein Traumhaus VR

Camina a **escala 1:1** por toda una casa Earthship y su jardín con unas **Meta Quest 3**: entra y sal por sus puertas, sube por la torre hasta la planta alta y el observatorio, sin cable y sin instalar nada. También funciona en móvil y PC.

**Autor: Alirio Jiménez Franco** · [autoría detallada](AUTHORS.md)

![Salón con kiva y fachada sur con el pabellón y la piscina](docs/salon.jpg)

## Cómo entrar con las Quest 3

1. Abre el navegador de las gafas y entra en la dirección de la página.
2. Pulsa **Entrar en VR** y acepta el permiso.
3. Apunta al suelo, mantén el gatillo (o pellizca) y suelta para teletransportarte.
4. Mueve la palanca a los lados para girar 30°.
5. Pulsa **X** o **A** (con manos: pellizco izquierdo) para el menú: día o noche, puntos de vista, cinta métrica, ingeniería y rendimiento.

La planta baja se carga primero; la planta alta y el jardín, mientras ya caminas. Un aviso dice cuándo están listos.

En PC: arrastra para mirar, haz clic en el suelo o usa WASD. La tecla P muestra el rendimiento.

## Resultados

| Medida | Planta baja | Planta alta | Jardín |
|---|---|---|---|
| Triángulos de la zona | 449 mil | 265 mil, más 86 mil del jardín | 542 mil |
| Superficie para caminar | 114 m² | 64 m² | 1.779 m² |
| Descarga | 95 MB | 70 MB | 74 MB |

En el punto de vista más cargado (la piscina) se dibujan 566.619 triángulos por ojo. En el salón, 842.600 y 38 draw calls con los dos ojos. No hay ninguna luz en tiempo real; la casa completa tiene 14,6 millones de triángulos y 63 luces.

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

La casa se divide en tres zonas (planta baja, planta alta y jardín) y solo se dibuja una. Cada zona incluye lo que se ve de las otras desde ella, así que el cambio en una puerta o en la escalera no se nota.

Correcciones del modelo descubiertas al recorrerlo, en `blender/modelo/`:

- `v14_raices.py`: tierra, raíces y suelo de la torre.
- `v15_visita_vr.py`: cambios tras la primera visita con las gafas.
- `v16_accesible.py`: anchos de paso, puertas, balcones, bancales y rampa.

| Archivo | Función |
|---|---|
| `src/main.js` | Arranque, interfaz y bucle |
| `src/zona.js` | Carga y materiales con luz horneada |
| `src/vr.js` | Teletransporte, giro, avance suave y viñeta |
| `src/paso.js` | Colisiones y alturas: mapas de celdas de 5 cm (10 cm en el jardín) |
| `src/menu.js`, `src/cinta.js`, `src/carteles.js` | Menú de muñeca, cinta métrica y etiquetas |
| `src/pantalla.js` | Controles de móvil y PC |
| `config/baja.json`, `alta.json`, `exterior.json` | Todo lo específico de cada zona |

## Reproducir

El archivo `.blend` (unos 480 MB) no está en el repositorio. Con él:

```bash
for z in baja alta exterior; do
  blender -b Earthship_V16.blend -P blender/01_preparar_zona.py -- config/$z.json trabajo
  blender -b trabajo/${z}_vr.blend -P blender/02_hornear.py -- config/$z.json trabajo
  blender -b trabajo/${z}_luz.blend -P blender/03_exportar.py -- config/$z.json trabajo
done
npm install && npm run empaquetar
npm run servir      # http://localhost:8080
npm run probar      # emulador de Quest 3 en Chrome
```

WebXR exige HTTPS; `localhost` es la excepción.

## Límites

- La preparación tarda horas por zona en 2 núcleos.
- Las pruebas automáticas usan un emulador. Los fps reales, la comodidad y las manos solo se comprueban con las gafas.
- La luz está fijada: si se mueve un mueble hay que volver a hornear.
- Los brillos de metal y vidrio son aproximados.
- Las puertas están siempre abiertas: es una visita, no una simulación.
- Los datos estructurales de las etiquetas son un predimensionado, no un cálculo oficial.

## Licencia

Código: [MIT](LICENSE). Diseño de la casa y archivos de `assets/`: [todos los derechos reservados](LICENSE-DISENO.md). Terceros: [TERCEROS.md](TERCEROS.md).
