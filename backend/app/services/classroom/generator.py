"""Generador determinista de retos (Fase 8.4, docs/CONTRACT_PHASE8_4.md §1).

Sin IA ni APIs externas: plantillas, vocabulario y una semilla (``random.Random(seed)``).
Cada tema describe una tarea real: una bandeja desordenada, documentos con su categoría,
temporales que solo se borran, notas que solo se leen y una copia de seguridad. El plan sigue
siempre el mismo orden narrativo (leer la nota, crear la estructura, clasificar, renombrar,
copiar lo importante, limpiar, comprobar y terminar en una carpeta) y cada objetivo agrupa
acciones de un mismo tipo en una misma zona.

Un modelo mínimo del sistema de archivos replica las reglas del simulador: la solución de
referencia se valida al generarla y ningún objetivo está cumplido al empezar ni se deshace.
Solo se usan órdenes que el simulador acepta de verdad: no hay ``rm -r``, ``mkdir -p`` ni
``cp`` de carpetas, así que los directorios se crean de uno en uno y se borran solo archivos.
"""

from __future__ import annotations

import posixpath
import random
from dataclasses import dataclass, field
from typing import Any

from app.services.classroom.spec import SpecError, parse_spec
from app.services.missions.catalog import HOME

_ROOT = "/home"
MAX_ATTEMPTS = 500


# ---------------------------------------------------------------------------
# Opciones públicas
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ThemeInfo:
    id: str
    label: str
    description: str


@dataclass(frozen=True)
class LengthInfo:
    id: str
    label: str
    low: int
    high: int

    @property
    def objectives(self) -> str:
        return f"{self.low}–{self.high}"


THEMES: tuple[ThemeInfo, ...] = (
    ThemeInfo("oficina", "Oficina", "Documentos de una empresa que hay que clasificar antes del cierre."),
    ThemeInfo("proyecto", "Proyecto de software", "Código, pruebas y documentación de un proyecto antes de entregarlo."),
    ThemeInfo("respaldo", "Copias de seguridad", "Ordenar el escritorio, guardar copias y borrar los temporales."),
    ThemeInfo("servidor", "Servidor", "Mantenimiento semanal: registros, configuración e incidencias."),
)

LENGTH_OPTIONS: tuple[LengthInfo, ...] = (
    LengthInfo("short", "Corto", 4, 5),
    LengthInfo("medium", "Medio", 7, 9),
    LengthInfo("long", "Largo", 11, 14),
)
LENGTHS: dict[str, tuple[int, int]] = {item.id: (item.low, item.high) for item in LENGTH_OPTIONS}


@dataclass(frozen=True)
class GeneratedChallenge:
    spec: dict[str, Any]
    reference_solution: tuple[str, ...]
    seed: int


# ---------------------------------------------------------------------------
# Vocabulario: categorías, documentos (con su categoría), temporales y notas
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Category:
    folder: str
    phrase: str  # cómo se nombra el grupo en un objetivo: «Clasifica {phrase} en {folder}»


@dataclass(frozen=True)
class _Doc:
    name: str
    category: str | None  # None = distractor: no pertenece al encargo y no se toca
    content: str
    important: bool = True  # solo los importantes se copian a la copia de seguridad
    renamed: bool = False  # se renombra según la convención del tema


@dataclass(frozen=True)
class _Vocab:
    titles: tuple[str, ...]
    intro: tuple[str, str]
    inbox: str
    backup: str
    final_word: str  # sustituye a «borrador» al renombrar
    suffix: str  # se añade al nombre en el resto de renombres
    categories: tuple[_Category, ...]
    docs: tuple[_Doc, ...]
    temps: tuple[tuple[str, str], ...]  # solo se borran
    note: tuple[str, str]  # solo se leen


