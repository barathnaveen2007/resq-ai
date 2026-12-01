"""Extensible dispatch for receiver-independent telemetry input formats."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Callable

from agents.schemas import FrameMetadata
from ingest.metadata_parser import (
    parse_dji_srt,
    parse_metadata_csv,
    parse_metadata_json,
)
from ingest.nmea_parser import parse_nmea

TelemetryParser = Callable[
    [bytes, str, str, date | None], list[FrameMetadata]
]


def _json_parser(
    raw: bytes, _filename: str, _media_file: str, _reference_date: date | None
) -> list[FrameMetadata]:
    return parse_metadata_json(raw)


def _csv_parser(
    raw: bytes, _filename: str, _media_file: str, _reference_date: date | None
) -> list[FrameMetadata]:
    return parse_metadata_csv(raw)


def _srt_parser(
    raw: bytes, _filename: str, media_file: str, _reference_date: date | None
) -> list[FrameMetadata]:
    return parse_dji_srt(raw.decode("utf-8", errors="replace"), media_file)


def _nmea_parser(
    raw: bytes, _filename: str, media_file: str, reference_date: date | None
) -> list[FrameMetadata]:
    return parse_nmea(raw, media_file, reference_date=reference_date)


_PARSERS: dict[str, TelemetryParser] = {}


def register_telemetry_parser(extension: str, parser: TelemetryParser) -> None:
    """Register a receiver-specific parser without changing existing format handlers."""
    normalized = extension.strip().lower()
    if not normalized.startswith(".") or len(normalized) < 2:
        raise ValueError("Telemetry parser extension must include a leading dot.")
    if normalized in _PARSERS:
        raise ValueError(f"A telemetry parser is already registered for '{normalized}'.")
    _PARSERS[normalized] = parser


def supported_telemetry_extensions() -> tuple[str, ...]:
    """Return registered suffixes for the upload UI and import validation."""
    return tuple(sorted(_PARSERS))


for _extension, _parser in {
    ".json": _json_parser,
    ".csv": _csv_parser,
    ".srt": _srt_parser,
    ".nmea": _nmea_parser,
    ".log": _nmea_parser,
    ".txt": _nmea_parser,
}.items():
    register_telemetry_parser(_extension, _parser)


def parse_telemetry_file(
    filename: str,
    raw: bytes,
    media_file: str,
    reference_date: date | None = None,
) -> list[FrameMetadata]:
    """Parse a telemetry upload through its registered format adapter."""
    extension = Path(filename).suffix.lower()
    parser = _PARSERS.get(extension)
    if parser is None:
        raise ValueError(f"Unsupported telemetry format '{extension or filename}'.")
    return parser(raw, filename, media_file, reference_date)
