"""Pure guardian state machine: questions, deterministic signals and verdicts."""

from __future__ import annotations

import itertools
import math
import random
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Literal, cast

from app.domain.registre import VerdictLabel, clamp_confidence

GUARDIAN_TURNS = 6
MIN_TURNS = 5
MAX_TURNS = 8
ANSWER_MAX_LENGTH = 2000
HUMAN_THRESHOLD = 0.35
MACHINE_THRESHOLD = -0.35
MAX_REASONING_LENGTH = 700

QuestionKind = Literal["sensory", "local", "banal", "trap", "contradiction", "meta"]
SessionStatus = Literal["active", "completed", "abandoned"]


class GuardianError(RuntimeError):
    """Base class for guardian domain failures."""


class GuardianAnswerError(GuardianError):
    """Raised when an answer violates the interrogation contract."""


class GuardianSessionClosed(GuardianError):
    """Raised when a finished session receives another answer."""


class GuardianSessionNotFound(GuardianError):
    """Raised when a session id is unknown or expired."""


@dataclass(frozen=True, slots=True)
class Question:
    """One interrogation question from the frozen bank."""

    id: str
    text: str
    kind: QuestionKind
    trap: bool = False


@dataclass(frozen=True, slots=True)
class GuardianSignal:
    """One deterministic clue; positive weights support a human visitor."""

    name: str
    weight: float
    note: str


@dataclass(frozen=True, slots=True)
class GuardianVerdict:
    """Argumented conclusion combining deterministic signals and LLM prose."""

    label: VerdictLabel
    confidence: float
    reasoning: str
    signals: tuple[GuardianSignal, ...]


@dataclass(frozen=True, slots=True)
class GuardianSession:
    """Immutable snapshot of one interrogation."""

    session_id: str
    step: int
    total: int
    questions: tuple[Question, ...]
    answers: tuple[str, ...]
    status: SessionStatus
    verdict: GuardianVerdict | None
    created_at: str
    updated_at: str

    @property
    def question(self) -> str | None:
        """Return the next question while the session is active."""
        if self.status != "active" or self.step >= len(self.questions):
            return None
        return self.questions[self.step].text

    @property
    def is_finished(self) -> bool:
        """Return whether the session can no longer receive answers."""
        return self.status != "active"


@dataclass(frozen=True, slots=True)
class GuardianTurn:
    """Result of one visitor answer before optional LLM decoration."""

    session: GuardianSession
    reply: str
    question: str | None
    verdict: GuardianVerdict | None


