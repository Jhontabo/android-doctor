import gc
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # sin pantalla, también en CI
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtCore = pytest.importorskip("PySide6.QtCore")
QtGui = pytest.importorskip("PySide6.QtGui")

from android_doctor import gui, settings  # noqa: E402
from android_doctor.adb import AdbError  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window(app, phone):
    window = gui.Window(connector=lambda: phone)
    yield window
    window.stop_monitor(restore=False)
    window.changing = False
    window.close()
    window.deleteLater()
    app.processEvents()


def pump(window, seconds=8.0):
    """Deja correr la ventana hasta que termine lo que está haciendo."""
    app = QtWidgets.QApplication.instance()
    limit = time.monotonic() + seconds
    while window.busy:
        assert time.monotonic() < limit, "La ventana se quedó ocupada"
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def wait(condition, message):
    app = QtWidgets.QApplication.instance()
    limit = time.monotonic() + 8
    while not condition():
        assert time.monotonic() < limit, message
        app.processEvents()
        time.sleep(0.01)


def texts(widget):
    return [child.text() for child in widget.findChildren(QtWidgets.QLabel)]


def test_examinar_aplicar_y_deshacer(window, phone):
    before = phone.snapshot()
    window.examine()
    pump(window)
    assert phone.snapshot() == before
    assert "moto test" in window.phone.text()
    assert window.pages.currentIndex() == gui.HOME

    window.apply()
    assert phone.snapshot() == before, "No debe cambiar nada antes de confirmar"
    window.accept_button.click()
    pump(window)
    assert "com.facebook.services" in phone.disabled
    assert window.title.text().startswith("Listo, 7 cambios aplicados")
    assert "Facebook Services" in window.log.toPlainText()

    window.undo()
    pump(window)
    window.accept_button.click()
    pump(window)
    assert phone.snapshot() == before
    assert window.title.text() == "Listo, todo deshecho"


def test_cancelar_no_cambia_nada(window, phone):
    before = phone.snapshot()
    window.examine()
    pump(window)
    window.apply()
    assert window.sheet is not None
    window._dismiss()
    pump(window)
    assert phone.snapshot() == before and window.sheet is None


def test_el_progreso_avanza_y_dice_en_que_va(window, monkeypatch):
    seen = []
    original = window._advance
    monkeypatch.setattr(window, "_advance", lambda f, text: (seen.append((f, text)), original(f, text)))
    window.examine()
    pump(window)
    seen.clear()
    window.apply()
    window.accept_button.click()
    pump(window)
    assert [f for f, _ in seen] == sorted(f for f, _ in seen)
    assert seen[0][1].startswith("1 de 7") and seen[-1][1].startswith("7 de 7")


def test_un_error_se_muestra_y_la_ventana_sigue_viva(window):
    def fail():
        raise AdbError("No hay ningún teléfono disponible.")

    window.connector = fail
    window.examine()
    pump(window)
    assert window.title.text() == "No se pudo completar"
    assert "ningún teléfono" in window.detail.text()
    assert window.again.isVisibleTo(window) and window.examine_button.isEnabled()


def test_la_ventana_propone_solo_lo_general(window):
    window.examine()
    pump(window)
    assert window.chosen
    assert not [a for a in window.actions[2] if "font_scale" in a.apply or a.kind == "density"]


def test_marcar_una_fila_cambia_el_total(window):
    window.examine()
    pump(window)
    window._open(gui.OPTIMIZE)
    count = len(window.chosen)
    window.findChildren(gui.Check)[0].click()
    assert len(window.chosen) == count - 1
    assert window.apply_button.text() == f"Aplicar {count - 1} cambios"


def test_recuerda_el_tema(window):
    assert gui.load_theme() == "system"
    window._change_theme("dark")
    assert window.palette_ is gui.DARK
    assert gui.load_theme() == "dark"
    window._change_theme("light")
    assert window.palette_ is gui.LIGHT
    settings.save("theme", "x")
    settings.save("tema", "Oscuro")
    assert gui.load_theme() == "system"
    (settings.home() / "ajustes.json").write_text('{"tema": "Oscuro"}', encoding="utf-8")
    assert gui.load_theme() == "dark"  # preferencia guardada por la primera versión
    (settings.home() / "ajustes.json").write_text("roto", encoding="utf-8")
    assert gui.load_theme() == "system"


def test_cambiar_de_idioma_conserva_lo_marcado(window):
    window.examine()
    pump(window)
    window.actions[0][0].selected = False
    marked = [a.apply for a in window.chosen]
    window._change_language("en")
    pump(window)
    assert window.examine_button.text().strip() == "Examine phone"
    assert "Motorola help" in [a.title for a in window.actions[0]]
    assert [a.apply for a in window.chosen] == marked
    assert window.apply_button.text() == f"Apply {len(marked)} changes"
    assert settings.load("language") == "en"