_VOCAB: dict[str, _Vocab] = {
    "oficina": _Vocab(
        titles=("Ordena los archivos de la oficina", "Cierre del trimestre", "Preparación de la auditoría"),
        intro=(
            "Eres la persona encargada del archivo de una pequeña empresa.",
            "Antes del cierre hay que dejar cada documento en su departamento.",
        ),
        inbox="bandeja",
        backup="copias",
        final_word="final_2025",
        suffix="_2025",
        categories=(
            _Category("contabilidad", "las facturas"),
            _Category("personal", "los documentos de personal"),
            _Category("compras", "los presupuestos y pedidos"),
            _Category("ventas", "los contratos y clientes"),
        ),
        docs=(
            _Doc("factura_enero.txt", "contabilidad", "Factura de enero: 1.200 euros.", renamed=True),
            _Doc("factura_febrero.txt", "contabilidad", "Factura de febrero: 950 euros.", renamed=True),
            _Doc("factura_marzo.txt", "contabilidad", "Factura de marzo: 1.030 euros.", renamed=True),
            _Doc("nomina_marzo.txt", "personal", "Nóminas de marzo revisadas."),
            _Doc("alta_empleado.txt", "personal", "Alta de una persona en plantilla."),
            _Doc("nomina_abril.txt", "personal", "Nóminas de abril pendientes."),
            _Doc("presupuesto_borrador.txt", "compras", "Presupuesto anual en revisión.", important=False, renamed=True),
            _Doc("pedido_papel.txt", "compras", "Pedido de papel: 20 paquetes."),
            _Doc("pedido_toner.txt", "compras", "Pedido de tóner: 4 cartuchos."),
            _Doc("contrato_proveedor.txt", "ventas", "Contrato vigente hasta 2027."),
            _Doc("cliente_lista.txt", "ventas", "Lista de clientes activos."),
            _Doc("cliente_nuevo.txt", "ventas", "Cliente nuevo: Taller Sol."),
            _Doc("ideas_reunion.txt", None, "Ideas para la reunión del jueves.", important=False),
            _Doc("foto_oficina.txt", None, "Foto de la sala de juntas.", important=False),
        ),
        temps=(
            ("borrador.tmp", "Versión antigua del presupuesto."),
            ("copia_vieja.bak", "Copia obsoleta."),
            ("cache_excel.tmp", ""),
        ),
        note=(
            "LEEME.txt",
            "Cierre del mes: clasifica cada documento en su departamento, renombra los borradores "
            "con el año, copia lo importante en la carpeta de copias y borra los temporales.",
        ),
    ),
    "proyecto": _Vocab(
        titles=("Organiza el proyecto de software", "Prepara la entrega del proyecto", "Limpia el repositorio"),
        intro=(
            "Formas parte de un equipo que mantiene un proyecto de software.",
            "Hay que dejar el proyecto ordenado antes de la entrega.",
        ),
        inbox="sin_clasificar",
        backup="respaldo",
        final_word="final",
        suffix="_v2",
        categories=(
            _Category("codigo", "el código"),
            _Category("pruebas", "las pruebas"),
            _Category("documentacion", "la documentación"),
            _Category("recursos", "los recursos"),
        ),
        docs=(
            _Doc("login.py", "codigo", "def login(usuario): ..."),
            _Doc("api_cliente.py", "codigo", "class ClienteApi: ...", renamed=True),
            _Doc("main.py", "codigo", "def main(): ..."),
            _Doc("test_login.py", "pruebas", "def test_login(): ..."),
            _Doc("test_api.py", "pruebas", "def test_api(): ..."),
            _Doc("test_main.py", "pruebas", "def test_main(): ..."),
            _Doc("guia_instalacion.md", "documentacion", "Pasos para instalar el proyecto."),
            _Doc("api_borrador.md", "documentacion", "Borrador de la API.", important=False, renamed=True),
            _Doc("changelog.md", "documentacion", "Cambios de la versión 1.2."),
            _Doc("logo.svg", "recursos", "<svg></svg>"),
            _Doc("estilos.css", "recursos", "body { margin: 0; }"),
            _Doc("fuentes_info.txt", "recursos", "Fuentes usadas en la interfaz."),
            _Doc("reunion_equipo.txt", None, "Acta de la reunión de equipo.", important=False),
            _Doc("captura_pantalla.png", None, "Captura de prueba.", important=False),
        ),
        temps=(
            ("cache.tmp", ""),
            ("compilado_viejo.bak", "Compilación anterior."),
            ("salida.tmp", "Restos de una compilación."),
        ),
        note=(
            "LEEME.txt",
            "Antes de la entrega: separa el código, las pruebas, la documentación y los recursos, "
            "renombra las versiones de trabajo, copia lo importante en respaldo y borra los temporales.",
        ),
    ),
    "respaldo": _Vocab(
        titles=("Copia de seguridad de los documentos", "Limpieza del equipo", "Respaldo mensual"),
        intro=(
            "Tienes que cuidar las copias de seguridad de tu equipo.",
            "Antes de borrar nada, hay que guardar una copia de lo importante.",
        ),
        inbox="escritorio",
        backup="copias",
        final_word="final",
        suffix="_2025",
        categories=(
            _Category("documentos", "los documentos"),
            _Category("fotos", "las fotos"),
            _Category("personal", "los documentos personales"),
            _Category("trabajo", "los documentos de trabajo"),
        ),
        docs=(
            _Doc("tesis_borrador.txt", "documentos", "Capítulo 1 terminado.", important=False, renamed=True),
            _Doc("contrato_alquiler.txt", "documentos", "Contrato de alquiler vigente."),
            _Doc("carta_banco.txt", "documentos", "Carta del banco sobre la cuenta."),
            _Doc("foto_playa.jpg", "fotos", "Foto de la playa."),
            _Doc("foto_familia.jpg", "fotos", "Foto de la familia."),
            _Doc("foto_viaje.jpg", "fotos", "Foto del viaje de verano."),
            _Doc("curriculum.txt", "personal", "Versión de 2025 del currículum."),
            _Doc("seguro_salud.txt", "personal", "Póliza del seguro de salud."),
            _Doc("agenda.txt", "personal", "Citas de la semana.", important=False),
            _Doc("informe_proyecto.txt", "trabajo", "Informe del proyecto.", renamed=True),
            _Doc("presentacion.txt", "trabajo", "Guion de la presentación."),
            _Doc("factura_servicio.txt", "trabajo", "Factura del servicio de limpieza."),
            _Doc("ideas_sueltas.txt", None, "Ideas sin ordenar.", important=False),
            _Doc("lista_compra.txt", None, "Leche, pan y huevos.", important=False),
        ),
        temps=(
            ("descarga_parcial.tmp", ""),
            ("copia_rota.bak", "Archivo incompleto."),
            ("miniatura.tmp", ""),
        ),
        note=(
            "LEEME.txt",
            "Antes de borrar nada: ordena documentos, fotos y papeles en sus carpetas, renombra los "
            "borradores, copia lo importante en la carpeta de copias y borra los temporales del escritorio.",
        ),
    ),
    "servidor": _Vocab(
        titles=("Ordena los registros del servidor", "Mantenimiento del servidor", "Revisión de registros y configuración"),
        intro=(
            "Administras un servidor que guarda registros, configuración e incidencias.",
            "Hay que dejarlo ordenado antes de la revisión semanal.",
        ),
        inbox="volcado",
        backup="copias",
        final_word="final",
        suffix="_2025",
        categories=(
            _Category("logs", "los registros"),
            _Category("config", "los ficheros de configuración"),
            _Category("incidencias", "las incidencias"),
            _Category("informes", "los informes"),
        ),
        docs=(
            _Doc("acceso.log", "logs", "GET /inicio 200"),
            _Doc("errores.log", "logs", "ERROR: disco al 91 por ciento."),
            _Doc("backup.log", "logs", "Copia completada sin errores."),
            _Doc("puerto.conf", "config", "puerto=8080"),
            _Doc("usuarios.conf", "config", "limite=50"),
            _Doc("red.conf", "config", "interfaz=eth0"),
            _Doc("incidencia_disco_borrador.txt", "incidencias", "Disco casi lleno.", important=False, renamed=True),
            _Doc("reinicio_servicio.txt", "incidencias", "Reinicio del servicio a las 03:00."),
            _Doc("corte_red.txt", "incidencias", "Corte breve de red el lunes."),
            _Doc("estado.txt", "informes", "Servicio en marcha."),
            _Doc("cron.txt", "informes", "Limpieza cada noche.", renamed=True),
            _Doc("resumen_mes.txt", "informes", "Resumen del mes."),
            _Doc("notas_turno.txt", None, "Notas del turno de noche.", important=False),
            _Doc("ping_prueba.txt", None, "Prueba de conexión.", important=False),
        ),
        temps=(
            ("sesion_1.tmp", ""),
            ("cola.tmp", "Trabajos en espera."),
            ("salida_vieja.bak", "Salida anterior."),
        ),
        note=(
            "LEEME.txt",
            "Mantenimiento semanal: clasifica registros, configuración, incidencias e informes en sus "
            "carpetas, renombra los borradores, copia los ficheros importantes en copias y borra los temporales.",
        ),
    ),
}

