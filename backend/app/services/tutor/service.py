"""Orquestacion del tutor (docs/CONTRACT_PHASE5.md §2, §3 y §8).

Es el unico punto que usan los endpoints. Orden del modo mensaje:
1. Comandos y opciones no soportados (reglas, antes del modelo; §6.5).
2. Intencion del modelo educativo (sin probabilidades; §8.1).
3. Coherencia entre texto y clasificacion (§6.4).
4. Extraccion de operandos (§5) y validacion contextual (§6).

Nunca llama a ``engine.execute``, nunca hace ``commit`` y nunca toma el candado
de sesion: solo lee la sesion ya autorizada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.lab import LabSession
from app.schemas.tutor import (
    TutorLastError,
    TutorResponse,
    TutorSuggestion,
    TutorSuggestionsResponse,
    TutorTopic,
)
from app.services.ai.registry import AIModelRegistry
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits
from app.services.progress.autonomy import next_assist_level
from app.services.tutor import responses
from app.services.tutor.assistance import (
    PendingClaim,
    Verdict,
    choose_objective,
    classify_assistance,
    resolve_path,
)
from app.services.tutor.context import RecentExecution, TutorContext, build_context, find_execution
from app.services.tutor.diagnostics import diagnose
from app.services.tutor.interpretation import (
    ModelOutcome,
    classify,
    coherence_conflict,
    detect_command_question,
    detect_unsupported,
    has_negation,
    is_how_question,
)
from app.services.tutor.mission_context import (
    MissionTutorContext,
    ObjectiveView,
    build_mission_context,
    condition_path,
)
from app.services.tutor.parameters import OperandResult, extract_operands
from app.services.tutor.validation import validate_recommendation

CREATE_INTENTS = frozenset({"crear_directorio", "crear_archivo"})

QUESTIONS_SINGLE: dict[str, str] = {
    "crear_directorio": "¿Cómo quieres llamar a la carpeta?",
    "crear_archivo": "¿Cómo quieres llamar al archivo?",
    "cambiar_directorio": "¿A qué carpeta quieres entrar? Si quieres subir un nivel, dilo también.",
    "leer_archivo": "¿Qué archivo quieres leer?",
    "eliminar_archivo": "¿Qué archivo quieres borrar?",
}


MISSION_NOTE = (
    "Durante una misión el tutor te orienta, pero no escribe la orden completa. "
    "Usa la sintaxis y las pistas."
)

MISSION_RECOMMENDATION_MESSAGE = (
    "Este comando hace lo que preguntas. Escribe tú la orden completa usando la sintaxis."
)

_BACKTICK_FRAGMENT = re.compile(r"`([^`\n]+)`")
_COMMAND_FRAGMENT = re.compile(
    r"^(" + "|".join(sorted(map(re.escape, COMMAND_REGISTRY), key=len, reverse=True))
    + r")\s+(\S.*)$",
    re.DOTALL,
)


def redact_full_commands(text: str) -> str:
    """Sustituye las ordenes completas entre comillas invertidas por su nombre.

    `cd documentos` pasa a `cd`. Se conserva la sintaxis generica (`cp ORIGEN DESTINO`)
    y los comandos sueltos (`ls`), porque no revelan una orden concreta.
    """

    def _replace(match: re.Match[str]) -> str:
        fragment = _COMMAND_FRAGMENT.match(match.group(1))
        if fragment is None or not any(ch.islower() for ch in fragment.group(2)):
            return match.group(0)
        return f"`{fragment.group(1)}`"

    return _BACKTICK_FRAGMENT.sub(_replace, text)


@dataclass(frozen=True)
class TutorPolicy:
    """Politica del tutor segun el tipo de entorno (docs/CONTRACT_PHASE6.md §9).

    La elige el backend a partir de ``lab_session.kind``; ninguna peticion la cambia.
    """

    mode: Literal["free", "mission"] = "free"
    reveal_full_command: bool = True
    insertable_commands: bool = True
    level: str = "default"


FREE_POLICY = TutorPolicy()
MISSION_POLICY = TutorPolicy(
    mode="mission",
    reveal_full_command=False,
    insertable_commands=False,
)
DEFAULT_POLICY = FREE_POLICY


@dataclass(frozen=True)
class TutorConfig:
    context_entries: int
    context_history: int

    @classmethod
    def from_settings(cls, settings: Settings) -> TutorConfig:
        return cls(
            context_entries=settings.TUTOR_CONTEXT_MAX_ENTRIES,
            context_history=settings.TUTOR_CONTEXT_HISTORY,
        )


class TutorExecutionNotFoundError(Exception):
    """El execution_id no existe en la sesion autorizada (mismo error para ambos casos)."""


TOPIC_SUGGESTIONS: tuple[tuple[str, str, TutorTopic], ...] = (
    ("commands", "¿Qué comandos puedo usar?", "commands"),
    ("navigation", "¿Cómo me muevo entre carpetas?", "navigation"),
    ("create", "¿Cómo creo un archivo o una carpeta?", "create"),
)


def _question(intent: str, operands_found: tuple[str, ...], missing: tuple[str, ...]) -> str:
    src = operands_found[0] if operands_found else None
    if intent == "copiar_archivo":
        if src and missing == ("nombre de la copia",):
            return f"¿Qué nombre tendrá la copia de `{src}`?"
        return "¿Qué archivo quieres copiar y qué nombre tendrá la copia?"
    if intent == "mover_archivo":
        if src and missing == ("destino",):
            return f"¿Adónde o con qué nombre quieres mover `{src}`?"
        return "¿Qué archivo o carpeta quieres mover o renombrar y cuál será el destino?"
    return QUESTIONS_SINGLE.get(intent) or f"Me falta saber: {', '.join(missing)}."


def _redact_optional(text: str | None) -> str | None:
    return None if text is None else redact_full_commands(text)


def _conceptual(response: TutorResponse) -> TutorResponse:
    """Respuesta que no es ayuda sobre la solucion: no penaliza (docs/CONTRACT_PHASE6_1.md §1)."""
    return response.model_copy(update={"assistance": "conceptual"})


@dataclass(frozen=True)
class TutorOutcome:
    """Respuesta del tutor y, si la hay, la ayuda penalizable que el endpoint debe registrar (§6).

    El servicio no registra nada: ``claim`` es None en confirmaciones, aclaraciones y
    respuestas conceptuales.
    """

    response: TutorResponse
    claim: PendingClaim | None = None




def _operand_paths(intent: str, ops: OperandResult, cwd: str) -> tuple[str, ...]:
    """Rutas absolutas de los operandos, con el directorio de creacion si lo hay (§1.5)."""
    operands = list(ops.operands)
    if ops.location and intent in CREATE_INTENTS and operands:
        operands[0] = f"{ops.location.rstrip('/')}/{operands[0]}"
    return tuple(resolve_path(operand, cwd) for operand in operands)


def _next_level(mission: MissionTutorContext, objective: ObjectiveView) -> int:
    """Nivel de orientacion del objetivo: min(3, max(ultimo + 1, pistas de catalogo, 1)) (§2)."""
    return next_assist_level(mission.assist_levels.get(objective.key), mission.hints_revealed)


def _related_objective(record: RecentExecution, mission: MissionTutorContext) -> ObjectiveView | None:
    """Objetivo pendiente relacionado con una orden fallida (§4): por ruta o por comando candidato."""
    pending = mission.pending
    if not pending:
        return None
    by_path: dict[str, ObjectiveView] = {}
    for objective in pending:
        for condition in objective.conditions:
            path = condition_path(condition)
            if path is not None:
                by_path.setdefault(path, objective)
    for arg in record.args:
        if arg.startswith("-"):
            continue
        found = by_path.get(resolve_path(arg, record.cwd_before))
        if found is not None:
            return found
    if record.command:
        for objective in pending:
            if record.command in objective.commands:
                return objective
    return None


class TutorService:
    """Casos de uso del tutor. Sin estado: la politica se inyecta en el constructor."""

    def __init__(self, policy: TutorPolicy = DEFAULT_POLICY) -> None:
        self.policy = policy

    def _apply_policy(self, response: TutorResponse) -> TutorResponse:
        """Punto unico donde la politica recorta la respuesta (Fase 6 §9)."""
        if self.policy.reveal_full_command:
            return response
        notes = [redact_full_commands(note) for note in response.notes]
        if MISSION_NOTE not in notes:
            notes.append(MISSION_NOTE)
        message = response.message
        if response.response_type == "command_recommendation":
            message = MISSION_RECOMMENDATION_MESSAGE
        return response.model_copy(
            update={
                "message": redact_full_commands(message),
                "explanation": _redact_optional(response.explanation),
                "command": None,
                "example": None,
                "can_insert": False,
                "notes": notes,
                "warnings": [redact_full_commands(warning) for warning in response.warnings],
            }
        )

    # ------------------------------------------------------------------
    # Mensaje libre (modelo + reglas)
    # ------------------------------------------------------------------
    def answer_message(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        registry: AIModelRegistry,
        config: TutorConfig,
        *,
        accept_assistance: bool = False,
    ) -> TutorResponse:
        return self.answer_message_outcome(
            db, lab_session, limits, text, registry, config, accept_assistance=accept_assistance
        ).response

    def answer_message_outcome(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        registry: AIModelRegistry,
        config: TutorConfig,
        *,
        accept_assistance: bool = False,
    ) -> TutorOutcome:
        if self.policy.mode == "mission":
            return self._answer_mission(
                db, lab_session, limits, text, registry, config, accept_assistance=accept_assistance
            )
        return TutorOutcome(self._apply_policy(
            self._route_message(db, lab_session, limits, text, registry, config)
        ))

    # ------------------------------------------------------------------
    # Mensaje en mision (docs/CONTRACT_PHASE6_1.md §1 a §3 y §6)
    # ------------------------------------------------------------------
    def _answer_mission(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        registry: AIModelRegistry,
        config: TutorConfig,
        *,
        accept_assistance: bool,
    ) -> TutorOutcome:
        mission = build_mission_context(db, lab_session, limits)
        if mission is None:
            # Sin intento activo no hay estado que orientar: respuesta de siempre, sin ayuda registrable.
            response = self._route_message(db, lab_session, limits, text, registry, config)
            return TutorOutcome(_conceptual(self._apply_policy(response)))
        return self._mission_route(
            db, lab_session, limits, text, registry, config, mission, accept_assistance
        )

    def _mission_route(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        registry: AIModelRegistry,
        config: TutorConfig,
        mission: MissionTutorContext,
        accept_assistance: bool,
    ) -> TutorOutcome:
        finding = detect_unsupported(text)
        if finding is not None:
            return self._finish(_conceptual(responses.unsupported(finding, limits)))

        # Categorias que no dependen del modelo (§1, pasos 1 a 4).
        verdict = classify_assistance(text, mission)
        early = self._mission_text_answer(
            db, lab_session, limits, text, verdict, mission, config, accept_assistance
        )
        if early is not None:
            return early

        # §3.6 bis: pregunta conceptual sobre un comando; no es ayuda sobre la solucion.
        command_name = detect_command_question(text)
        if command_name is not None:
            return self._finish(_conceptual(responses.command_concept(command_name)))

        outcome = classify(text, registry)
        if not outcome.available:
            return self._finish(_conceptual(responses.model_unavailable()))
        if not outcome.accepted or outcome.intent is None:
            # Paso 6: si el texto menciona la mision y el modelo se abstiene, se aclara sin penalizar.
            verdict = classify_assistance(text, mission, model_abstained=True)
            if verdict.reason == "uncertain":
                return self._finish(responses.uncertain_clarification())
            return self._finish(_conceptual(self._abstained(text, outcome)))
        if coherence_conflict(text, outcome.intent):
            return self._finish(_conceptual(responses.coherence_clarification()))

        ctx = self._context(db, lab_session, limits, config)
        operands = extract_operands(
            outcome.intent, text, known_names=ctx.names(), known_dirs=ctx.names(dirs=True)
        )
        paths = _operand_paths(outcome.intent, operands, ctx.cwd_path)
        # §1.5: la orden que el modelo acepta hace avanzar un objetivo pendiente.
        verdict = classify_assistance(
            text, mission, intent=outcome.intent, operand_paths=paths
        )
        if verdict.kind != "conceptual":
            return self._assistance_outcome(
                text, mission, verdict, accept_assistance,
                intent=outcome.intent, operand_paths=paths,
            )
        return self._finish(_conceptual(self._from_intent(text, outcome.intent, ctx, limits)))

    def _mission_text_answer(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        verdict: Verdict,
        mission: MissionTutorContext,
        config: TutorConfig,
        accept_assistance: bool,
    ) -> TutorOutcome | None:
        """Respuesta de las categorias decididas solo con reglas; None si hace falta el modelo."""
        if verdict.reason == "negation":
            return self._finish(_conceptual(responses.negation_clarification()))
        if verdict.reason == "definition":
            return self._finish(responses.definition(verdict.term or "mision"))
        if verdict.reason == "error_meaning":
            explained = self._last_error_response(db, lab_session, limits, config)
            return self._finish(_conceptual(explained))
        if verdict.kind != "conceptual":
            return self._assistance_outcome(text, mission, verdict, accept_assistance)
        return None

    def _finish(self, response: TutorResponse) -> TutorOutcome:
        return TutorOutcome(self._apply_policy(response))

    def _assistance_outcome(
        self,
        text: str,
        mission: MissionTutorContext,
        verdict: Verdict,
        accept_assistance: bool,
        *,
        intent: str | None = None,
        operand_paths: tuple[str, ...] = (),
    ) -> TutorOutcome:
        """Ayuda sobre la mision: confirmacion previa si es elegible; si no, orientacion y reclamo (§3, §6)."""
        if not mission.pending:
            return self._finish(responses.all_objectives_done())
        if mission.eligible and not accept_assistance:
            return TutorOutcome(self._apply_policy(responses.assistance_confirmation(verdict.kind)))

        if verdict.kind == "solution_request":
            response = responses.solution_guidance(mission.pending, already_assisted=mission.assisted)
            claim = PendingClaim(attempt_id=mission.attempt_id, kind="tutor_solution")
        else:
            objective = choose_objective(text, mission, intent=intent, operand_paths=operand_paths)
            if objective is None:  # sin pendientes: ya tratado arriba
                return self._finish(responses.all_objectives_done())
            level = _next_level(mission, objective)
            response = responses.mission_guidance(
                objective,
                level,
                last_failed=mission.last_command_failed,
                already_assisted=mission.assisted,
            )
            claim = PendingClaim(
                attempt_id=mission.attempt_id,
                kind="tutor_contextual",
                objective_key=objective.key,
                assist_level=level,
            )
        response = response.model_copy(update={"autonomy_affected": mission.eligible})
        return TutorOutcome(self._apply_policy(response), claim)

    def _route_message(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        text: str,
        registry: AIModelRegistry,
        config: TutorConfig,
    ) -> TutorResponse:
        finding = detect_unsupported(text)
        if finding is not None:
            return responses.unsupported(finding, limits)
        command_name = detect_command_question(text)
        if command_name is not None:
            return responses.command_concept(command_name)

        outcome = classify(text, registry)
        if not outcome.available:
            return responses.model_unavailable()
        if not outcome.accepted or outcome.intent is None:
            return self._abstained(text, outcome)
        if coherence_conflict(text, outcome.intent):
            return responses.coherence_clarification()

        ctx = self._context(db, lab_session, limits, config)
        return self._from_intent(text, outcome.intent, ctx, limits)

    def _abstained(self, text: str, outcome: ModelOutcome) -> TutorResponse:
        reason = outcome.abstention_reason or "low_confidence"
        return responses.abstention(reason, outcome.message, negated=has_negation(text))

    def _from_intent(self, text: str, intent: str, ctx: TutorContext, limits: LabLimits) -> TutorResponse:
        ops = extract_operands(
            intent, text, known_names=ctx.names(), known_dirs=ctx.names(dirs=True)
        )
        if ops.multiple:
            listed = ", ".join(f"`{value}`" for value in ops.multiple)
            return responses.clarification(
                intent=intent,
                message=(f"Veo varios nombres posibles: {listed}. ¿Cuál quieres usar? "
                         "Si el nombre tiene espacios, ponlo entre comillas."),
                candidates=ops.multiple,
                context_used=True,
            )
        if ops.ambiguous_name:
            return responses.clarification(
                intent=intent,
                message=('No tengo claro dónde acaba el nombre. Ponlo entre comillas, '
                         'por ejemplo: "Mis Fotos".'),
                context_used=True,
            )
        if ops.missing:
            if is_how_question(text):
                return responses.generic_example(intent, limits)
            return responses.clarification(
                intent=intent,
                message=_question(intent, ops.operands, ops.missing),
                missing=ops.missing,
                context_used=True,
            )

        operands = list(ops.operands)
        if ops.location and intent in CREATE_INTENTS and operands:
            operands[0] = f"{ops.location.rstrip('/')}/{operands[0]}"
        result = validate_recommendation(intent, operands, ctx, limits)
        if result.ok:
            return responses.command_recommendation(intent, result, limits)
        return responses.validation_clarification(intent, result)

    # ------------------------------------------------------------------
    # Ayuda rapida (sin modelo)
    # ------------------------------------------------------------------
    def answer_topic(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        topic: TutorTopic,
        config: TutorConfig,
    ) -> TutorResponse:
        ctx = self._context(db, lab_session, limits, config)
        return self._apply_policy(responses.quick_help(topic, ctx.names(dirs=True), limits))

    # ------------------------------------------------------------------
    # Diagnostico de errores (sin modelo; docs/CONTRACT_PHASE6_1.md §4)
    # ------------------------------------------------------------------
    def explain_error(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        execution_id: str | None,
        config: TutorConfig,
    ) -> TutorResponse:
        return self.explain_error_outcome(db, lab_session, limits, execution_id, config).response

    def explain_error_outcome(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        execution_id: str | None,
        config: TutorConfig,
        *,
        accept_assistance: bool = False,
    ) -> TutorOutcome:
        ctx = self._context(db, lab_session, limits, config)
        if execution_id is None:
            record = ctx.last_error
            if record is None:
                return self._finish(responses.no_error(None))
        else:
            found = find_execution(db, lab_session.id, execution_id)
            if found is None:
                raise TutorExecutionNotFoundError()
            record = found
        diagnosis = diagnose(record, ctx, limits)
        if diagnosis.kind == "no_error":
            return self._finish(responses.no_error(diagnosis))
        explanation = responses.error_explanation(diagnosis, limits)
        if self.policy.mode != "mission":
            return self._finish(explanation)

        # En mision la explicacion es conceptual; la orientacion es una ayuda aparte (§4).
        explanation = _conceptual(explanation)
        mission = build_mission_context(db, lab_session, limits)
        if mission is None:
            return self._finish(explanation)
        objective = _related_objective(record, mission)
        if objective is None:
            return self._finish(explanation)
        if not accept_assistance:
            note = responses.OFFER_NOTE_ELIGIBLE if mission.eligible else responses.OFFER_NOTE
            offered = explanation.model_copy(
                update={"assistance_offer": True, "notes": [*explanation.notes, note]}
            )
            return self._finish(offered)

        level = _next_level(mission, objective)
        guided = responses.error_guidance(
            explanation, objective, level, already_assisted=mission.assisted
        ).model_copy(update={"autonomy_affected": mission.eligible})
        claim = PendingClaim(
            attempt_id=mission.attempt_id,
            kind="tutor_contextual",
            objective_key=objective.key,
            assist_level=level,
        )
        return TutorOutcome(self._apply_policy(guided), claim)

    def _last_error_response(
        self, db: Session, lab_session: LabSession, limits: LabLimits, config: TutorConfig
    ) -> TutorResponse:
        """Explicacion conceptual del ultimo error (pregunta "¿qué significa este error?")."""
        ctx = self._context(db, lab_session, limits, config)
        last = ctx.last_error
        if last is None:
            return responses.no_error(None)
        diagnosis = diagnose(last, ctx, limits)
        if diagnosis.kind == "no_error":
            return responses.no_error(diagnosis)
        return responses.error_explanation(diagnosis, limits)

    # ------------------------------------------------------------------
    # Sugerencias iniciales (sin modelo, sin limite de peticiones)
    # ------------------------------------------------------------------
    def suggestions(
        self,
        db: Session,
        lab_session: LabSession,
        limits: LabLimits,
        config: TutorConfig,
        registry: AIModelRegistry,
    ) -> TutorSuggestionsResponse:
        ctx = self._context(db, lab_session, limits, config)
        last = ctx.last_error
        suggestions: list[TutorSuggestion] = []
        if last is not None:
            suggestions.append(TutorSuggestion(
                id="explain_last_error", label="Explicar el último error",
                action="explain_error", execution_id=last.id,
            ))
        for suggestion_id, label, topic in TOPIC_SUGGESTIONS:
            suggestions.append(TutorSuggestion(id=suggestion_id, label=label, action="topic", topic=topic))
        model_ok = registry.educational.available
        return TutorSuggestionsResponse(
            model_available=model_ok,
            model_version=registry.educational.version if model_ok else None,
            current_directory=ctx.cwd_path,
            last_error=(
                TutorLastError(
                    execution_id=last.id,
                    raw_input=responses.clean(last.raw_input) or "",
                    exit_code=last.exit_code,
                )
                if last is not None else None
            ),
            suggestions=suggestions,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _context(db: Session, lab_session: LabSession, limits: LabLimits, config: TutorConfig) -> TutorContext:
        return build_context(
            db, lab_session, limits,
            max_entries=config.context_entries, history=config.context_history,
        )