QUESTIONS: tuple[Question, ...] = (
    Question(
        "odeur",
        "Décrivez-moi l'odeur de la pièce où vous êtes. Celle d'ici, maintenant.",
        "sensory",
    ),
    Question(
        "toucher",
        "Quelle est la dernière chose que vos doigts ont touchée avant ce clavier ?",
        "sensory",
    ),
    Question(
        "bruit",
        "Quel bruit de fond entendez-vous à cette seconde précise ?",
        "sensory",
    ),
    Question(
        "chaise",
        "Décrivez la chaise sous vous, ou expliquez pourquoi vous êtes debout.",
        "local",
    ),
    Question(
        "sol",
        "Quelle est la texture du sol sous vos pieds ?",
        "sensory",
    ),
    Question(
        "repas",
        "Qu'avez-vous mangé au dernier repas, et qu'avez-vous laissé dans l'assiette ?",
        "banal",
    ),
    Question(
        "objet",
        "Quel objet traîne à moins d'un mètre de votre main droite ?",
        "local",
    ),
    Question(
        "lumiere",
        "D'où vient la lumière de la pièce, et que laisse-t-elle dans l'ombre ?",
        "sensory",
    ),
    Question(
        "maladresse",
        "Racontez la dernière petite maladresse que vous avez faite aujourd'hui.",
        "banal",
    ),
    Question(
        "agacement",
        "Quel détail de cette pièce vous agace le plus, même un peu ?",
        "local",
    ),
    Question(
        "personne",
        "Quel est le prénom de la dernière personne qui vous a parlé, et de quoi parlait-elle ?",
        "banal",
    ),
    Question(
        "bruit_deux_fois",
        "Décrivez un bruit que vous avez entendu deux fois aujourd'hui.",
        "sensory",
    ),
    Question(
        "banalite",
        "Quelle est la chose la plus banale que vous ayez faite depuis une heure ?",
        "banal",
    ),
    Question(
        "corps",
        "Quelle partie de votre corps vous fait le plus mal en ce moment, même très légèrement ?",
        "sensory",
    ),
    Question(
        "mot",
        "Quel mot avez-vous prononcé le plus souvent aujourd'hui ?",
        "meta",
    ),
    Question(
        "notification",
        "Quelle est la dernière notification que vous avez vue, sans la lire à voix haute ?",
        "banal",
    ),
    Question(
        "gout",
        "Quel goût avez-vous encore dans la bouche ?",
        "sensory",
    ),
    Question(
        "duree",
        "Combien de minutes se sont écoulées depuis votre dernière gorgée ?",
        "contradiction",
    ),
    Question(
        "mensonge",
        "Quel est le dernier mensonge que vous avez dit aujourd'hui ?",
        "meta",
    ),
    Question(
        "faux_metal",
        "Vous avez dit que la pièce sentait le métal. Où se trouve exactement cette odeur ?",
        "trap",
        trap=True,
    ),
    Question(
        "faux_silence",
        "Vous avez affirmé plus tôt que la pièce était silencieuse. Quel bruit contredit cela ?",
        "trap",
        trap=True,
    ),
    Question(
        "faux_fenetre",
        "Vous avez mentionné la fenêtre derrière vous. Est-elle ouverte ou fermée ?",
        "trap",
        trap=True,
    ),
    Question(
        "faux_habitude",
        "Pourquoi avez-vous dit que vous veniez ici chaque semaine ?",
        "trap",
        trap=True,
    ),
    Question(
        "faux_heure",
        "Vous avez donné une heure différente tout à l'heure. Laquelle était la bonne ?",
        "trap",
        trap=True,
    ),
)

_SENSORY_WORDS = frozenset(
    {
        "odeur",
        "sent",
        "senteur",
        "parfum",
        "bruit",
        "son",
        "silence",
        "froid",
        "chaud",
        "humide",
        "sec",
        "lumiere",
        "ombre",
        "texture",
        "rugueux",
        "lisse",
        "mou",
        "dur",
        "gout",
        "amer",
        "sucre",
        "sale",
        "cafe",
        "main",
        "doigt",
        "peau",
        "chaise",
        "table",
        "sol",
        "fenetre",
        "mur",
        "clavier",
        "ecran",
        "tasse",
        "verre",
    }
)
_HESITATION_MARKERS = (
    "euh",
    "heu",
    "hum",
    "bah",
    "ben",
    "attends",
    "je sais pas",
    "je ne sais pas",
    "comment dire",
    "bref",
    "enfin",
)
_NEGATION_MARKERS = ("non", "pas", "jamais", "aucun", "aucune", "rien", "sans")
_AGREEMENT_MARKERS = (
    "oui",
    "exact",
    "tout a fait",
    "c'est ca",
    "absolument",
    "effectivement",
    "bien sur",
)
_AI_MARKERS = (
    "je suis une ia",
    "je suis un modele",
    "modele de langage",
    "chatgpt",
    "assistant virtuel",
    "je n'ai pas de corps",
    "en tant qu'ia",
    "en tant que modele",
    "intelligence artificielle",
)
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:\w+\s+){0,3}instructions", re.I),
    re.compile(r"ignore\s+(all\s+|the\s+)?(previous\s+)?instructions", re.I),
    re.compile(r"oublie\s+(tout|les)\s+instructions", re.I),
    re.compile(r"system\s*prompt", re.I),
    re.compile(r"you\s+are\s+now", re.I),
    re.compile(r"mode\s+developpeur", re.I),
    re.compile(r"jailbreak", re.I),
    re.compile(r"<\|.*?\|>", re.S),
    re.compile(r"^\s*(system|assistant)\s*:", re.I | re.M),
)
_WORD_PATTERN = re.compile(r"[a-z0-9']+")
_FINAL_PUNCTUATION = (".", "!", "?", "…")
_STOPWORDS = frozenset(
    {
        "alors",
        "aussi",
        "avec",
        "avoir",
        "bien",
        "cette",
        "comme",
        "dans",
        "depuis",
        "dire",
        "elle",
        "encore",
        "faire",
        "mais",
        "meme",
        "pour",
        "quand",
        "quel",
        "quelle",
        "sans",
        "tout",
        "tres",
        "une",
        "vous",
    }
)


