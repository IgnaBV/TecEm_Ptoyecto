> Texto íntegro de la propuesta de val. Lo implementado, con sus desviaciones, está en [CONTRACT_PHASE8_X.md](CONTRACT_PHASE8_X.md).

# ROOTQUEST — PROPUESTA DEL MÓDULO DE DOCENTES, CLASES Y RETOS PERSONALIZADOS

## 1. Introducción

RootQuest es una plataforma educativa orientada al aprendizaje de Sistemas Operativos mediante la simulación de Linux, inteligencia artificial y gamificación adaptativa.

Actualmente, la plataforma está enfocada principalmente en el aprendizaje individual, permitiendo que los estudiantes practiquen comandos, completen misiones, reciban asistencia de un tutor inteligente y desarrollen sus habilidades mediante un sistema de experiencia, niveles y logros.

Como ampliación del proyecto, se propone incorporar un módulo de docentes que permita trasladar esta experiencia a un entorno de enseñanza grupal, donde los responsables académicos puedan crear clases, gestionar estudiantes, diseñar retos personalizados y realizar un seguimiento del rendimiento académico.

## 2. Objetivo general

Desarrollar un módulo de gestión educativa que permita a los docentes crear clases virtuales, diseñar actividades prácticas personalizadas y evaluar el desempeño de sus estudiantes mediante laboratorios virtuales, inteligencia artificial, validación automática y sistemas de gamificación independientes por clase.

## 3. Objetivos específicos

- Incorporar cuentas y permisos específicos para docentes.
- Permitir la creación y administración de clases virtuales.
- Implementar mecanismos de incorporación de estudiantes mediante códigos de invitación.
- Desarrollar un constructor visual de retos personalizados.
- Implementar la validación automática de los objetivos definidos por los docentes.
- Establecer sistemas de puntuación y clasificación independientes por clase.
- Integrar el tutor inteligente dentro de los retos personalizados.
- Proporcionar herramientas de seguimiento y análisis del rendimiento académico.
- Evaluar la integración de la gamificación adaptativa dentro de las clases.

## 4. Roles del sistema

### Estudiante

Es el usuario encargado de realizar las actividades educativas. Podrá utilizar el laboratorio libre, completar las misiones oficiales, incorporarse a diferentes clases, resolver retos personalizados, consultar su rendimiento y competir dentro de su grupo académico.

### Docente o instructor

Es el usuario responsable de gestionar clases y actividades educativas. Podrá crear grupos, incorporar estudiantes, diseñar retos, establecer condiciones de evaluación, configurar recompensas y consultar el rendimiento individual y colectivo.

Este rol será independiente del tutor inteligente de RootQuest, que continuará funcionando como asistente educativo basado en inteligencia artificial.

### Administrador

Será el responsable de la administración general de la plataforma, la autorización de cuentas docentes, la gestión de permisos y la supervisión del funcionamiento del sistema.

## 5. Gestión de clases virtuales

Los docentes podrán crear clases independientes según sus asignaturas, grupos académicos o necesidades educativas.

Cada clase contará con:

- Nombre de la clase.
- Descripción.
- Docente responsable.
- Código de invitación.
- Lista de estudiantes inscritos.
- Retos publicados.
- Configuración de evaluación.
- Ranking propio.
- Indicadores de rendimiento.
- Estado de la clase.

Por ejemplo, un docente podría crear una clase denominada «Sistemas Operativos I — Grupo A» y compartir un código de invitación con sus estudiantes.

Los estudiantes introducirán dicho código desde sus cuentas personales para incorporarse a la clase. Un mismo estudiante podrá pertenecer a diferentes clases sin perder su progreso individual dentro de RootQuest.

El docente únicamente podrá administrar las clases sobre las cuales tenga autorización.

## 6. Panel del docente

El docente contará con un espacio de trabajo especializado para gestionar sus actividades académicas.

Este panel estará dividido en los siguientes apartados:

**Resumen:** información general sobre las clases, estudiantes, retos activos y rendimiento colectivo.

**Estudiantes:** listado de integrantes, actividades completadas, intentos realizados, progreso y dificultades identificadas.

**Retos personalizados:** creación, edición, configuración, publicación y seguimiento de actividades prácticas.

**Ranking:** clasificación de estudiantes según los puntos obtenidos dentro de cada clase.

**Analítica:** representación de estadísticas, indicadores de aprendizaje, errores frecuentes y resultados de las actividades.

**Configuración:** administración de invitaciones, permisos, disponibilidad de actividades y políticas de evaluación.

## 7. Constructor de retos personalizados

El constructor de retos será una de las principales funcionalidades del nuevo módulo.

Permitirá que los docentes diseñen actividades prácticas mediante una interfaz gráfica, sin necesidad de programar ni modificar directamente el código fuente de RootQuest.

