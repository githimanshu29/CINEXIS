"""Question selection is local, so recording feedback never requires an LLM."""

from app.memory.dimensions import ASPECT_DIMENSIONS, DIMENSIONS
from app.schemas.profile_schema import Dimension
from app.schemas.viewing_schema import AnswerInput, Question, Status

ASPECTS = (
    "story",
    "characters",
    "acting",
    "pacing",
    "tension",
    "ideas",
    "visuals",
    "emotion",
    "dialogue",
    "music",
    "cinematography",
    "theme",
    "other",
    "nothing",
)
FEELINGS = ("gripped", "curious", "moved", "confused", "bored", "uncomfortable", "other")


def questions(status: Status) -> list[Question]:
    result = [
        Question(
            id="reaction",
            prompt="How did it feel overall?",
            options=("loved", "liked", "mixed", "disliked", "unsure"),
        ),
    ]
    if status == "stopped":
        result.append(
            Question(
                id="stopped_reason",
                accepts_scene=True,
                prompt="What made you stop?",
                options=(
                    "interrupted",
                    "too_slow",
                    "too_intense",
                    "lost_interest",
                    "technical",
                    "other",
                ),
            )
        )
    aspects = ASPECTS + ("ending",) if status == "finished" else ASPECTS
    result.extend(
        [
            Question(id="liked", prompt="What worked for you?", options=aspects, multiple=True),
            Question(
                id="disliked", prompt="What didn't work for you?", options=aspects, multiple=True
            ),
            Question(
                id="opening",
                accepts_scene=True,
                prompt="How did the opening feel?",
                options=FEELINGS,
                multiple=True,
                ask_impact=True,
            ),
        ]
    )
    result.extend(
        [
            Question(
                id="admiration",
                prompt="How much did you admire the filmmaking?",
                options=("a_lot", "somewhat", "not_much", "unsure"),
            ),
            Question(
                id="viewing_context",
                prompt="Did anything outside the film affect this viewing?",
                options=("tired", "distracted", "with_others", "wrong_mood", "none", "skip"),
                multiple=True,
            ),
            Question(
                id="moment",
                prompt="How did a moment you choose feel?",
                options=FEELINGS,
                multiple=True,
                ask_impact=True,
                accepts_scene=True,
            ),
        ]
    )
    if status == "finished":
        for segment in ("first_half", "turning_point", "climax"):
            result.append(
                Question(
                    id=segment,
                    prompt=f"How did the {segment.replace('_', ' ')} feel?",
                    options=FEELINGS,
                    multiple=True,
                    ask_impact=True,
                    accepts_scene=True,
                )
            )
        result.extend(
            [
                Question(
                    id="midpoint",
                    accepts_scene=True,
                    prompt="How did you feel halfway through?",
                    options=FEELINGS,
                    multiple=True,
                    ask_impact=True,
                ),
                Question(
                    id="ending",
                    accepts_scene=True,
                    prompt="How did the ending feel?",
                    options=(
                        "satisfying",
                        "predictable",
                        "surprising",
                        "rushed",
                        "ambiguous",
                        "confusing",
                        "powerful",
                        "unsatisfying",
                        "other",
                    ),
                    multiple=True,
                    ask_impact=True,
                ),
                Question(
                    id="rewatch", prompt="Would you watch it again?", options=("yes", "maybe", "no")
                ),
            ]
        )
    for dim, (prompt, choices) in DIMENSIONS.items():
        if dim == Dimension.ENDING and status != "finished":
            continue
        result.append(Question(id=dim.value, prompt=prompt, options=(*choices, "depends")))
    return result


def suggest_question(
    status: Status,
    answered: dict[str, list[str]],
    preference_status: dict[Dimension, str] | None = None,
) -> str | None:
    """Keep the default path short. Other eligible questions stay open for voluntary detail."""
    if len(answered) >= 3 or "stopped_reason" in answered:
        return None
    if status == "stopped":
        return "stopped_reason"
    if "reaction" not in answered:
        return "reaction"
    reaction = answered["reaction"][0]
    if reaction == "unsure":
        return None
    aspects = answered.get("liked", []) + answered.get("disliked", [])
    if status == "finished" and "ending" in aspects and "ending" not in answered:
        return "ending"

    # Ask only about dimensions the viewer raised. Keep ties in template order.
    if status == "finished" and answered.get("ending") == ["ambiguous"]:
        aspects.append("ending")
    priority = {"conflicted": 0, "unknown": 1, "provisional": 2}
    candidates = []
    for aspect in aspects:
        dim = ASPECT_DIMENSIONS.get(aspect)
        if dim is None or dim in answered or (dim == Dimension.ENDING and status != "finished"):
            continue
        uncertainty = (preference_status or {}).get(dim, "unknown")
        if uncertainty in priority:
            candidates.append((priority[uncertainty], dim.value))
    if candidates:
        return min(candidates, key=lambda item: item[0])[1]
    if reaction == "mixed":
        return next((q for q in ("liked", "disliked") if q not in answered), None)
    target = "liked" if reaction in {"liked", "loved"} else "disliked"
    return target if target not in answered else None


class InvalidAnswer(ValueError):
    pass


def validate_answer(status: Status, question_id: str, answer: AnswerInput) -> AnswerInput:
    question = next((q for q in questions(status) if q.id == question_id), None)
    if question is None:
        raise InvalidAnswer("Question is not available for this viewing")
    choices = set(answer.choices)
    if len(choices) != len(answer.choices) or not choices.issubset(question.options):
        raise InvalidAnswer("Use distinct options from the question")
    if not question.multiple and len(choices) != 1:
        raise InvalidAnswer("Choose a single option")
    if answer.impact is not None and not question.ask_impact:
        raise InvalidAnswer("Impact is only available for a specific point in the film")
    if (answer.minute is not None or answer.scene_cue is not None) and not question.accepts_scene:
        raise InvalidAnswer("A scene cue or minute requires a moment or interruption")
    if choices & {"nothing", "none", "skip"} and len(choices) > 1:
        raise InvalidAnswer("Choose this option on its own")
    # Selection order has no meaning. Reordered retries should not create a revision.
    return answer.model_copy(update={"choices": [v for v in question.options if v in choices]})
