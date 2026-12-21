from fastapi import APIRouter

from app.controllers import mission_controller as controller

router = APIRouter(prefix="/missions", tags=["Manual discovery"])
router.post("/preview")(controller.preview)
router.post("")(controller.create)
router.get("/{mission_id}")(controller.get)
router.post("/{mission_id}/resume")(controller.resume)
router.post("/{mission_id}/cancel")(controller.cancel)
