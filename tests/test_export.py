import io

from openpyxl import load_workbook

from conftest import speed_up, wait_for
from test_monitor import create, snapshot


def test_excel_protocol_has_three_text_sheets(client, fake_network):
    fake_network.add("192.0.2.10")
    sid = create(client, "192.0.2.10 =cmd|' /C calc'!A0\n192.0.2.1 never", name="Export")
    speed_up(client, sid)
    wait_for(lambda: snapshot(client, sid)["session"]["rounds"] >= 3)
    client.post(f"/api/m/ping/sessions/{sid}/baseline", json={})
    client.app.state.services["ping"].record_gap(1_800_000_000, 1_800_000_060)

    response = client.post(f"/api/m/ping/sessions/{sid}/export", json={})
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(response.content))
    assert wb.sheetnames == ["Übersicht", "Ziele", "Ereignisse"]

    overview = {row[0].value: row[1].value for row in wb["Übersicht"].iter_rows()}
    assert overview["Sitzung"] == "Export"
    assert overview["Wieder da"] == "1"
    assert overview["Schon vorher nicht erreichbar"] == "1"
    assert overview["Messlücken"] == "1"

    targets = list(wb["Ziele"].iter_rows(values_only=True))
    assert targets[0] == (
        "Name",
        "Adresse",
        "Aufgelöste IP",
        "Methode",
        "Zustand Ausgangslage",
        "Zustand aktuell",
        "Wieder da seit",
        "Wieder da seit (UTC)",
        "Ausfallzeit total",
        "Neu nach Ausgangslage",
    )
    assert targets[1][0] == "=cmd|' /C calc'!A0"

    events = list(wb["Ereignisse"].iter_rows(values_only=True))
    assert events[0] == ("Zeit", "Zeit (UTC)", "Ziel", "Adresse", "Ereignis", "Details")
    assert any(row[4] == "nicht gemessen" for row in events)
    assert all(row[1].endswith("Z") for row in events[1:])

    for ws in wb:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                assert cell.data_type == "s", (ws.title, cell.coordinate)
    assert snapshot(client, sid)["session"]["exported_at"]
