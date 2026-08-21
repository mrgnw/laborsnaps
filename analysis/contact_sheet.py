# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

samples = sorted(Path('samples').glob('*.jpeg'))
COLS, THUMB = 5, 360
rows_per_sheet = 3
per_sheet = COLS * rows_per_sheet

for sheet_i in range(0, len(samples), per_sheet):
	batch = samples[sheet_i : sheet_i + per_sheet]
	rows = (len(batch) + COLS - 1) // COLS
	sheet = Image.new('RGB', (COLS * THUMB, rows * (THUMB + 24)), '#222')
	draw = ImageDraw.Draw(sheet)
	for i, p in enumerate(batch):
		img = ImageOps.exif_transpose(Image.open(p))
		img.thumbnail((THUMB, THUMB))
		x, y = (i % COLS) * THUMB, (i // COLS) * (THUMB + 24)
		sheet.paste(img, (x + (THUMB - img.width) // 2, y))
		draw.text((x + 8, y + THUMB + 4), p.stem[-4:], fill='#fff')
	out = f'/tmp/lsn_prev/sheet{sheet_i // per_sheet}.jpg'
	sheet.save(out, quality=80)
	print(out)
