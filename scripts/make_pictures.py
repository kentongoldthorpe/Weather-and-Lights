"""Remake the slides' weather pictures from the web page's drawings.

Run this after changing templates/pictures.html:  uv run python scripts/make_pictures.py
It needs Google Chrome on a Mac.
"""

import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
WEB = Path(__file__).parent.parent / "src/weather_light/web"


def make(name: str) -> None:
    drawings = (WEB / "templates/pictures.html").read_text()
    style = (WEB / "static/style.css").read_text().replace("@media screen", "@media tv")
    page = (
        f"<!doctype html><style>{style} body{{padding:0;background:none}}</style>"
        f'{drawings}<svg width="480" height="340" style="display:block">'
        f'<use href="#{name}"/></svg>'
    )
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "page.html"
        source.write_text(page)
        subprocess.run(  # noqa: S603 - fixed arguments
            [
                CHROME,
                "--headless=new",
                f"--user-data-dir={folder}/profile",
                "--hide-scrollbars",
                "--default-background-color=00000000",
                "--window-size=480,340",
                f"--screenshot={WEB / 'pictures' / name}.png",
                source.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )


if __name__ == "__main__":
    (WEB / "pictures").mkdir(exist_ok=True)
    found = re.findall(
        r'symbol id="(\w+)"', (WEB / "templates/pictures.html").read_text()
    )
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(make, found))
    print("made", ", ".join(found))
