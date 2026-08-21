# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
import http.server
import threading

from playwright.sync_api import sync_playwright

PORT = 8643
hits = []

HTML = b"""<!doctype html><meta charset="utf-8">
<script src="https://docs.opencv.org/4.x/opencv.js"></script>
<script>
(async () => {
	for (let i = 0; i < 600; i++) {
		if (typeof cv !== 'undefined' && cv.Mat) break;
		if (typeof cv !== 'undefined' && typeof cv.then === 'function' && !window.hooked) {
			window.hooked = true; cv.then(m => { cv = m; });
		}
		await new Promise(r => setTimeout(r, 100));
	}
	const has = n => (typeof cv[n] === 'function' || typeof cv[n] === 'object') ? 'yes' : 'no';
	fetch(`/probe-SIFT-${has('SIFT')}-AKAZE-${has('AKAZE')}-BFL2-${cv.NORM_L2 !== undefined ? 'yes' : 'no'}-adaptive-${typeof cv.adaptiveThreshold === 'function' ? 'yes' : 'no'}`);
})();
</script>"""


class H(http.server.BaseHTTPRequestHandler):
	def do_GET(self):
		hits.append(self.path)
		body = HTML if self.path == '/' else b'ok'
		self.send_response(200)
		self.send_header('Content-Type', 'text/html')
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *a):
		pass


srv = http.server.HTTPServer(('127.0.0.1', PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as pw:
	browser = pw.webkit.launch()
	page = browser.new_page()
	page.goto(f'http://127.0.0.1:{PORT}/', wait_until='domcontentloaded')
	import time

	deadline = time.time() + 60
	while time.time() < deadline and not any('probe' in h for h in hits):
		time.sleep(1)
	browser.close()

print([h for h in hits if 'probe' in h] or 'no probe response')
