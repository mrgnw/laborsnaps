# /// script
# requires-python = ">=3.12"
# dependencies = ["opencv-python-headless~=4.11", "numpy", "pillow"]
# ///
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

OUT = Path('/tmp/lsn_warped')
OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(11)

for name in ['IMG_6923', 'IMG_6924', 'IMG_6947', 'IMG_6951']:
	img = ImageOps.exif_transpose(Image.open(f'samples/{name}.jpeg'))
	img.thumbnail((2000, 2000))
	arr = np.array(img)
	h, w = arr.shape[:2]
	src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
	dst = np.float32(
		[[rng.uniform(0, w * 0.04), rng.uniform(0, h * 0.04)] for _ in range(4)]
	) + src * np.float32([0.96, 0.96])
	H = cv2.getPerspectiveTransform(src, dst)
	warped = cv2.warpPerspective(arr, H, (w, h), borderValue=(170, 165, 155))
	gamma = rng.uniform(0.85, 1.2)
	lut = (np.linspace(0, 1, 256) ** gamma * 255).astype(np.uint8)
	Image.fromarray(cv2.LUT(warped, lut)).save(OUT / f'{name}.jpeg', quality=80)
	print(OUT / f'{name}.jpeg')
