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
    assert "dumpsys meminfo" in phone.log  # la terminal sí muestra qué usa más memoria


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
    assert (Session.all()[0] / "apply.ps1").is_file()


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


def test_una_sesion_danada_no_impide_deshacer(run, phone, capsys):
    before = phone.snapshot()
    assert run(["optimizar"], ["", "", "", "si"]) == 0
    good = Session.all()[0]
    broken = good.parent / "99999999-999999"  # más nueva, así que se lee primero
    broken.mkdir()
    (broken / "sesion.json").write_text("{roto", encoding="utf-8")
    capsys.readouterr()
    assert run(["historial"]) == 0
    out = capsys.readouterr().out
    assert "No pude leer la sesión 99999999-999999" in out and good.name in out
    assert Session.latest(phone.serial).folder == good
    assert run(["deshacer"], ["si"]) == 0
    assert phone.snapshot() == before
    assert run(["deshacer", broken.name]) == 2  # si la pide por nombre, se le dice por qué no


def test_lee_la_sesion_aunque_la_guarden_con_bom(run, phone):
    assert run(["optimizar"], ["", "", "", "si"]) == 0
    folder = Session.all()[0]
    data = (folder / "sesion.json").read_text(encoding="utf-8")
    (folder / "sesion.json").write_text(data, encoding="utf-8-sig")  # como el Bloc de notas
    assert len(Session.load(folder).undoable) > 0


def test_cuenta_como_fallo_lo_que_no_respondio(run, phone, monkeypatch, capsys):
    from android_doctor.adb import NoAnswer

    original = phone.shell

    def shell(command, **kwargs):
        if command.startswith("pm disable-user") and "com.facebook.services" in command:
            raise NoAnswer("sin respuesta")
        return original(command, **kwargs)

    monkeypatch.setattr(phone, "shell", shell)
    assert run(["optimizar"], ["", "", "", "si"]) == 2
    assert "Fallidos: 1." in capsys.readouterr().out
