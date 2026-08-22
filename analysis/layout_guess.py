# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless~=4.11", "numpy", "pillow", "pillow-heif"]
# ///
# Validates a single-vs-spread heuristic for photos that match nothing in the library.
# Ground truth: every photo in samples/ is a two-up spread (spine horizontal);
# each half of one is a single page.
import io
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
SAMPLES = Path(__file__).parent.parent / 'samples'


def load_gray(path):
	img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
	img.thumbnail((1600, 1600))
	buf = io.BytesIO()
	img.save(buf, 'JPEG', quality=80)
	arr = np.frombuffer(buf.getvalue(), np.uint8)
	return cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)


def profile_features(gray):
	ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
	axis = 0 if gray.shape[0] >= gray.shape[1] else 1
	sums = ink.sum(axis=1 - axis).astype(np.float64)
	k = max(len(sums) // 40, 3)
	sums = np.convolve(sums, np.ones(k) / k, mode='same')
	L = len(sums)
	center = sums[int(0.42 * L) : int(0.58 * L)]
	m1, m2 = sums[: L // 2].sum(), sums[L // 2 :].sum()
	base = np.median(sums[sums > 0]) or 1
	return {
		'valley': center.min() / base,
		'peak': center.max() / base,
		'balance': min(m1, m2) / max(m1 + m2, 1),
	}


def guess(f):
	return 'spread' if f['valley'] < 0.35 and f['balance'] > 0.18 else 'single'


files = sorted(SAMPLES.glob('IMG_*'))
rows, wrong = [], []
for p in files:
	g = load_gray(p)
	f = profile_features(g)
	got = guess(f)
	rows.append((p.name, 'spread', got, f))
	if got != 'spread':
		wrong.append((p.name, 'spread', got, f))
	h, w = g.shape
	halves = [g[: h // 2], g[h // 2 :]] if h >= w else [g[:, : w // 2], g[:, w // 2 :]]
	for i, half in enumerate(halves):
		f = profile_features(half)
		got = guess(f)
		rows.append((f'{p.name}#{i}', 'single', got, f))
		if got != 'single':
			wrong.append((f'{p.name}#{i}', 'single', got, f))

n = len(rows)
print(f'{n - len(wrong)}/{n} correct')
for name, truth, got, f in wrong:
	print(
		f'WRONG {name}: truth={truth} got={got} '
		f'valley={f["valley"]:.2f} peak={f["peak"]:.2f} balance={f["balance"]:.2f}'
	)
if '-v' in sys.argv:
	for name, truth, got, f in rows:
		print(
			f'{name}: {truth}->{got} valley={f["valley"]:.2f} peak={f["peak"]:.2f} balance={f["balance"]:.2f}'
		)
sys.exit(1 if wrong else 0)
