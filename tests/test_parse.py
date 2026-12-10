import json

import pytest

from netdeck.modules.ping.parse import ParseError, expand_address, parse


def rows_by_line(result):
    return {r.line: r for r in result.rows}


def test_paste_lines_with_names_ports_ranges_and_problems():
    text = "\n".join(
        [
            "192.0.2.2 SW-2OG-01",
            "192.0.2.41 Drucker Empfang",
            "192.0.2.57 Zeiterfassung Eingang 4370",
            "192.0.2.80-90 AP-2OG-",
            "nas.example.com NAS Archiv 443",
            "192.0.2.112 Kamera Treppenhaus 70000",
            "192.0.2.41 Drucker",
            "",
            "# comment",
        ]
    )
    result = parse("paste", text)
    rows = rows_by_line(result)
    assert rows[1].status == "ok" and rows[1].name == "SW-2OG-01" and rows[1].method == "ICMP"
    assert rows[2].name == "Drucker Empfang"
    assert rows[3].method == "TCP 4370" and rows[3].name == "Zeiterfassung Eingang"
    assert rows[4].status == "range" and rows[4].message == "Bereich: 11 Ziele"
    assert [t.name for t in rows[4].targets][:2] == ["AP-2OG-01", "AP-2OG-02"]
    assert rows[5].address == "nas.example.com" and rows[5].method == "TCP 443"
    assert rows[6].status == "invalid" and rows[6].message == "Ungültig: Port 70000"
    assert rows[7].status == "duplicate" and rows[7].message == "Doppelt: wie Zeile 2"
    # problem rows come first, nothing is dropped silently
    assert [r.status for r in result.rows[:2]] == ["invalid", "duplicate"]
    assert len(result.rows) == 7
    assert len(result.targets) == 4 + 11
    assert result.invalid == 1 and result.duplicates == 1


def test_networks_up_to_22():
    assert len(expand_address("192.0.2.0/24")) == 254
    assert len(expand_address("198.51.100.0/22")) == 1022
    assert expand_address("192.0.2.8/31") == ["192.0.2.8", "192.0.2.9"]
    with pytest.raises(ValueError, match="/22"):
        expand_address("198.51.96.0/21")


def test_full_range_and_invalid_addresses():
    assert expand_address("192.0.2.250-192.0.2.252") == [
        "192.0.2.250",
        "192.0.2.251",
        "192.0.2.252",
    ]
    assert expand_address("2001:db8::1") == ["2001:db8::1"]
    for bad in ("192.0.2.300", "192.0.2.10-5", "bad_host!", "999.1.1.1"):
        with pytest.raises(ValueError):
            expand_address(bad)


def test_same_address_with_other_port_is_not_a_duplicate():
    result = parse("paste", "192.0.2.5\n192.0.2.5 web 443")
    assert result.duplicates == 0 and len(result.targets) == 2


def test_existing_targets_count_as_duplicates():
    result = parse("paste", "192.0.2.5", existing={("192.0.2.5", None)})
    assert result.rows[0].status == "duplicate"
    assert result.rows[0].message == "Doppelt: schon in der Sitzung"


def test_csv_with_header_and_semicolons():
    text = "Name;IP;Port\nCore 1;192.0.2.1;\nWeb;192.0.2.2;443\nKaputt;192.0.2.999;\n"
    result = parse("csv", text)
    rows = rows_by_line(result)
    assert rows[2].name == "Core 1" and rows[2].address == "192.0.2.1"
    assert rows[3].method == "TCP 443"
    assert rows[4].status == "invalid"


def test_csv_without_header():
    result = parse("csv", "192.0.2.1,Core\n192.0.2.2,Edge,22\n")
    assert [t.name for t in result.targets] == ["Core", "Edge"]
    assert result.targets[1].port == 22


def test_sshawk_json():
    doc = {
        "generator": "sshawk 1.0",
        "devices": [
            {"host": "192.0.2.10", "hostname": "sw-core-01", "status": "ok"},
            {"host": "sw-edge.example.com", "hostname": "sw-edge", "status": "timeout"},
            {"host": "", "hostname": "broken"},
        ],
    }
    result = parse("sshawk", json.dumps(doc))
    assert [t.name for t in result.targets] == ["sw-core-01", "sw-edge"]
    assert result.invalid == 1


def test_sshawk_rejects_other_json():
    with pytest.raises(ParseError):
        parse("sshawk", '{"foo": 1}')
    with pytest.raises(ParseError):
        parse("sshawk", "not json")


def test_input_size_limit():
    with pytest.raises(ParseError, match="1 MB"):
        parse("paste", "x" * 1_000_001)


def test_names_are_cleaned():
    result = parse("paste", '192.0.2.1 =HYPERLINK("x")\x07')
    assert result.targets[0].name == '=HYPERLINK("x")'


def test_trailing_number_with_leading_zero_is_part_of_the_name():
    result = parse("paste", "192.0.2.36 Dock 01\n192.0.2.37 Dock 2")
    assert result.targets[0].name == "Dock 01" and result.targets[0].port is None
    assert result.targets[1].name == "Dock" and result.targets[1].port == 2
