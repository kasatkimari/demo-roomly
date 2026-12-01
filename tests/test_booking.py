import re
from datetime import date, datetime, timedelta

import pytest
from playwright.sync_api import Page, expect


def tomorrow_iso() -> str:
    """Возвращает завтрашнюю дату в формате YYYY-MM-DD для input type='date'."""
    return (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")


def fill_booking_form(
        page: Page,
        *,
        room: str = "Малая",
        booking_date: str | None = None,
        start: str = "10:00",
        end: str = "10:30",
        participants: int = 3,
        name: str = "Иван Тестов",
        email: str = "ivan.test@example.com",
) -> None:
    """Заполняет поля формы валидными значениями (по умолчанию)."""

    # Выбор комнаты (используем value из предыдущего шага)
    room_values = {
        "Малая": "small",
        "Средняя": "medium",
        "Большая": "large"
    }
    page.locator("#room").select_option(value=room_values.get(room, room))
    page.locator("#date").fill(booking_date or tomorrow_iso())

    # Время
    page.locator("#start-time").fill(start)
    page.locator("#end-time").fill(end)

    # Количество участников
    page.locator("#participants").fill(str(participants))

    # Имя и почта
    page.locator("#name").fill(name)
    page.locator("#email").fill(email)

def submit_form(page: Page) -> None:
    page.get_by_role("button", name=re.compile("забронир", re.I)).click()


# ---------------------------------------------------------------------------
# 1. Позитивный сценарий
# ---------------------------------------------------------------------------
def test_successful_booking(page: Page, base_url: str):
    page.goto(base_url)
    expect(page.locator("#booking-form")).to_be_visible()

    fill_booking_form(page, name="Иван Тестов")
    submit_form(page)

    status = page.locator("#form-status")
    expect(status).to_be_visible()

    # Проверяем, что появилось сообщение об успехе
    # Ищем слово "создано" (или "успешно")
    expect(status).to_contain_text(re.compile("создано|успешн", re.I))

    # Проверяем наличие деталей брони
    expect(status).to_contain_text(re.compile("Малая", re.I))
    expect(status).to_contain_text("2026-12-02")
    expect(status).to_contain_text("10:00–10:30")
    expect(status).to_contain_text("Иван Тестов")

# ---------------------------------------------------------------------------
# 2. Негативный сценарий: превышение вместимости
# ---------------------------------------------------------------------------
def test_invalid_booking(page: Page, base_url: str):
    """Малая комната вмещает до 4 человек, но пользователь вводит 5."""
    page.goto(base_url)
    expect(page.locator("#booking-form")).to_be_visible()

    fill_booking_form(page, room="Малая", participants=5)
    submit_form(page)

    # Ищем любую ошибку, в которой есть текст про вместимость или участников
    error = page.locator(".field-error:not(:empty), #form-status:not(:empty)").first
    expect(error).to_be_visible()
    expect(error).to_contain_text(re.compile("вместим|участник", re.I))

    # И отсутствие текста об успехе
    expect(page.locator("#form-status")).not_to_contain_text(
        re.compile("успешн|создан", re.I)
    )


# ---------------------------------------------------------------------------
# 3. Тест на найденный дефект BUG-01:
#    прошедшее время для сегодняшней даты не блокируется
# ---------------------------------------------------------------------------
@pytest.mark.xfail(
    strict=True,
    reason="BUG-01: Прошедшее время для сегодняшней даты не блокируется, форма успешно бронирует",
    raises=AssertionError,
)
def test_discovered_defect(page: Page, base_url: str):
    """
    Ожидаемое корректное поведение: для сегодняшней даты прошедшее время
    не проходит валидацию — форма показывает ошибку, бронь не создаётся.
    На текущей версии приложения дефект воспроизводится, поэтому тест помечен xfail.
    """
    now = datetime.now()
    if now.hour < 2:
        pytest.skip("Слишком раннее время суток для стабильного воспроизведения прошедшего времени")

    page.goto(base_url)
    expect(page.locator("#booking-form")).to_be_visible()

    today = date.today().strftime("%Y-%m-%d")
    past_start = (now - timedelta(hours=2)).strftime("%H:%M")
    past_end = (now - timedelta(hours=1, minutes=30)).strftime("%H:%M")

    fill_booking_form(page, booking_date=today, start=past_start, end=past_end)
    submit_form(page)

    # Ищем непустой блок с ошибкой (игнорируем пустые спаны)
    error = page.locator(".field-error:not(:empty), #form-status:not(:empty)").first

    # Если форма НЕ показала ошибку (что и есть наш баг),
    # этот шаг упадет, и тест уйдет в XFAIL. Это правильное поведение.
    expect(error).to_be_visible()
    expect(error).to_contain_text(re.compile("прошл|не может быть", re.I))

    # Убедимся, что успеха нет
    expect(page.locator("#form-status")).not_to_contain_text(
        re.compile("успешн|создан", re.I)
    )