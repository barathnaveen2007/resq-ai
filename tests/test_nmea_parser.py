from datetime import date

import pytest

from ingest.nmea_parser import parse_nmea


def _sentence(body: str) -> str:
    checksum = 0
    for character in body:
        checksum ^= ord(character)
    return f"${body}*{checksum:02X}"


def test_nmea_extracts_fix_quality_accuracy_and_explicit_navic():
    gsa_fields = ["GNGSA", "A", "3", "01", "02"] + [""] * 10 + [
        "1.0",
        "0.7",
        "0.8",
        "6",
    ]
    log = "\r\n".join(
        [
            _sentence(",".join(gsa_fields)),
            _sentence("GIGSV,1,1,3,01,40,083,42,02,17,273,39,03,10,153,35"),
            _sentence("GNRMC,123519.00,A,4807.038,N,01131.000,E,0.0,0.0,230394,,,A"),
            _sentence("GNGGA,123519.00,4807.038,N,01131.000,E,4,12,0.7,545.4,M,46.9,M,,"),
            _sentence("GNGST,123519.00,0.1,0.2,0.3,45.0,0.4,0.5,0.6"),
        ]
    )

    record = parse_nmea(log, "receiver.nmea")[0]

    assert record.timestamp == "1994-03-23T12:35:19+00:00"
    assert record.lat == pytest.approx(48.1173)
    assert record.lon == pytest.approx(11.5166667)
    assert record.gnss_altitude_m == pytest.approx(545.4)
    assert record.altitude_reference == "MSL"
    assert record.gnss_fix_valid is True
    assert record.gnss_fix_quality == 4
    assert record.gnss_fix_type == "rtk_fixed"
    assert record.gnss_hdop == pytest.approx(0.7)
    assert record.gnss_satellites_used == 12
    assert record.gnss_satellites_in_view == 3
    assert record.gnss_constellations == ["NavIC"]
    assert record.gnss_horizontal_sigma_m == pytest.approx((0.4**2 + 0.5**2) ** 0.5)
    assert record.nmea_checksum_status == "verified"
    assert len(record.nmea_checksums) == 5


def test_generic_gn_talker_does_not_infer_navic_and_can_use_reference_date():
    log = _sentence("GNGGA,120000.00,1306.1200,N,08014.5200,E,1,08,0.9,10.0,M,0.0,M,,")

    record = parse_nmea(log, "receiver.nmea", reference_date=date(2026, 12, 1))[0]

    assert record.timestamp == "2026-12-01T12:00:00+00:00"
    assert record.gnss_constellations == []
    assert record.gnss_fix_valid is True
    assert record.nmea_checksum_status == "verified"


def test_invalid_fix_is_preserved_and_bad_checksum_is_reported():
    valid = _sentence("GPGGA,120000,1306.1200,N,08014.5200,E,0,00,99.9,10.0,M,0.0,M,,")
    invalid_checksum = "$GPGGA,120001,1306.1200,N,08014.5200,E,1,08,0.9,10.0,M,0.0,M,,*00"

    record = parse_nmea("\n".join([valid, invalid_checksum]))[0]

    assert record.gnss_fix_valid is False
    assert record.gnss_fix_quality == 0
    assert record.gnss_constellations == ["GPS"]
    assert any("invalid checksum" in warning for warning in record.warnings)
    assert record.nmea_checksum_status == "contains_invalid"
    assert len(record.nmea_checksums) == 1


def test_gns_combined_mode_and_simulation_quality_are_not_misclassified():
    gns = _sentence(
        "GNGNS,120000,1306.1200,N,08014.5200,E,AN,08,0.9,10.0,0.0,,"
    )
    simulated = _sentence(
        "GPGGA,120001,1306.1200,N,08014.5200,E,8,08,0.9,10.0,M,0.0,M,,"
    )

    records = parse_nmea("\n".join([gns, simulated]))

    assert records[0].gnss_fix_valid is True
    assert records[0].gnss_constellations == []
    assert records[1].gnss_fix_valid is False
    assert records[1].gnss_fix_type == "simulation"


def test_bad_sentence_checksum_without_valid_position_raises():
    with pytest.raises(ValueError, match="No valid NMEA position records"):
        parse_nmea("$GPGGA,120000,1306.1200,N,08014.5200,E,1,08,0.9,10.0,M,0.0,M,,*00")
