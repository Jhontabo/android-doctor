import pytest

from android_doctor import catalog
from android_doctor.adb import AdbError
from android_doctor.diagnosis import BAD, diagnose
from android_doctor.facts import Facts, collect
from android_doctor.plan import app_actions, disable, tuning_actions


def by_package(actions):
    return {a.package: a for a in actions}


def test_diagnostico(phone):
    findings = diagnose(collect(phone))
    titles = " ".join(f.title for f in findings)
    assert findings[0].level == BAD
    assert "89 %" in titles and "1263 ciclos" in titles and "5 años" in titles


def test_sin_lista_de_apps_avisa_en_vez_de_callar(phone):
    phone.enabled.clear()
    with pytest.raises(AdbError, match="lista de apps"):
        collect(phone)


def test_parches_de_mas_de_un_ano():
    title = diagnose(Facts(today="2026-12-31", patch="2025-12-01"))[0].title
    assert title.endswith("1 año")
    assert diagnose(Facts(today="2026-12-31", patch="2026-06-01")) == []


def test_diagnostico_sin_datos_no_inventa():
    assert diagnose(Facts()) == []


def test_xiaomi_con_otro_launcher_recomienda_hypergesture():
    facts = Facts(brand="Xiaomi", three_buttons=True, launcher="bitpit.launcher")
    assert "HyperGesture" in diagnose(facts)[0].detail
    facts.launcher = "com.miui.home"
    assert diagnose(facts) == []


def test_leer_no_modifica_el_telefono(phone):
    before = phone.snapshot()
    facts = collect(phone)
    tuning_actions(phone, facts, "senior")
    assert phone.snapshot() == before
    assert not [c for c in phone.log if phone._changes(c)]


def test_lo_esencial_nunca_se_ofrece(phone):
    factory, installed = app_actions(collect(phone), "lean")
    offered = by_package(factory + installed)
    for package in ("com.google.android.gms", "com.whatsapp", "com.launcher.nice"):
        assert package not in offered


def test_que_viene_marcado(phone):
    factory, installed = app_actions(collect(phone), "lean")
    offered = by_package(factory)
    assert offered["com.facebook.services"].selected
    assert offered["com.google.android.apps.maps"].selected  # opcional y sin uso
    assert not offered["com.google.android.youtube"].selected  # usada ayer
    assert not offered["com.miui.analytics"].selected  # sin probar
    assert not any(a.selected for a in installed)
    nequi = by_package(installed)["com.nequi.MobileApp"]
    assert "DINERO" in nequi.note
    assert nequi.title.startswith("Nequi")


def test_lo_que_trabaja_solo_nunca_viene_marcado(phone):
    phone.enabled.add("com.google.android.apps.photos")
    factory, _ = app_actions(collect(phone), "lean")
    assert not by_package(factory)["com.google.android.apps.photos"].selected


def test_equilibrado_no_marca_lo_opcional(phone):
    factory, _ = app_actions(collect(phone), "balanced")
    assert not by_package(factory)["com.google.android.apps.maps"].selected


def test_desinstalar_incluye_las_apps_ya_desactivadas(phone):
    phone.shell("pm disable-user --user 0 com.example.game")
    phone.shell("pm disable-user --user 0 com.whatsapp")  # protegida
    phone.shell("pm disable-user --user 0 com.motorola.help")  # de fábrica
    facts = collect(phone)
    _, installed = app_actions(facts, "balanced")
    assert "com.example.game" not in by_package(installed)  # desactivarla otra vez no sirve

    factory, installed = app_actions(facts, "balanced", uninstall=True)
    offered = by_package(installed)
    game = offered["com.example.game"]
    assert game.kind == "uninstall" and game.undo is None and not game.selected
    assert "ya desactivada" in game.note
    assert "ya desactivada" not in offered["com.nequi.MobileApp"].note
    assert not {"com.whatsapp", "com.motorola.help"} & set(by_package(factory + installed))


def test_rechaza_nombres_peligrosos():
    with pytest.raises(ValueError):
        disable("com.a; reboot", "x", "y")


def test_catalogo_coherente():
    entries = catalog.load()
    assert len({e.id for e in entries}) == len(entries)
    for entry in entries:
        assert catalog.PACKAGE_NAME.fullmatch(entry.id)
        assert entry.level in ("recommended", "optional", "manual")
        assert entry.name and entry.impact
        assert not catalog.is_protected(entry.id)
        assert entry.tested or entry.level != "recommended"


def ajustes(phone, profile="senior"):
    return {a.apply.split()[3]: a for a in tuning_actions(phone, collect(phone), profile) if a.kind == "setting"}


def test_no_vuelve_a_poner_animaciones_que_la_persona_quito(phone):
    phone.settings[("global", "window_animation_scale")] = "0"  # 'Quitar animaciones'
    phone.settings[("global", "transition_animation_scale")] = "0.0"
    phone.settings[("global", "animator_duration_scale")] = "0.5"
    assert not {"window_animation_scale", "transition_animation_scale", "animator_duration_scale"} & set(ajustes(phone))


def test_acorta_animaciones_normales_o_sin_valor(phone):
    found = ajustes(phone)
    assert found["window_animation_scale"].apply.endswith(" 0.5")  # estaba en 1.0
    assert found["animator_duration_scale"].undo == "settings delete global animator_duration_scale"  # null


def test_no_achica_un_texto_que_ya_es_grande(phone):
    phone.settings[("system", "font_scale")] = "1.3"
    assert "font_scale" not in ajustes(phone)
    phone.settings[("system", "font_scale")] = "1.0"
    assert ajustes(phone)["font_scale"].apply.endswith(" 1.15")
