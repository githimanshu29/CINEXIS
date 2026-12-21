"""Print a reproducible offline evaluation without touching the private ledger."""

import json

from app.evaluation.development import development
from app.intelligence.ridge import experiment
from app.schemas.ridge_schema import RidgePreview, sample_rows


def main():
    preview = RidgePreview(rows=sample_rows())
    ratings = experiment(preview.rows, prospective=False)
    print(
        json.dumps(
            {
                "source": "synthetic",
                "snapshot": "cinema-1",
                "ratings": ratings.model_dump(mode="json"),
                "development": development(),
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
