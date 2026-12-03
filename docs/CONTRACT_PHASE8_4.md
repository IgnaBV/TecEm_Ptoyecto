# Contrato de la Fase 8.4: generador automático de retos

El docente puede pedir a RootQuest que genere un reto **largo y encadenado** a partir de un
tema, una dificultad y una duración. El resultado se carga en el constructor (`RetoEditorPage`),
donde el docente lo revisa y edita antes de guardarlo. **No se guarda nada al generar.**

Restricciones del proyecto: el generador es **local y determinista** (plantillas, vocabulario y
semilla). No hay APIs externas de IA, no se entrena ningún modelo y no se añaden dependencias.
Por eso, en la interfaz se llama «Generar reto automáticamente» y **no** se presenta como IA
generativa.

## 1. Servicio `backend/app/services/classroom/generator.py`

```python
THEMES: tuple[ThemeInfo, ...]          # id, label, description (en español)
LENGTHS = {"short": (4, 5), "medium": (7, 9), "long": (11, 14)}  # rango de objetivos

@dataclass(frozen=True)
class GeneratedChallenge:
    spec: dict[str, Any]               # forma de entrada de parse_spec (sin "key" en objetivos)
    reference_solution: tuple[str, ...]  # órdenes que resuelven el reto, en orden
    seed: int

def generate_challenge(theme: str, difficulty: int, length: str, seed: int | None = None) -> GeneratedChallenge
```

- **Errores:** si el tema o la duración no existen, o la dificultad está fuera de 1–5, lanza `SpecError` con un mensaje legible.
- **Semilla:** con `seed=None` se elige una al azar y se devuelve. Con la misma semilla y los mismos parámetros, el reto es idéntico (`random.Random(seed)`).
- **Validez:** `spec` **siempre** pasa `parse_spec` y respeta todos los límites de `spec.py` (≤ 15 objetivos, ≤ 6 condiciones, ≤ 60 elementos de entorno, ≤ 5 pistas, etc.).
- **Temas:** cuatro como mínimo. Cada uno tiene su propio vocabulario y narrativa:
  - `oficina`: archivos de una empresa por departamentos.
  - `proyecto`: estructura de un proyecto de software.
  - `respaldo`: copias de seguridad y limpieza.
  - `servidor`: registros (logs), temporales y configuración.

### 1.1 Biblioteca de pasos

Cada paso produce un objetivo y sus órdenes de solución. Solo se usan comandos del simulador:
`pwd ls cd mkdir touch rm cp mv cat help clear`. El agente debe comprobar en
`app/services/lab/commands` qué opciones existen de verdad, por ejemplo si `rm -r` y `cp` a una carpeta funcionan.

| Paso | Condiciones típicas |
|---|---|
| Explorar una carpeta | `visited`, `command_succeeded ls` con `target` |
| Leer un archivo de instrucciones o nota | `command_succeeded cat` con `target` |
| Crear una estructura de carpetas (anidada si la dificultad es alta) | `path_exists directory` (varias) |
| Clasificar archivos en carpetas | `path_exists file` en el destino y `path_absent` en el origen |
| Renombrar | `path_exists` el nuevo y `path_absent` el antiguo |
| Copia de seguridad | `path_exists` y `file_content_equals` con el contenido del original |
| Crear archivos vacíos (marcadores, `LEEME`) | `path_exists file` |
| Limpieza de temporales o de una carpeta obsoleta | `path_absent` |
| Terminar en una carpeta | `cwd_is`. Como mucho uno y **siempre el último objetivo** |

### 1.2 Coherencia

Hay un planificador que modela el sistema de archivos. Garantiza que:

- **Nada se deshace.** El estado final satisface **todas** las condiciones de todos los objetivos: ningún paso posterior borra ni mueve lo que exige un objetivo anterior. Basta con una regla sencilla: cada archivo o carpeta lo modifica como mucho un paso.
- **Nada está resuelto de antemano.** En el estado inicial ningún objetivo está ya cumplido.
- **Las rutas existen.** Cada orden de la solución actúa sobre rutas que existen en ese momento.

### 1.3 Escalado por dificultad y duración

- **Duración:** número de objetivos dentro del rango de `LENGTHS`.
- **Dificultad 1–2:**
  - 1–2 condiciones por objetivo y carpetas de un nivel;
  - 4–5 pistas;
  - descripciones con rutas explícitas.
- **Dificultad 4–5:**
  - objetivos que combinan varias acciones (3–6 condiciones);
  - carpetas anidadas (p. ej. `archivo/2025/q1`) y más archivos de distracción en el entorno;
  - 1–2 pistas.
  - Las rutas siguen siendo explícitas en las descripciones: el reto es más largo y exigente, no ambiguo.
