import pytest

from android_doctor.measure import measure, verdict


def test_mide_arranques_y_memoria(phone):
    result = measure(phone, phone.enabled, sleep=lambda _: None)
    assert result.launches == {"com.whatsapp": 1000, "com.facebook.lite": 1000}
    assert result.ram_available == 730076


@pytest.mark.parametrize(
    ("before", "after", "lower", "expected"),
    [(1223, 1597, True, "peor"), (682, 652, True, "igual"), (713, 966, False, "mejor"), (0, 5, True, "igual")],
)
def test_veredicto(before, after, lower, expected):
    assert verdict(before, after, lower) == expected
