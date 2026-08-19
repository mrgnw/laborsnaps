# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
import sys
import time

from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:8642/index.html?report'
LOG = sys.argv[1]

E2E = r"""
indexedDB.deleteDatabase('laborsnaps-poc');
const e2ePing = m => fetch('/e2e-' + m).catch(() => {});
function e2ePage(lines, shift = 0) {
	const c = document.createElement('canvas');
	c.width = 600; c.height = 800;
	const x = c.getContext('2d');
	x.fillStyle = '#faf8f2'; x.fillRect(0, 0, 600, 800);
	x.strokeStyle = '#d8d2c6';
	for (let y = 60; y < 800; y += 40) { x.beginPath(); x.moveTo(30, y); x.lineTo(570, y); x.stroke(); }
	x.fillStyle = '#1a1a2e'; x.font = '26px cursive';
	lines.forEach((t, i) => x.fillText(t, 44 + shift, 54 + i * 40 + shift));
	return new Promise(r => c.toBlob(b => r(new File([b], 'e2e.jpg', { type: 'image/jpeg' })), 'image/jpeg', 0.85));
}
window.addEventListener('load', async () => {
	for (let i = 0; i < 900 && !(window.cvOk ?? cvOk); i++) await new Promise(r => setTimeout(r, 100));
	try {
		const A = ['groceries', 'eggs + oat milk', 'call dentist', 'fix bike tube'];
		const B = ['sketch: garden', 'raised beds x3', 'drip line?', 'tomatoes basil'];
		const C = ['meeting notes', 'ship poc friday', 'ask m about api', 'budget: 40h'];
		await importFiles([await e2ePage(A), await e2ePage(B), await e2ePage(C)]);
		e2ePing('step1-' + state.proposals.map(p => p.mode).join(','));
		await ui.confirm();
		e2ePing('saved1-pages-' + state.pages.length);
		const A2 = await e2ePage([...A, 'NEW: buy stamps'], 9);
		const D = await e2ePage(['recipe: dal', 'red lentils 2c', 'cumin mustard seed', 'simmer 25min']);
		await importFiles([A2, D]);
		e2ePing('step2-' + state.proposals.map(p => `${p.mode}:${p.pageId ?? 'x'}:${p.flag}:` + p.candidates.map(c => c.inliers).join('_')).join(','));
		await ui.confirm();
		const p1 = state.pages[0];
		e2ePing(`final-pages-${state.pages.length}-p1snaps-${p1.snaps.length}`);
	} catch (err) {
		e2ePing('error-' + String(err).slice(0, 80).replace(/[^a-zA-Z0-9]/g, '_'));
	}
});
"""

with sync_playwright() as pw:
	browser = pw.webkit.launch()
	page = browser.new_page()
	page.add_init_script(E2E)
	page.goto(URL, wait_until='domcontentloaded')
	deadline = time.time() + 120
	while time.time() < deadline:
		time.sleep(3)
		tail = open(LOG).read()
		if '/e2e-final' in tail or '/e2e-error' in tail:
			break
	browser.close()

import re

marks = re.findall(r'GET /(e2e-[^ ]+|selftest-\w+|mark-[\w-]+)', open(LOG).read())
for m in marks[-12:]:
	print(m)
