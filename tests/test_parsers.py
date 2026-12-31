from android_doctor import parsers


def test_df_ignora_la_cabecera():
    text = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/a 22723564 6856720 15822948  31% /data\n"
    assert parsers.df(text) == (6856720, 15822948)
    assert parsers.df("") is None


def test_uso_ignora_fechas_sin_aperturas_y_conserva_la_mas_reciente():
    row = 'package=a.b totalTimeUsed="0" lastTimeUsed="{} 19:00:00" x="1" appLaunchCount={} \n'
    text = row.format("1969-12-31", 0) + row.format("2026-12-01", 3) + row.format("2026-12-20", 1)
    assert parsers.usage(text)["a.b"] == parsers.Usage(3, "2026-12-20")
    assert parsers.usage(row.format("2026-12-31", 0))["a.b"].last_used is None


def test_arranque_solo_cuenta_en_frio():
    assert parsers.launch_time("LaunchState: COLD\nTotalTime: 640\n") == 640
    assert parsers.launch_time("LaunchState: HOT\nTotalTime: 66\n") is None
    assert parsers.launch_time("LaunchState: UNKNOWN (-1)\n") is None
    assert parsers.launch_time("TotalTime: 500\n") == 500  # Android 9 no da LaunchState


def test_memoria_por_proceso():
    text = "Total PSS by process:\n    199,343K: com.google.android.gms (pid 1)\n     50,411K: com.facebook.lite (pid 2)\n\nTotal PSS by OOM\n"
    assert parsers.memory_by_process(text) == [("com.google.android.gms", 199343), ("com.facebook.lite", 50411)]
    assert parsers.memory_by_process("") == []


def test_componentes_y_roles():
    assert parsers.component_package("priority=0\ncom.a.b/com.a.Home\n") == "com.a.b"
    assert parsers.component_package("No activity found\n") is None
    assert parsers.role_holders(" name=x\n holders=com.a.b\n") == {"com.a.b"}
    line = "Current WebView package (name, version): (com.google.android.webview, 159.0)"
    assert parsers.webview_package(line) == "com.google.android.webview"


def test_densidad_y_segundo_plano():
    assert parsers.density("Physical density: 280\nOverride density: 300\n") == (280, 300)
    assert parsers.density("Physical density: 280\n") == (280, None)
    assert parsers.appop_mode("RUN_ANY_IN_BACKGROUND: ignore; time=1") == "ignore"
    assert parsers.appop_mode("No operations.\nDefault mode: allow") == "default"
