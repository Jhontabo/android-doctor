"""Punto de entrada del ejecutable de Windows."""

from android_doctor import catalog, i18n
from android_doctor.gui import main

# Si el .exe se creó sin sus datos, falla aquí y no a mitad de uso.
catalog.load()
assert len(i18n.available()) > 1
raise SystemExit(main())