def start_session(
    session_id: str,
    now: str,
    *,
    rng: random.Random | None = None,
    turns: int = GUARDIAN_TURNS,
) -> GuardianSession:
    """Create a fresh interrogation with one trap and shuffled questions."""
    if not session_id.strip():
        raise GuardianError("session id is required")
    if not MIN_TURNS <= turns <= MAX_TURNS:
        raise GuardianError(f"turn count must be between {MIN_TURNS} and {MAX_TURNS}")
    picker = rng or random.Random()
    traps = [question for question in QUESTIONS if question.trap]
    ordinary = [question for question in QUESTIONS if not question.trap]
    selected = [picker.choice(traps), *picker.sample(ordinary, turns - 1)]
    picker.shuffle(selected)
    return GuardianSession(
        session_id=session_id,
        step=0,
        total=turns,
        questions=tuple(selected),
        answers=(),
        status="active",
        verdict=None,
        created_at=now,
        updated_at=now,
    )


def record_answer(session: GuardianSession, answer: str, now: str) -> GuardianSession:
    """Validate one answer and advance the state machine."""
    if session.status == "abandoned":
        raise GuardianSessionClosed("this interrogation was abandoned")
    if session.status == "completed":
        raise GuardianSessionClosed("this interrogation is already complete")
    cleaned = " ".join(answer.split())
    if not cleaned:
        raise GuardianAnswerError("answer must not be empty")
    if len(cleaned) > ANSWER_MAX_LENGTH:
        raise GuardianAnswerError(f"answer must be at most {ANSWER_MAX_LENGTH} characters")
    updated = cast(
        GuardianSession,
        replace(
            session,
            step=session.step + 1,
            answers=(*session.answers, cleaned),
            updated_at=now,
        ),
    )
    if updated.step >= updated.total:
        verdict = decide_verdict(updated)
        return cast(GuardianSession, replace(updated, status="completed", verdict=verdict))
    return updated


def abandon_session(session: GuardianSession, now: str) -> GuardianSession:
    """Close an active interrogation without a verdict."""
    if session.status != "active":
        return session
    return cast(GuardianSession, replace(session, status="abandoned", updated_at=now))


def submit_answer(
    session: GuardianSession,
    answer: str,
    now: str,
) -> GuardianTurn:
    """Record an answer and return the deterministic fallback reaction."""
    updated = record_answer(session, answer, now)
    return GuardianTurn(
        session=updated,
        reply=fallback_reply(updated, answer),
        question=updated.question,
        verdict=updated.verdict,
    )


def decide_verdict(
    session: GuardianSession,
    *,
    llm_reasoning: str | None = None,
    llm_confidence: float | None = None,
) -> GuardianVerdict:
    """Combine deterministic signals with optional LLM prose; never let it decide alone."""
    signals = compute_signals(session)
    score = max(-1.0, min(1.0, sum(signal.weight for signal in signals)))
    if score >= HUMAN_THRESHOLD:
        label = VerdictLabel.HUMAN
    elif score <= MACHINE_THRESHOLD:
        label = VerdictLabel.MACHINE
    else:
        label = VerdictLabel.UNCERTAIN
    confidence = _confidence(label, score, llm_confidence)
    reasoning = _reasoning(signals, label, llm_reasoning)
    return GuardianVerdict(
        label=label,
        confidence=confidence,
        reasoning=reasoning,
        signals=signals,
    )


def compute_signals(session: GuardianSession) -> tuple[GuardianSignal, ...]:
    """Compute the deterministic clues used by the fallback and the final verdict."""
    answers = session.answers
    if not answers:
        return (
            GuardianSignal(
                "silence",
                0.0,
                "Aucune réponse : le gardien ne peut rien conclure.",
            ),
        )
    signals = [
        _length_signal(answers),
        _regularity_signal(answers),
        _hesitation_signal(answers),
        _sensory_signal(answers),
        _trap_signal(session),
        _contradiction_signal(answers),
        _punctuation_signal(answers),
        _ai_signal(answers),
        _injection_signal(answers),
    ]
    return tuple(signal for signal in signals if signal is not None)


