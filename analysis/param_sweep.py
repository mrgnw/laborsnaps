# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless", "numpy", "pillow"]
# ///
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

RATIO = 0.75
RANSAC_PX = 5.0
samples = sorted(Path('samples').glob('*.jpeg'))


def load_gray(path, dim):
	img = ImageOps.exif_transpose(Image.open(path))
	img.thumbnail((dim, dim))
	return np.array(img.convert('L'))


def compare(bf, fa, fb):
	(kpa, desa), (kpb, desb) = fa, fb
	if desa is None or desb is None or len(desa) < 2 or len(desb) < 2:
		return 0
	good = [m for m, n in bf.knnMatch(desa, desb, k=2) if m.distance < RATIO * n.distance]
	if len(good) < 4:
		return 0
	src = np.float32([kpa[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
	dst = np.float32([kpb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
	_, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_PX)
	return 0 if mask is None else int(mask.sum())


CONFIGS = [
	('orb-900-800', 900, cv2.ORB_create(nfeatures=800), cv2.NORM_HAMMING),
	('orb-1600-2000', 1600, cv2.ORB_create(nfeatures=2000), cv2.NORM_HAMMING),
	('orb-2000-4000', 2000, cv2.ORB_create(nfeatures=4000), cv2.NORM_HAMMING),
	('sift-1400-2000', 1400, cv2.SIFT_create(nfeatures=2000), cv2.NORM_L2),
]

for label, dim, det, norm in CONFIGS:
	bf = cv2.BFMatcher(norm)
	feats = {}
	for p in samples:
		kp, des = det.detectAndCompute(load_gray(p, dim), None)
		feats[p.stem] = (kp, des)
	names = list(feats)
	scores = []
	for i, a in enumerate(names):
		for b in names[i + 1 :]:
			s = compare(bf, feats[a], feats[b])
			if s:
				scores.append((s, a[-4:], b[-4:]))
	scores.sort(reverse=True)
	nkp = int(np.mean([len(k) for k, d in feats.values()]))
	top = ' · '.join(f'{a}~{b}×{s}' for s, a, b in scores[:8])
	print(f'{label} (avg {nkp} kp): {top}', flush=True)
