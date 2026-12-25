import pytest

from netdeck.modules.mac.parse import Source, parse, preview


@pytest.mark.parametrize(
    "platform, row",
    [
        ("ios", "10 0011.2233.4455 STATIC Gi1/0/1"),
        ("nxos", "* 10 0011.2233.4455 dynamic 0 F F Eth1/1"),
        ("vrp", "0011-2233-4455 10/-/- GE1/0/1 dynamic"),
        ("exos", "00:11:22:33:44:55 clients(0010) 0 n m v 1:1"),
        ("exos", "00:11:22:33:44:55 Clients 10 30 d m 1:1"),
        ("voss", "10 learned 00:11:22:33:44:55 1/1 -"),
        ("procurve", "001122-334455 1 10"),
        ("cx", "00:11:22:33:44:55 10 dynamic 1/1/1"),
        ("comware", "0011-2233-4455 10 Learned GE1/0/1 Y"),
    ],
)
def test_vendor_and_nac(platform, row):
    source = Source(raw=f"switch#\n{row}\nTotal: 1")
    result = parse(source)
    assert result.format == platform
    assert result.status == "complete"
    assert result.entries[0][:2] == ("00:11:22:33:44:55", "10")
    assert result.entries[0].port.endswith("1")


def test_preview():
    source = Source(
        raw="""switch#show mac address-table
Vlan    Mac Address       Type       Ports
----    -----------       ----       -----
10 0011.2233.4455 STATIC Gi1
10 0011.2233.4455 STATIC Gi1
10 0011.2233.4456 STATIC CPU
10 ffff.ffff.ffff STATIC Gi1
10 0100.5e00.0001 DYNAMIC Gi2
10 0011.zzzz.0001 DYNAMIC Gi2
Total Mac Addresses for this criterion: 8""",
        lldp="Gi1 core B",
    )
    p = preview(source, [])
    assert len(p["entries"]) == 1 and len(p["skipped"]) == 3
    assert p["duplicates"] == 1 and len(p["problems"]) == 2
    assert p["status"] == "partial" and p["ports"][0]["suggest"]
    source.exclude_static = True
    assert not parse(source).entries


def test_columns_and_arp():
    s = Source(
        format="columns",
        columns=(3, 1, 2),
        raw="20;Gi1;001122334455",
        arp="192.0.2.1 00:11:22:33:44:55\n192.0.2.2 0011.2233.4455",
    )
    data = parse(s)
    assert data.entries == [("00:11:22:33:44:55", "20", "Gi1", "")]
    assert data.ips[data.entries[0].mac] == {"192.0.2.1", "192.0.2.2"}


@pytest.mark.parametrize(
    "fmt,text",
    [
        (
            "voss",
            """Switch:1>show vlan mac-address-entry
===============
 Vlan Fdb
VLAN          MAC        SMLT
ID STATUS     ADDRESS    INTERFACE REMOTE TUNNEL
1 learned 00:11:22:33:44:55 Port-1/1 false -""",
        ),
        (
            "procurve",
            """Status and Counters - Port Address Table
 MAC Address       Port   VLAN
 001122-334455      1      1""",
        ),
        (
            "vrp",
            """<switch>display mac-address
MAC Address VLAN/VSI/BD Learned-From Type
0011-2233-4455 1/-/- GE1/0/1 dynamic
Total items displayed = 1""",
        ),
        (
            "exos",
            """switch.1 # show fdb
MAC VLAN Name( Tag) Age Flags Port / Virtual Port List
00:11:22:33:44:55 Default(0001) 0 n m v 1:1
Flags: d - Dynamic, s - Static
Total: 1""",
        ),
        (
            "nxos",
            """switch# show mac address-table
Legend:
* - primary entry, G - Gateway MAC, (R) - Routed MAC
age - seconds since last seen,+ - primary entry using vPC Peer-Link
VLAN MAC Address Type age Secure NTFY Ports
* 1 0011.2233.4455 dynamic 10 F F Eth1/1""",
        ),
    ],
)
def test_console_headers(fmt, text):
    result = parse(Source(raw=text))
    assert result.format == fmt
    assert result.status == "complete", result.problems
    assert result.entries[0].vlan == "1"


def test_bad_data_is_not_mistaken_for_a_valid_table():
    for text in [
        "",
        "nothing here",
        "10 0011.2233.4455 dynamic",
        "10 0011.2233.4455 dynamic Gi1, Gi2",
        "10 0011.2233.4455 nonsense text here",
    ]:
        assert parse(Source(raw=text)).status == "failed", text


def test_voss_rejects_oversized_port_numbers_and_keeps_valid_subports():
    mac = "00:11:22:33:44:55"
    raw = f"10 learned {mac} Port-{'9' * 80}/1\n20 learned {mac} Port-1/2/3 false -"
    result = parse(Source(format="voss", raw=raw))
    assert result.status == "partial"
    assert [e.port for e in result.entries] == ["Port-1/2/3"]


def test_long_spacing_in_console_output():
    spaces = " " * 100_000
    raw = f"*{spaces}switch.1 # show fdb\n*{spaces}unexpected\n00:11:22:33:44:55 clients(0010) 0 n m v 1:1"
    result = parse(Source(format="exos", raw=raw))
    assert result.problems == ["Zeile 2 · nicht erkannt"]
    assert len(result.entries) == 1


def test_cached_parse_is_not_mutated_by_preview_and_validates_arp_ips():
    source = Source(
        raw="10 0011.2233.4455 dynamic Gi1",
        arp=(
            "192.0.2.1 0011.2233.4455\n"
            "192.0.2.01 0011.2233.4455\n"
            "192.0.2.256 0011.2233.4455\n"
            "0.0.0.0 0011.2233.4455"
        ),
        lldp="Gi99 core B",
    )
    first = preview(source, [])
    assert any("LLDP" in w for w in first["warnings"])
    second = parse(source)
    assert not any("LLDP" in w for w in second.warnings)
    assert second.ips["00:11:22:33:44:55"] == {"192.0.2.1", "0.0.0.0"}
    assert len(second.warnings) == 2
