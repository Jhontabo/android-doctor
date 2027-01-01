"""Monitor en vivo: solo lee, calcula bien la CPU y la red, y aguanta que se suelte el cable."""

import itertools

import pytest

from android_doctor import agent, cli, parsers
from android_doctor.monitor import Monitor, Reading, as_dict, duration, gauges, speed


def monitor(phone):
    times = itertools.count(0, 2.0)  # cada lectura, 2 segundos después de la anterior
    return Monitor(phone, clock=lambda: next(times), sleep=lambda seconds: None)


def test_lee_todo_sin_cambiar_nada(phone):
    before = phone.snapshot()
    reading = monitor(phone).read()
    assert phone.snapshot() == before
    assert not any("dumpsys meminfo" in command for command in phone.log)
    assert len(phone.log) == 2  # dos muestras para tener la CPU y la red desde el inicio
    assert reading.battery_level == 47
    assert reading.battery_temp == 31.4
    assert reading.battery_status == "charging" and reading.power_source == "usb"
    assert reading.battery_voltage == 4.012
    assert reading.cpu_percent == 30
    assert reading.ram_total == 1846936 and reading.ram_used == 1846936 - 730076
    assert reading.storage_free == 2500000
    assert reading.download == 102400 and reading.upload == 5120  # sin contar lo
    assert reading.app == "com.whatsapp"
    assert reading.uptime == 11520


def test_cada_lectura_es_un_solo_comando(phone):
    watch = monitor(phone)
    watch.read()
    count = len(phone.log)
    watch.read()
    assert len(phone.log) == count + 1


def test_filas_en_espanol(phone):
    rows = {row.key: row for row in gauges(monitor(phone).read())}
    assert list(rows) == ["battery", "temperature", "cpu", "ram", "storage", "network", "app", "uptime"]
    assert rows["battery"].value == "47%" and rows["battery"].detail == "Cargando (USB) · 4,0 V"
    assert rows["temperature"].value == "31,4 °C"
    assert rows["storage"].value == "89%" and rows["storage"].alert
    assert rows["network"].value == "100 KB/s" and rows["network"].detail == "de bajada · 5 KB/s de subida"
    assert rows["app"].value == "WhatsApp" and rows["app"].detail == "com.whatsapp"
    assert rows["uptime"].value == "3 h 12 min"


def test_un_dato_que_falta_no_se_muestra():
    assert gauges(Reading()) == []
    rows = gauges(Reading(battery_level=80, app="com.desconocida"))
    assert [row.key for row in rows] == ["battery", "app"]
    assert rows[0].detail == "" and rows[1].value == "com.desconocida"
    assert as_dict(Reading(cpu_percent=12)) == {"cpu_percent": 12}


def test_se_desconecta_y_vuelve(phone):
    watch = monitor(phone)
    watch.read()
    phone.offline = True
    with pytest.raises(agent.DeviceLost):
        watch.read()
    watch.reset()
    phone.offline = False
    assert watch.read().cpu_percent == 30


def test_la_red_que_se_reinicia_no_da_numeros_negativos(phone, monkeypatch):
    watch = monitor(phone)
    watch.read()
    phone.readings = 0  # los contadores vuelven a empezar
    reading = watch.read()
    assert reading.download is None and reading.upload is None


def test_terminal(phone, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_connect", lambda args: phone)
    monkeypatch.setattr("android_doctor.monitor.time.sleep", lambda seconds: None)
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)
    before = phone.snapshot()
    assert cli.main(["monitorear", "--lecturas", "2"]) == 0
    out = capsys.readouterr().out
    assert phone.snapshot() == before
    assert out.count("Monitor en vivo  ·  motorola moto test") == 2
    assert "Batería" in out and "47%" in out and "[#########...........]" in out
    assert "WhatsApp" in out


def test_terminal_avisa_si_se_suelta_el_cable(phone, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_connect", lambda args: phone)
    monkeypatch.setattr("android_doctor.monitor.time.sleep", lambda seconds: None)
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)
    real = phone.shell

    def unplugged(command, **options):
        if command.startswith("echo ::memory"):
            phone.offline = True
        return real(command, **options)

    monkeypatch.setattr(phone, "shell", unplugged)
    assert cli.main(["monitor", "--count", "1"]) == 0
    assert "Esperando a que vuelva" in capsys.readouterr().out


def test_agentes(phone, monkeypatch):
    monkeypatch.setattr(agent, "_connect", lambda serial: phone)
    monkeypatch.setattr("android_doctor.monitor.time.sleep", lambda seconds: None)
    stats = agent.live_stats()["stats"]
    assert stats["battery_percent"] == 47 and stats["foreground_app"] == "com.whatsapp"
    assert stats["ram_total_mb"] == 1803 and "cpu_percent" in stats


def test_interpretes_sueltos():
    assert parsers.cpu_ticks("cpu  10 0 10 80 0 0 0 0 0 0\ncpu0 1 2 3 4") == (20, 100)
    assert parsers.cpu_ticks("") is None
    assert parsers.network_bytes("  lo: 5 0 0 0 0 0 0 0 5 0 0 0 0 0 0 0") is None
    assert parsers.battery_voltage("  voltage: 0") is None
    assert parsers.power_source("  AC powered: false\n  USB powered: false") is None
    assert parsers.resumed_package("  mResumedActivity: ActivityRecord{9f u0 com.android.chrome/.Main t5}") == (
        "com.android.chrome"
    )
    assert speed(900) == "900 B/s" and speed(3 * 1024 * 1024) == "3,0 MB/s"
    assert duration(90061) == "1 d 1 h" and duration(300) == "5 min"
