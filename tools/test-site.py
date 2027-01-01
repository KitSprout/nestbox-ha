#!/usr/bin/env python3
"""Click through the demo (site/) in a browser, as a visitor who follows its marks.

    python3 tools/test-site.py <the built site> <folder for pictures>

In both languages: the tour from its beginning and from each of its steps, by clicking what is marked until every step is
done; that what is written on one side is on the other; the panel's menu, keys and folders; that a question of the panel
wants a y; that the installation's steps lead to the place they speak of; that nothing is wider than the page on a
computer and on a phone; and that no script fails. Needs selenium, Chrome and its driver.
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
import time

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

STEPS = 5


class Quiet(SimpleHTTPRequestHandler):
    """Serves the site without a line for each file."""

    def log_message(self, *_: object) -> None:
        """Say nothing."""


class Visitor:
    """Somebody with the demo open."""

    def __init__(self, address: str, pictures: Path) -> None:
        """Open a browser."""
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
        self.browser = webdriver.Chrome(options=options)
        self.address = address
        self.pictures = pictures

    def open(self, page: str, width: int = 1400, height: int = 1150) -> None:
        """Open a page in a window of this size."""
        size = {"width": width, "height": height, "deviceScaleFactor": 1}
        self.browser.execute_cdp_cmd(
            "Emulation.setDeviceMetricsOverride", size | {"mobile": width < 600}
        )
        self.browser.get(self.address + page)

    def all(self, selector: str) -> list[str]:
        """Return the text of each of these."""
        script = (
            "return Array.from(document.querySelectorAll(arguments[0]),"
            " e => e.textContent.trim())"
        )
        found: list[str] = self.browser.execute_script(script, selector)
        return found

    def click(self, selector: str) -> None:
        """Click the one element that this names."""
        found = self.browser.find_elements(By.CSS_SELECTOR, selector)
        assert len(found) == 1, f"{selector}: {len(found)} of them"
        found[0].click()

    def keys(self, *keys: str) -> None:
        """Press keys in the panel, one after the other, after Ctrl+B."""
        self.browser.find_element(By.ID, "term").send_keys(Keys.CONTROL + "b")
        ActionChains(self.browser).key_up(Keys.CONTROL).perform()
        for key in keys:
            self.browser.switch_to.active_element.send_keys(key)

    def answer(self, text: str) -> None:
        """Type into the panel's open question."""
        self.browser.find_element(By.ID, "field").send_keys(text)

    def until(self, what: str, true: object, seconds: float = 6) -> None:
        """Wait until this holds."""
        end = time.time() + seconds
        assert callable(true)
        while not true():
            assert time.time() < end, f"not so: {what}"
            time.sleep(0.1)

    def picture(self, name: str) -> None:
        """Keep what is to be seen."""
        self.browser.save_screenshot(str(self.pictures / f"{name}.png"))

    def in_view(self) -> bool:
        """Return whether what is marked is on the page, uncovered and at rest.

        Where the devices are one above the other, the page itself goes there.
        """
        script = """
            const marked = document.querySelector(".hot");
            if (!marked) return null;
            const box = marked.getBoundingClientRect();
            const x = box.left + box.width / 2, y = box.top + box.height / 2;
            const hit = document.elementFromPoint(x, y);
            return hit && marked.contains(hit) ? [x, y] : null;
        """
        before = self.browser.execute_script(script)
        time.sleep(0.15)
        return before is not None and before == self.browser.execute_script(script)

    def follow(self) -> int:
        """Click what is marked until the tour is over; return how often."""
        clicks = 0
        while len(self.all("#try .done")) < STEPS:
            self.until("something is marked", lambda: self.all(".hot"))
            assert len(self.all(".hot")) == 1, f"marked: {self.all('.hot')}"
            self.until("what is marked can be seen and clicked", self.in_view)
            try:
                if self.all("input.hot"):
                    self.answer("y")
                    self.until("Enter is marked", lambda: self.all(".row .hot"))
                self.click(".hot")
            except StaleElementReferenceException:
                continue  # Drawn anew just then, as Claude had answered.
            clicks += 1
            assert clicks < 40, "the tour has no end"
        return clicks

    def check_both_sides(self) -> None:
        """Check that the session of the last step is the same on both sides."""
        written = self.all("#app .you")
        assert len(written) == 2, f"on the phone: {written}"
        panel = " ".join(self.all("#browser .pane.on .msg"))
        assert all(line in panel for line in written), f"{written} is not in: {panel}"

    def check_width(self, what: str) -> None:
        """Check that nothing makes the page scroll sideways."""
        script = (
            "return document.documentElement.scrollWidth"
            " - document.documentElement.clientWidth"
        )
        over = self.browser.execute_script(script)
        assert over <= 0, f"{what}: {over} pixels too wide"

    def check_scripts(self) -> None:
        """Check that no script failed and every file was there."""
        failed = [
            line["message"]
            for line in self.browser.get_log("browser")
            if line["level"] == "SEVERE"
        ]
        assert not failed, "\n".join(failed)


