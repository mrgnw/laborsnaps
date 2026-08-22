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

	def upload(names, mode, folder='samples'):
		files = [
			('files', (f'{n}.jpeg', (ROOT / folder / f'{n}.jpeg').read_bytes(), 'image/jpeg')) for n in names
		]
		httpx.post(f'{BASE}/api/snaps', files=files, data={'mode': mode}, timeout=60).raise_for_status()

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

	upload(['IMG_6924', 'IMG_6928', 'IMG_6942', 'IMG_6947', 'IMG_6948', 'IMG_6951'], 'single')
	s = drain()
	check(
		'6 distinct pages appended',
		len(s['pages']) == 6 and not s['inbox'],
		f'pages={len(s["pages"])} inbox={len(s["inbox"])}',
	)

	upload(['IMG_6923'], 'spread')
	s = drain()
	check('spread split into 2 pages', len(s['pages']) == 8 and not s['inbox'], f'pages={len(s["pages"])}')

	upload(['IMG_6924', 'IMG_6947', 'IMG_6951'], 'single', folder='/tmp/lsn_warped')
	s = drain()
	check(
		'warped re-shots update right pages',
		snaps_of(s, ['p.1', 'p.4', 'p.6']) == [2, 2, 2] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["p.1", "p.4", "p.6"])} pages={len(s["pages"])} inbox={len(s["inbox"])}',
	)

	upload(['IMG_6923'], 'single', folder='/tmp/lsn_warped')
	s = drain()
	check(
		'warped spread uploaded as single still updates both halves',
		snaps_of(s, ['p.7', 'p.8']) == [2, 2] and len(s['pages']) == 8,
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
	httpx.post(
		f'{BASE}/api/snaps',
		files=[('files', ('stacked.jpeg', buf.getvalue(), 'image/jpeg'))],
		data={'mode': 'single'},
		timeout=60,
	).raise_for_status()
	s = drain()
	check(
		'mixed: two known singles stacked as spread, uploaded as single, update both',
		snaps_of(s, ['languages', 'p.4']) == [4, 3] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["languages", "p.4"])} pages={len(s["pages"])}',
	)

	upload(['IMG_6947'], 'spread', folder='/tmp/lsn_warped')
	s = drain()
	check(
		'mixed: known single uploaded as spread stays one page',
		snaps_of(s, ['p.4']) == [4] and len(s['pages']) == 8,
		f'snaps={snaps_of(s, ["p.4"])} pages={len(s["pages"])}',
	)

	with sync_playwright() as pw:
		browser = pw.chromium.launch()
		page = browser.new_page()
		page.goto(BASE)
		page.wait_for_selector('.nb', timeout=10_000)
		check('UI renders notebook card', page.locator('.nb').count() == 1)
		page.fill('#nbname', 'second notebook')
		page.click('button.quiet')
		page.wait_for_function("document.querySelectorAll('.nb').length === 2", timeout=5_000)
		check('UI add notebook', True)
		page.click('.nb')
		page.wait_for_selector('.cell', timeout=5_000)
		check('UI notebook grid shows pages', page.locator('.cell').count() >= 8)
		browser.close()
finally:
	srv.terminate()

sys.exit(1 if fails else 0)
