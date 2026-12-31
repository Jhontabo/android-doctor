"""Punto de entrada del ejecutable de Windows."""

from android_doctor import catalog
from android_doctor.gui import main

catalog.load()  # si el .exe se creó sin el catálogo, falla aquí y no a mitad de uso
raise SystemExit(main())
