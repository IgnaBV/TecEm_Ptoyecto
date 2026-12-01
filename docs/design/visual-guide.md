# Guía visual de RootQuest

Referencia aportada por el usuario: [reference-landing-leccion-terminal.png](reference-landing-leccion-terminal.png). Muestra tres pantallas: landing, lección y terminal de práctica.

Esta guía **reemplaza** la paleta azul/violeta de la especificación inicial de la Fase 1.

## Principios
- **Estética "sistema operativo retro-moderno":** las tarjetas parecen ventanas de una aplicación de escritorio. Tienen barra de título, nombre de "proceso" en monoespaciada (`terminal.exe`, `paso_1.exe`, `estructura`) y controles de ventana (`_ □ ×`); el `×` va en color de acento.
- **Fondo y acento:** fondo carbón cálido (no gris neutro puro) con un único color de acento melocotón/terracota. No se usan degradados de marca.
- **Contraste tipográfico:** titulares grandes y compactos en una sans grotesca; etiquetas, kickers y metadatos en monoespaciada, pequeños y en mayúsculas o snake_case.
- **Terminal:** fondo más oscuro que la superficie. El prompt `user@rootquest:~$` va en verde y los comandos en texto claro.
- **Densidad:** espaciado generoso entre secciones y compacto dentro de las ventanas. Bordes finos y radios pequeños (6–10 px).

## Paleta oficial (definida por el usuario)
| Color | Token | Uso |
|---|---|---|
| `#181919` | `surface` | fondo de la app |
| `#272929` | `surface-raised` | ventanas, tarjetas, barras de título |
| `#3A3C3B` | `line` / `surface-overlay` | bordes, separadores, hover |
| `#CC947B` | `accent` | CTA primaria, insignias, logo, `×` de ventana, ítem activo, foco |
| `#9A9B98` | `fg-muted` | texto secundario, etiquetas mono |
| `#EEEAE6` | `fg` | texto principal |

### Derivados (no son colores nuevos de marca)
| Token | Valor | Uso |
|---|---|---|
| `surface-sunken` | `#181919` o algo más oscuro (`#121313`) | interior de la terminal y bloques de código |
| `accent-soft` | `#CC947B` al ~15 % de opacidad | fondo del ítem activo y de avisos |
| `on-accent` | `#181919` | texto sobre botones de acento |

### Colores semánticos auxiliares
Solo se usan para estados y para el prompt de la terminal, nunca como color de marca:
- **`prompt` / `success`:** verde suave, p. ej. `#8FC46A`. Prompt y estado "en línea".
- **`warning`:** ámbar suave. Estado "degradado".
- **`danger`:** rojo suave. Estado "sin conexión".

## Tipografía
- **Display/UI:** Space Grotesk (vía `@fontsource-variable`, sin CDN).
- **Mono:** JetBrains Mono (vía `@fontsource-variable`).

## Componentes base
- **`AppWindow`:** barra de título con nombre en mono a la izquierda y controles a la derecha. Son decorativos y llevan `aria-hidden`, así que no son botones.
- **`TerminalBlock`:** muestra líneas `prompt + comando` y su salida. Solo es de lectura; nunca ejecuta nada.
- **`Kicker`:** etiqueta mono pequeña sobre los títulos de sección (`// 01 · TEMAS`).
- **`Button`:**
  - `primary`: fondo de acento con texto oscuro.
  - `secondary`: borde con fondo transparente.
- **`Badge`:** píldora pequeña en mono para dificultad o estado.
- **Header superior:** logo (cuadro de acento con icono de terminal) + nombre + enlaces + CTA.
- **Navegación lateral tipo lección:** panel-ventana con lista de ítems; el activo lleva fondo `accent-soft`.

## Las tres pantallas y su fase
| Pantalla | Contenido | Fase |
|---|---|---|
| Landing | hero + terminal demo, grid de temas, "Tres pasos por lección" | Estructura visual en Fase 1, sin datos ficticios |
| Lección | índice lateral, contenido, quiz | Fase posterior (misiones/lecciones) |
| Terminal de práctica | Xterm + panel de tarea con checklist + pistas | Fase posterior (terminal virtual) |
