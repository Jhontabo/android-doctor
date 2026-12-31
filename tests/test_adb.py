import subprocess

import pytest

from android_doctor.adb import Adb, AdbError, DeviceLost


def reply(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


def adb_with(monkeypatch, replies):
    adb, calls = Adb("adb", "S1"), []

    def run(args, timeout):
        calls.append(args)
        return replies.pop(0)

    monkeypatch.setattr(adb, "_run", run)
    return adb, calls


def test_reintenta_si_se_corta_el_cable(monkeypatch):
    lost = reply(1, err="adb.exe: no devices/emulators found")
    adb, calls = adb_with(monkeypatch, [lost, reply(), reply(out="hola\r\n")])
    assert adb.shell("echo hola") == "hola\n"
    assert calls[1] == ["wait-for-device"]


def test_se_rinde_si_no_vuelve(monkeypatch):
    lost = [reply(1, err="error: device 'S1' not found")] * 3
    adb, _ = adb_with(monkeypatch, [lost[0], reply(), lost[1], reply(), lost[2]])
    with pytest.raises(DeviceLost):
        adb.shell("true")


def test_un_fallo_normal_no_se_confunde_con_desconexion(monkeypatch):
    adb, _ = adb_with(monkeypatch, [reply(1, err="cat: x: Permission denied")])
    with pytest.raises(AdbError, match="Permission denied"):
        adb.shell("cat x", check=True)


@pytest.mark.parametrize(
    ("listing", "message"),
    [
        ("", "No hay ningún teléfono"),
        ("A\tunauthorized\n", "acepta el aviso"),
        ("A\toffline\n", "offline"),
        ("A\tdevice\nB\tdevice\n", "--serial"),
    ],
)
def test_explica_por_que_no_conecta(monkeypatch, listing, message):
    adb = Adb("adb")
    monkeypatch.setattr(adb, "_run", lambda args, timeout: reply(out="List of devices attached\n" + listing))
    with pytest.raises(AdbError, match=message):
        adb.connect()