_DIFFICULTY_NOTES = {
    "basic": "Empieza por lo sencillo: cada objetivo indica su ruta.",
    "medium": "Algunos objetivos agrupan varios archivos.",
    "hard": "Hay grupos grandes de archivos y algunos documentos que no forman parte del encargo.",
}

# Pistas: nombran un comando como concepto, nunca una orden completa.
_HINT_BY_COMMAND: dict[str, str] = {
    "ls": "El comando ls muestra lo que contiene una carpeta.",
    "cat": "Con cat puedes leer el contenido de un archivo de texto.",
    "mkdir": "mkdir crea carpetas nuevas, y la carpeta padre tiene que existir antes.",
    "mv": "mv sirve tanto para mover archivos como para renombrarlos.",
    "cp": "cp deja el original en su sitio y crea una copia.",
    "rm": "rm borra archivos; en este simulador no borra carpetas.",
    "cd": "cd cambia la carpeta en la que estás; el reto comprueba dónde terminas.",
}
_GENERIC_HINTS: tuple[str, ...] = (
    "Las rutas del reto son relativas a tu carpeta personal.",
    "Comprueba con ls lo que has hecho antes de avanzar.",
    "Si un comando falla, lee el mensaje: indica qué ruta no existe.",
    "Los nombres distinguen mayúsculas y minúsculas.",
)

