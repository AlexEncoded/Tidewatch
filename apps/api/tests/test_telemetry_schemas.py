"""HTTP validation for shared telemetry metadata."""

import pytest
from pydantic import BaseModel, ValidationError

from app.adapters.http.schemas import telemetry


SENSOR_READING_SCHEMAS = tuple(
    model
    for name, model in vars(telemetry).items()
    if name.endswith("ReadingCreate")
    and isinstance(model, type)
    and issubclass(model, BaseModel)
)


@pytest.mark.parametrize("schema", SENSOR_READING_SCHEMAS, ids=lambda model: model.__name__)
@pytest.mark.parametrize("field", ["device_id", "sensor_id", "firmware_version"])
def test_sensor_reading_schemas_reject_blank_optional_identifiers(schema, field):
    with pytest.raises(ValidationError) as error:
        schema(**{field: "   "})

    assert any(issue["loc"] == (field,) for issue in error.value.errors())
