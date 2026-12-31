import pytest

from android_doctor.adb import AdbError, DeviceLost
from android_doctor.facts import collect
from android_doctor.plan import app_actions, tuning_actions
from android_doctor.session import DONE, FAILED, Session


def quiet(action, error):
    pass


def make_session(phone, profile="mayor"):
    facts = collect(phone)
    factory, _ = app_actions(facts, profile)
    actions = [a for a in factory + tuning_actions(phone, facts, profile) if a.selected]
    return Session.create(phone.serial, facts.model, actions)


def test_aplicar_y_deshacer_deja_todo_como_estaba(phone):
    before = phone.snapshot()
    session = make_session(phone)
    session.apply(phone, quiet)
    assert all(a.status == DONE for a in session.actions)
    assert phone.snapshot() != before
    Session.load(session.folder).undo(phone, quiet)
    assert phone.snapshot() == before
    assert Session.load(session.folder).undoable == []


def test_si_se_corta_a_mitad_se_puede_deshacer(phone):
    before = phone.snapshot()
    session = make_session(phone)
    phone.lose_after = 3
    with pytest.raises(DeviceLost):
        session.apply(phone, quiet)
    phone.lose_after = None
    saved = Session.load(session.folder)
    assert len(saved.undoable) == 4  # tres aplicados y uno en duda
    saved.undo(phone, quiet)
    assert phone.snapshot() == before


def test_un_fallo_no_detiene_el_resto(phone, monkeypatch):
    session = make_session(phone)
    original = phone.shell

    def shell(command, **kwargs):
        if "com.facebook.services" in command:
            return "Error: java.lang.SecurityException\n"
        return original(command, **kwargs)

    monkeypatch.setattr(phone, "shell", shell)
    session.apply(phone, quiet)
    statuses = {a.package: a.status for a in session.actions if a.kind == "disable"}
    assert statuses["com.facebook.services"] == FAILED
    assert statuses["com.motorola.help"] == DONE


def test_no_deshace_en_otro_telefono(phone):
    session = make_session(phone)
    session.apply(phone, quiet)
    phone.serial = "OTRO"
    with pytest.raises(AdbError, match="otro teléfono"):
        session.undo(phone, quiet)


def test_guiones(phone):
    session = make_session(phone)
    apply = (session.folder / "aplicar.sh").read_text(encoding="utf-8")
    undo = (session.folder / "deshacer.sh").read_text(encoding="utf-8")
    assert "pm disable-user --user 0 com.facebook.services" in apply
    assert "pm enable --user 0 com.facebook.services" in undo
    assert "settings put global window_animation_scale 1.0" in undo
    assert "settings delete global animator_duration_scale" in undo
    assert (session.folder / "deshacer.ps1").read_bytes().startswith(b"\xef\xbb\xbf")
