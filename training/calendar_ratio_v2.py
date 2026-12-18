"""Offline-only TBRATIO2 reader, isolated from the legacy TBRATIO1 model ABI.

This validates the binary *structure*, not calendar provenance, broker identity,
market-history completeness or permission to train/trade. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
import struct
from typing import BinaryIO

MAGIC = b"TBRATIO2"
SCHEMA = "TBRATIO2-CALENDAR-RAW-V1"
FRAME_MINUTES = (1, 5, 15, 30, 60, 240)
FRAMES = 6
FRAME_WIDTH = 55
TRAILING_WIDTH = 1902
BASE_BYTES = 48 + FRAMES * (8 + FRAME_WIDTH * 8) + TRAILING_WIDTH * 8
PACKET_BYTES = BASE_BYTES + 160
SIGN_ZERO = 1 << 63


class CalendarRatioError(ValueError):
    """Invalid, truncated, noncanonical or unsupported calendar-ratio packet."""


@dataclass(frozen=True)
class RatioFrame:
    mask: int
    values: tuple[float, ...]

    @property
    def validity(self) -> tuple[int, ...]:
        return tuple((self.mask >> i) & 1 for i in range(FRAME_WIDTH))


@dataclass(frozen=True)
class CalendarRatioPacket:
    origin: int
    frames: tuple[RatioFrame, ...]
    trailing: tuple[float, ...]
    calendar_id: int
    dependency_start: int
    run_minutes: int
    closures: int
    resets: int
    reopened: int
    closed_minutes: int
    closure_jump_bps: float
    counts: tuple[int, ...]
    elapsed: tuple[int, ...]

    def training_input(self) -> dict:
        """Explicit versioned RAW input; do not feed to unqualified V1 weights."""
        return {
            "schema": SCHEMA,
            "origin": self.origin,
            "snapshot": tuple(v for f in self.frames for v in f.values),
            "validity": tuple(bit for f in self.frames for bit in f.validity),
            "trailing": self.trailing,
            "calendar": {
                "calendar_id": self.calendar_id,
                "dependency_start": self.dependency_start,
                "run_minutes": self.run_minutes,
                "closures": self.closures,
                "resets": self.resets,
                "reopened": self.reopened,
                "closed_minutes": self.closed_minutes,
                "closure_jump_bps": self.closure_jump_bps,
                "counts": self.counts,
                "elapsed": self.elapsed,
            },
        }


def _u64(data: bytes, offset: int) -> int:
    return struct.unpack_from("<Q", data, offset)[0]


def _canonical_double(data: bytes, offset: int) -> float:
    if _u64(data, offset) == SIGN_ZERO:
        raise CalendarRatioError("noncanonical negative zero")
    v = struct.unpack_from("<d", data, offset)[0]
    if not math.isfinite(v):
        raise CalendarRatioError("nonfinite binary64")
    return v


def parse_packet(data: bytes) -> CalendarRatioPacket:
    """Mirror native tb_cal_unpack + tb_ratio_unpack structural constraints."""
    if len(data) != PACKET_BYTES:
        raise CalendarRatioError(f"packet size {len(data)} != {PACKET_BYTES}")
    if data[:8] != MAGIC:
        raise CalendarRatioError("invalid or legacy packet magic")
    origin, version, frames, width, trailing = struct.unpack_from("<5Q", data, 8)
    if (version, frames, width, trailing) != (2, FRAMES, FRAME_WIDTH, TRAILING_WIDTH):
        raise CalendarRatioError("unsupported packet ABI")
    if origin == 0:
        raise CalendarRatioError("zero origin")

    offset = 48
    parsed_frames = []
    for frame_index, step in enumerate(FRAME_MINUTES):
        mask = _u64(data, offset)
        offset += 8
        if mask >> FRAME_WIDTH or not mask & 1:
            raise CalendarRatioError(f"frame {frame_index}: invalid age/upper mask")
        values = []
        for i in range(FRAME_WIDTH):
            v = _canonical_double(data, offset)
            offset += 8
            if not (mask >> i) & 1 and v != 0:
                raise CalendarRatioError(f"frame {frame_index}: nonzero masked field {i}")
            values.append(v)
        if values[0] != (origin % step) / step:
            raise CalendarRatioError(f"frame {frame_index}: origin age mismatch")
        parsed_frames.append(RatioFrame(mask, tuple(values)))

    values = []
    for i in range(TRAILING_WIDTH):
        v = _canonical_double(data, offset)
        offset += 8
        if i % 6 >= 2 and v < 0:
            raise CalendarRatioError(f"trailing {i}: negative nonnegative feature")
        values.append(v)
    if offset != BASE_BYTES:
        raise CalendarRatioError("invalid base byte alignment")
    words = struct.unpack_from("<20Q", data, offset)
    calendar_id, dep, run, closures, resets, reopened, closed = words[:7]
    jump = _canonical_double(data, offset + 56)
    counts = tuple(words[8:14])
    elapsed = tuple(words[14:20])

    if not calendar_id or dep >= origin or not 241 <= run <= origin - dep:
        raise CalendarRatioError("invalid calendar identity/dependency/run")
    if reopened:
        if not (closures and closed and dep < reopened <= origin and
                closed < reopened - dep and run == origin - reopened + 1):
            raise CalendarRatioError("inconsistent reopened session")
    elif closed or jump != 0 or run != origin - dep:
        raise CalendarRatioError("inconsistent uninterrupted session")

    for f, step in enumerate(FRAME_MINUTES):
        at = (origin // step) * step
        if (at <= dep or counts[f] < 50 or counts[f] > (at - dep) // step or
                elapsed[f] < step or elapsed[f] % step != 0 or
                elapsed[f] > at - dep - step):
            raise CalendarRatioError(f"frame {f}: invalid count/elapsed")
    if counts[0] < run or elapsed[0] != 1:
        raise CalendarRatioError("invalid M1 continuity")

    return CalendarRatioPacket(origin, tuple(parsed_frames), tuple(values),
                               calendar_id, dep, run, closures, resets,
                               reopened, closed, jump, counts, elapsed)


def audit_stream(handle: BinaryIO) -> dict:
    """Validate complete file and temporal progression, without inferring provenance."""
    digest = hashlib.sha256()
    count = 0
    prev: CalendarRatioPacket | None = None
    first = last = calendar = None
    while True:
        packet_bytes = handle.read(PACKET_BYTES)
        if not packet_bytes:
            break
        digest.update(packet_bytes)
        p = parse_packet(packet_bytes)
        if prev is not None:
            if (p.calendar_id != prev.calendar_id or p.origin <= prev.origin or
                    p.dependency_start < prev.dependency_start or
                    p.resets < prev.resets or p.closures < prev.closures):
                raise CalendarRatioError("non-monotone stream or changed calendar identity")
            if p.resets == prev.resets:
                if p.dependency_start != prev.dependency_start:
                    raise CalendarRatioError("dependency changed without a recorded reset")
                if any(now < before for now, before in zip(p.counts, prev.counts)):
                    raise CalendarRatioError("frame counts decreased without a recorded reset")
                if p.closures == prev.closures and p.reopened != prev.reopened:
                    raise CalendarRatioError("reopen state changed without closure or reset")
            elif p.dependency_start < prev.origin:
                raise CalendarRatioError("reset dependency does not follow the prior origin")
            if p.closures > prev.closures:
                if p.resets == prev.resets and p.reopened <= prev.origin:
                    raise CalendarRatioError("closure was not observed after the prior packet")
                if p.reopened and p.reopened <= prev.origin:
                    raise CalendarRatioError("closure reopen time did not follow the prior packet")
        if first is None:
            first = p.origin
            calendar = p.calendar_id
        last = p.origin
        count += 1
        prev = p
    if not count:
        raise CalendarRatioError("empty stream")
    return {"schema": SCHEMA, "packets": count, "first_origin": first,
            "last_origin": last, "calendar_id": calendar,
            "sha256": digest.hexdigest(),
            "provenance": "STRUCTURAL_ONLY_NOT_AUTHENTICATED"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Raw concatenated TBRATIO2 packet stream")
    args = parser.parse_args(argv)
    try:
        with args.file.open("rb") as f:
            result = audit_stream(f)
    except (OSError, CalendarRatioError) as err:
        print(json.dumps({"status": "FAIL", "error": str(err)}))
        return 1
    print(json.dumps({"status": "PASS", **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