- **Instrucciones:** una narrativa de 2–4 frases según el tema, en `instructions` y en `description`. `learning_goals` enumera los comandos que se practican.
- **Puntuación y asistencia:**
  - `base_points = clamp(round(objetivos * 10 * (1 + (dificultad - 1) * 0.25)), 10, 1000)`.
  - `assistance = {"tutor": "conceptual", "autonomy_bonus_pct": 10}`.
- **Texto para el estudiante:** las **descripciones y pistas nunca contienen una orden completa** como «mv a b» o «mkdir x». Las pistas pueden nombrar un comando como concepto («El comando mv también sirve para renombrar»).
- **Idioma:** todo el texto está en español, con tildes.

## 2. API

- **Generar:** `POST /api/v1/classes/{class_id}/challenges/generate`. Requiere CSRF y que el usuario sea el docente dueño de la clase, con la misma comprobación que crear un reto. Ningún otro usuario puede usarlo, y obtiene el mismo error que en la creación.
  - Cuerpo: `{"theme": str, "difficulty": int 1-5, "length": "short"|"medium"|"long", "seed": int|null}`.
  - 200: `{"spec": <ChallengeSpecIn>, "reference_solution": [str], "seed": int}`.
  - Un `SpecError` devuelve 422 con el mismo formato que el resto del constructor.
  - No persiste nada.
- **Temas:** `GET /classes/meta` (`BuilderMetaOut`) añade `generator_themes: [{id, label, description}]` y `generator_lengths: [{id, label, objectives: "4–5"}]`.

## 3. Frontend (`RetoEditorPage` y `features/classroom`)

- **Botón:** «Generar reto automáticamente», visible siempre en el constructor, al crear y al editar.
- **Diálogo:**
  - Campos: tema (select con descripción), dificultad (1–5), duración (Corto, Medio o Largo, con el número de objetivos).
  - Botones «Generar» y «Cancelar».
  - Si el constructor ya tiene contenido, el diálogo avisa: «Se reemplazará el contenido actual del reto».
- **Al generar:**
  - El `spec` se carga en el constructor con `setSpec`; la programación no cambia.
  - Se guarda la semilla y aparece una nota: «Reto generado. Revísalo y ajústalo antes de guardarlo».
  - La nota incluye el botón «Otra variante», que vuelve a generar con los mismos parámetros y sin semilla.
- **Solución de referencia:** desplegable «Solución de referencia (solo la ves tú)» con las órdenes en monoespaciado. No se envía al guardar.
- **Estado y errores:** mientras genera, el botón muestra que está trabajando y queda deshabilitado. Los errores van en un `Callout` de error.
- **Estilo:** se reutilizan los componentes existentes (`Button`, `Callout`, el diálogo que ya usa el proyecto y `FormField`). Nada de neón, brillos ni degradados.
- **Tipos y validadores:** en `types/classroom.ts` y `services/classroomService.ts`, con el mismo estilo de guardas `isX` que ya existen.

## 4. Pruebas obligatorias

**Backend** (`tests/test_phase8_4_generator.py`):

- **Validez de todas las combinaciones:** temas × duraciones × dificultades 1–5 × 5 semillas. Para cada una:
  - `parse_spec` acepta el `spec` y se respetan los límites;
  - el número de objetivos está en el rango de la duración.
- **Solubilidad real:** ejecutar la `reference_solution` con el simulador y el motor de evaluación reales, en una vista previa del docente vía HTTP o con el servicio de intentos. Al final **todos** los objetivos están completos y **ninguna** orden falla.
  - Hacerlo al menos para cada tema × duración × {1, 3, 5} × 2 semillas.
- **No trivial:** en el estado inicial ningún objetivo está cumplido.
- **Determinismo:** la misma semilla da el mismo resultado; semillas distintas dan retos distintos para al menos un caso.
- **Textos sin solución:** ni las descripciones ni las pistas contienen ninguna línea de `reference_solution`.
- **Un solo `cwd_is`:** como mucho uno, y en el último objetivo.
- **API:**
  - El docente dueño obtiene 200 y no se crea ningún reto en la base.
  - Un estudiante o un docente de otra clase reciben un error.
  - Sin CSRF, error.
  - Tema inválido, 422.
  - `/classes/meta` incluye los temas.
- **Retos generados de extremo a extremo:** al menos un reto largo generado se guarda, se publica y un estudiante lo resuelve con la solución de referencia y obtiene puntos.

**Frontend** (vitest):

- El diálogo genera y carga el reto en el constructor.
- La advertencia de reemplazo aparece solo si hay contenido.
- «Otra variante» vuelve a llamar a la API.
- Se muestra la solución de referencia.
- Hay estado de error.
- Las guardas de tipo cubren la respuesta.

**Comandos de verificación:**

- Backend: `backend\.venv\Scripts\python.exe -m pytest -q`.
- Frontend: `npm test`, `npm run typecheck`, `npm run lint` y `npm run build` dentro de `frontend`.
