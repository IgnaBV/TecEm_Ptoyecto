"""Catalogo declarativo de las 12 misiones (docs/CONTRACT_PHASE6.md §3).

Solo datos: no contiene logica. La fuente de verdad es este fichero; la tabla
``missions`` es una proyeccion sincronizada por ``sync_catalog``.

Las rutas de ``initial_fs`` son absolutas y bajo ``/home/estudiante``; los
directorios padre aparecen antes que sus hijos. Las pistas van de lo conceptual a
la sintaxis generica y nunca dan la orden exacta con los nombres de la mision.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.services.missions.conditions import (
    CommandSucceeded,
    Condition,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)

CATALOG_VERSION = 1
HOME = "/home/estudiante"

CHAPTER_TITLES: dict[int, str] = {
    1: "Fundamentos",
    2: "Gestión de archivos",
    3: "Dominio de la terminal",
}

# Textos fijos de los archivos de las misiones.
INFORME_TXT = "Informe mensual.\nLos datos de este informe son importantes.\nNo lo modifiques.\n"
IMPORTANTE_TXT = "Este archivo es importante: no lo borres.\n"
PLANTILLA_TXT = "Plantilla base del proyecto.\nSección 1: objetivos.\nSección 2: calendario.\n"
NOTAS_TXT = "Notas de reunión del proyecto.\n"
REPORTE_TXT = "Reporte trimestral.\nVentas: sin cambios significativos.\n"


@dataclass(frozen=True)
class FsEntry:
    """Nodo del entorno inicial de una mision."""

    path: str
    type: Literal["file", "directory"]
    content: str | None = None


@dataclass(frozen=True)
class ObjectiveSpec:
    """Objetivo verificable: todas sus condiciones deben cumplirse a la vez (AND)."""

    key: str
    description: str
    conditions: tuple[Condition, ...]


@dataclass(frozen=True)
class MissionSpec:
    """Definicion completa de una mision en codigo."""

    id: str
    chapter: int
    position: int
    title: str
    summary: str
    description: str
    difficulty: int
    xp_reward: int
    learning_goals: str
    commands: tuple[str, ...]
    prerequisites: tuple[str, ...]
    initial_fs: tuple[FsEntry, ...]
    objectives: tuple[ObjectiveSpec, ...]
    hints: tuple[str, str, str]
    available: bool = True

    def __post_init__(self) -> None:
        if len(self.hints) != 3:
            raise ValueError(f"{self.id}: cada misión tiene exactamente 3 pistas")


_H = HOME

MISSIONS: tuple[MissionSpec, ...] = (
    MissionSpec(
        id="m01-primera-terminal",
        chapter=1,
        position=1,
        title="Tu primera terminal",
        summary="Aprende a saber dónde estás y a consultar los comandos disponibles.",
        description=(
            "En esta misión conocerás la terminal simulada. Tendrás que averiguar en qué "
            "directorio te encuentras y consultar la lista de comandos disponibles."
        ),
        difficulty=1,
        xp_reward=100,
        learning_goals=(
            "Entender que la terminal siempre trabaja desde un directorio actual. "
            "Aprender a consultar la ayuda para descubrir los comandos disponibles."
        ),
        commands=("pwd", "help"),
        prerequisites=(),
        initial_fs=(
            FsEntry(
                f"{_H}/readme.txt",
                "file",
                "Bienvenido a tu primera misión.\n"
                "Aquí aprenderás a orientarte en la terminal. Cuando cumplas todos los "
                "objetivos, la misión se validará.\n",
            ),
        ),
        objectives=(
            ObjectiveSpec(
                "pwd",
                "Muestra en qué directorio estás",
                (CommandSucceeded("pwd"),),
            ),
            ObjectiveSpec(
                "help",
                "Consulta la ayuda de los comandos disponibles",
                (CommandSucceeded("help"),),
            ),
        ),
        hints=(
            "Necesitas dos cosas: saber en qué directorio estás y qué comandos existen en "
            "el laboratorio. La terminal tiene un comando para cada una.",
            "El comando pwd muestra la ruta del directorio actual. El comando help enumera "
            "los comandos disponibles con una breve explicación de cada uno.",
            "Escribe COMANDO sin argumentos y pulsa Intro. Repite el proceso con otro "
            "COMANDO para cumplir el segundo objetivo.",
        ),
    ),
    MissionSpec(
        id="m02-explorador",
        chapter=1,
        position=2,
        title="Explorador de archivos",
        summary="Descubre cómo ver el contenido de un directorio.",
        description=(
            "Tu directorio personal guarda varios elementos, algunos dentro de carpetas. "
            "Tendrás que listar tanto tu directorio personal como la carpeta documentos "
            "para ver qué contiene."
        ),
        difficulty=1,
        xp_reward=100,
        learning_goals=(
            "Usar ls para mostrar el contenido de un directorio. Diferenciar el directorio "
            "en el que estás de otro que quieres consultar sin entrar en él."
        ),
        commands=("ls", "cd"),
        prerequisites=("m01-primera-terminal",),
        initial_fs=(
            FsEntry(f"{_H}/documentos", "directory"),
            FsEntry(f"{_H}/documentos/apuntes.txt", "file", "Apuntes de la primera semana.\n"),
            FsEntry(f"{_H}/descargas", "directory"),
            FsEntry(f"{_H}/notas.txt", "file", "Recuerda revisar la carpeta documentos.\n"),
        ),
        objectives=(
            ObjectiveSpec(
                "listar-home",
                "Lista el contenido de tu directorio personal",
                (CommandSucceeded("ls", target=_H),),
            ),
            ObjectiveSpec(
                "listar-documentos",
                "Lista el contenido de la carpeta documentos",
                (CommandSucceeded("ls", target=f"{_H}/documentos"),),
            ),
        ),
        hints=(
            "Para ver qué hay en un sitio necesitas un comando de listado. Puedes consultar "
            "un directorio sin estar dentro de él.",
            "ls muestra los nombres de los elementos de un directorio. Si le indicas una "
            "ruta, lista esa carpeta; si no, lista la carpeta en la que estás.",
            "ls RUTA lista el contenido de RUTA. Sin argumentos, ls lista el directorio "
            "actual.",
        ),
    ),
    MissionSpec(
        id="m03-navegacion",
        chapter=1,
        position=3,
        title="Navegación básica",
        summary="Muévete entre carpetas y vuelve a tu directorio personal.",
        description=(
            "Ahora te moverás por la estructura de carpetas. Deberás entrar en una carpeta "
            "anidada y después regresar a tu directorio personal."
        ),
        difficulty=1,
        xp_reward=100,
        learning_goals=(
            "Cambiar de directorio con cd y comprobar la posición con pwd. Entender que cd "
            "admite rutas de varios niveles y que puedes volver a tu directorio personal."
        ),
        commands=("cd", "pwd", "ls"),
        prerequisites=("m02-explorador",),
        initial_fs=(
            FsEntry(f"{_H}/documentos", "directory"),
            FsEntry(f"{_H}/documentos/trabajos", "directory"),
            FsEntry(
                f"{_H}/documentos/trabajos/tarea.txt",
                "file",
                "Tarea pendiente: completar el ejercicio de la semana.\n",
            ),
            FsEntry(f"{_H}/descargas", "directory"),
        ),
        objectives=(
            ObjectiveSpec(
                "entrar-trabajos",
                "Entra en la carpeta documentos/trabajos",
                (Visited(f"{_H}/documentos/trabajos"),),
            ),
            ObjectiveSpec(
                "volver-home",
                "Vuelve a tu directorio personal",
                (Visited(f"{_H}/documentos/trabajos"), CwdIs(_H)),
            ),
        ),
        hints=(
            "Vas a cambiar de directorio y, al final, volver al punto de partida. Hay un "
            "comando para cambiar de directorio y otro para comprobar dónde estás.",
            "cd cambia el directorio actual. Puedes entrar en una carpeta dando su nombre, "
            "o recorrer varios niveles separando los nombres con /. Sin argumentos, cd te "
            "lleva a tu directorio personal.",
            "cd RUTA entra en RUTA. Usa pwd para confirmar en qué directorio estás.",
        ),
    ),
    MissionSpec(
        id="m04-lectura",
        chapter=1,
        position=4,
        title="Lectura de documentos",
        summary="Aprende a leer el contenido de un archivo.",
        description=(
            "Hay un archivo con una pista que te indicará dónde está el mensaje final. "
            "Tendrás que leer la pista y después localizar y leer el mensaje."
        ),
        difficulty=1,
        xp_reward=100,
        learning_goals=(
            "Leer el contenido de un archivo con cat. Combinar la lectura con el listado y "
            "la navegación para localizar archivos."
        ),
        commands=("cat", "ls", "cd"),
        prerequisites=("m03-navegacion",),
        initial_fs=(
            FsEntry(
                f"{_H}/pista.txt",
                "file",
                "Pista: el mensaje final está en la carpeta documentos, en un archivo "
                "llamado mensaje.txt.\n",
            ),
            FsEntry(f"{_H}/documentos", "directory"),
            FsEntry(
                f"{_H}/documentos/mensaje.txt",
                "file",
                "¡Enhorabuena! Has leído el mensaje final de esta misión.\n",
            ),
        ),
        objectives=(
            ObjectiveSpec(
                "leer-pista",
                "Lee el archivo pista.txt",
                (CommandSucceeded("cat", target=f"{_H}/pista.txt"),),
            ),
            ObjectiveSpec(
                "leer-mensaje",
                "Lee el archivo documentos/mensaje.txt",
                (CommandSucceeded("cat", target=f"{_H}/documentos/mensaje.txt"),),
            ),
        ),
        hints=(
            "Para entender un archivo primero tienes que leerlo. Un archivo puede indicarte "
            "dónde buscar lo siguiente.",
            "cat muestra el contenido completo de un archivo. Puedes usar ls para ver qué "
            "archivos hay en una carpeta y cd para entrar en ella.",
            "cat RUTA muestra el contenido del archivo RUTA. RUTA puede ser relativa a la "
            "carpeta en la que estés.",
        ),
    ),
    MissionSpec(
        id="m05-construye",
        chapter=2,
        position=5,
        title="Construye tu espacio",
        summary="Crea directorios nuevos para organizar tus archivos.",
        description=(
            "Tu espacio de trabajo está vacío. Crea las carpetas que necesitas para organizar "
            "fotos y música, y una subcarpeta dentro de fotos."
        ),
        difficulty=2,
        xp_reward=150,
        learning_goals=(
            "Crear directorios con mkdir y comprobar el resultado con ls. Crear un directorio "
            "dentro de otro que ya existe."
        ),
        commands=("mkdir", "ls"),
        prerequisites=("m04-lectura",),
        initial_fs=(),
        objectives=(
            ObjectiveSpec(
                "fotos",
                "Crea el directorio fotos",
                (PathExists(f"{_H}/fotos", "directory"),),
            ),
            ObjectiveSpec(
                "musica",
                "Crea el directorio musica",
                (PathExists(f"{_H}/musica", "directory"),),
            ),
            ObjectiveSpec(
                "viajes",
                "Crea la carpeta viajes dentro de fotos",
                (PathExists(f"{_H}/fotos/viajes", "directory"),),
            ),
        ),
        hints=(
            "Vas a crear varias carpetas nuevas. Una de ellas tiene que ir dentro de otra, "
            "así que el orden importa.",
            "mkdir crea un directorio con el nombre que le indiques. Puedes indicar una ruta "
            "para crearlo dentro de otra carpeta que ya exista.",
            "mkdir NOMBRE crea un directorio en la carpeta actual. mkdir CARPETA/NOMBRE lo "
            "crea dentro de CARPETA, si CARPETA ya existe.",
        ),
    ),
    MissionSpec(
        id="m06-primeros-archivos",
        chapter=2,
        position=6,
        title="Crea tus primeros archivos",
        summary="Crea carpetas y archivos vacíos.",
        description=(
            "Necesitas una carpeta para tus proyectos y, dentro de ella, un archivo de notas. "
            "Crea ambos elementos y comprueba después que existen."
        ),
        difficulty=2,
        xp_reward=150,
        learning_goals=(
            "Diferenciar la creación de directorios (mkdir) de la de archivos vacíos (touch). "
            "Crear un archivo dentro de una carpeta concreta."
        ),
        commands=("mkdir", "touch", "cd", "ls"),
        prerequisites=("m05-construye",),
        initial_fs=(),
        objectives=(
            ObjectiveSpec(
                "carpeta-proyectos",
                "Crea el directorio proyectos",
                (PathExists(f"{_H}/proyectos", "directory"),),
            ),
            ObjectiveSpec(
                "archivo-notas",
                "Crea el archivo notas.txt dentro de proyectos",
                (PathExists(f"{_H}/proyectos/notas.txt", "file"),),
            ),
        ),
        hints=(
            "Necesitas un directorio y un archivo vacío que esté dentro de él. Cada uno se "
            "crea con un comando distinto.",
            "mkdir crea directorios y touch crea archivos vacíos. Puedes entrar en un "
            "directorio con cd para crear allí el archivo.",
            "touch NOMBRE crea un archivo vacío en el directorio actual. cd NOMBRE entra en "
            "un directorio, y así puedes crear dentro de él.",
        ),
    ),
    MissionSpec(
        id="m07-copias",
        chapter=2,
        position=7,
        title="Copias de seguridad",
        summary="Copia un archivo sin perder el original.",
        description=(
            "Tienes un informe importante que debes proteger. Haz una copia en una carpeta de "
            "respaldos sin modificar el original."
        ),
        difficulty=3,
        xp_reward=150,
        learning_goals=(
            "Copiar un archivo con cp usando un directorio como destino. Comprobar con cat "
            "que la copia tiene el mismo contenido que el original."
        ),
        commands=("cp", "ls", "cat"),
        prerequisites=("m06-primeros-archivos",),
        initial_fs=(
            FsEntry(f"{_H}/informe.txt", "file", INFORME_TXT),
            FsEntry(f"{_H}/respaldos", "directory"),
        ),
        objectives=(
            ObjectiveSpec(
                "copia",
                "Copia informe.txt dentro de respaldos",
                (FileContentEquals(f"{_H}/respaldos/informe.txt", INFORME_TXT),),
            ),
            ObjectiveSpec(
                "original",
                "Conserva el archivo original sin cambios",
                (FileContentEquals(f"{_H}/informe.txt", INFORME_TXT),),
            ),
        ),
        hints=(
            "Necesitas un duplicado del archivo, pero el original tiene que quedarse donde "
            "está y sin cambios.",
            "cp copia un archivo y deja el original intacto. Si el destino es una carpeta "
            "existente, la copia conserva el nombre del archivo.",
            "cp ORIGEN CARPETA copia ORIGEN dentro de CARPETA. Puedes comprobar el contenido "
            "con cat.",
        ),
    ),
    MissionSpec(
        id="m08-organizacion",
        chapter=2,
        position=8,
        title="Organización de archivos",
        summary="Mueve y renombra archivos con mv.",
        description=(
            "Tu carpeta personal tiene una foto y un borrador sin ordenar. Guarda la foto en "
            "la carpeta adecuada y cambia el nombre del borrador para convertirlo en la "
            "versión final."
        ),
        difficulty=3,
        xp_reward=150,
        learning_goals=(
            "Mover archivos entre directorios con mv. Renombrar un archivo con mv indicando "
            "un nombre nuevo en el mismo directorio."
        ),
        commands=("mv", "ls"),
        prerequisites=("m07-copias",),
        initial_fs=(
            FsEntry(f"{_H}/foto1.jpg", "file", "imagen simulada"),
            FsEntry(f"{_H}/borrador.txt", "file", "Borrador inicial del documento.\n"),
            FsEntry(f"{_H}/imagenes", "directory"),
        ),
        objectives=(
            ObjectiveSpec(
                "mover-foto",
                "Mueve foto1.jpg a la carpeta imagenes",
                (
                    PathExists(f"{_H}/imagenes/foto1.jpg", "file"),
                    PathAbsent(f"{_H}/foto1.jpg"),
                    CommandSucceeded("mv"),
                ),
            ),
            ObjectiveSpec(
                "renombrar",
                "Renombra borrador.txt como final.txt",
                (
                    PathExists(f"{_H}/final.txt", "file"),
                    PathAbsent(f"{_H}/borrador.txt"),
                    CommandSucceeded("mv"),
                ),
            ),
        ),
        hints=(
            "Hay dos cambios: llevar un archivo a otra carpeta y cambiarle el nombre a otro. "
            "Los dos se hacen con el mismo comando.",
            "mv mueve un archivo a otra ruta. Si el destino es una carpeta existente, el "
            "archivo se mete dentro; si el destino es un nombre nuevo, el archivo se renombra.",
            "mv ORIGEN DESTINO. Si DESTINO es una carpeta, ORIGEN se mueve dentro; si no, "
            "se renombra a DESTINO.",
        ),
    ),
    MissionSpec(
        id="m09-limpieza",
        chapter=3,
        position=9,
        title="Limpieza del sistema",
        summary="Borra solo los archivos temporales y conserva los importantes.",
        description=(
            "En la carpeta temporal hay archivos que sobran y uno que es importante. Elimina "
            "solo los temporales y asegúrate de que el archivo importante sigue intacto."
        ),
        difficulty=3,
        xp_reward=250,
        learning_goals=(
            "Eliminar archivos con rm comprobando antes qué contiene cada carpeta. Entender "
            "que borrar es irreversible y que conviene revisar los nombres antes."
        ),
        commands=("rm", "ls", "cd"),
        prerequisites=("m08-organizacion",),
        initial_fs=(
            FsEntry(f"{_H}/temporal", "directory"),
            FsEntry(f"{_H}/temporal/basura1.tmp", "file", "residuo temporal 1\n"),
            FsEntry(f"{_H}/temporal/basura2.tmp", "file", "residuo temporal 2\n"),
            FsEntry(f"{_H}/temporal/importante.txt", "file", IMPORTANTE_TXT),
        ),
        objectives=(
            ObjectiveSpec(
                "borrar-temporales",
                "Elimina los dos archivos .tmp de temporal",
                (
                    PathAbsent(f"{_H}/temporal/basura1.tmp"),
                    PathAbsent(f"{_H}/temporal/basura2.tmp"),
                    CommandSucceeded("rm"),
                ),
            ),
            ObjectiveSpec(
                "conservar",
                "Conserva temporal/importante.txt sin cambios",
                (FileContentEquals(f"{_H}/temporal/importante.txt", IMPORTANTE_TXT),),
            ),
        ),
        hints=(
            "Algunos archivos son residuos que puedes eliminar, pero hay uno que no debes "
            "tocar. Antes de borrar, comprueba los nombres.",
            "rm elimina archivos. Puedes usar ls dentro de una carpeta para ver sus nombres "
            "exactos antes de borrar.",
            "rm ARCHIVO borra ARCHIVO. Puedes indicar varios archivos en la misma orden, "
            "separados por espacios.",
        ),
    ),
    MissionSpec(
        id="m10-navegacion-avanzada",
        chapter=3,
        position=10,
        title="Navegación avanzada",
        summary="Usa rutas absolutas y relativas, y sube de nivel.",
        description=(
            "Vas a practicar distintas formas de indicar una ruta. Tendrás que entrar en una "
            "carpeta de proyectos, usar una ruta absoluta y subir de nivel, y terminar en la "
            "carpeta documentos."
        ),
        difficulty=4,
        xp_reward=250,
        learning_goals=(
            "Distinguir rutas absolutas (que empiezan por /) de rutas relativas. Usar .. para "
            "subir al directorio padre y comprobar la posición con pwd."
        ),
        commands=("cd", "pwd", "ls"),
        prerequisites=("m09-limpieza",),
        initial_fs=(
            FsEntry(f"{_H}/proyectos", "directory"),
            FsEntry(f"{_H}/proyectos/2026", "directory"),
            FsEntry(f"{_H}/proyectos/2026/redes", "directory"),
            FsEntry(
                f"{_H}/proyectos/2026/redes/informe.txt",
                "file",
                "Informe de la red del proyecto.\n",
            ),
            FsEntry(f"{_H}/documentos", "directory"),
        ),
        objectives=(
            ObjectiveSpec(
                "entrar-redes",
                "Entra en la carpeta proyectos/2026/redes",
                (Visited(f"{_H}/proyectos/2026/redes"),),
            ),
            ObjectiveSpec(
                "ruta-absoluta",
                "Usa cd con una ruta absoluta (empieza por /)",
                (CommandSucceeded("cd", arg_style="absolute"),),
            ),
            ObjectiveSpec(
                "subir-nivel",
                "Sube de nivel con ..",
                (CommandSucceeded("cd", arg_style="parent"),),
            ),
            ObjectiveSpec(
                "terminar-documentos",
                "Termina en /home/estudiante/documentos",
                (CwdIs(f"{_H}/documentos"),),
            ),
        ),
        hints=(
            "Puedes indicar una ruta desde el directorio actual o desde la raíz del sistema. "
            "Además, puedes subir al directorio padre.",
            "cd acepta rutas relativas al directorio actual, rutas absolutas que empiezan por "
            "/ y el segmento .. para subir un nivel. pwd te dice dónde estás.",
            "cd RUTA_ABSOLUTA entra usando la ruta completa desde /. cd .. sube al directorio "
            "padre.",
        ),
    ),
    MissionSpec(
        id="m11-proyecto",
        chapter=3,
        position=11,
        title="Organización de proyectos",
        summary="Crea una estructura de carpetas y mueve y copia archivos.",
        description=(
            "Vas a preparar la estructura de un proyecto final. Crea las carpetas que lo "
            "componen, añade su archivo principal, copia la plantilla conservando el original "
            "y mueve las notas a la carpeta de documentación."
        ),
        difficulty=4,
        xp_reward=250,
        learning_goals=(
            "Combinar mkdir, touch, cp y mv en un flujo real. Comprobar que cada paso deja el "
            "sistema en el estado esperado antes de dar el siguiente."
        ),
        commands=("mkdir", "touch", "cp", "mv"),
        prerequisites=("m10-navegacion-avanzada",),
        initial_fs=(
            FsEntry(f"{_H}/plantilla.txt", "file", PLANTILLA_TXT),
            FsEntry(f"{_H}/notas.txt", "file", NOTAS_TXT),
        ),
        objectives=(
            ObjectiveSpec(
                "estructura",
                "Crea proyecto_final con las carpetas src y docs",
                (
                    PathExists(f"{_H}/proyecto_final", "directory"),
                    PathExists(f"{_H}/proyecto_final/src", "directory"),
                    PathExists(f"{_H}/proyecto_final/docs", "directory"),
                ),
            ),
            ObjectiveSpec(
                "main",
                "Crea el archivo src/main.txt",
                (PathExists(f"{_H}/proyecto_final/src/main.txt", "file"),),
            ),
            ObjectiveSpec(
                "copiar-plantilla",
                "Copia plantilla.txt a proyecto_final/docs y conserva el original",
                (
                    FileContentEquals(f"{_H}/proyecto_final/docs/plantilla.txt", PLANTILLA_TXT),
                    FileContentEquals(f"{_H}/plantilla.txt", PLANTILLA_TXT),
                ),
            ),
            ObjectiveSpec(
                "mover-notas",
                "Mueve notas.txt a proyecto_final/docs",
                (
                    FileContentEquals(f"{_H}/proyecto_final/docs/notas.txt", NOTAS_TXT),
                    PathAbsent(f"{_H}/notas.txt"),
                    CommandSucceeded("mv"),
                ),
            ),
        ),
        hints=(
            "El proyecto necesita varias carpetas anidadas, archivos nuevos y movimientos de "
            "archivos existentes. Haz primero la estructura y después los archivos.",
            "mkdir crea carpetas de una en una, sin opciones. touch crea archivos vacíos, cp "
            "copia un archivo y mv lo mueve. Puedes entrar en carpetas con cd.",
            "mkdir CARPETA crea una carpeta. cp ORIGEN CARPETA copia ORIGEN dentro de una "
            "carpeta existente, y mv ORIGEN CARPETA lo mueve dentro de ella.",
        ),
    ),
    MissionSpec(
        id="m12-desafio-final",
        chapter=3,
        position=12,
        title="Desafío final",
        summary="Combina lo aprendido para ordenar una carpeta de descargas.",
        description=(
            "Tu carpeta de descargas está desordenada. Ordena el reporte, guarda una copia de "
            "seguridad, separa la imagen, limpia los temporales y termina en tu directorio "
            "personal."
        ),
        difficulty=5,
        xp_reward=250,
        learning_goals=(
            "Aplicar en una misma sesión navegación, lectura, copia, movimiento y borrado. "
            "Planificar varios pasos y verificar cada uno antes de seguir."
        ),
        commands=("cd", "ls", "mkdir", "cp", "mv", "rm", "cat"),
        prerequisites=("m11-proyecto",),
        initial_fs=(
            FsEntry(f"{_H}/descargas", "directory"),
            FsEntry(f"{_H}/descargas/reporte.txt", "file", REPORTE_TXT),
            FsEntry(f"{_H}/descargas/foto.jpg", "file", "imagen simulada"),
            FsEntry(f"{_H}/descargas/temp.tmp", "file", "temporal\n"),
            FsEntry(f"{_H}/descargas/cache.tmp", "file", "caché\n"),
            FsEntry(f"{_H}/documentos", "directory"),
        ),
        objectives=(
            ObjectiveSpec(
                "reporte",
                "Mueve reporte.txt a documentos",
                (
                    FileContentEquals(f"{_H}/documentos/reporte.txt", REPORTE_TXT),
                    PathAbsent(f"{_H}/descargas/reporte.txt"),
                ),
            ),
            ObjectiveSpec(
                "respaldo",
                "Guarda una copia del reporte en la carpeta respaldo",
                (FileContentEquals(f"{_H}/respaldo/reporte.txt", REPORTE_TXT),),
            ),
            ObjectiveSpec(
                "imagenes",
                "Mueve foto.jpg a una nueva carpeta imagenes",
                (
                    PathExists(f"{_H}/imagenes", "directory"),
                    PathExists(f"{_H}/imagenes/foto.jpg", "file"),
                    PathAbsent(f"{_H}/descargas/foto.jpg"),
                ),
            ),
            ObjectiveSpec(
                "limpieza",
                "Elimina los archivos .tmp de descargas",
                (
                    PathAbsent(f"{_H}/descargas/temp.tmp"),
                    PathAbsent(f"{_H}/descargas/cache.tmp"),
                    CommandSucceeded("rm"),
                ),
            ),
            ObjectiveSpec(
                "terminar-home",
                "Termina en tu directorio personal",
                (CwdIs(_H),),
            ),
        ),
        hints=(
            "Son varios cambios en la misma carpeta. Piensa en el orden: si mueves un archivo, "
            "después ya no estará en su ubicación original.",
            "mv mueve y cp copia; mkdir crea la carpeta que falte y rm borra archivos. Usa ls "
            "para comprobar los nombres antes de cada paso.",
            "mv ORIGEN CARPETA mueve ORIGEN a una carpeta. cp ORIGEN CARPETA hace una copia "
            "dentro de ella. rm ARCHIVO borra un archivo.",
        ),
    ),
)


def get_mission(mission_id: str) -> MissionSpec | None:
    """Mision con ese id, o None si no existe en el catalogo."""
    for mission in MISSIONS:
        if mission.id == mission_id:
            return mission
    return None
