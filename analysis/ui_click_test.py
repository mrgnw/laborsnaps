# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
	browser = pw.chromium.launch()
	page = browser.new_page()
	page.on('console', lambda m: print('console:', m.text[:200]))
	page.on('pageerror', lambda e: print('pageerror:', str(e)[:300]))
	page.route('**/opencv.js', lambda r: r.abort())
	page.goto('http://127.0.0.1:8642/index.html', wait_until='domcontentloaded')
	blocker = page.evaluate("""() => {
		const el = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
		return el ? el.id || el.tagName : 'none';
	}""")
	print('element at center:', blocker)
	page.fill('#nbname', 'click test')
	page.click('button.quiet', timeout=3000)
	try:
		page.wait_for_selector('.nb', timeout=3000)
	except Exception:
		diag = page.evaluate("""async () => ({
			nbs: state.notebooks.length,
			view: state.view,
			dbOpen: !!db,
			inDb: await getAll('notebooks').then(r => r.length).catch(e => String(e)),
			appHtml: document.querySelector('#app').innerHTML.slice(0, 150),
		})""")
		print('diag:', diag)
		raise
	print('PASS: add clicked, notebook card rendered')
	browser.close()
	sys.exit(0)
