import os
from PIL import Image

raw = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\_raw"
img = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\img"
d = Image.open(os.path.join(raw, "street-day.png"))
n = Image.open(os.path.join(raw, "street-night.png"))
d.resize((800, 531), Image.Resampling.LANCZOS).save(os.path.join(img, "street-day-800.webp"), "WEBP", quality=36, method=6)
n.resize((800, 531), Image.Resampling.LANCZOS).save(os.path.join(img, "street-night-800.webp"), "WEBP", quality=72, method=6)
d.resize((1920, 1275), Image.Resampling.LANCZOS).save(os.path.join(img, "street-day-1920.webp"), "WEBP", quality=22, method=6)
print("day-800:", os.path.getsize(os.path.join(img, "street-day-800.webp")), "day-1920:", os.path.getsize(os.path.join(img, "street-day-1920.webp")))

