"""Leer el teléfono con pocas llamadas a adb: cada una cuesta un proceso y un viaje por USB."""

from android_doctor import facts
from android_doctor.facts import collect


def test_examinar_usa_tres_llamadas(phone):
    found = collect(phone, processes=False)
    assert phone.calls == 3  # lo básico, las apps en uso y el historial de uso
    assert (found.brand, found.model, found.android, found.patch) == ("motorola", "moto test", "10", "2021-10-01")
    assert found.today == "2026-12-31"
    assert found.ram_total == 1846936 and found.storage_percent == 89
    assert found.battery_level == 47 and found.battery_temp == 31.4 and found.battery_cycles == 1263
    assert found.launcher == "com.launcher.nice" and "com.launcher.nice" in found.in_use
    assert found.usage["com.google.android.youtube"].launches == 5


def test_el_historial_de_uso_se_filtra_en_el_telefono(phone):
    collect(phone)
    assert "dumpsys usagestats | grep appLaunchCount" in phone.log
    assert "dumpsys usagestats" not in phone.log  # no hizo falta leerlo completo


def test_si_el_filtro_no_da_nada_lee_todo(phone, monkeypatch):
    original = phone._answer
    monkeypatch.setattr(phone, "_answer", lambda c: "" if "grep" in c else original(c))
    phone_log = phone.log
    usage = facts.usage(phone)
    assert "dumpsys usagestats" in phone_log
    assert usage["com.google.android.youtube"].launches == 5


def test_una_lectura_que_falla_no_borra_las_demas(phone, monkeypatch):
    original = phone._answer
    monkeypatch.setattr(phone, "_answer", lambda c: "" if c == "dumpsys role" else original(c))
    found = collect(phone)
    assert found.launcher == "com.launcher.nice" and found.battery_cycles == 1263


def test_valores_nulos_de_ajustes_se_ignoran():
    in_use, launcher = facts.packages_in_use({"sms": "null\n", "dialer": "com.dialer\n", "accessibility": "null"})
    assert in_use == {"com.dialer"} and launcher is None