# Configuración de cada longitud: cuántas partes del encargo se incluyen.
_LENGTH_SPACE: dict[str, dict[str, tuple[Any, ...]]] = {
    "short": {"cats": (1, 2), "explore": (False,), "backup": (False,), "rename": (False, True), "temps": (0, 1), "checks": (0,)},
    "medium": {"cats": (2, 3), "explore": (True, False), "backup": (True, False), "rename": (True, False), "temps": (1, 2), "checks": (0, 1)},
    "long": {"cats": (3, 4), "explore": (True,), "backup": (True,), "rename": (True, False), "temps": (2, 3), "checks": (1, 2)},
}


def catalog(theme: str) -> dict[str, Any]:
    """Catálogo público de un tema: carpetas, categoría de cada documento y tipos de archivo."""
    vocab = _VOCAB[theme]
    return {
        "inbox": vocab.inbox,
        "backup": vocab.backup,
        "note": vocab.note[0],
        "categories": tuple(c.folder for c in vocab.categories),
        "file_category": {d.name: d.category for d in vocab.docs if d.category is not None},
        "distractors": {d.name for d in vocab.docs if d.category is None},
        "temps": {name for name, _ in vocab.temps},
        "important": {d.name for d in vocab.docs if d.important},
        "renamed": {d.name for d in vocab.docs if d.renamed},
    }


# ---------------------------------------------------------------------------
# Modelo del sistema de archivos (replica las reglas del simulador que usa el plan)
# ---------------------------------------------------------------------------
class _PlanError(Exception):
    """El plan pide algo que el simulador no admitiría. Es un error interno del generador."""


@dataclass
class _Node:
    kind: str  # "file" | "directory"
    content: str = ""


