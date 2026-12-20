from fastapi import APIRouter

from app.controllers import profile_controller as controller

router = APIRouter(tags=["Personal memory"])
router.get("/profile")(controller.get_profile)
router.post("/profile/preview")(controller.preview_profile)
router.patch("/preferences/{dimension}")(controller.correct_preference)
router.delete("/preferences/{dimension}")(controller.forget_preference)
