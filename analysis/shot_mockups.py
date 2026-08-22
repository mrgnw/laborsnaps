# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MOCKUPS = Path(__file__).parent.parent / 'mockups'
OUT = Path('/tmp/lsn_mockshots')
OUT.mkdir(exist_ok=True)

with sync_playwright() as pw:
	browser = pw.chromium.launch()
	page = browser.new_page(viewport={'width': 1500, 'height': 1000})
	for f in sorted(MOCKUPS.glob('m*.html')):
		page.goto(f.as_uri())
		page.wait_for_timeout(700)
		page.screenshot(path=OUT / f'{f.stem}.png', full_page=True)
		print(f.stem)
	browser.close()
print('->', OUT, file=sys.stderr)