A diferencia de las misiones oficiales, que poseen objetivos previamente establecidos, los retos personalizados podrán ser más extensos, complejos y específicos según los contenidos desarrollados en una asignatura.

### 7.1. Información general del reto

El docente podrá establecer:

- Nombre del reto.
- Descripción.
- Instrucciones generales.
- Objetivos de aprendizaje.
- Nivel de dificultad.
- Puntuación base.
- Fecha de publicación.
- Fecha límite de entrega.
- Cantidad de intentos permitidos.
- Tiempo disponible, cuando corresponda.

### 7.2. Configuración del entorno virtual

El docente podrá construir un sistema de archivos inicial sobre el cual los estudiantes deberán trabajar.

Podrá crear directorios, subdirectorios, archivos y contenidos iniciales, simulando diferentes situaciones prácticas.

Cada estudiante recibirá una copia independiente del entorno, evitando modificaciones sobre los archivos de otros participantes o sobre su laboratorio personal.

### 7.3. Configuración de objetivos

El docente podrá establecer diferentes condiciones que el sistema deberá verificar automáticamente.

Entre las condiciones disponibles se contemplan:

- Existencia de archivos y directorios.
- Ausencia de determinados archivos.
- Ubicación correcta de elementos.
- Contenido específico de archivos.
- Conservación de documentos importantes.
- Navegación hacia determinados directorios.
- Ejecución exitosa de comandos.
- Cumplimiento simultáneo de múltiples condiciones.

Estas condiciones utilizarán el motor declarativo de validación existente en RootQuest, evitando la ejecución de código arbitrario y permitiendo diferentes soluciones válidas para un mismo problema.

### 7.4. Configuración de asistencia

El docente podrá determinar las condiciones de asistencia disponibles durante cada reto:

- Tutor inteligente habilitado.
- Tutor limitado a consultas conceptuales.
- Tutor deshabilitado.
- Pistas progresivas personalizadas.
- Bonificación por autonomía.
- Restricciones según el tipo de actividad.

Esto permitirá diferenciar actividades de aprendizaje guiado, prácticas independientes y evaluaciones académicas.

### 7.5. Prueba y publicación

Antes de publicar un reto, el docente podrá acceder a una vista de prueba para resolverlo desde la perspectiva de un estudiante.

De esta manera, podrá comprobar que los objetivos son alcanzables, que las condiciones funcionan correctamente y que la actividad es compatible con los comandos disponibles en el simulador.

Los retos publicados deberán mantener versiones independientes, evitando que una modificación posterior altere las condiciones de una actividad que ya fue iniciada por los estudiantes.

## 8. Ejemplo de reto personalizado

### Administración del sistema de archivos de una empresa

**Contexto:** el estudiante asume el rol de administrador encargado de organizar los archivos digitales de una empresa.

El entorno inicial contiene directorios administrativos, archivos de empleados, documentos contables y archivos temporales.

El estudiante deberá realizar las siguientes actividades:

1. Crear una estructura de directorios para organizar la información.
2. Trasladar documentos hacia sus respectivas áreas.
3. Crear copias de seguridad de archivos importantes.
4. Renombrar documentos.
5. Eliminar archivos temporales específicos.
6. Verificar el contenido de determinados documentos.
7. Conservar intactos los archivos considerados importantes.
8. Regresar al directorio de trabajo solicitado.

El sistema verificará automáticamente el cumplimiento de cada objetivo mediante el estado del sistema de archivos virtual y el historial de comandos.

**Dificultad:** 4 de 5.

**Puntuación base propuesta:** 500 puntos de clase.

**Comandos relacionados:** mkdir, cd, ls, cp, mv, rm, cat y pwd.

Este tipo de actividad permitirá evaluar varios conocimientos de manera conjunta, en lugar de practicar únicamente un comando por misión.

## 9. Sistema de evaluación automática

Los retos personalizados utilizarán el motor de evaluación existente en RootQuest.

Cada vez que un estudiante ejecute comandos, el sistema podrá comprobar el progreso de los objetivos establecidos por el docente.

La evaluación se basará principalmente en los resultados obtenidos, no exclusivamente en una secuencia de comandos predeterminada.

Esto significa que dos estudiantes podrán utilizar diferentes procedimientos para resolver un mismo reto y obtener una evaluación válida, siempre que cumplan las condiciones requeridas.

Al finalizar una actividad, el sistema registrará:

- Objetivos completados.
- Objetivos pendientes.
- Comandos ejecutados.
- Comandos exitosos y fallidos.
- Errores de sintaxis.
- Intentos realizados.
- Tiempo de permanencia en la actividad.
- Solicitudes de asistencia.
- Pistas utilizadas.
- Puntuación obtenida.

