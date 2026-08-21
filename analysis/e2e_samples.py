# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
import http.server
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8644
ROOT = Path(__file__).parent.parent
pings = []

DRIVER = r"""
indexedDB.deleteDatabase('laborsnaps-poc');
const e2ePing = m => fetch('/e2e-' + m).catch(() => {});
const grab = async url =>
	new File([await (await fetch(url)).blob()], url.split('/').pop(), { type: 'image/jpeg' });
const drain = async () => {
	while (state.inbox.some(x => x.status === 'pending') || processing)
		await new Promise(r => setTimeout(r, 500));
};
const snapsOf = ids => ids.map(id => state.pages.find(p => p.identifier === id)?.snaps.length ?? 0).join(',');
window.addEventListener('load', async () => {
	for (let i = 0; i < 1800 && !(typeof cvOk !== 'undefined' && cvOk); i++)
		await new Promise(r => setTimeout(r, 100));
	try {
		localStorage.setItem('captureMode', 'single');
		const A = ['IMG_6924', 'IMG_6928', 'IMG_6942', 'IMG_6947', 'IMG_6948', 'IMG_6951'];
		await importFiles(await Promise.all(A.map(n => grab(`/samples/${n}.jpeg`))));
		await drain();
		e2ePing(`s1-pages-${state.pages.length}-unsure-${state.inbox.length}`);
		localStorage.setItem('captureMode', 'spread');
		await importFiles([await grab('/samples/IMG_6923.jpeg')]);
		await drain();
		e2ePing(`s2-pages-${state.pages.length}-unsure-${state.inbox.length}`);
		localStorage.setItem('captureMode', 'single');
		const W = ['IMG_6924', 'IMG_6947', 'IMG_6951'];
		await importFiles(await Promise.all(W.map(n => grab(`/warped/${n}.jpeg`))));
		await drain();
		e2ePing(`s3-snaps-${snapsOf(['p.1', 'p.4', 'p.6'])}-pages-${state.pages.length}-unsure-${state.inbox.length}`);
		localStorage.setItem('captureMode', 'spread');
		await importFiles([await grab('/warped/IMG_6923.jpeg')]);
		await drain();
		e2ePing(`s4-snaps-${snapsOf(['p.7', 'p.8'])}-pages-${state.pages.length}-unsure-${state.inbox.length}`);
		e2ePing('done');
	} catch (err) {
		e2ePing('error-' + String(err).slice(0, 100).replace(/[^a-zA-Z0-9]/g, '_'));
	}
});
"""


class H(http.server.SimpleHTTPRequestHandler):
	def __init__(self, *a, **kw):
		super().__init__(*a, directory=str(ROOT / 'poc'), **kw)

	def do_GET(self):
		if self.path.startswith('/e2e-'):
			pings.append(self.path)
			self.send_response(200)
			self.end_headers()
			return
		for prefix, base in (('/samples/', ROOT / 'samples'), ('/warped/', Path('/tmp/lsn_warped'))):
			if self.path.startswith(prefix):
				f = base / self.path[len(prefix) :]
				self.send_response(200)
				self.send_header('Content-Type', 'image/jpeg')
				self.end_headers()
				self.wfile.write(f.read_bytes())
				return
		super().do_GET()

	def log_message(self, *a):
		pass


srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as pw:
	browser = pw.webkit.launch()
	page = browser.new_page()
	page.add_init_script(DRIVER)
	page.goto(f'http://127.0.0.1:{PORT}/index.html', wait_until='domcontentloaded')
	deadline = time.time() + 600
	while time.time() < deadline and not any('done' in p or 'error' in p for p in pings):
		time.sleep(3)
	browser.close()

for p in pings:
	print(p)
