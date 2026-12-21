from fastapi import APIRouter

from app.controllers import autonomy_controller as controller

router = APIRouter(tags=["Scheduled discovery"])
router.get("/autonomy")(controller.get)
router.put("/autonomy")(controller.put)
router.get("/autonomy/latest")(controller.latest)
router.post("/missions/{mission_id}/events")(controller.event)
router.get("/activity/daily")(controller.daily)