El docente podrá consultar esta información para identificar dificultades y evaluar el proceso de aprendizaje.

## 10. Ranking independiente por clase

Cada clase contará con su propio sistema de clasificación.

Los estudiantes competirán exclusivamente con los integrantes de su grupo, según los puntos obtenidos al completar los retos publicados por el docente.

Se establecerán dos sistemas de puntuación independientes:

### Ranking general

Estará relacionado con las misiones oficiales de RootQuest, la experiencia académica global, los niveles, los logros y las bonificaciones generales.

### Ranking de clase

Estará relacionado exclusivamente con los retos personalizados, los puntos obtenidos dentro de la clase y las bonificaciones locales configuradas.

Esta separación evitará que los estudiantes obtengan ventajas injustificadas en el ranking general debido a diferencias en la cantidad, dificultad o puntuación de los retos creados por distintos docentes.

Los puntos de una clase no modificarán la experiencia global ni los niveles oficiales del estudiante.

## 11. Gamificación adaptativa dentro de las clases

Se contempla la integración del modelo Gradient Boosting Regressor para personalizar los incentivos dentro de cada grupo académico.

El modelo podrá utilizar información histórica del estudiante, como:

- Actividades completadas.
- Tasa de comandos exitosos.
- Promedio de intentos.
- Tiempo promedio.
- Racha de rendimiento.
- Dificultad de la actividad.
- Progreso académico.

A partir de estas características, el sistema estimará la dificultad que podría presentar el estudiante al resolver una nueva actividad.

Posteriormente, una política determinista podrá utilizar esta predicción y la posición relativa dentro de la clase para calcular una bonificación limitada.

El propósito será incentivar a los estudiantes que presentan mayores dificultades, sin reducir las recompensas base de quienes obtienen mejores resultados.

El docente podrá habilitar o deshabilitar este mecanismo según las características de su clase.

Debido a que los retos personalizados pueden presentar diferencias importantes respecto a las misiones oficiales, será necesario verificar la compatibilidad de los datos con el modelo adaptativo antes de utilizarlo. Inicialmente, su aplicación deberá considerarse experimental.

Las bonificaciones competitivas no deberán confundirse con las calificaciones académicas.

## 12. Integración del tutor inteligente

El tutor inteligente utilizará el modelo educativo basado en NLP, TF-IDF y Logistic Regression para interpretar las consultas de los estudiantes.

Durante un reto personalizado, podrá analizar el contexto de la actividad, los objetivos pendientes, el entorno virtual y los errores registrados.

Dependiendo de la configuración establecida por el docente, podrá:

- Explicar conceptos relacionados con Linux.
- Describir el funcionamiento de los comandos.
- Proporcionar sintaxis general.
- Diagnosticar errores.
- Ofrecer orientación contextual.
- Entregar pistas progresivas.

En actividades que requieran autonomía, el tutor no proporcionará soluciones completas ni ejecutará instrucciones automáticamente.

Las consultas conceptuales no deberán generar penalizaciones. Sin embargo, la asistencia que revele directamente cómo resolver un objetivo podrá afectar una bonificación opcional por autonomía, siempre que el estudiante haya sido informado previamente.

La puntuación base obtenida por cumplir los objetivos permanecerá intacta.

## 13. Analítica y seguimiento académico

El docente dispondrá de un dashboard que le permitirá consultar el rendimiento de su clase mediante estadísticas e indicadores.

Entre los principales indicadores se contemplan:

- Cantidad de estudiantes inscritos.
- Estudiantes activos.
- Retos publicados.
- Porcentaje de actividades completadas.
- Promedio de comandos exitosos.
- Comandos con mayor cantidad de errores.
- Promedio de intentos por reto.
- Tiempo promedio de permanencia.
- Solicitudes de asistencia.
- Pistas utilizadas.
- Objetivos con mayor dificultad.
- Evolución individual del estudiante.
- Distribución de puntuaciones.

Esta información permitirá identificar contenidos que requieren refuerzo, estudiantes que necesitan orientación adicional y actividades que presentan una dificultad excesiva.

Asimismo, proporcionará información para mejorar futuras estrategias de enseñanza.

## 14. Arquitectura tecnológica

El módulo se desarrollará sobre la arquitectura existente de RootQuest, manteniendo el enfoque cliente-servidor y el backend monolítico modular.

### Frontend

- React.
- TypeScript.
- Vite.
- Tailwind CSS.
- Lucide.
- Xterm.js.
- Recharts o una biblioteca equivalente para la representación de estadísticas.

### Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.

### Base de datos

- SQLite.
- Alembic.

### Inteligencia artificial

- Scikit-learn.
- Pandas.
- NumPy.
- Joblib.
- TF-IDF.
- Logistic Regression.
- Gradient Boosting Regressor.

