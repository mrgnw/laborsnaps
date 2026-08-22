# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx", "playwright", "pillow"]
# ///
import io
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
PORT = 8645
BASE = f'http://127.0.0.1:{PORT}'
tmp = tempfile.mkdtemp(prefix='lsn-e2e-')
srv = subprocess.Popen(
	['uv', 'run', str(ROOT / 'server' / 'main.py')],
	env={**os.environ, 'LSN_PORT': str(PORT), 'LSN_DATA': tmp},
	stdout=subprocess.DEVNULL,
	stderr=subprocess.STDOUT,
)

fails = []


def check(label, cond, detail=''):
	print(('PASS' if cond else 'FAIL'), label, detail)
	if not cond:
		fails.append(label)


try:
	for _ in range(60):
		try:
			httpx.get(f'{BASE}/api/state', timeout=2)
			break
		except Exception:
			time.sleep(1)

	def upload(names, folder='samples'):
		files = [
			('files', (f'{n}.jpeg', (ROOT / folder / f'{n}.jpeg').read_bytes(), 'image/jpeg')) for n in names
		]
		httpx.post(f'{BASE}/api/snaps', files=files, timeout=60).raise_for_status()

	def upload_bytes(name, data):
		httpx.post(
			f'{BASE}/api/snaps', files=[('files', (name, data, 'image/jpeg'))], timeout=60
		).raise_for_status()

	def drain(timeout=300):
		deadline = time.time() + timeout
		while time.time() < deadline:
			s = httpx.get(f'{BASE}/api/state', timeout=10).json()
			if not any(x['status'] == 'pending' for x in s['inbox']):
				return s
			time.sleep(2)
		raise TimeoutError('inbox did not drain')

	def snaps_of(s, idents):
		by_ident = {p['identifier']: len(p['snaps']) for p in s['pages']}
		return [by_ident.get(i, 0) for i in idents]

	upload(['IMG_6924', 'IMG_6928', 'IMG_6942', 'IMG_6947', 'IMG_6948', 'IMG_6951'])
	s = drain()
	check(
		'6 new photos auto-append, nothing to declare',
		len(s['pages']) == 6 and not s['inbox'],
		f'pages={len(s["pages"])} inbox={len(s["inbox"])}',
	)

	upload(['IMG_6923'])
	s = drain()
	check(
		'new photo appends as one page', len(s['pages']) == 7 and not s['inbox'], f'pages={len(s["pages"])}'
	)
	combined = next(p for p in s['pages'] if p['identifier'] == 'p.7')
	httpx.post(f'{BASE}/api/pages/{combined["id"]}/split').raise_for_status()
	s = httpx.get(f'{BASE}/api/state').json()
	check(
		'split-after-upload turns it into two pages',
		len(s['pages']) == 8 and snaps_of(s, ['p.7', 'p.8']) == [2, 1],
		f'pages={len(s["pages"])} snaps={snaps_of(s, ["p.7", "p.8"])}',
	)

	upload(['IMG_6924', 'IMG_6947', 'IMG_6951'], folder='/tmp/lsn_warped')
	s = drain()
	check(
		'warped re-shots update right pages',
		snaps_of(s, ['p.1', 'p.4', 'p.6']) == [2, 2, 2] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["p.1", "p.4", "p.6"])} pages={len(s["pages"])} inbox={len(s["inbox"])}',
	)

	upload(['IMG_6923'], folder='/tmp/lsn_warped')
	s = drain()
	check(
		'warped spread re-shot updates both split pages',
		snaps_of(s, ['p.7', 'p.8']) == [3, 2] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["p.7", "p.8"])} pages={len(s["pages"])}',
	)

	r = httpx.patch(f'{BASE}/api/pages/1', json={'identifier': 'languages'}).json()
	s = httpx.get(f'{BASE}/api/state').json()
	check('identifier rename', any(p['identifier'] == 'languages' for p in s['pages']))

	page1 = next(p for p in s['pages'] if p['id'] == 1)
	old_at = page1['snaps'][-1]['at']
	httpx.post(f'{BASE}/api/pages/1/restore', json={'at': old_at})
	s = httpx.get(f'{BASE}/api/state').json()
	page1 = next(p for p in s['pages'] if p['id'] == 1)
	check(
		'restore old snap',
		len(page1['snaps']) == 3 and page1['snaps'][0]['file'] == page1['snaps'][-1]['file'],
	)

	a = Image.open('/tmp/lsn_warped/IMG_6924.jpeg')
	b = Image.open('/tmp/lsn_warped/IMG_6947.jpeg')
	w = min(a.width, b.width)
	a = a.resize((w, a.height * w // a.width))
	b = b.resize((w, b.height * w // b.width))
	stack = Image.new('RGB', (w, a.height + b.height))
	stack.paste(a, (0, 0))
	stack.paste(b, (0, a.height))
	buf = io.BytesIO()
	stack.save(buf, 'JPEG')
	upload_bytes('stacked.jpeg', buf.getvalue())
	s = drain()
	check(
		'mixed: two known singles arriving stacked as a spread update both',
		snaps_of(s, ['languages', 'p.4']) == [4, 3] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["languages", "p.4"])} pages={len(s["pages"])}',
	)

	upload(['IMG_6947'], folder='/tmp/lsn_warped')
	s = drain()
	check(
		'mixed: known single re-shot stays one page',
		snaps_of(s, ['p.4']) == [4] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["p.4"])} pages={len(s["pages"])}',
	)

	from PIL import ImageOps

	full = ImageOps.exif_transpose(Image.open(ROOT / 'samples' / 'IMG_6924.jpeg'))
	half = full.crop((0, 0, full.width, full.height // 2))
	buf = io.BytesIO()
	half.save(buf, 'JPEG')
	upload_bytes('half_of_combined.jpeg', buf.getvalue())
	s = drain()
	row = next((x for x in s['inbox'] if x['status'] == 'unsure'), None)
	check(
		'photo of one member of a combined page goes to sorting, not silent overwrite',
		row is not None and len(s['pages']) == 8 and snaps_of(s, ['languages']) == [4],
		f'inbox={[(x["status"]) for x in s["inbox"]]} snaps={snaps_of(s, ["languages"])}',
	)

	with sync_playwright() as pw:
		browser = pw.chromium.launch()
		page = browser.new_page()
		page.goto(BASE)
		page.wait_for_selector('.stack', timeout=10_000)
		check(
			'UI shows one collapsed notebook stack, no loose pages',
			page.locator('.stack:not(.ghost)').count() == 1 and page.locator('.cell').count() == 0,
		)
		page.click('.stack >> nth=0')
		page.wait_for_function('document.querySelectorAll(".cell").length >= 8', timeout=5_000)
		check('UI stack expands pages into the same grid', True)
		page.screenshot(path='/tmp/lsn_poc.png', full_page=True)
		page.on('dialog', lambda d: d.accept('second notebook'))
		page.click('.stack.ghost')
		page.wait_for_function('document.querySelectorAll(".stack").length === 3', timeout=5_000)
		check('UI add notebook via ghost tile', True)
		page.click('.stack >> nth=0')
		page.wait_for_function('document.querySelectorAll(".cell").length === 0', timeout=5_000)
		check('UI stack collapses back', True)
		page.click('.stack >> nth=1')
		page.wait_for_selector('.nbdel', timeout=5_000)
		page.click('.nbdel')
		page.wait_for_function('document.querySelectorAll(".stack").length === 2', timeout=5_000)
		check('UI delete notebook', True)
		browser.close()
finally:
	srv.terminate()

sys.exit(1 if fails else 0)