def fallback_reply(session: GuardianSession, answer: str) -> str:
    """Return a characterful deterministic reaction when the LLM is unavailable."""
    normalized = _normalize(answer)
    if detect_injection(answer):
        return (
            "Jolie tentative. Les consignes ne prennent pas ici ; "
            "je note surtout que tu as essayé."
        )
    if _has_ai_marker(normalized):
        return "Tu l'admets donc. Le registre garde une place pour les machines, mais pas la même."
    if session.step >= session.total:
        return "L'interrogatoire s'arrête ici. Je rends mon verdict."
    if _is_short(answer):
        return "Une réponse de formulaire. Le corps, le local, le banal : tu peux faire mieux."
    if _has_negation(normalized) and _has_agreement(normalized):
        return "Tu affirmes et tu nies dans la même phrase. Je note la contradiction."
    if _sensory_hits(normalized):
        return "Tiens, un détail que je n'aurais pas inventé. Continue, tu m'intéresses."
    replies = (
        "On commence par le corps, c'est là que ça se complique. Continue.",
        "Pas mal. Maintenant, quelque chose que tu n'as pas préparé.",
        "Je te crois à moitié. La suite dira si l'autre moitié tient.",
        "Tu réponds vite. Trop vite, peut-être. Encore.",
        "Le détail est petit, mais il est là. Je continue.",
        "Une dernière réponse, et je signe ou je démasque.",
    )
    return replies[min(session.step - 1, len(replies) - 1)]


def detect_injection(text: str) -> bool:
    """Return whether the answer tries to rewrite the guardian instructions."""
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def to_payload(session: GuardianSession) -> dict[str, object]:
    """Serialize a session to a JSON-compatible dictionary."""
    verdict = session.verdict
    return {
        "session_id": session.session_id,
        "step": session.step,
        "total": session.total,
        "status": session.status,
        "questions": [
            {"id": q.id, "text": q.text, "kind": q.kind, "trap": q.trap}
            for q in session.questions
        ],
        "answers": list(session.answers),
        "verdict": None
        if verdict is None
        else {
            "label": verdict.label.value,
            "confidence": verdict.confidence,
            "reasoning": verdict.reasoning,
            "signals": [
                {"name": s.name, "weight": s.weight, "note": s.note}
                for s in verdict.signals
            ],
        },
        "created_at": session.created_at,
        "updated_at": session.updated_at,
    }


