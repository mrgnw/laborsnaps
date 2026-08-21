# /// script
# requires-python = ">=3.12"
# dependencies = ["fastapi", "uvicorn", "python-multipart", "opencv-python-headless~=4.11", "numpy", "pillow", "pillow-heif"]
# ///
import io
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np
import uvicorn
from fastapi import Body, FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

PORT = int(os.environ.get('LSN_PORT', '8642'))
DATA = Path(os.environ.get('LSN_DATA', str(Path(__file__).parent / 'data')))
SNAPS = DATA / 'snaps'
POC = Path(__file__).parent.parent / 'poc'
SNAPS.mkdir(parents=True, exist_ok=True)

# calibrated on samples/ via analysis/validate.py (SIFT): true matches 33-2900, false floor <=30
MATCH = {
	'ratio': 0.7,
	'ransac': 5.0,
	'dim': 1600,
	'min_good': 10,
	'confident': 60,
	'unsure': 25,
	'hull': 120 * 120,
}


@contextmanager
def db():
	# sqlite3's own context manager never closes the connection — that leaked fds
	# until accept() died with EMFILE under the frontend's polling
	c = sqlite3.connect(DATA / 'laborsnaps.db', check_same_thread=False)
	c.row_factory = sqlite3.Row
	c.execute('PRAGMA journal_mode=WAL')
	try:
		yield c
		c.commit()
	except Exception:
		c.rollback()
		raise
	finally:
		c.close()


with db() as c:
	c.executescript("""
		CREATE TABLE IF NOT EXISTS notebooks(id INTEGER PRIMARY KEY, name TEXT, at REAL);
		CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, notebook_id INT, seq INT, identifier TEXT);
		CREATE TABLE IF NOT EXISTS snaps(id INTEGER PRIMARY KEY, page_id INT, file TEXT, at REAL);
		CREATE TABLE IF NOT EXISTS inbox(id INTEGER PRIMARY KEY, file TEXT, name TEXT, mode TEXT,
			notebook_id INT, status TEXT, at REAL, props TEXT);
	""")

# ---------- matcher (port of analysis/validate.py) ----------
sift = cv2.SIFT_create(nfeatures=2000)
bf = cv2.BFMatcher(cv2.NORM_L2)
feat_cache = {}


def gray_of(file):
	return cv2.imread(str(SNAPS / file), cv2.IMREAD_GRAYSCALE)


def features(gray):
	ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
	ink = cv2.dilate(ink, np.ones((13, 13), np.uint8))
	return sift.detectAndCompute(gray, ink)


def page_features(page_id, file):
	cached = feat_cache.get(page_id)
	if cached and cached[0] == file:
		return cached[1], cached[2]
	kp, des = features(gray_of(file))
	feat_cache[page_id] = (file, kp, des)
	return kp, des


def sane_homography(H, src_in, dst_in):
	if H is None:
		return False
	det = H[0, 0] * H[1, 1] - H[0, 1] * H[1, 0]
	if not 0.04 < det < 25 or abs(H[2, 0]) > 0.002 or abs(H[2, 1]) > 0.002:
		return False
	return all(
		len(p) >= 4 and cv2.contourArea(cv2.convexHull(p.astype(np.float32))) >= MATCH['hull']
		for p in (src_in, dst_in)
	)


