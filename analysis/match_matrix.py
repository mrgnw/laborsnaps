# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless", "numpy", "pillow"]
# ///
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

MATCH_DIM = 900
FEATURES = 800
RATIO = 0.75
RANSAC_PX = 5.0

samples = sorted(Path('samples').glob('*.jpeg'))
if not samples:
	sys.exit('no samples found — run from repo root')

orb = cv2.ORB_create(nfeatures=FEATURES)
bf = cv2.BFMatcher(cv2.NORM_HAMMING)


def load_gray(path):
	img = ImageOps.exif_transpose(Image.open(path))
	img.thumbnail((MATCH_DIM, MATCH_DIM))
	return np.array(img.convert('L'))


def features(gray):
	kp, des = orb.detectAndCompute(gray, None)
	return kp, des


def compare(fa, fb):
	(kpa, desa), (kpb, desb) = fa, fb
	if desa is None or desb is None or len(desa) < 2 or len(desb) < 2:
		return 0, 0
	good = [m for m, n in bf.knnMatch(desa, desb, k=2) if m.distance < RATIO * n.distance]
	if len(good) < 4:
		return 0, len(good)
	src = np.float32([kpa[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
	dst = np.float32([kpb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
	_, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_PX)
	return (0 if mask is None else int(mask.sum())), len(good)


feats = {p.stem: features(load_gray(p)) for p in samples}
names = [p.stem for p in samples]
print(f'{len(names)} images, features each:', {n: len(feats[n][0]) for n in names[:3]}, '...')

inl = {}
for i, a in enumerate(names):
	for b in names[i + 1 :]:
		inliers, good = compare(feats[a], feats[b])
		inl[(a, b)] = (inliers, good)

print('\npairs with inliers >= 20:')
for (a, b), (i_, g) in sorted(inl.items(), key=lambda kv: -kv[1][0]):
	if i_ >= 20:
		print(f'  {a} ~ {b}: {i_} inliers / {g} good')

print('\nper-image top-3:')
for a in names:
	scores = []
	for b in names:
		if a == b:
			continue
		key = (a, b) if (a, b) in inl else (b, a)
		scores.append((inl[key][0], b))
	scores.sort(reverse=True)
	top = ' · '.join(f'{b[-4:]}×{s}' for s, b in scores[:3])
	print(f'  {a[-4:]}: {top}')