class _Model:
    def __init__(self, nodes: dict[str, _Node]) -> None:
        self.nodes: dict[str, _Node] = dict(nodes)
        self.cwd = HOME
        self.log: list[tuple[str, tuple[str, ...]]] = []  # (comando, operandos resueltos)

    def abs(self, arg: str) -> str:
        return posixpath.normpath(arg if arg.startswith("/") else posixpath.join(self.cwd, arg))

    def _dir(self, path: str) -> None:
        node = self.nodes.get(path)
        if node is None or node.kind != "directory":
            raise _PlanError(f"no existe la carpeta {path}")

    def _file(self, path: str) -> _Node:
        node = self.nodes.get(path)
        if node is None or node.kind != "file":
            raise _PlanError(f"no existe el archivo {path}")
        return node

    def apply(self, line: str) -> None:
        command, *args = line.split(" ")
        if command == "mkdir":
            path = self.abs(args[0])
            if path in self.nodes:
                raise _PlanError(f"ya existe {path}")
            self._dir(posixpath.dirname(path))
            self.nodes[path] = _Node("directory")
            resolved: tuple[str, ...] = (path,)
        elif command == "ls":
            resolved = tuple(self.abs(arg) for arg in args) or (self.cwd,)
            for path in resolved:
                if path not in self.nodes:
                    raise _PlanError(f"no existe {path}")
        elif command == "cat":
            resolved = tuple(self.abs(arg) for arg in args)
            for path in resolved:
                self._file(path)
        elif command == "cd":
            resolved = (self.abs(args[0]),)
            self._dir(resolved[0])
            self.cwd = resolved[0]
        elif command == "rm":
            path = self.abs(args[0])
            self._file(path)
            del self.nodes[path]
            resolved = (path,)
        elif command in ("mv", "cp"):
            source = self.abs(args[0])
            node = self._file(source)
            dest = self.abs(args[1])
            if dest in self.nodes and self.nodes[dest].kind == "directory":
                dest = posixpath.join(dest, posixpath.basename(source))
            self._dir(posixpath.dirname(dest))
            if dest == source or (dest in self.nodes and self.nodes[dest].kind == "directory"):
                raise _PlanError(f"destino no válido para {line}")
            if command == "mv":
                del self.nodes[source]
            self.nodes[dest] = _Node("file", node.content)
            resolved = (source, dest)
        else:  # El planificador solo emite los comandos anteriores.
            raise _PlanError(f"comando no modelado: {command}")
        self.log.append((command, resolved))

    def holds(self, cond: dict[str, Any]) -> bool:
        kind = cond["kind"]
        if kind == "path_exists":
            node = self.nodes.get(cond["path"])
            return node is not None and cond.get("node_type") in (None, node.kind)
        if kind == "path_absent":
            return cond["path"] not in self.nodes
        if kind == "file_content_equals":
            node = self.nodes.get(cond["path"])
            return node is not None and node.kind == "file" and node.content == cond["content"]
        if kind == "cwd_is":
            return self.cwd == cond["path"]
        if kind == "command_succeeded":
            target = cond.get("target")
            return any(
                command == cond["command"] and (target is None or target in resolved)
                for command, resolved in self.log
            )
        raise _PlanError(f"condición no modelada: {kind}")


# ---------------------------------------------------------------------------
# Configuración y entorno inicial
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Config:
    categories: tuple[_Category, ...]
    docs: tuple[_Doc, ...]
    distractors: tuple[_Doc, ...]
    temps: tuple[tuple[str, str], ...]
    explore: bool
    backup: bool
    rename: bool
    checks: tuple[str, ...]


def _bucket(difficulty: int) -> int:
    return 0 if difficulty <= 2 else (1 if difficulty == 3 else 2)


def _draw(rng: random.Random, vocab: _Vocab, difficulty: int, length: str) -> _Config:
    space = _LENGTH_SPACE[length]
    level = _bucket(difficulty)
    chosen = sorted(rng.sample(vocab.categories, rng.choice(space["cats"])), key=vocab.categories.index)
    low, high = ((1, 1), (1, 2), (2, 3))[level]
    docs: list[_Doc] = []
    for category in chosen:
        pool = [doc for doc in vocab.docs if doc.category == category.folder]
        picked = rng.sample(pool, min(rng.randint(low, high), len(pool)))
        docs.extend(sorted(picked, key=pool.index))
    distractor_pool = [doc for doc in vocab.docs if doc.category is None]
    distractor_count = (0, 1, len(distractor_pool))[level]
    distractors = sorted(rng.sample(distractor_pool, distractor_count), key=distractor_pool.index)
    temps = sorted(rng.sample(vocab.temps, min(rng.choice(space["temps"]), len(vocab.temps))), key=vocab.temps.index)
    checks = rng.sample(list(chosen), min(rng.choice(space["checks"]), len(chosen)))
    return _Config(
        categories=tuple(chosen),
        docs=tuple(docs),
        distractors=tuple(distractors),
        temps=tuple(temps),
        explore=rng.choice(space["explore"]),
        backup=rng.choice(space["backup"]),
        rename=rng.choice(space["rename"]),
        checks=tuple(category.folder for category in checks),
    )


