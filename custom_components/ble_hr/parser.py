"""Bluetooth GATT Heart Rate Measurement (0x2A37) parser."""
from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class HRSample:
    """Parsed heart rate sample from a Heart Rate Measurement payload."""

    bpm: int
    contact_detected: bool | None  # None when the sensor reports no contact info


def parse_heart_rate(data: bytes | bytearray) -> HRSample | None:
    """Extract heart rate from a Heart Rate Measurement (0x2A37) payload.

    Flags byte layout:
      bit 0    - heart rate value is uint16 (otherwise uint8)
      bits 1-2 - sensor contact: bit 1 = feature supported, bit 2 = detected
      bit 3    - energy expended field present (skipped)
      bit 4    - RR interval field(s) present (skipped)
    """
    if not data or len(data) < 2:
        return None
    flags = data[0]
    if flags & 0x01:  # uint16 heart rate
        if len(data) < 3:
            return None
        bpm = struct.unpack_from("<H", data, 1)[0]
    else:  # uint8 heart rate
        bpm = data[1]
    if bpm == 0:  # 0 means "no reading" on most broadcasters
        return None
    contact: bool | None = None
    if flags & 0x02:  # contact feature supported
        contact = bool(flags & 0x04)
    return HRSample(bpm=bpm, contact_detected=contact)
