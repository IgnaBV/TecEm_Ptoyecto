"""Modelos ORM de dominio.

Importarlos aqui los registra en ``Base.metadata`` para ``init_db()``.
"""

from app.models.adaptive import AdaptiveReward
from app.models.auth_session import AuthSession
from app.models.classroom import (
    Challenge,
    ChallengeAttempt,
    ChallengeVersion,
    ClassMembership,
    ClassPointTransaction,
    Classroom,
    TeacherRequest,
)
from app.models.lab import LabCommandExecution, LabNode, LabSession
from app.models.mission import Mission, MissionAttempt, MissionHelpEvent
from app.models.progress import Achievement, UserAchievement, XpTransaction
from app.models.user import User

__all__ = [
    "Achievement",
    "AdaptiveReward",
    "AuthSession",
    "Challenge",
    "ChallengeAttempt",
    "ChallengeVersion",
    "ClassMembership",
    "ClassPointTransaction",
    "Classroom",
    "LabCommandExecution",
    "LabNode",
    "LabSession",
    "Mission",
    "MissionAttempt",
    "MissionHelpEvent",
    "TeacherRequest",
    "User",
    "UserAchievement",
    "XpTransaction",
]
