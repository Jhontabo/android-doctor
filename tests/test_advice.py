"""Recomendaciones generales: solo con datos claros, y siempre con el aviso."""

from android_doctor import agent, cli, i18n
from android_doctor.advice import disclaimer, recommend
from android_doctor.facts import Facts, collect

GB = 1024 * 1024


def titles(facts):
    return [a.title for a in recommend(facts)]


def test_telefono_simulado(phone):
    found = titles(collect(phone))
    assert found == [
        "Considera cambiar la batería",
        "Libera espacio",
        "Usa apps más livianas",
        "Cuidado con la banca y los datos personales",
    ]


def test_sin_datos_no_se_inventa_nada():
    assert recommend(Facts()) == []
    assert recommend(Facts(android="desconocida", patch="", today="2026-12-31")) == []


def test_un_telefono_sano_no_recibe_recomendaciones():
    facts = Facts(
        android="15", patch="2026-11-01", today="2026-12-31", ram_total=8 * GB, storage_used=40 * GB,
        storage_free=60 * GB, battery_temp=30.0, battery_cycles=250, battery_health=2,
    )
    assert recommend(facts) == []


def test_bateria_con_falla_pide_cambiarla_una_sola_vez():
    found = titles(Facts(battery_health=4, battery_cycles=1200))
    assert found == ["Se recomienda cambiar la batería"]


def test_ciclos_en_el_limite():
    assert titles(Facts(battery_cycles=799)) == []
    assert titles(Facts(battery_cycles=800)) == ["Considera cambiar la batería"]


def test_calor_por_temperatura_o_por_estado():
    assert titles(Facts(battery_temp=42.0)) == ["Deja que el teléfono se enfríe"]
    assert titles(Facts(battery_temp=35.0, battery_health=3)) == ["Deja que el teléfono se enfríe"]
    assert titles(Facts(battery_temp=41.9)) == []


def test_almacenamiento_y_android_antiguo():
    assert titles(Facts(storage_used=80, storage_free=20)) == []
    assert titles(Facts(storage_used=85, storage_free=15)) == ["Libera espacio"]
    assert titles(Facts(android="9")) == ["Versión de Android antigua"]
    assert titles(Facts(android="8.1.0")) == ["Versión de Android antigua"]
    assert titles(Facts(android="10")) == []


def test_parche_de_un_anio_no_basta():
    assert titles(Facts(patch="2025-11-01", today="2026-12-31")) == []
    assert titles(Facts(patch="2024-11-01", today="2026-12-31")) == ["Cuidado con la banca y los datos personales"]


def test_la_terminal_muestra_recomendaciones_y_aviso(phone, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_connect", lambda args: phone)
    before = phone.snapshot()
    assert cli.main(["diagnosticar"]) == 0
    out = capsys.readouterr().out
    assert "Recomendaciones" in out and "Considera cambiar la batería" in out
    assert "lo mejor es llevarlo a una persona experta" in out
    assert phone.snapshot() == before


def test_el_agente_recibe_recomendaciones_y_aviso(phone, monkeypatch):
    monkeypatch.setattr(agent, "_connect", lambda serial: phone)
    report = agent.examine_phone()
    assert {"title": "Libera espacio", "detail": report["recommendations"][1]["detail"]} in report["recommendations"]
    assert report["recommendations_note"] == disclaimer()
    assert not report["changed_anything"]


def test_en_ingles(phone):
    i18n.set_language("en")
    assert "Consider replacing the battery" in titles(collect(phone))
    assert "take the phone to an expert" in disclaimer()