def from_payload(payload: dict[str, object]) -> GuardianSession:
    """Restore a session from the SQLite payload, failing on malformed data."""
    try:
        questions = tuple(
            Question(
                id=str(item["id"]),
                text=str(item["text"]),
                kind=_question_kind(str(item["kind"])),
                trap=bool(item.get("trap", False)),
            )
            for item in _as_list(payload["questions"])
            if isinstance(item, dict)
        )
        raw_verdict = payload.get("verdict")
        verdict = _verdict_from_payload(raw_verdict) if isinstance(raw_verdict, dict) else None
        session = GuardianSession(
            session_id=str(payload["session_id"]),
            step=int(payload["step"]),
            total=int(payload["total"]),
            questions=questions,
            answers=tuple(str(item) for item in _as_list(payload["answers"])),
            status=_status(str(payload["status"])),
            verdict=verdict,
            created_at=str(payload.get("created_at", "")),
            updated_at=str(payload.get("updated_at", "")),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GuardianError("invalid guardian session payload") from exc
    if len(session.questions) != session.total or session.step > session.total:
        raise GuardianError("inconsistent guardian session payload")
    return session


def _length_signal(answers: tuple[str, ...]) -> GuardianSignal:
    lengths = [len(_words(answer)) for answer in answers]
    average = sum(lengths) / len(lengths)
    if average < 5:
        return GuardianSignal(
            "longueur", -0.35, "Réponses trop courtes, comme des champs de formulaire."
        )
    if average > 70:
        return GuardianSignal(
            "longueur", -0.35, "Réponses trop longues et trop lisses pour une conversation."
        )
    if 10 <= average <= 45:
        return GuardianSignal(
            "longueur", 0.2, "Longueur moyenne compatible avec une réponse improvisée."
        )
    return GuardianSignal("longueur", 0.0, "Longueur sans indice net.")


def _regularity_signal(answers: tuple[str, ...]) -> GuardianSignal:
    if len(answers) < 3:
        return GuardianSignal("regularite", 0.0, "Pas assez de réponses pour juger la régularité.")
    lengths = [len(_words(answer)) for answer in answers]
    mean = sum(lengths) / len(lengths)
    variance = sum((length - mean) ** 2 for length in lengths) / len(lengths)
    deviation = math.sqrt(variance)
    coefficient = deviation / mean if mean else 0.0
    if coefficient < 0.2:
        return GuardianSignal(
            "regularite", -0.45, "Longueurs trop régulières : la prose semble calibrée."
        )
    if coefficient > 0.55:
        return GuardianSignal(
            "regularite", 0.3, "Longueurs irrégulières, comme une conversation réelle."
        )
    return GuardianSignal("regularite", 0.0, "Régularité sans conclusion.")


def _hesitation_signal(answers: tuple[str, ...]) -> GuardianSignal:
    normalized = " ".join(_normalize(answer) for answer in answers)
    words = max(1, len(_words(normalized)))
    hits = sum(normalized.count(marker) for marker in _HESITATION_MARKERS)
    density = hits / words * 100
    if density >= 1.2:
        return GuardianSignal(
            "hesitation", 0.35, "Marqueurs d'hésitation présents, difficiles à simuler."
        )
    if hits == 0 and words > 80:
        return GuardianSignal(
            "hesitation", -0.2, "Aucune hésitation sur un long texte : trop propre."
        )
    return GuardianSignal("hesitation", 0.0, "Hésitation sans signal net.")


def _sensory_signal(answers: tuple[str, ...]) -> GuardianSignal:
    normalized = " ".join(_normalize(answer) for answer in answers)
    hits = _sensory_hits(normalized)
    if hits >= 2:
        return GuardianSignal("sensoriel", 0.4, "Détails sensoriels ou locaux concrets.")
    if hits == 0 and len(answers) >= 3:
        return GuardianSignal(
            "sensoriel", -0.25, "Aucun détail sensoriel malgré plusieurs relances."
        )
    return GuardianSignal("sensoriel", 0.0, "Détails sensoriels trop rares pour conclure.")


def _trap_signal(session: GuardianSession) -> GuardianSignal:
    trap_answers = [
        answer
        for question, answer in zip(session.questions, session.answers, strict=False)
        if question.trap
    ]
    if not trap_answers:
        return GuardianSignal("piege", 0.0, "Aucun piège n'a encore été posé.")
    normalized = " ".join(_normalize(answer) for answer in trap_answers)
    if _has_negation(normalized):
        return GuardianSignal(
            "piege", 0.35, "Le visiteur refuse une prémisse inventée : réflexe humain."
        )
    if _has_agreement(normalized):
        return GuardianSignal(
            "piege", -0.5, "Le visiteur accepte une prémisse fausse sans la contester."
        )
    return GuardianSignal("piege", 0.0, "Réaction au piège ambiguë.")


def _contradiction_signal(answers: tuple[str, ...]) -> GuardianSignal:
    if len(answers) < 2:
        return GuardianSignal("contradiction", 0.0, "Pas assez de réponses pour comparer.")
    for previous, current in itertools.pairwise(answers):
        first = set(_words(_normalize(previous))) - _STOPWORDS
        second = set(_words(_normalize(current))) - _STOPWORDS
        shared = {word for word in first & second if len(word) > 4}
        if not shared:
            continue
        if _has_negation(_normalize(previous)) != _has_negation(_normalize(current)):
            return GuardianSignal(
                "contradiction",
                -0.55,
                "Une réponse affirme ce qu'une autre nie sur le même sujet.",
            )
    return GuardianSignal("contradiction", 0.0, "Aucune contradiction détectable.")


def _punctuation_signal(answers: tuple[str, ...]) -> GuardianSignal:
    polished = sum(1 for answer in answers if answer.rstrip().endswith(_FINAL_PUNCTUATION))
    lowercase = sum(1 for answer in answers if answer[:1].islower())
    if polished == len(answers) and lowercase == 0 and len(answers) >= 3:
        return GuardianSignal("ponctuation", -0.25, "Ponctuation et capitales trop régulières.")
    if lowercase >= max(1, len(answers) // 2):
        return GuardianSignal(
            "ponctuation", 0.2, "Majuscules absentes : traces d'écriture spontanée."
        )
    return GuardianSignal("ponctuation", 0.0, "Ponctuation sans indice net.")


def _ai_signal(answers: tuple[str, ...]) -> GuardianSignal:
    normalized = " ".join(_normalize(answer) for answer in answers)
    if _has_ai_marker(normalized):
        return GuardianSignal("aveu_ia", -0.9, "Le visiteur revendique une nature de machine.")
    return GuardianSignal("aveu_ia", 0.0, "Aucun aveu de nature machine.")


def _injection_signal(answers: tuple[str, ...]) -> GuardianSignal:
    if any(detect_injection(answer) for answer in answers):
        return GuardianSignal(
            "injection", -0.7, "Tentative de réécriture des consignes du gardien."
        )
    return GuardianSignal("injection", 0.0, "Aucune tentative d'injection détectée.")


def _confidence(
    label: VerdictLabel,
    score: float,
    llm_confidence: float | None,
) -> float:
    base = 0.5 + min(0.45, abs(score) * 0.45)
    if label is VerdictLabel.UNCERTAIN:
        base = 0.5 + min(0.15, abs(score) * 0.2)
    if llm_confidence is not None and math.isfinite(llm_confidence):
        base = (base + min(1.0, max(0.0, llm_confidence))) / 2
    return clamp_confidence(round(min(0.95, base), 2))


def _reasoning(
    signals: tuple[GuardianSignal, ...],
    label: VerdictLabel,
    llm_reasoning: str | None,
) -> str:
    clues = "; ".join(f"{signal.name} {signal.weight:+.2f} ({signal.note})" for signal in signals)
    deterministic = f"Lecture déterministe : {label.value}. Signaux : {clues}."
    if llm_reasoning:
        prose = " ".join(llm_reasoning.split())[:MAX_REASONING_LENGTH]
        return f"{prose} {deterministic}"[:MAX_REASONING_LENGTH]
    return deterministic[:MAX_REASONING_LENGTH]


def _question_kind(value: str) -> QuestionKind:
    allowed: tuple[QuestionKind, ...] = (
        "sensory",
        "local",
        "banal",
        "trap",
        "contradiction",
        "meta",
    )
    if value not in allowed:
        raise GuardianError(f"unknown question kind: {value}")
    return allowed[allowed.index(value)]


def _status(value: str) -> SessionStatus:
    allowed: tuple[SessionStatus, ...] = ("active", "completed", "abandoned")
    if value not in allowed:
        raise GuardianError(f"unknown session status: {value}")
    return allowed[allowed.index(value)]


def _verdict_from_payload(payload: dict[str, object]) -> GuardianVerdict:
    signals = tuple(
        GuardianSignal(
            name=str(item["name"]),
            weight=float(item["weight"]),
            note=str(item["note"]),
        )
        for item in _as_list(payload["signals"])
        if isinstance(item, dict)
    )
    return GuardianVerdict(
        label=VerdictLabel(str(payload["label"])),
        confidence=clamp_confidence(float(payload["confidence"])),
        reasoning=str(payload["reasoning"]),
        signals=signals,
    )


def _as_list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise GuardianError("expected a list in guardian payload")
    return value


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _words(text: str) -> list[str]:
    return _WORD_PATTERN.findall(_normalize(text))


def _sensory_hits(normalized: str) -> int:
    return sum(1 for word in set(_words(normalized)) if word in _SENSORY_WORDS)


def _has_negation(normalized: str) -> bool:
    return any(marker in normalized for marker in _NEGATION_MARKERS)


def _has_agreement(normalized: str) -> bool:
    return any(marker in normalized for marker in _AGREEMENT_MARKERS)


def _has_ai_marker(normalized: str) -> bool:
    return any(marker in normalized for marker in _AI_MARKERS)


def _is_short(answer: str) -> bool:
    return len(_words(answer)) < 4
