"""Optional live Chromium integration tests. Set ARENA_BROWSER_TEST=1 to run."""
import os
import threading
import time

import pytest
from werkzeug.serving import make_server

from app import create_app
from app.models import db

pytestmark = pytest.mark.skipif(os.getenv("ARENA_BROWSER_TEST") != "1", reason="Browser opt-in")


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    directory = tmp_path_factory.mktemp("arena")
    app = create_app({"SECRET_KEY": "browser-test-key", "RATELIMIT_ENABLED": False},
                     instance_path=str(directory))
    with app.app_context():
        db.create_all()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


@pytest.fixture
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        options = {}
        if os.getenv("ARENA_CHROMIUM"):
            options["executable_path"] = os.environ["ARENA_CHROMIUM"]
            options["args"] = ["--no-sandbox", "--disable-gpu"]
        browser = playwright.chromium.launch(**options)
        yield browser
        browser.close()


def move(page, origin, destination):
    page.locator(f'[data-square="{origin}"]').click()
    page.locator(f'[data-square="{destination}"]').click()


def test_browser_two_accounts_room_websocket_and_reload(live, browser):
    first, second = browser.new_page(), browser.new_page()
    for page, username in [(first, "browser_alice"), (second, "browser_bob")]:
        page.goto(live + "/register")
        page.locator('[name="name"]').fill(username)
        page.locator('[name="password"]').fill("browser-password")
        page.locator('form.stack button').click()
        page.wait_for_url("**/dashboard")
    first.goto(live + "/play/online")
    frames = []
    first.on("websocket", lambda socket: socket.on("framereceived", lambda frame: frames.append(frame)))
    first.reload()
    first.locator('#setup [name="time"]').select_option("5+3")
    first.locator('#setup [value="create"]').click()
    first.locator("#invite").wait_for()
    invitation = first.locator("#invite-url").input_value()
    second.goto(invitation)
    second.locator("#export").wait_for()
    first.wait_for_function("document.querySelector('#invite').hidden")
    move(first, "e2", "e4")
    second.locator('[data-square="e4"] img').wait_for()
    move(second, "e7", "e5")
    first.locator('[data-square="e5"] img').wait_for()
    second.reload()
    second.locator('[data-square="e5"] img').wait_for()
    deadline = time.monotonic() + 3
    while not any(isinstance(frame, str) and "game_updated" in frame for frame in frames) and time.monotonic() < deadline:
        first.wait_for_timeout(100)
    assert any(isinstance(frame, str) and "game_updated" in frame for frame in frames)


def test_browser_mobile_local_and_computer(live, browser):
    page = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page.goto(live + "/play/local")
    assert page.locator("html").get_attribute("dir") == "rtl"
    page.locator('form[action="/language"] button').click()
    assert page.locator("html").get_attribute("dir") == "ltr"
    page.locator('#setup [value="create"]').click()
    page.locator("#export").wait_for()
    move(page, "e2", "e4")
    page.locator("#moves button").first.wait_for()
    assert page.locator('[data-square="e4"] img').count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.goto(live + "/play/computer")
    page.locator('[name="level"]').select_option("1")
    page.locator('#setup [value="create"]').click()
    page.locator("#export").wait_for()
    move(page, "d2", "d4")
    page.locator("#moves button").nth(1).wait_for()


def test_pwa_offline_fallback(live, browser):
    context = browser.new_context()
    page = context.new_page()
    page.goto(live)
    deadline = time.monotonic() + 5
    while not page.evaluate("Boolean(navigator.serviceWorker.controller)") and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    assert page.evaluate("Boolean(navigator.serviceWorker.controller)")
    context.set_offline(True)
    page.goto(live + "/play/local")
    assert page.get_by_text("The server is unreachable.", exact=False).is_visible()
