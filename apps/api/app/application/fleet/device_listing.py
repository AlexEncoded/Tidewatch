"""Application service for listing devices assigned to a buoy."""

from collections.abc import Sequence

from ...domain.shared.device import DeviceSnapshot
from .device_ports import DeviceHealthReader, DeviceListingReader


def list_devices_for_buoy(
    reader: DeviceListingReader, buoy_id: str
) -> Sequence[DeviceSnapshot] | None:
    """Return device snapshots, or ``None`` when the buoy does not exist."""
    if not reader.buoy_exists(buoy_id):
        return None
    return reader.list_device_snapshots(buoy_id)
