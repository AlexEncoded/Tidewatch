"""HTTP validation for shared telemetry metadata."""

from datetime import datetime, timezone

import pytest
from pydantic import BaseModel, ValidationError

from app.adapters.http.schemas import telemetry
from app.adapters.http.schemas.telemetry import TemperatureReadingCreate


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


def test_temperature_schema_trims_optional_metadata_values():
    reading = TemperatureReadingCreate(
        temperature_celsius=18.5,
        device_id=" device-a ",
        sensor_id=" sensor-a ",
        firmware_version=" v1.2 ",
        measured_at=datetime(2026, 12, 17, 12, 30),
    )

    assert reading.device_id == "device-a"
    assert reading.sensor_id == "sensor-a"
    assert reading.firmware_version == "v1.2"
    assert reading.measured_at.tzinfo == timezone.utc
