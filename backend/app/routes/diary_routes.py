from fastapi import APIRouter

from app.controllers import diary_controller as controller

router = APIRouter(prefix="/missions", tags=["Prospective diary"])
router.get("/{mission_id}/diary")(controller.read)
router.put("/{mission_id}/diary/{tmdb_id}")(controller.replace)
