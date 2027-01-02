"""Lo que usan los agentes de IA: nada cambia sin el código del plan mostrado."""

import pytest

from android_doctor import agent
from android_doctor.agent import AgentError
from android_doctor.session import Session


@pytest.fixture
def connected(phone, monkeypatch):
    monkeypatch.setattr(agent, "_connect", lambda serial: phone)
    return phone


def test_examinar_y_proponer_no_cambian_nada(connected):
    before = connected.snapshot()
    report = agent.examine_phone()
    assert report["phone"] == "motorola moto test"
    assert report["storage_used_percent"] == 89
    assert any(f["level"] == "problem" for f in report["findings"])
    changes = {c["id"]: c for c in agent.propose_changes()["changes"]}
    assert changes["disable:com.facebook.services"]["preselected"]
    assert not changes["disable:com.example.game"]["preselected"]  # una app de la persona nunca viene marcada
    assert changes["setting:window_animation_scale"]["can_undo"]
    assert not changes["cache"]["can_undo"]
    assert connected.snapshot() == before
    assert Session.all() == []
    assert "dumpsys meminfo" not in connected.log  # lento y no hace falta


def test_lo_protegido_y_lo_que_esta_en_uso_nunca_se_ofrece(connected):
    ids = {c["id"] for c in agent.propose_changes(profile="lean")["changes"]}
    for package in ("com.google.android.gms", "com.whatsapp", "com.launcher.nice"):
        assert f"disable:{package}" not in ids
    with pytest.raises(AgentError, match="com.whatsapp"):
        agent.apply_changes(["disable:com.whatsapp"])
    with pytest.raises(AgentError, match="profile"):
        agent.propose_changes(profile="todo")


def test_aplicar_sin_codigo_solo_muestra_el_plan(connected):
    before = connected.snapshot()
    plan = agent.apply_changes(["disable:com.facebook.services", "cache"])
    assert plan["dry_run"] and not plan["changed_anything"]
    assert [c["id"] for c in plan["would_do"]] == ["disable:com.facebook.services", "cache"]
    assert plan["cannot_be_undone"] == ["Vaciar la caché de las apps"]
    assert connected.snapshot() == before
    assert Session.all() == []

    wrong = agent.apply_changes(["disable:com.facebook.services"], confirmation="000000000000")
    assert wrong["dry_run"] and "warning" in wrong
    assert connected.snapshot() == before


def test_el_codigo_solo_vale_para_el_plan_mostrado(connected):
    code = agent.apply_changes(["disable:com.facebook.services"])["confirmation"]
    other = agent.apply_changes(["disable:com.facebook.services", "disable:com.motorola.help"], confirmation=code)
    assert other["dry_run"]  # otra lista: no se aplica nada
    assert "com.motorola.help" in connected.enabled

    connected.settings["global", "window_animation_scale"] = "0.75"  # el teléfono cambió después de mostrarlo
    code = agent.apply_changes(["setting:window_animation_scale"])["confirmation"]
    connected.settings["global", "window_animation_scale"] = "2.0"
    assert agent.apply_changes(["setting:window_animation_scale"], confirmation=code)["dry_run"]


def test_aplicar_guarda_sesion_y_deshacer_vuelve_atras(connected):
    before = connected.snapshot()
    code = agent.apply_changes()["confirmation"]  # los que el perfil marca
    result = agent.apply_changes(confirmation=code)
    assert result["applied"] and result["failed"] == 0
    assert "com.facebook.services" in connected.disabled
    assert (Session.all()[0] / "undo.ps1").is_file()

    plan = agent.undo_changes()
    assert plan["dry_run"] and plan["session"] == result["session"]
    assert "com.facebook.services" in connected.disabled
    undone = agent.undo_changes(session=plan["session"], confirmation=plan["confirmation"])
    assert undone["undone"]
    assert connected.snapshot() == before
    assert agent.undo_changes()["message"] == "There are no changes to undo on this phone."
    history = agent.list_sessions()["sessions"]
    assert history[0]["left_to_undo"] == 0


def test_desinstalar_avisa_que_se_pierden_los_datos(connected):
    plan = agent.apply_changes(["uninstall:com.example.game"], uninstall_installed_apps=True)
    assert "data_loss" in plan and plan["cannot_be_undone"]
    with pytest.raises(AgentError):
        agent.apply_changes(["uninstall:com.example.game"])  # sin pedir desinstalar, no existe
    result = agent.apply_changes(
        ["uninstall:com.example.game"], uninstall_installed_apps=True, confirmation=plan["confirmation"]
    )
    assert result["applied"] and "com.example.game" not in connected.enabled


def test_desinstala_una_app_que_ya_estaba_desactivada(connected):
    connected.shell("pm disable-user --user 0 com.example.game")
    ids = ["uninstall:com.example.game"]
    plan = agent.apply_changes(ids, uninstall_installed_apps=True)
    result = agent.apply_changes(ids, uninstall_installed_apps=True, confirmation=plan["confirmation"])
    assert result["applied"] and result["failed"] == 0
    assert "com.example.game" not in connected.disabled | connected.third


def test_un_corte_deja_la_sesion_para_deshacer(connected):
    code = agent.apply_changes()["confirmation"]
    connected.lose_after = 1
    result = agent.apply_changes(confirmation=code)
    assert not result["applied"] and result["changed_anything"]
    assert result["session"] == Session.all()[0].name


def test_sesion_que_no_existe(connected):
    with pytest.raises(AgentError, match="no session"):
        agent.undo_changes(session="19990101-000000")


def test_listar_telefonos(monkeypatch):
    monkeypatch.setattr(agent, "find_adb", lambda: "adb")
    monkeypatch.setattr(agent.Adb, "devices", lambda self: [])
    assert "hint" in agent.list_phones()


def test_sin_el_sdk_de_mcp_explica_como_instalarlo(monkeypatch, capsys):
    import sys

    from android_doctor import cli

    monkeypatch.setitem(sys.modules, "android_doctor.mcp_server", None)
    assert cli.main(["mcp"]) == 2
    assert 'pip install "android-doctor[mcp]"' in capsys.readouterr().err