def compare(fa, fb):
	(kpa, desa), (kpb, desb) = fa, fb
	if desa is None or desb is None or len(desa) < 2 or len(desb) < 2:
		return 0, 0
	good = [m for m, n in bf.knnMatch(desa, desb, k=2) if m.distance < MATCH['ratio'] * n.distance]
	if len(good) < MATCH['min_good']:
		return 0, len(good)
	src = np.float32([kpa[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
	dst = np.float32([kpb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
	H, mask = cv2.findHomography(src, dst, cv2.RANSAC, MATCH['ransac'])
	if mask is None:
		return 0, len(good)
	inl = mask.ravel().astype(bool)
	if not sane_homography(H, src[inl].reshape(-1, 2), dst[inl].reshape(-1, 2)):
		return 0, len(good)
	return int(inl.sum()), len(good)


def analyze(file, notebook_id):
	fq = features(gray_of(file))
	with db() as c:
		rows = c.execute("""SELECT p.id, s.file FROM pages p JOIN snaps s ON s.page_id = p.id
			WHERE s.at = (SELECT MAX(at) FROM snaps WHERE page_id = p.id)""").fetchall()
	cands = []
	for r in rows:
		inliers, good = compare(fq, page_features(r['id'], r['file']))
		if good:
			cands.append({'pageId': r['id'], 'inliers': inliers, 'good': good})
	cands.sort(key=lambda x: (-x['inliers'], -x['good']))
	best, second = (cands + [None, None])[0], (cands + [None, None])[1]
	margin = lambda k: best and (not second or best['inliers'] >= k * second['inliers'])
	if best and best['inliers'] >= MATCH['confident'] and margin(3):
		d = {'mode': 'update', 'pageId': best['pageId'], 'flag': 'ok'}
	elif best and best['inliers'] >= MATCH['unsure'] and margin(2):
		d = {'mode': 'update', 'pageId': best['pageId'], 'flag': 'warn'}
	else:
		d = {'mode': 'new', 'notebookId': notebook_id, 'flag': 'new'}
	return {**d, 'candidates': cands[:3]}


# ---------- ingest / apply ----------
def ingest(data, name):
	img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB')
	img.thumbnail((MATCH['dim'], MATCH['dim']))
	fname = f'{time.time_ns()}-{Path(name).stem}.jpg'[:120]
	img.save(SNAPS / fname, quality=80)
	return fname


def split_file(file, name):
	img = cv2.imread(str(SNAPS / file))
	h, w = img.shape[:2]
	halves = (
		[(img[: h // 2], 'top'), (img[h // 2 :], 'bottom')]
		if h >= w
		else [(img[:, : w // 2], 'left'), (img[:, w // 2 :], 'right')]
	)
	units = []
	for arr, label in halves:
		f = f'{Path(file).stem}_{label}.jpg'
		cv2.imwrite(str(SNAPS / f), arr)
		units.append({'file': f, 'name': f'{name} · {label}', 'partLabel': label})
	return units


def default_notebook(preferred):
	with db() as c:
		if preferred and c.execute('SELECT id FROM notebooks WHERE id = ?', (preferred,)).fetchone():
			return preferred
		row = c.execute('SELECT id FROM notebooks ORDER BY id LIMIT 1').fetchone()
		if row:
			return row['id']
		return c.execute(
			'INSERT INTO notebooks(name, at) VALUES (?, ?)', ('First notebook', time.time())
		).lastrowid


def apply_prop(p):
	now = time.time()
	with db() as c:
		if p['mode'] == 'update':
			c.execute('INSERT INTO snaps(page_id, file, at) VALUES (?, ?, ?)', (p['pageId'], p['file'], now))
		else:
			nb = default_notebook(p.get('notebookId'))
			seq = (
				c.execute('SELECT MAX(seq) m FROM pages WHERE notebook_id = ?', (nb,)).fetchone()['m'] or 0
			) + 1
			pid = c.execute(
				'INSERT INTO pages(notebook_id, seq, identifier) VALUES (?, ?, ?)', (nb, seq, f'p.{seq}')
			).lastrowid
			c.execute('INSERT INTO snaps(page_id, file, at) VALUES (?, ?, ?)', (pid, p['file'], now))


# ---------- background worker ----------
wake = threading.Event()


def process_item(row):
	units = (
		split_file(row['file'], row['name'])
		if row['mode'] == 'spread'
		else [{'file': row['file'], 'name': row['name']}]
	)
	props = [{**u, **analyze(u['file'], row['notebook_id'])} for u in units]
	with db() as c:
		if any(p['flag'] == 'warn' for p in props):
			c.execute(
				'UPDATE inbox SET status = ?, props = ? WHERE id = ?',
				('unsure', json.dumps(props), row['id']),
			)
		else:
			for p in props:
				apply_prop(p)
			c.execute('DELETE FROM inbox WHERE id = ?', (row['id'],))


def worker():
	while True:
		with db() as c:
			row = c.execute("SELECT * FROM inbox WHERE status = 'pending' ORDER BY id LIMIT 1").fetchone()
		if row is None:
			wake.wait(timeout=2)
			wake.clear()
			continue
		try:
			process_item(dict(row))
		except Exception as e:
			print('worker failed on', row['name'], e, flush=True)
			with db() as c:
				c.execute("UPDATE inbox SET status = 'unsure', props = '[]' WHERE id = ?", (row['id'],))


threading.Thread(target=worker, daemon=True).start()

# ---------- api ----------
app = FastAPI()


@app.get('/api/state')
def get_state():
	with db() as c:
		notebooks = [dict(r) for r in c.execute('SELECT id, name FROM notebooks ORDER BY id')]
		pages = [
			dict(r) | {'notebookId': r['notebook_id']}
			for r in c.execute('SELECT * FROM pages ORDER BY notebook_id, seq')
		]
		for p in pages:
			p['snaps'] = [
				dict(s)
				for s in c.execute(
					'SELECT file, at FROM snaps WHERE page_id = ? ORDER BY at DESC', (p['id'],)
				)
			]
		inbox = [
			dict(r) | {'props': json.loads(r['props'] or 'null')}
			for r in c.execute('SELECT * FROM inbox ORDER BY id')
		]
	return {'notebooks': notebooks, 'pages': [p for p in pages if p['snaps']], 'inbox': inbox}


@app.post('/api/notebooks')
def add_notebook(body: dict = Body(...)):
	with db() as c:
		c.execute('INSERT INTO notebooks(name, at) VALUES (?, ?)', (body['name'], time.time()))
	return {'ok': True}


@app.post('/api/snaps')
def upload(
	files: list[UploadFile] = File(...), mode: str = Form('single'), notebook_id: int | None = Form(None)
):
	nb = default_notebook(notebook_id)
	n = 0
	with db() as c:
		for f in files:
			try:
				fname = ingest(f.file.read(), f.filename or 'photo')
			except Exception as e:
				print('ingest failed', f.filename, e, flush=True)
				continue
			c.execute(
				'INSERT INTO inbox(file, name, mode, notebook_id, status, at) VALUES (?, ?, ?, ?, ?, ?)',
				(fname, f.filename or fname, mode, nb, 'pending', time.time()),
			)
			n += 1
	wake.set()
	return {'accepted': n}


@app.post('/api/inbox/{iid}/mode')
def set_mode(iid: int, body: dict = Body(...)):
	with db() as c:
		c.execute(
			"UPDATE inbox SET mode = ?, status = 'pending', props = NULL WHERE id = ?", (body['mode'], iid)
		)
	wake.set()
	return {'ok': True}


@app.post('/api/inbox/{iid}/resolve')
def resolve(iid: int, body: dict = Body(...)):
	for u in body['units']:
		kind, _, target = u['action'].partition(':')
		prop = {'file': u['file'], 'mode': kind}
		if kind == 'update':
			prop['pageId'] = int(target)
		else:
			prop['notebookId'] = int(target)
		apply_prop(prop)
	with db() as c:
		c.execute('DELETE FROM inbox WHERE id = ?', (iid,))
	return {'ok': True}


@app.post('/api/pages/{pid}/restore')
def restore(pid: int, body: dict = Body(...)):
	with db() as c:
		row = c.execute('SELECT file FROM snaps WHERE page_id = ? AND at = ?', (pid, body['at'])).fetchone()
		if row:
			c.execute(
				'INSERT INTO snaps(page_id, file, at) VALUES (?, ?, ?)', (pid, row['file'], time.time())
			)
	return {'ok': True}


@app.patch('/api/pages/{pid}')
def edit_page(pid: int, body: dict = Body(...)):
	with db() as c:
		c.execute('UPDATE pages SET identifier = ? WHERE id = ?', (body['identifier'], pid))
	return {'ok': True}


@app.delete('/api/pages/{pid}')
def delete_page(pid: int):
	with db() as c:
		c.execute('DELETE FROM snaps WHERE page_id = ?', (pid,))
		c.execute('DELETE FROM pages WHERE id = ?', (pid,))
	feat_cache.pop(pid, None)
	return {'ok': True}


@app.get('/img/{name}')
def img(name: str):
	return FileResponse(SNAPS / Path(name).name)


app.mount('/', StaticFiles(directory=POC, html=True), name='static')

if __name__ == '__main__':
	uvicorn.run(app, host='0.0.0.0', port=PORT)