Se reutilizarán los servicios existentes de autenticación, terminal virtual, sistema de archivos, motor de misiones, validación de objetivos, tutor inteligente y registro de rendimiento.

No será necesario desarrollar un simulador independiente ni reconstruir la arquitectura actual.

## 15. Ampliación del modelo de datos

Se propone incorporar las siguientes entidades:

| Entidad | Función |
|---|---|
| classes | Almacenar las clases creadas por los docentes. |
| class_memberships | Relacionar estudiantes con sus clases. |
| class_invitations | Administrar los códigos de invitación. |
| challenges | Almacenar los retos personalizados. |
| challenge_versions | Conservar las diferentes versiones de un reto. |
| challenge_objectives | Registrar los objetivos y condiciones de evaluación. |
| challenge_attempts | Registrar los intentos de los estudiantes. |
| class_point_transactions | Administrar las puntuaciones obtenidas dentro de cada clase. |

Estas entidades se integrarán con los modelos existentes de usuarios, laboratorios, ejecuciones, asistencia y rendimiento.

El modelo definitivo deberá evitar duplicaciones y garantizar la independencia de los datos entre clases.

## 16. Seguridad e integridad

El módulo deberá garantizar:

- Autorización de cuentas docentes.
- Control de acceso basado en roles y propiedad.
- Aislamiento de información entre clases.
- Protección de los datos académicos.
- Validación de códigos de invitación.
- Independencia de los entornos virtuales.
- Prevención de puntuaciones duplicadas.
- Protección contra la manipulación de resultados.
- Conservación del historial académico.
- Validación segura de los retos personalizados.
- Restricciones sobre las operaciones permitidas en el simulador.

Los docentes no podrán ejecutar código arbitrario sobre el servidor ni acceder a información de clases que no administren.

## 17. Plan de implementación

El desarrollo del módulo se dividirá en tres etapas adicionales dentro del roadmap de RootQuest.

### Fase 8.1 — Docentes y clases virtuales

Implementación de cuentas docentes, roles, permisos, creación de clases, códigos de invitación, incorporación de estudiantes y panel básico de administración.

### Fase 8.2 — Constructor de retos personalizados

Implementación del editor de actividades, configuración del entorno virtual, definición de objetivos, pistas, políticas de asistencia, versiones, pruebas y publicación de retos.

### Fase 8.3 — Ranking y analítica por clase

Implementación de puntuaciones independientes, ranking de estudiantes, estadísticas grupales, seguimiento individual e integración experimental de la gamificación adaptativa.

Posteriormente, la Fase 9 incluirá las pruebas integrales, correcciones, optimización y validación de todos los módulos.

## 18. Beneficios del nuevo módulo

La incorporación de docentes y clases virtuales permitirá:

- Aplicar RootQuest en instituciones educativas.
- Personalizar las actividades según los contenidos de cada asignatura.
- Desarrollar retos de mayor complejidad.
- Automatizar la evaluación de actividades prácticas.
- Reducir el trabajo manual de revisión.
- Identificar dificultades de aprendizaje.
- Fomentar la autonomía de los estudiantes.
- Incentivar la participación mediante gamificación.
- Facilitar el seguimiento académico individual y colectivo.
- Aprovechar la inteligencia artificial como herramienta de apoyo educativo.

## 19. Visión final del proyecto

Con la incorporación de este módulo, RootQuest evolucionará de una plataforma de aprendizaje individual gamificado hacia un sistema de gestión del aprendizaje especializado en Sistemas Operativos.

La plataforma combinará dos modalidades educativas: el aprendizaje autónomo mediante misiones oficiales y el aprendizaje dirigido mediante clases y retos diseñados por docentes.

Ambas modalidades compartirán la infraestructura de simulación de Linux, inteligencia artificial, evaluación automática y seguimiento del rendimiento, manteniendo sistemas de puntuación independientes.

## 20. Conclusión

El módulo de docentes, clases virtuales y retos personalizados representa una ampliación estratégica de RootQuest, permitiendo que la plataforma pueda utilizarse como herramienta de apoyo dentro de universidades e instituciones educativas.

Su implementación permitirá que los docentes diseñen experiencias prácticas adaptadas a sus contenidos académicos, mientras que los estudiantes podrán aplicar sus conocimientos en entornos virtuales seguros, recibir asistencia inteligente y participar en competencias controladas.

La finalidad no será reemplazar al docente, sino proporcionarle herramientas tecnológicas que faciliten la enseñanza, la evaluación y el seguimiento del aprendizaje.

De esta manera, RootQuest se proyecta como una plataforma educativa especializada que integra simulación de Sistemas Operativos, inteligencia artificial, gamificación adaptativa y gestión académica en un mismo entorno.
