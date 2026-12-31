import pytest

from android_doctor import cli, ui
from android_doctor.measure import Measurement
from android_doctor.session import Session


@pytest.fixture
def run(phone, monkeypatch):
    monkeypatch.setattr(cli, "_connect", lambda args: phone)

    def execute(argv, answers=()):
        pending = iter(answers)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(pending))
        return cli.main(argv)

    return execute


def test_diagnosticar_no_cambia_nada(run, phone, capsys):
    before = phone.snapshot()
    assert run(["diagnosticar"]) == 0
    assert phone.snapshot() == before
    assert "Almacenamiento casi lleno" in capsys.readouterr().out


def test_flujo_completo_y_deshacer(run, phone, capsys):
    before = phone.snapshot()
    assert run(["optimizar"], ["", "", "", "si"]) == 0
    assert "com.facebook.services" in phone.disabled
    assert "Desactivar Facebook Services" in capsys.readouterr().out
    assert run(["deshacer"], ["si"]) == 0
    assert phone.snapshot() == before


def test_sin_confirmar_no_cambia_nada(run, phone):
    before = phone.snapshot()
    assert run(["optimizar"], ["", "", "", "no"]) == 1
    assert phone.snapshot() == before
    assert Session.all() == []


def test_solo_guion_no_cambia_nada(run, phone):
    before = phone.snapshot()
    assert run(["optimizar", "--solo-guion"], ["", "", ""]) == 0
    assert phone.snapshot() == before
    assert (Session.all()[0] / "aplicar.ps1").is_file()


def test_desinstalar_exige_escribir_borrar(run, phone):
    assert run(["optimizar", "--desinstalar"], ["nada", "", "1", "", "", "si"]) == 1
    assert "com.example.game" in phone.enabled
    assert run(["optimizar", "--desinstalar"], ["nada", "", "2", "", "nada", "", "BORRAR", "si"]) == 0


def test_si_empeora_ofrece_deshacer(run, phone, monkeypatch):
    before = phone.snapshot()
    results = iter([Measurement(launches={"com.whatsapp": 1200}), Measurement(launches={"com.whatsapp": 1600})])
    monkeypatch.setattr(cli, "measure", lambda *a, **k: next(results))
    assert run(["optimizar", "--medir"], ["", "", "", "si", "si"]) == 0
    assert phone.snapshot() == before


def test_seleccion():
    assert ui.parse_selection("1 3-5, 7", 7) == {1, 3, 4, 5, 7}
    for wrong in ("0", "8", "5-3", "a", ""):
        with pytest.raises(ValueError):
            ui.parse_selection(wrong, 7)
