from fastapi import APIRouter

from app.controllers import gateway_controller as controller

router = APIRouter(prefix="/gateway", tags=["LLM gateway"])
router.get("/status")(controller.provider_status)
router.post("/preview")(controller.preview)
router.post("/route")(controller.route)
