from fastapi import APIRouter

from app.controllers import prediction_controller as controller

router = APIRouter(tags=["Taste scoring"])
router.post("/shortlists/preview")(controller.preview_shortlist)
router.post("/shortlists")(controller.shortlist)
router.put("/predictions/{tmdb_id}")(controller.freeze_prediction)
router.get("/predictions/{tmdb_id}")(controller.get_prediction)
router.post("/evaluations/audience/preview")(controller.preview_audience)
router.get("/evaluations/audience")(controller.audience)
router.post("/evaluations/ridge/preview")(controller.preview_ridge)
router.get("/evaluations/ridge")(controller.ridge)
