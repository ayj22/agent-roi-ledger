"""Start the app, walk through it in a headless browser with a live brief, and save screenshots and an animated GIF to docs/."""
import io
import subprocess  # starts this project's own app  # nosec B404
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS, PORT = ROOT / "docs", 8599
SIZE = (1280, 940)
OUT_WIDTH = 960


def wait_for(url: str, seconds: int = 60) -> None:
    for _ in range(seconds):
        try:
            urllib.request.urlopen(url, timeout=2)  # a fixed http://localhost address  # nosec B310
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError("the app did not start")


def captioned(png: bytes, caption: str) -> Image.Image:
    """The screenshot scaled down, with a caption bar that says what the viewer is looking at."""
    shot = Image.open(io.BytesIO(png)).convert("RGB")
    height = round(shot.height * OUT_WIDTH / shot.width)
    frame = Image.new("RGB", (OUT_WIDTH, height + 48), (20, 22, 43))
    frame.paste(shot.resize((OUT_WIDTH, height), Image.LANCZOS), (0, 0))
    draw = ImageDraw.Draw(frame)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default(22)
    width = draw.textlength(caption, font=font)
    draw.text(((OUT_WIDTH - width) / 2, height + 11), caption, font=font, fill=(255, 255, 255))
    return frame


def main() -> None:
    server = subprocess.Popen(  # fixed arguments  # nosec B603
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "roi" / "app.py"), "--server.headless", "true",
         "--server.port", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    frames: list[tuple[Image.Image, int]] = []      # (picture, milliseconds on screen)
    try:
        wait_for(f"http://localhost:{PORT}/_stcore/health")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]}, color_scheme="light")
            page.goto(f"http://localhost:{PORT}", wait_until="networkidle")
            page.get_by_text("What moves the answer").wait_for(timeout=60_000)
            time.sleep(3)

            def snap(name: str, caption: str, ms: int) -> None:
                png = page.screenshot()
                if name:
                    (DOCS / f"{name}.png").write_bytes(png)
                    print("captured", name)
                frames.append((captioned(png, caption), ms))

            def scroll_to(text: str, offset: int = 40) -> None:
                """Glide to a section, so the viewer can follow where the page went."""
                target = page.get_by_text(text, exact=True).first
                distance = target.bounding_box()["y"] - offset
                for step in range(1, 6):
                    page.evaluate(f"() => document.querySelector('[data-testid=stMain]').scrollBy(0, {distance / 5})")
                    time.sleep(0.15)
                    if step < 5:
                        snap("", "…", 160)
                time.sleep(1)

            snap("overview", "1 of 5 · Do your AI agents pay for themselves?", 6000)
            page.get_by_text("Low", exact=True).click()
            page.get_by_text("Calculating…").wait_for(state="hidden")
            time.sleep(2.5)
            snap("low", "2 of 5 · Test a cautious scenario: the answer can change", 5500)
            page.get_by_text("Base", exact=True).click()
            time.sleep(2.5)
            scroll_to("By agent")
            snap("agents", "3 of 5 · See which agent pays back and which does not", 6000)
            scroll_to("Value by kind of task")
            snap("drivers", "4 of 5 · Find the assumption that matters most", 6000)
            scroll_to("Executive brief")
            page.get_by_role("button", name="Write brief with OpenAI").click()
            started = time.monotonic()
            done = page.locator(".brief")
            while time.monotonic() - started < 120 and not done.count():
                snap("", "5 of 5 · Writing a brief and checking every figure…", 450)
                page.wait_for_timeout(500)
            done.wait_for(timeout=10_000)
            time.sleep(1.5)
            scroll_to("Executive brief")
            snap("brief", "5 of 5 · A brief that may only use the computed figures", 8000)
            browser.close()
    finally:
        server.terminate()
    images = [image.quantize(colors=160, method=Image.MEDIANCUT, dither=Image.Dither.NONE) for image, _ in frames]
    durations = [ms for _, ms in frames]
    images[0].save(DOCS / "demo.gif", save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True)
    print(f"docs/demo.gif {(DOCS / 'demo.gif').stat().st_size // 1024} KB, {len(images)} frames, {sum(durations) / 1000:.0f} s")


if __name__ == "__main__":
    main()
