import gc
import time

import pytest

tk = pytest.importorskip("tkinter")
ctk = pytest.importorskip("customtkinter")

from android_doctor import gui, settings  # noqa: E402
from android_doctor.adb import AdbError  # noqa: E402


@pytest.fixture(scope="module")
def root():
    try:
        root = ctk.CTk()
    except tk.TclError:
        pytest.skip("No hay pantalla disponible")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def window(root, phone):
    yield gui.Window(root, connector=lambda: phone)
    for child in root.winfo_children():
        child.destroy()


def wait(window):
    limit = time.monotonic() + 8
    while window.busy:
        assert time.monotonic() < limit, "La ventana se quedó ocupada"
        window.root.update()
        time.sleep(0.01)
    window.root.update()


def test_examinar_aplicar_y_deshacer(window, phone):
    before = phone.snapshot()
    window.examine()
    wait(window)
    assert phone.snapshot() == before
    assert "moto test" in window.phone.cget("text")

    window.apply()
    assert phone.snapshot() == before, "No debe cambiar nada antes de confirmar"
    window.accept_button.invoke()
    wait(window)
    assert "com.facebook.services" in phone.disabled
    assert window.title.cget("text").startswith("Listo, 7 cambios aplicados")
    assert "Facebook Services" in window.log.get("1.0", "end")

    window.undo()
    wait(window)
    window.accept_button.invoke()
    wait(window)
    assert phone.snapshot() == before
    assert window.title.cget("text") == "Listo, todo deshecho"


def test_cancelar_no_cambia_nada(window, phone):
    before = phone.snapshot()
    window.examine()
    wait(window)
    window.apply()
    window._dismiss()
    wait(window)
    assert phone.snapshot() == before and window.sheet is None


def test_el_progreso_avanza_y_dice_en_que_va(window, monkeypatch):
    seen = []
    original = window._advance
    monkeypatch.setattr(window, "_advance", lambda f, text: (seen.append((f, text)), original(f, text)))
    window.examine()
    wait(window)
    seen.clear()
    window.apply()
    window.accept_button.invoke()
    wait(window)
    assert [f for f, _ in seen] == sorted(f for f, _ in seen)
    assert seen[0][1].startswith("1 de 7") and seen[-1][1].startswith("7 de 7")


def test_un_error_se_muestra_y_la_ventana_sigue_viva(window):
    def fail():
        raise AdbError("No hay ningún teléfono disponible.")

    window.connector = fail
    window.examine()
    wait(window)
    assert window.title.cget("text") == "No se pudo completar"
    assert "ningún teléfono" in window.detail.cget("text")
    assert window.examine_button.cget("state") == "normal"


def test_cambiar_de_perfil_rehace_la_propuesta(window):
    window.examine()
    wait(window)
    before = len(window.chosen)
    window.profile.set("Mayor")
    window.replan()
    wait(window)
    assert len(window.chosen) == before + 2  # letra e iconos


def test_recuerda_el_tema(window):
    assert gui.load_theme() == "system"
    window._change_theme("dark")
    assert ctk.get_appearance_mode() == "Dark"
    assert gui.load_theme() == "dark"
    settings.save("theme", "x")
    settings.save("tema", "Oscuro")
    assert gui.load_theme() == "system"
    (settings.home() / "ajustes.json").write_text('{"tema": "Oscuro"}', encoding="utf-8")
    assert gui.load_theme() == "dark"  # preferencia guardada por la primera versión
    (settings.home() / "ajustes.json").write_text("roto", encoding="utf-8")
    assert gui.load_theme() == "system"


def test_cambiar_de_idioma_conserva_lo_marcado(window):
    window.examine()
    wait(window)
    window.actions[0][0].selected = False
    marked = [a.apply for a in window.chosen]
    window._change_language("en")
    wait(window)
    assert window.examine_button.cget("text") == "Examine phone"
    assert "Motorola help" in [a.title for a in window.actions[0]]
    assert [a.apply for a in window.chosen] == marked
    assert window.apply_button.cget("text") == f"Apply {len(marked)} changes"
    assert settings.load("language") == "en"


def test_liberar_controles_viejos_no_frena_el_trabajo(window, phone):
    """Python puede limpiar memoria en cualquier hilo.

    Si lo hace el que habla con el teléfono, borrar fuentes y variables de Tk
    lo deja esperando a la ventana. Pasó en macOS con Python 3.10.
    """
    window.examine()
    wait(window)
    window._draw_list()  # deja controles viejos por liberar
    collecting = []

    def connect():
        collecting.append(gc.isenabled())
        return phone

    window.connector = connect
    window.examine()
    wait(window)
    assert collecting == [False]
    assert gc.isenabled()


def test_tras_un_corte_al_aplicar_hay_que_examinar_de_nuevo(window, phone):
    """La lista vieja ya tiene cambios aplicados: volver a aplicarla no hace nada."""
    window.examine()
    wait(window)
    window.apply()
    phone.lose_after = 2
    window.accept_button.invoke()
    wait(window)
    assert window.title.cget("text") == "No se pudo completar"
    assert "Deshacer" in window.detail.cget("text")
    assert window.chosen == []
    assert window.apply_button.cget("state") == "disabled"


def test_examinar_no_mide_la_memoria_por_proceso(window, phone):
    """`dumpsys meminfo` tarda varios segundos y la ventana no lo muestra."""
    window.examine()
    wait(window)
    assert "dumpsys meminfo" not in phone.log
    assert "dumpsys usagestats" in phone.log


def _texts(widget):
    found = []
    for child in widget.winfo_children():
        if isinstance(child, ctk.CTkLabel):
            found.append(child.cget("text"))
        found += _texts(child)
    return found


def test_muestra_recomendaciones_con_aviso(window, phone):
    window.examine()
    wait(window)
    texts = _texts(window.findings)
    assert "Recomendaciones" in texts and "Considera cambiar la batería" in texts
    assert any("persona experta" in text for text in texts)


def test_monitor_en_vivo(window, phone, monkeypatch):
    monkeypatch.setattr("android_doctor.monitor.WARMUP", 0)
    before = phone.snapshot()
    window.start_monitor(interval=0.05)
    limit = time.monotonic() + 8
    while "temperature" not in window.tiles:
        assert time.monotonic() < limit, "El monitor no mostró datos"
        window.root.update()
        time.sleep(0.01)
    assert window.tiles["battery"]["value"].cget("text") == "47%"
    assert window.tiles["app"]["value"].cget("text") == "WhatsApp"
    assert window.live_phone.cget("text") == "motorola moto test"
    assert window.monitor_button.cget("text") == "Detener monitor"

    phone.offline = True
    while "desconectó" not in window.live_status.cget("text"):
        assert time.monotonic() < limit, "No avisó que se soltó el cable"
        window.root.update()
        time.sleep(0.01)
    phone.offline = False

    window.examine()  # examinar detiene el monitor
    assert window.watching is None
    wait(window)
    assert window.monitor_button.cget("text") == "Monitor en vivo"
    assert phone.snapshot() == before
    assert not any("dumpsys meminfo" in command for command in phone.log)
