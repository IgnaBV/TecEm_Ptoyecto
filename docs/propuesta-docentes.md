# Propuesta: módulo de docentes, clases y retos personalizados

> Resumen de la propuesta original («RootQuest — Propuesta del módulo de docentes, clases y retos personalizados», 20 secciones). Lo que se implementó, con sus desviaciones, está en [CONTRACT_PHASE8_X.md](CONTRACT_PHASE8_X.md).

## Idea

Añadir tutores (docentes) que crean clases, generan retos sobre el simulador de terminal y siguen el progreso de sus estudiantes, sin mezclarlo con la XP y el ranking globales.

## Puntos principales

1. **Roles:** estudiante, docente y administrador. El administrador autoriza a los docentes.
2. **Clases:** acceso con código de invitación. Panel del docente con Resumen, Estudiantes, Retos, Ranking, Analítica y Configuración.
3. **Constructor de retos:**
   - 7.1 Información general: título, descripción, instrucciones, objetivos de aprendizaje, dificultad y puntos.
   - 7.2 Sistema de archivos virtual inicial.
   - 7.3 Objetivos evaluados con el motor declarativo existente.
   - 7.4 Asistencia: tutor completo, conceptual o desactivado; pistas progresivas y bono de autonomía.
   - 7.5 Vista previa, prueba y publicación versionada.
4. **Reto de ejemplo:** organizar el sistema de archivos de una empresa (dificultad 4, 500 puntos).
5. **Evaluación automática:** se registran objetivos, comandos, errores, intentos, tiempo, pistas y peticiones de ayuda.
6. **Ranking por clase**, separado de la XP global.
7. **Bonificación adaptativa experimental por clase** (Gradient Boosting), que el docente puede activar o desactivar.
8. **Integración con el tutor** e **indicadores de analítica** para el docente.
9. **Modelo de datos propuesto:**
   - clases, inscripciones (`class_memberships`) e invitaciones (`class_invitations`);
   - retos (`challenges`), versiones (`challenge_versions`) y objetivos (`challenge_objectives`);
   - intentos (`challenge_attempts`) y transacciones de puntos (`class_point_transactions`).
10. **Reglas de seguridad (§16):**
    - aislamiento entre clases;
    - solo el docente propietario gestiona su clase;
    - los estudiantes no ven las reglas de evaluación;
    - el servidor calcula los puntos.
11. **Plan:** Fase 8.1 (docentes y clases), 8.2 (constructor de retos) y 8.3 (ranking y analítica de clase).
