# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless", "numpy", "pillow"]
# ///
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

RATIO = 0.7
RANSAC_PX = 5.0
DIM = 1600
samples = sorted(Path('samples').glob('*.jpeg'))


def load_gray(path):
	img = ImageOps.exif_transpose(Image.open(path))
	img.thumbnail((DIM, DIM))
	return np.array(img.convert('L'))


def ink_mask(gray):
	ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
	return cv2.dilate(ink, np.ones((13, 13), np.uint8))


def sane_homography(H, src_in, dst_in):
	if H is None:
		return False
	a, b, c, d = H[0, 0], H[0, 1], H[1, 0], H[1, 1]
	det = a * d - b * c
	if not 0.04 < det < 25:
		return False
	if abs(H[2, 0]) > 0.002 or abs(H[2, 1]) > 0.002:
		return False
	for pts in (src_in, dst_in):
		if len(pts) < 4 or cv2.contourArea(cv2.convexHull(pts.astype(np.float32))) < 120 * 120:
			return False
	return True


def compare(bf, fa, fb):
	(kpa, desa), (kpb, desb) = fa, fb
	if desa is None or desb is None or len(desa) < 2 or len(desb) < 2:
		return 0, 0
	good = [m for m, n in bf.knnMatch(desa, desb, k=2) if m.distance < RATIO * n.distance]
	if len(good) < 4:
		return 0, len(good)
	src = np.float32([kpa[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
	dst = np.float32([kpb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
	H, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_PX)
	if mask is None:
		return 0, len(good)
	inl = mask.ravel().astype(bool)
	if not sane_homography(H, src[inl].reshape(-1, 2), dst[inl].reshape(-1, 2)):
		return 0, len(good)
	return int(inl.sum()), len(good)


CONFIGS = [
	('sift-masked', cv2.SIFT_create(nfeatures=2000), cv2.NORM_L2),
	('orb3000-masked', cv2.ORB_create(nfeatures=3000), cv2.NORM_HAMMING),
]

grays = {p.stem: load_gray(p) for p in samples}
masks = {n: ink_mask(g) for n, g in grays.items()}

for label, det, norm in CONFIGS:
	bf = cv2.BFMatcher(norm)
	feats = {n: det.detectAndCompute(g, masks[n]) for n, g in grays.items()}
	names = list(feats)
	pairs = []
	for i, a in enumerate(names):
		for b in names[i + 1 :]:
			inliers, good = compare(bf, feats[a], feats[b])
			pairs.append((inliers, good, a[-4:], b[-4:]))
	pairs.sort(reverse=True)
	nkp = int(np.mean([len(k) for k, d in feats.values() if k is not None]))
	print(f'\n{label} (avg {nkp} kp) — top 12 pairs:')
	for inliers, good, a, b in pairs[:12]:
		print(f'  {a}~{b}: {inliers} inliers / {good} good')
	scores = [p[0] for p in pairs]
	print(
		f'  score distribution: max {max(scores)}, #>=30: {sum(s >= 30 for s in scores)}, #15-29: {sum(15 <= s < 30 for s in scores)}, #8-14: {sum(8 <= s < 15 for s in scores)}'
	)
