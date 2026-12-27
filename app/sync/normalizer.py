
from copy import deepcopy
from datetime import datetime, timezone

from pydantic import ValidationError

from app.models.whoop_models import (
    RECORD_MODELS,
    RecordType,
)
from app.sync.whoop_exceptions import WhoopResponseError


SCHEMA_VERSION = 1


def normalize_record(
    record_type: RecordType,
    payload: dict,
) -> dict:
    """Validate and normalize a WHOOP API record."""

    model_class = RECORD_MODELS.get(record_type)

    if model_class is None:
        raise ValueError("Unsupported WHOOP record type.")

    try:
        record = model_class.model_validate(payload)
    except ValidationError as exc:
        raise WhoopResponseError(
            f"Invalid {record_type} record."
        ) from exc

    data = record.model_dump(mode="python")

    identifier = (
        data["cycle_id"]
        if record_type == "recovery"
        else data["id"]
    )

    return {
        "_id": f"{data['user_id']}:{identifier}",
        "whoop_id": identifier,
        "user_id": data["user_id"],
        "record_type": record_type,
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
        "start": data.get("start"),
        "end": data.get("end"),
        "score_state": data["score_state"],
        "score": data["score"],
        "data": data,
        "raw": deepcopy(payload),
        "synced_at": datetime.now(timezone.utc),
        "schema_version": SCHEMA_VERSION,
    }