def check_steps(visitor: Visitor, name: str) -> None:
    """Go from the installation's steps to the places they speak of.

    Each is marked there, and Enter alone answers a question with no.
    """
    visitor.click('[data-a="show:add"]')
    visitor.until("the panel's top line is marked", lambda: visitor.all(".line.hot"))
    folders = visitor.all("#app .list")
    visitor.until("it can be seen", visitor.in_view)
    visitor.click(".hot")
    visitor.click(".hot")
    visitor.answer(Keys.ENTER)
    visitor.picture(f"{name}-question")
    visitor.answer(Keys.ENTER)
    assert visitor.all("#app .list") == folders
    visitor.follow()
    visitor.click('[data-a="show:integration"]')
    visitor.until("the panel's top line is marked", lambda: visitor.all(".line.hot"))
    visitor.until("it can be seen", visitor.in_view)
    visitor.picture(f"{name}-show")
    visitor.follow()
    visitor.click('[data-a="top"]')
    assert "restart it to load the integration" in " ".join(visitor.all(".ov div"))


def check(visitor: Visitor, page: str, name: str) -> None:
    """Go through the demo in one language."""
    visitor.open(page)
    visitor.check_width("on a computer")
    visitor.picture(f"{name}-begin")
    print(f"{name}: the tour takes {visitor.follow()} clicks")
    visitor.check_both_sides()
    visitor.picture(f"{name}-end")

    for step in range(STEPS):
        visitor.click(f'[data-a="go:{step}"]')
        assert len(visitor.all("#try .done")) == step
        visitor.picture(f"{name}-step-{step + 1}")
        visitor.follow()
        visitor.check_both_sides()

    # Off the way: the tour can always be gone on with.
    visitor.click('[data-a="go:1"]')
    visitor.click('#app [data-a="home"]')
    visitor.follow()
    visitor.click('[data-a="go:4"]')
    visitor.click('[data-a="plus"]')
    visitor.follow()
    visitor.click('[data-a="go:4"]')
    visitor.click(".bar .x")
    visitor.follow()
    visitor.click('[data-a="go:1"]')
    visitor.click('[data-a="top"]')
    visitor.click('.ov [data-a="one:terminal"]')
    visitor.click('[data-a="toggle:terminal"]')
    visitor.follow()

    # The panel by itself: the overview, the menu and its keys, folders, the shell.
    visitor.click("#again")
    visitor.click('[data-a="top"]')
    visitor.picture(f"{name}-overview")
    visitor.click('.ov [data-a="one:terminal"]')
    visitor.click('[data-a="toggle:terminal"]')
    assert "terminal" not in " ".join(visitor.all("#app .list"))
    visitor.keys(Keys.ESCAPE)
    visitor.click('[data-a="top"]')
    visitor.click('.ov [data-a="asking"]')
    visitor.picture(f"{name}-integration")
    visitor.answer(Keys.ENTER)
    visitor.click('[data-a="top"]')
    visitor.click('.ov [data-a="asking"]')
    visitor.answer("y" + Keys.ENTER)
    visitor.click('[data-a="top"]')
    assert "restart it to load the integration" in " ".join(visitor.all(".ov div"))
    visitor.keys(Keys.ESCAPE)
    visitor.click('[data-a="menu"]')
    visitor.picture(f"{name}-menu")
    visitor.click('.box [data-a="split:c"]')
    assert len(visitor.all(".pane")) == 2
    visitor.keys("z")
    assert len(visitor.all(".pane")) == 1
    visitor.keys("z")
    visitor.keys("x", "y")
    assert len(visitor.all(".pane")) == 1
    visitor.click('[data-a="shell"]')
    assert "bash" in " ".join(visitor.all(".bar .on"))
    visitor.click('[data-a="shell"]')
    assert "bash" not in " ".join(visitor.all(".bar .on"))
    visitor.keys(",")
    field = visitor.browser.find_element(By.ID, "field")
    field.clear()
    field.send_keys("mine", Keys.ENTER)
    assert "1:mine" in " ".join(visitor.all(".bar .on"))
    visitor.click(".bar .x")
    visitor.click(".bar .x")
    assert len(visitor.all(".wins > *")) == 1

    check_steps(visitor, name)

    for width in (900, 390):
        visitor.open(page, width)
        visitor.check_width(f"{width} pixels")
        # A visitor scrolls down to the first mark; from there on the page leads.
        visitor.browser.execute_script(
            'document.querySelector(".hot")'
            '.scrollIntoView({block: "center", behavior: "instant"})'
        )
        visitor.follow()
        visitor.check_width(f"{width} pixels, at the end")
        visitor.picture(f"{name}-{width}")
    visitor.check_scripts()


def main() -> None:
    """Serve the site and visit it."""
    site, pictures = sys.argv[1], Path(sys.argv[2])
    pictures.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=site))
    Thread(target=server.serve_forever, daemon=True).start()
    visitor = Visitor(f"http://127.0.0.1:{server.server_port}/", pictures)
    try:
        check(visitor, "", "en")
        check(visitor, "zh-TW/", "zh-TW")
    except BaseException:
        visitor.picture("failed")
        raise
    finally:
        visitor.browser.quit()
    print("the demo: as expected")


if __name__ == "__main__":
    main()