def test_liberar_controles_viejos_no_frena_el_trabajo(window, phone):
    """Python puede limpiar memoria en cualquier hilo, y Qt no debe borrar controles fuera del suyo."""
    window.examine()
    pump(window)
    window._show_list()  # deja controles viejos por liberar
    collecting = []

    def connect():
        collecting.append(gc.isenabled())
        return phone

    window.connector = connect
    window.examine()
    pump(window)
    assert collecting == [False]
    assert gc.isenabled()


def test_tras_un_corte_al_aplicar_hay_que_examinar_de_nuevo(window, phone):
    """La lista vieja ya tiene cambios aplicados: volver a aplicarla no hace nada."""
    window.examine()
    pump(window)
    window.apply()
    phone.lose_after = 2
    window.accept_button.click()
    pump(window)
    assert window.title.text() == "No se pudo completar"
    assert "Deshacer" in window.detail.text()
    assert window.chosen == []
    assert not window.apply_button.isEnabled()


def test_examinar_no_mide_la_memoria_por_proceso(window, phone):
    """`dumpsys meminfo` tarda varios segundos y la ventana no lo muestra."""
    window.examine()
    pump(window)
    assert "dumpsys meminfo" not in phone.log
    assert any(command.startswith("dumpsys usagestats") for command in phone.log)


def test_el_inicio_resume_el_telefono(window):
    assert "Conecta el teléfono por USB" in texts(window.pages.widget(gui.HOME))
    window.examine()
    pump(window)
    shown = texts(window.pages.widget(gui.HOME))
    assert "89%" in shown and "1263 ciclos" in shown
    assert "Recomendaciones" in shown and "Considera cambiar la batería" in shown
    assert any("persona experta" in text for text in shown)
    buttons = [b.text().strip() for b in window.findChildren(QtWidgets.QPushButton)]
    assert "Revisar 7 cambios" in buttons


def test_cerrar_con_cambios_a_medias_pide_confirmar(window):
    window.show()
    window.changing = True
    window.close()
    assert window.isVisible() and window.sheet is not None
    window.accept_button.click()
    assert not window.isVisible()


def test_monitor_en_vivo(window, phone, monkeypatch):
    monkeypatch.setattr("android_doctor.monitor.WARMUP", 0)
    before = phone.snapshot()
    window.start_monitor(interval=0.05)
    assert window.pages.currentIndex() == gui.LIVE
    wait(lambda: "temperature" in window.tiles, "El monitor no mostró datos")
    assert window.tiles["battery"]["value"].text() == "47%"
    assert window.tiles["app"]["value"].text() == "WhatsApp"
    assert window.live_phone.text() == "motorola moto test"
    assert window.monitor_button.text().strip() == "Pausar"
    wait(lambda: len(window.history.get("cpu", [])) >= 3, "Las gráficas no guardan los valores")

    phone.offline = True
    wait(lambda: "desconectó" in window.live_status.text(), "No avisó que se soltó el cable")
    phone.offline = False

    window.toggle_monitor()  # pausar
    assert window.watching is None and window.live_status.text() == "En pausa"
    window.toggle_monitor()  # reanudar
    assert window.watching is not None

    window.examine()  # examinar detiene el monitor
    assert window.watching is None
    pump(window)
    assert window.monitor_button.text().strip() == "Reanudar"
    assert phone.snapshot() == before
    assert not any("dumpsys meminfo" in command for command in phone.log)


def test_tarjetas_del_inicio_sin_datos_opcionales():
    cards = gui.stat_cards(gui.Facts(android="12", ram_total=8 * 1024 * 1024))
    assert [card[0] for card in cards] == ["Memoria RAM", "Seguridad"]


def test_un_hilo_que_termina_tras_cerrar_la_ventana_no_falla(app, phone):
    window = gui.Window(connector=lambda: phone)
    bridge = window.bridge
    window.deleteLater()
    bridge.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)  # los borra ya, como al cerrar el programa
    window._post(lambda: None)  # el monitor avisa por última vez: no debe lanzar nada


def test_la_pestana_marcada_cabe_entera(window):
    window.examine()
    pump(window)
    window._open(gui.OPTIMIZE)
    window.show()
    for number, button in enumerate(window.tabs.group.buttons()):
        button.click()
        QtWidgets.QApplication.processEvents()
        assert window.tabs.index == number
        bold = button.font()
        bold.setPixelSize(12)
        bold.setBold(True)
        needed = QtGui.QFontMetrics(bold).horizontalAdvance(button.text())
        assert button.width() >= needed + 24, button.text()  # 12 px de margen a cada lado