def _home(relative: str) -> str:
    return f"{HOME}/{relative}"


def _backup_levels(vocab: _Vocab, difficulty: int) -> tuple[str, ...]:
    """Copia de seguridad con su estructura: copias, copias/2025 y copias/2025/q1 según dificultad."""
    levels = [vocab.backup]
    if difficulty >= 3:
        levels.append("2025")
    if difficulty >= 4:
        levels.append("q1")
    return tuple(levels)


def _entries(vocab: _Vocab, cfg: _Config) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = [{"path": _home(vocab.inbox), "type": "directory"}]
    for doc in (*cfg.docs, *cfg.distractors):
        entries.append({"path": _home(f"{vocab.inbox}/{doc.name}"), "type": "file", "content": doc.content})
    for name, content in cfg.temps:
        entries.append({"path": _home(f"{vocab.inbox}/{name}"), "type": "file", "content": content})
    name, content = vocab.note
    entries.append({"path": _home(name), "type": "file", "content": content})
    return entries


def _nodes(entries: list[dict[str, Any]]) -> dict[str, _Node]:
    nodes = {_ROOT: _Node("directory"), HOME: _Node("directory")}
    for entry in entries:
        nodes[entry["path"]] = _Node(entry["type"], entry.get("content", ""))
    return nodes


def _renamed(doc: _Doc, vocab: _Vocab) -> str:
    stem, ext = posixpath.splitext(doc.name)
    if "borrador" in stem:
        return stem.replace("borrador", vocab.final_word) + ext
    return stem + vocab.suffix + ext


def _join(items: list[str]) -> str:
    """Enumeración en español: «a, b y c»."""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " y " + items[-1]


