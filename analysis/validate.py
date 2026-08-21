# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless~=4.11", "numpy", "pillow"]
# ///
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

RATIO = 0.7
RANSAC_PX = 5.0
DIM = 1600
samples = sorted(Path('samples').glob('*.jpeg'))
DET = sys.argv[1] if len(sys.argv) > 1 else 'sift'
if DET == 'sift':
	sift = cv2.SIFT_create(nfeatures=2000)
	bf = cv2.BFMatcher(cv2.NORM_L2)
else:
	sift = cv2.AKAZE_create()
	bf = cv2.BFMatcher(cv2.NORM_HAMMING)
rng = np.random.default_rng(7)


def load_gray(path):
	img = ImageOps.exif_transpose(Image.open(path))
	img.thumbnail((DIM, DIM))
	return np.array(img.convert('L'))


def ink_mask(gray):
	ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
	return cv2.dilate(ink, np.ones((13, 13), np.uint8))


def features(gray):
	return sift.detectAndCompute(gray, ink_mask(gray))


def sane_homography(H, src_in, dst_in):
	if H is None:
		return False
	det = H[0, 0] * H[1, 1] - H[0, 1] * H[1, 0]
	if not 0.04 < det < 25:
		return False
	if abs(H[2, 0]) > 0.002 or abs(H[2, 1]) > 0.002:
		return False
	for pts in (src_in, dst_in):
		if len(pts) < 4 or cv2.contourArea(cv2.convexHull(pts.astype(np.float32))) < 120 * 120:
			return False
	return True


def compare(fa, fb):
	(kpa, desa), (kpb, desb) = fa, fb
	if desa is None or desb is None or len(desa) < 2 or len(desb) < 2:
		return 0
	good = [m for m, n in bf.knnMatch(desa, desb, k=2) if m.distance < RATIO * n.distance]
	if len(good) < 4:
		return 0
	src = np.float32([kpa[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
	dst = np.float32([kpb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
	H, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_PX)
	if mask is None:
		return 0
	inl = mask.ravel().astype(bool)
	if not sane_homography(H, src[inl].reshape(-1, 2), dst[inl].reshape(-1, 2)):
		return 0
	return int(inl.sum())


def fake_reshot(gray):
	h, w = gray.shape
	jx, jy = w * 0.04, h * 0.04
	src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
	dst = np.float32([[rng.uniform(0, jx), rng.uniform(0, jy)] for _ in range(4)]) + src * np.float32(
		[0.96, 0.96]
	)
	H = cv2.getPerspectiveTransform(src, dst)
	warped = cv2.warpPerspective(gray, H, (w, h), borderValue=180)
	gamma = rng.uniform(0.8, 1.25)
	lut = (np.linspace(0, 1, 256) ** gamma * 255).astype(np.uint8)
	return cv2.LUT(warped, lut)


def rank_report(label, queries, library, feats_lib):
	hits, margins, worst = 0, [], []
	for qname, truth, qgray in queries:
		fq = features(qgray)
		scores = sorted(((compare(fq, feats_lib[n]), n) for n in library), reverse=True)
		best_s, best_n = scores[0]
		second_s = next((s for s, n in scores[1:]), 0)
		ok = best_n == truth and best_s > 0
		hits += ok
		if ok:
			margins.append((best_s, second_s))
		else:
			worst.append(
				f'{qname}: best={best_n[-4:]}×{best_s} truth×{dict((n, s) for s, n in scores).get(truth, 0)}'
			)
	print(f'\n{label}: {hits}/{len(queries)} correct top-1')
	if margins:
		ts = [m[0] for m in margins]
		ss = [m[1] for m in margins]
		print(f'  true scores: min {min(ts)}, median {int(np.median(ts))}, max {max(ts)}')
		print(f'  runner-up scores: median {int(np.median(ss))}, max {max(ss)}')
	for w in worst[:6]:
		print('  MISS', w)


grays = {p.stem: load_gray(p) for p in samples}
feats_lib = {n: features(g) for n, g in grays.items()}
names = list(grays)

reshots = [(n + '-reshot', n, fake_reshot(g)) for n, g in grays.items()]
rank_report('warped re-shots vs full library', reshots, names, feats_lib)

halves = []
for n, g in grays.items():
	h, w = g.shape
	if h >= w:
		halves += [(n + '-top', n, g[: h // 2]), (n + '-bot', n, g[h // 2 :])]
	else:
		halves += [(n + '-left', n, g[:, : w // 2]), (n + '-right', n, g[:, w // 2 :])]
rank_report('spread halves vs full library', halves, names, feats_lib)
