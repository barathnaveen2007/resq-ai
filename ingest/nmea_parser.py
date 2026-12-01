"""NMEA 0183 GNSS log parser with explicit constellation and fix provenance."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Any

from agents.schemas import FrameMetadata

_TALKER_CONSTELLATION = {
    "GP": "GPS",
    "GL": "GLONASS",
    "GA": "Galileo",
    "GB": "BeiDou",
    "BD": "BeiDou",
    "GQ": "QZSS",
    "GI": "NavIC",
}
_GSA_SYSTEM_ID = {
    "1": "GPS",
    "2": "GLONASS",
    "3": "Galileo",
    "4": "BeiDou",
    "5": "QZSS",
    "6": "NavIC",
}
_GGA_QUALITY = {
    0: "invalid",
    1: "autonomous",
    2: "differential",
    3: "precise",
    4: "rtk_fixed",
    5: "rtk_float",
    6: "estimated",
    7: "manual",
    8: "simulation",
    9: "waas",
}
_VALID_GGA_QUALITIES = {1, 2, 3, 4, 5, 9}
_VALID_GNS_MODES = {"A", "D", "F", "P", "R"}


def _nmea_coordinate(value: str, hemisphere: str, degree_digits: int) -> float | None:
    if not value or hemisphere not in ({"N", "S"} if degree_digits == 2 else {"E", "W"}):
        return None
    try:
        degrees = int(value[:degree_digits])
        minutes = float(value[degree_digits:])
        if not 0 <= minutes < 60:
            return None
        coordinate = degrees + minutes / 60.0
        limit = 90 if degree_digits == 2 else 180
        if coordinate > limit:
            return None
        return -coordinate if hemisphere in {"S", "W"} else coordinate
    except (ValueError, TypeError):
        return None


def _parse_utc_time(value: str) -> time | None:
    match = re.fullmatch(r"(\d{2})(\d{2})(\d{2})(?:\.(\d+))?", value)
    if not match:
        return None
    hour, minute, second = (int(match.group(i)) for i in (1, 2, 3))
    fraction = match.group(4) or ""
    microsecond = int((fraction + "000000")[:6])
    try:
        return time(hour, minute, second, microsecond, tzinfo=timezone.utc)
    except ValueError:
        return None


def _parse_nmea_date(value: str) -> date | None:
    if not re.fullmatch(r"\d{6}", value):
        return None
    day, month, short_year = int(value[:2]), int(value[2:4]), int(value[4:6])
    year = 1900 + short_year if short_year >= 80 else 2000 + short_year
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _valid_sentence(line: str, line_number: int) -> tuple[str, str | None]:
    if not line.startswith("$"):
        raise ValueError(f"NMEA line {line_number} does not start with '$'.")
    body = line[1:]
    if "*" not in body:
        return body, None
    body, supplied = body.rsplit("*", 1)
    supplied = supplied[:2]
    if not re.fullmatch(r"[0-9A-Fa-f]{2}", supplied):
        raise ValueError(f"NMEA line {line_number} has an invalid checksum field.")
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    if checksum != int(supplied, 16):
        raise ValueError(f"NMEA line {line_number} checksum mismatch.")
    return body, supplied


def parse_nmea(
    raw: bytes | str,
    source_file: str = "receiver.nmea",
    reference_date: date | None = None,
) -> list[FrameMetadata]:
    """Parse NMEA RMC/GGA/GNS/GSA/GSV/GST records into timestamped GNSS epochs.

    A generic ``GN`` talker is deliberately not treated as evidence of NavIC.
    """
    text = raw.decode("ascii", errors="replace") if isinstance(raw, bytes) else raw
    epochs: dict[tuple[date | None, str], dict[str, Any]] = {}
    ordered_keys: list[tuple[date | None, str]] = []
    current_date: date | None = reference_date
    last_time_seconds: int | None = None
    latest_key: tuple[date | None, str] | None = None
    invalid_checksum_lines: list[int] = []
    pending_auxiliary: list[tuple[str, str, list[str], str | None]] = []

    def get_epoch(time_text: str, epoch_date: date | None = None) -> dict[str, Any] | None:
        nonlocal current_date, last_time_seconds
        parsed_time = _parse_utc_time(time_text)
        if parsed_time is None:
            return None
        seconds = parsed_time.hour * 3600 + parsed_time.minute * 60 + parsed_time.second
        if (
            epoch_date is None
            and current_date is not None
            and last_time_seconds is not None
            and seconds < last_time_seconds - 12 * 60 * 60
        ):
            current_date += timedelta(days=1)
        if epoch_date is None:
            last_time_seconds = seconds
        time_key = parsed_time.strftime("%H%M%S")
        key_date = epoch_date if epoch_date is not None else current_date
        key = (key_date, time_key)
        if key not in epochs and key_date is not None:
            undated = (None, time_key)
            if undated in epochs:
                epochs[key] = epochs.pop(undated)
                ordered_keys[ordered_keys.index(undated)] = key
        if key not in epochs:
            epochs[key] = {
                "time": parsed_time,
                "constellations": set(),
                "satellites_in_view": {},
                "warnings": [],
                "sources": set(),
                "nmea_checksums": [],
                "checksums_missing": 0,
            }
            ordered_keys.append(key)
        return epochs[key]

    def record_fix(state: dict[str, Any], is_valid: bool) -> None:
        previous = state.get("fix_valid")
        state["fix_valid"] = is_valid if previous is None else previous and is_valid

    def record_checksum(state: dict[str, Any], supplied: str | None) -> None:
        if supplied is None:
            state["checksums_missing"] += 1
        else:
            state["nmea_checksums"].append(supplied)

    def apply_auxiliary(
        state: dict[str, Any],
        sentence_type: str,
        talker: str,
        fields: list[str],
        supplied_checksum: str | None,
    ) -> None:
        if sentence_type == "GSA":
            state["sources"].add("GSA")
            record_checksum(state, supplied_checksum)
            state["fix_type"] = state.get("fix_type") or f"dimension_{fields[2]}"
            if fields[15]:
                state["pdop"] = float(fields[15])
            if fields[16]:
                state["hdop"] = float(fields[16])
            if fields[17]:
                state["vdop"] = float(fields[17])
            system_id = fields[18] if len(fields) > 18 else ""
            constellation = _GSA_SYSTEM_ID.get(system_id)
            if constellation:
                state["constellations"].add(constellation)
            elif talker in _TALKER_CONSTELLATION:
                state["constellations"].add(_TALKER_CONSTELLATION[talker])
            used = sum(bool(satellite_id) for satellite_id in fields[3:15])
            state["satellites_used"] = max(state.get("satellites_used", 0), used)
        elif sentence_type == "GSV":
            state["sources"].add("GSV")
            record_checksum(state, supplied_checksum)
            if fields[3].isdigit():
                state["satellites_in_view"][talker] = int(fields[3])
            if talker in _TALKER_CONSTELLATION:
                state["constellations"].add(_TALKER_CONSTELLATION[talker])

    def apply_pending(state: dict[str, Any]) -> None:
        for sentence_type, talker, fields, supplied_checksum in pending_auxiliary:
            apply_auxiliary(
                state, sentence_type, talker, fields, supplied_checksum
            )
        pending_auxiliary.clear()

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            body, supplied_checksum = _valid_sentence(line, line_number)
        except ValueError as exc:
            if "checksum mismatch" in str(exc):
                invalid_checksum_lines.append(line_number)
                continue
            raise

        fields = body.split(",")
        identifier = fields[0]
        if len(identifier) < 5 or identifier[0] != "G":
            continue
        talker, sentence_type = identifier[:2], identifier[-3:]
        talker_constellation = _TALKER_CONSTELLATION.get(talker)
        state: dict[str, Any] | None = None

        if sentence_type == "RMC" and len(fields) >= 10:
            parsed_date = _parse_nmea_date(fields[9])
            if parsed_date is not None:
                current_date = parsed_date
            state = get_epoch(fields[1], parsed_date)
            if state is None:
                continue
            apply_pending(state)
            state["sources"].add("RMC")
            record_checksum(state, supplied_checksum)
            state["positioning_source"] = "NMEA 0183"
            state["timestamp"] = (
                datetime.combine(parsed_date, state["time"].replace(tzinfo=None), tzinfo=timezone.utc).isoformat()
                if parsed_date is not None
                else None
            )
            status_valid = fields[2].upper() == "A"
            record_fix(state, status_valid)
            lat = _nmea_coordinate(fields[3], fields[4].upper(), 2)
            lon = _nmea_coordinate(fields[5], fields[6].upper(), 3)
            if lat is not None and lon is not None:
                state["lat"], state["lon"] = lat, lon
            state["fix_type"] = "active" if status_valid else "invalid"
            if talker_constellation:
                state["constellations"].add(talker_constellation)
            latest_key = next(
                (key for key, value in epochs.items() if value is state), None
            )

        elif sentence_type == "GGA" and len(fields) >= 12:
            state = get_epoch(fields[1])
            if state is None:
                continue
            apply_pending(state)
            state["sources"].add("GGA")
            record_checksum(state, supplied_checksum)
            state["positioning_source"] = "NMEA 0183"
            quality = int(fields[6]) if fields[6].isdigit() else None
            if quality is not None:
                state["fix_quality"] = quality
                state["fix_type"] = _GGA_QUALITY.get(quality, f"quality_{quality}")
                record_fix(state, quality in _VALID_GGA_QUALITIES)
            lat = _nmea_coordinate(fields[2], fields[3].upper(), 2)
            lon = _nmea_coordinate(fields[4], fields[5].upper(), 3)
            if lat is not None and lon is not None:
                state["lat"], state["lon"] = lat, lon
            if fields[7].isdigit():
                state["satellites_used"] = int(fields[7])
            if fields[8]:
                state["hdop"] = float(fields[8])
            if fields[9] and fields[10].upper() == "M":
                state["gnss_altitude_m"] = float(fields[9])
                state["altitude_reference"] = "MSL"
            if talker_constellation:
                state["constellations"].add(talker_constellation)
            latest_key = next(
                (key for key, value in epochs.items() if value is state), None
            )

        elif sentence_type == "GNS" and len(fields) >= 10:
            state = get_epoch(fields[1])
            if state is None:
                continue
            apply_pending(state)
            state["sources"].add("GNS")
            record_checksum(state, supplied_checksum)
            state["positioning_source"] = "NMEA 0183"
            modes = fields[6].upper()
            is_valid = any(mode in _VALID_GNS_MODES for mode in modes)
            record_fix(state, is_valid)
            state["fix_type"] = f"mode_{modes}" if modes else None
            lat = _nmea_coordinate(fields[2], fields[3].upper(), 2)
            lon = _nmea_coordinate(fields[4], fields[5].upper(), 3)
            if lat is not None and lon is not None:
                state["lat"], state["lon"] = lat, lon
            if fields[7].isdigit():
                state["satellites_used"] = int(fields[7])
            if fields[8]:
                state["hdop"] = float(fields[8])
            if fields[9]:
                state["gnss_altitude_m"] = float(fields[9])
                state["altitude_reference"] = "MSL"
            if talker_constellation:
                state["constellations"].add(talker_constellation)
            latest_key = next(
                (key for key, value in epochs.items() if value is state), None
            )

        elif sentence_type == "GSA" and len(fields) >= 18:
            state = epochs.get(latest_key) if latest_key is not None else None
            if state is None:
                pending_auxiliary.append(
                    ("GSA", talker, fields, supplied_checksum)
                )
            else:
                apply_auxiliary(state, "GSA", talker, fields, supplied_checksum)

        elif sentence_type == "GSV" and len(fields) >= 4:
            state = epochs.get(latest_key) if latest_key is not None else None
            if state is None:
                pending_auxiliary.append(
                    ("GSV", talker, fields, supplied_checksum)
                )
            else:
                apply_auxiliary(state, "GSV", talker, fields, supplied_checksum)

        elif sentence_type == "GST" and len(fields) >= 9:
            state = get_epoch(fields[1])
            if state is None:
                continue
            apply_pending(state)
            state["sources"].add("GST")
            record_checksum(state, supplied_checksum)
            for field_index, output_key in (
                (6, "latitude_sigma_m"),
                (7, "longitude_sigma_m"),
                (8, "altitude_sigma_m"),
            ):
                if fields[field_index]:
                    state[output_key] = float(fields[field_index])
            if talker_constellation:
                state["constellations"].add(talker_constellation)
            latest_key = next(
                (key for key, value in epochs.items() if value is state), None
            )

    records: list[FrameMetadata] = []
    for key in ordered_keys:
        state = epochs[key]
        if state.get("lat") is None or state.get("lon") is None:
            continue
        source_sentences = sorted(state["sources"])
        warnings = list(state["warnings"])
        if invalid_checksum_lines:
            warnings.append(
                f"Ignored NMEA sentence(s) with invalid checksum on line(s): "
                f"{', '.join(map(str, invalid_checksum_lines))}."
            )
        checksum_status = (
            "contains_invalid"
            if invalid_checksum_lines
            else "mixed"
            if state["nmea_checksums"] and state["checksums_missing"]
            else "verified"
            if state["nmea_checksums"]
            else "not_present"
        )
        lat_sigma = state.get("latitude_sigma_m")
        lon_sigma = state.get("longitude_sigma_m")
        records.append(
            FrameMetadata(
                source_file=source_file,
                frame_index=0,
                timestamp=state.get("timestamp")
                or (
                    datetime.combine(key[0], state["time"].replace(tzinfo=None), tzinfo=timezone.utc).isoformat()
                    if key[0] is not None
                    else None
                ),
                lat=state["lat"],
                lon=state["lon"],
                gnss_altitude_m=state.get("gnss_altitude_m"),
                altitude_reference=state.get("altitude_reference", "unknown"),
                gnss_hdop=state.get("hdop"),
                gnss_pdop=state.get("pdop"),
                gnss_vdop=state.get("vdop"),
                gnss_constellations=sorted(state["constellations"]),
                gnss_fix_valid=state.get("fix_valid"),
                gnss_fix_quality=state.get("fix_quality"),
                gnss_fix_type=state.get("fix_type"),
                gnss_satellites_used=state.get("satellites_used"),
                gnss_satellites_in_view=max(state["satellites_in_view"].values(), default=None),
                gnss_latitude_sigma_m=lat_sigma,
                gnss_longitude_sigma_m=lon_sigma,
                gnss_altitude_sigma_m=state.get("altitude_sigma_m"),
                gnss_horizontal_sigma_m=(
                    (lat_sigma**2 + lon_sigma**2) ** 0.5
                    if lat_sigma is not None and lon_sigma is not None
                    else None
                ),
                nmea_checksums=state["nmea_checksums"],
                nmea_checksum_status=checksum_status,
                positioning_source=f"NMEA 0183 ({', '.join(source_sentences)})",
                metadata_source="nmea",
                warnings=warnings,
            )
        )

    if not records:
        raise ValueError(
            "No valid NMEA position records found. Expected RMC, GGA, or GNS "
            "sentences containing latitude and longitude."
        )
    return records
