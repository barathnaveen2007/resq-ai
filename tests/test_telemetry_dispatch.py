import pytest

from agents.schemas import FrameMetadata
from ingest.telemetry import (
    parse_telemetry_file,
    register_telemetry_parser,
    supported_telemetry_extensions,
)


def test_dispatcher_routes_nmea_logs_through_standard_parser():
    record = parse_telemetry_file(
        "receiver.nmea",
        b"$GPGGA,120000,1306.1200,N,08014.5200,E,1,08,0.9,10.0,M,0.0,M,,",
        "flight.mp4",
    )[0]

    assert record.source_file == "flight.mp4"
    assert record.positioning_source == "NMEA 0183 (GGA)"
    assert ".nmea" in supported_telemetry_extensions()


def test_receiver_specific_parser_can_be_added_without_overriding_nmea():
    def custom_parser(raw, filename, media_file, reference_date):
        return [
            FrameMetadata(
                source_file=media_file,
                metadata_source="receiver-test",
                positioning_source=f"custom:{filename}",
            )
        ]

    register_telemetry_parser(".receiver-test", custom_parser)
    record = parse_telemetry_file(
        "log.receiver-test", b"receiver-owned bytes", "flight.mp4"
    )[0]

    assert record.positioning_source == "custom:log.receiver-test"
    with pytest.raises(ValueError, match="already registered"):
        register_telemetry_parser(".nmea", custom_parser)
