# Kindle Dashboard — guía de uso del logo

**Idea:** el panel achaflanado del dashboard con una puerta en arco: el panel de casa.

## Piezas

| Fichero | Uso |
|---|---|
| `kindle-dashboard-symbol.svg` | Símbolo, master |
| `kindle-dashboard-symbol-small.svg` | Símbolo por debajo de 32 px (llena el lienzo, puerta más ancha) |
| `kindle-dashboard-horizontal.svg` | Lockup principal: símbolo + nombre en dos líneas, de la altura del panel |
| `kindle-dashboard-wide.svg` | Una línea, para franjas estrechas (cabeceras) |
| `kindle-dashboard-stacked.svg` | Apilado, para formatos verticales |
| `kindle-dashboard-wordmark.svg` | Solo el nombre |
| `symbol/` | Negro, blanco, gris, cuadrado, app icon, favicon y `favicon.ico` (los iconos web que usa la página están en `web/`) |
| `lockups/` | Cada lockup en negro y blanco, SVG y PNG de 1200 px |

Todo son trazados: no hay texto vivo ni fuentes que instalar. Las letras están dibujadas a mano (monoespaciadas, trazo 14 sobre una celda de 52×80, chaflanes a 45°), así que no dependen de ninguna licencia de fuente.

## Color

| Nombre | HEX | RGB | CMYK | Pantone (aprox.) | Uso |
|---|---|---|---|---|---|
| Tinta | `#111111` | 17 17 17 | 0 0 0 93 | Neutral Black C | Logo sobre claro |
| Papel | `#FFFFFF` | 255 255 255 | 0 0 0 0 | — | Fondo; logo sobre oscuro |
| Gris | `#969696` | 150 150 150 | 0 0 0 41 | Cool Gray 7 C | Solo usos secundarios (el gris de los textos del dashboard) |

En el Kindle (e-ink, 16 grises) usa negro puro `#000000` y blanco puro: el `#111111` es para pantalla e impresión.

## Espacio de respeto

Alrededor del logo deja como mínimo el **ancho de la puerta** (36 % del ancho del panel) libre de texto y bordes.

## Tamaños mínimos

- Símbolo: 32 px; entre 16 y 31 px usa `kindle-dashboard-symbol-small.svg` (el favicon ya lo usa).
- Lockup horizontal: 120 px de ancho.
- Lockup de una línea: 200 px de ancho; por debajo, solo el símbolo.

## Fondos

- Tinta sobre blanco o sobre el papel claro del dashboard.
- Blanco sobre negro (tema oscuro). El blanco sobre negro parece más grueso: si se usa grande, revisa la versión blanca a ojo.
- Sobre fotos (p. ej. el póster) solo si la zona es lisa y con buen contraste.

## No hacer

- Estirar, inclinar o girar el símbolo.
- Cerrar la puerta, rellenarla o poner algo dentro.
- Quitar los chaflanes o pasarlos a las otras esquinas.
- Volver a escribir el nombre con una fuente: usa los trazados.
- Añadir sombras, degradados o el halo neón al logo (el halo es del tema oscuro del dashboard, no de la marca).
- Más de una tinta a la vez.

## Pendiente

- No se ha hecho búsqueda de marcas registradas. "Kindle" es una marca de Amazon: vale para un proyecto personal, no para publicarlo como producto.
- La versión blanca no está adelgazada a mano.
