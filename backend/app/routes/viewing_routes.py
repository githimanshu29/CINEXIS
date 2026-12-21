from fastapi import APIRouter

from app.controllers import viewing_controller as controller
from app.schemas.viewing_schema import Question, Status
from app.services.check_in import questions

router = APIRouter(tags=["Viewing check-ins"])


@router.get("/check-in/questions")
def preview_questions(status: Status) -> list[Question]:
    """Preview the optional questions without creating a database record."""
    return questions(status)


router.post("/viewings")(controller.create_viewing)
router.get("/viewings")(controller.list_viewings)
router.patch("/viewings/{viewing_id}")(controller.edit_viewing)
router.get("/viewings/{viewing_id}")(controller.get_viewing)
router.put("/viewings/{viewing_id}/answers/{question_id}")(controller.put_answer)
router.delete("/viewings/{viewing_id}/answers/{question_id}")(controller.delete_answer)
