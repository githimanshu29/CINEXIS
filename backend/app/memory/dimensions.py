"""Names are shared by check-in validation, memory extraction and explicit corrections."""

from app.schemas.profile_schema import Dimension

# Low to high. These describe levels of a feature, not goodness or badness.
DIMENSIONS = {
    Dimension.TENSION: (
        "How much psychological tension would you choose in a similar film?",
        ("gentle", "moderate", "intense"),
    ),
    Dimension.COMPLEXITY: (
        "How intricate would you like a similar story to be?",
        ("straightforward", "layered", "complex"),
    ),
    Dimension.PACING: (
        "Which pace would you choose for a similar film?",
        ("slow", "steady", "fast"),
    ),
    Dimension.EMOTION: (
        "How emotionally intense would you like a similar film to be?",
        ("restrained", "moderate", "intense"),
    ),
    Dimension.ENDING: (
        "How much should a similar ending leave open?",
        ("resolved", "partly_open", "open"),
    ),
}

# General aspects are useful prompts, but do not reveal a preferred level.
ASPECT_DIMENSIONS = {
    "tension": Dimension.TENSION,
    "pacing": Dimension.PACING,
    "emotion": Dimension.EMOTION,
    "ending": Dimension.ENDING,
}
