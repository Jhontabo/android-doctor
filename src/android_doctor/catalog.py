"""Catálogo de apps de fábrica y reglas sobre lo que nunca se toca."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources

PACKAGE_NAME = re.compile(r"[A-Za-z][\w]*(\.[\w]+)+")

# Sin estos paquetes el teléfono puede quedar inutilizable o incomunicado.
PROTECTED = {
    "android",
    "com.android.vending",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.webview",
    "com.android.webview",
    "com.whatsapp",
    "com.whatsapp.w4b",
}
PROTECTED_PREFIXES = (
    "com.android.phone",
    "com.android.providers",
    "com.android.server",
    "com.android.settings",
    "com.android.shell",
    "com.android.systemui",
    "com.android.permissioncontroller",
    "com.google.android.permissioncontroller",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
    "com.miui.securitycenter",
    "com.miui.home",
    "com.xiaomi.finddevice",
)

# Android no da el nombre visible de una app por adb; estos son los más comunes.
COMMON_NAMES = {
    "com.facebook.katana": "Facebook",
    "com.facebook.lite": "Facebook Lite",
    "com.facebook.orca": "Messenger",
    "com.instagram.android": "Instagram",
    "com.instagram.barcelona": "Threads",
    "com.zhiliaoapp.musically": "TikTok",
    "com.zhiliaoapp.musically.go": "TikTok Lite",
    "org.telegram.messenger": "Telegram",
    "com.twitter.android": "X (Twitter)",
    "com.snapchat.android": "Snapchat",
    "com.pinterest": "Pinterest",
    "com.discord": "Discord",
    "com.spotify.music": "Spotify",
    "com.netflix.mediaclient": "Netflix",
    "com.nequi.MobileApp": "Nequi",
    "com.mercadolibre": "Mercado Libre",
    "com.ubercab": "Uber",
    "com.waze": "Waze",
}


def display_name(package: str) -> str:
    name = COMMON_NAMES.get(package)
    return f"{name} ({package})" if name else package


# Apps que manejan dinero: se muestran con aviso y nunca vienen marcadas.
_MONEY = re.compile(
    r"nequi|davi(plata|vienda)|banc|bank|bbva|itau|scotia|paypal|nubank|\.nu\.|wallet|"
    r"mercadopago|binance|coinbase|authenticator",
    re.I,
)


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    # recommended: se marca sola. optional: solo en el perfil ligero y sin uso reciente.
    # manual: nunca se marca, porque trabaja sin que nadie la abra (avisos, respaldos).
    level: str
    impact: str
    tested: bool


def load() -> list[Entry]:
    raw = resources.files(__package__).joinpath("data/catalog.json").read_text(encoding="utf-8")
    return [Entry(**item) for item in json.loads(raw)["packages"]]


def is_protected(package: str) -> bool:
    return package in PROTECTED or package.startswith(PROTECTED_PREFIXES)


def handles_money(package: str) -> bool:
    return bool(_MONEY.search(package))