def _chunks(items: list[Any], size: int) -> list[list[Any]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


def _shown(path: str) -> str:
    """Ruta tal como la lee el estudiante: relativa a su carpeta personal."""
    return path[len(HOME) + 1 :] if path.startswith(HOME + "/") else path


# ---------------------------------------------------------------------------
# Planificador: fases en orden narrativo
# ---------------------------------------------------------------------------
@dataclass
class _Planner:
    vocab: _Vocab
    cfg: _Config
    difficulty: int
    model: _Model
    solution: list[str] = field(default_factory=list)
    objectives: list[tuple[str, list[dict[str, Any]]]] = field(default_factory=list)
    location: dict[str, str] = field(default_factory=dict)  # nombre original -> ruta actual

    def __post_init__(self) -> None:
        for doc in (*self.cfg.docs, *self.cfg.distractors):
            self.location[doc.name] = _home(f"{self.vocab.inbox}/{doc.name}")
        for name, _ in self.cfg.temps:
            self.location[name] = _home(f"{self.vocab.inbox}/{name}")

    @property
    def move_size(self) -> int:
        return (1, 2, 3)[_bucket(self.difficulty)]

    @property
    def folder_size(self) -> int:
        return (2, 3, 4)[_bucket(self.difficulty)]

    @property
    def temp_size(self) -> int:
        return (2, 3, 3)[_bucket(self.difficulty)]

    @property
    def backup_path(self) -> str:
        return posixpath.join(HOME, *_backup_levels(self.vocab, self.difficulty))

    def run(self, line: str) -> None:
        self.model.apply(line)
        self.solution.append(line)

    def rel(self, path: str) -> str:
        rel = posixpath.relpath(path, self.model.cwd)
        return path if rel.startswith("..") else rel

    def add(self, text: str, conditions: list[dict[str, Any]]) -> None:
        self.objectives.append((text[0].upper() + text[1:], conditions))

    def build(self) -> None:
        self.read_note()
        if self.cfg.explore:
            self.explore()
        for group in _chunks(list(self.cfg.categories), self.folder_size):
            self.make_folders(group)
        if self.cfg.backup:
            self.make_backup()
        for category in self.cfg.categories:
            docs = [doc for doc in self.cfg.docs if doc.category == category.folder]
            for group in _chunks(docs, self.move_size):
                self.classify(category, group)
        if self.cfg.backup:
            important = [doc for doc in self.cfg.docs if doc.important]
            for group in _chunks(important, self.move_size):
                self.copy_backup(group)
        for group in _chunks(list(self.cfg.temps), self.temp_size):
            self.delete_temps(group)
        for folder in self.cfg.checks:
            self.check(folder)
        self.finish()

    # --- fases ------------------------------------------------------------
    def read_note(self) -> None:
        note = _home(self.vocab.note[0])
        self.run(f"cat {self.rel(note)}")
        self.add(
            f"lee la nota {self.vocab.note[0]} con las instrucciones",
            [{"kind": "command_succeeded", "command": "cat", "target": note}],
        )

    def explore(self) -> None:
        inbox = _home(self.vocab.inbox)
        self.run(f"ls {self.rel(inbox)}")
        self.add(
            f"revisa el contenido de {self.vocab.inbox}",
            [{"kind": "command_succeeded", "command": "ls", "target": inbox}],
        )

    def make_folders(self, group: list[_Category]) -> None:
        conditions = []
        for category in group:
            path = _home(category.folder)
            self.run(f"mkdir {self.rel(path)}")
            conditions.append({"kind": "path_exists", "path": path, "node_type": "directory"})
        folders = [c.folder for c in group]
        self.add(("crea la carpeta " if len(folders) == 1 else "crea las carpetas ") + _join(folders), conditions)

    def make_backup(self) -> None:
        conditions = []
        path = HOME
        for level in _backup_levels(self.vocab, self.difficulty):
            path = posixpath.join(path, level)
            self.run(f"mkdir {self.rel(path)}")
            conditions.append({"kind": "path_exists", "path": path, "node_type": "directory"})
        text = f"crea la carpeta {_shown(path)}"
        if len(conditions) > 1:
            text += " con sus carpetas padre"
        self.add(text, conditions)

    def classify(self, category: _Category, group: list[_Doc]) -> None:
        """Mueve cada documento a su carpeta; si toca renombrarlo, se hace en el mismo movimiento.

        Renombrar en una segunda orden dejaría sin cumplir la condición de la clasificación
        (el archivo ya no tiene ese nombre), así que el nombre final se fija aquí.
        """
        conditions = []
        items = []
        folder = _home(category.folder)
        for doc in group:
            source = self.location[doc.name]
            final = _renamed(doc, self.vocab) if (self.cfg.rename and doc.renamed) else doc.name
            dest = posixpath.join(folder, final)
            self.run(f"mv {self.rel(source)} {self.rel(dest)}")
            conditions += [
                {"kind": "path_exists", "path": dest, "node_type": "file"},
                {"kind": "path_absent", "path": source},
            ]
            self.location[doc.name] = dest
            items.append(doc.name if final == doc.name else f"{doc.name} como {final}")
        self.add(f"clasifica {category.phrase} en {category.folder}: {_join(items)}", conditions)

    def copy_backup(self, group: list[_Doc]) -> None:
        conditions = []
        names = []
        for doc in group:
            source = self.location[doc.name]
            content = self.model.nodes[source].content
            dest = posixpath.join(self.backup_path, posixpath.basename(source))
            self.run(f"cp {self.rel(source)} {self.rel(self.backup_path)}")
            conditions += [
                {"kind": "path_exists", "path": dest, "node_type": "file"},
                {"kind": "file_content_equals", "path": dest, "content": content},
            ]
            names.append(posixpath.basename(source))
        self.add(f"copia {_join(names)} en {_shown(self.backup_path)}", conditions)

    def delete_temps(self, group: list[tuple[str, str]]) -> None:
        conditions = []
        for name, _ in group:
            path = self.location[name]
            self.run(f"rm {self.rel(path)}")
            conditions.append({"kind": "path_absent", "path": path})
        self.add(
            f"elimina los temporales de {self.vocab.inbox}: {_join([name for name, _ in group])}",
            conditions,
        )

    def check(self, folder: str) -> None:
        path = _home(folder)
        self.run(f"ls {self.rel(path)}")
        self.add(
            f"comprueba el contenido de {folder}",
            [{"kind": "command_succeeded", "command": "ls", "target": path}],
        )

    def finish(self) -> None:
        if self.cfg.backup:
            target = self.backup_path
        else:
            target = _home(self.cfg.categories[-1].folder)
        self.run(f"cd {self.rel(target)}")
        self.add(f"termina en la carpeta {_shown(target)}", [{"kind": "cwd_is", "path": target}])


def _hints(rng: random.Random, difficulty: int, commands: list[str]) -> list[str]:
    if difficulty <= 2:
        count = rng.randint(4, 5)
    elif difficulty == 3:
        count = 3
    else:
        count = rng.randint(1, 2)
    pool = [_HINT_BY_COMMAND[c] for c in commands if c in _HINT_BY_COMMAND]
    generic = list(_GENERIC_HINTS)
    rng.shuffle(generic)
    return (pool + generic)[:count]


def _score(objectives: int, difficulty: int) -> int:
    return max(10, min(1000, round(objectives * 10 * (1 + (difficulty - 1) * 0.25))))


def _check(initial: dict[str, _Node], planner: _Planner) -> None:
    """Invariantes del plan: nada cumplido al empezar y todo cumplido al final (nada se deshace)."""
    start = _Model(initial)
    for text, conditions in planner.objectives:
        if all(start.holds(c) for c in conditions):
            raise _PlanError(f"objetivo resuelto desde el inicio: {text}")
    for text, conditions in planner.objectives:
        if not all(planner.model.holds(c) for c in conditions):
            raise _PlanError(f"objetivo deshecho al final: {text}")


def generate_challenge(theme: str, difficulty: int, length: str, seed: int | None = None) -> GeneratedChallenge:
    """Reto determinista para ``theme``, ``difficulty`` (1-5) y ``length`` (short/medium/long)."""
    if theme not in _VOCAB:
        raise SpecError(f"Tema desconocido: «{theme}».")
    if isinstance(difficulty, bool) or not isinstance(difficulty, int) or not 1 <= difficulty <= 5:
        raise SpecError("La dificultad debe ser un número entero entre 1 y 5.")
    if length not in LENGTHS:
        raise SpecError("La duración debe ser «short», «medium» o «long».")
    if seed is None:
        seed = random.SystemRandom().randint(1, 999_999)
    elif isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**32:
        raise SpecError("La semilla debe ser un número entero entre 0 y 4294967295.")

    rng = random.Random(seed)
    vocab = _VOCAB[theme]
    low, high = LENGTHS[length]
    planner: _Planner | None = None
    initial: dict[str, _Node] = {}
    for _ in range(MAX_ATTEMPTS):
        cfg = _draw(rng, vocab, difficulty, length)
        entries = _entries(vocab, cfg)
        initial = _nodes(entries)
        candidate = _Planner(vocab, cfg, difficulty, _Model(initial))
        try:
            candidate.build()
        except _PlanError:
            continue
        if low <= len(candidate.objectives) <= high:
            planner = candidate
            break
    if planner is None:
        raise _PlanError(f"no se pudo ajustar el reto a la duración «{length}»")
    _check(initial, planner)

    commands = sorted({line.split(" ", 1)[0] for line in planner.solution})
    level = "basic" if difficulty <= 2 else ("medium" if difficulty == 3 else "hard")
    description = " ".join(vocab.intro)
    spec: dict[str, Any] = {
        "title": rng.choice(vocab.titles),
        "description": description,
        "instructions": f"{description} {_DIFFICULTY_NOTES[level]}",
        "learning_goals": "Comandos que practicas: " + ", ".join(commands) + ".",
        "difficulty": difficulty,
        "base_points": _score(len(planner.objectives), difficulty),
        "commands": commands,
        "initial_fs": _entries_of(initial),
        "objectives": [{"description": text, "conditions": conditions} for text, conditions in planner.objectives],
        "hints": _hints(rng, difficulty, commands),
        "assistance": {"tutor": "conceptual", "autonomy_bonus_pct": 10},
    }
    parse_spec(spec)  # Garantiza que el resultado acepta el mismo validador que el constructor.
    return GeneratedChallenge(spec=spec, reference_solution=tuple(planner.solution), seed=seed)


def _entries_of(nodes: dict[str, _Node]) -> list[dict[str, Any]]:
    """Entorno inicial en la forma de ``parse_spec`` (sin /home ni HOME, que el simulador crea)."""
    result = []
    for path, node in sorted(nodes.items()):
        if path in (_ROOT, HOME):
            continue
        entry: dict[str, Any] = {"path": path, "type": node.kind}
        if node.kind == "file":
            entry["content"] = node.content
        result.append(entry)
    return result
