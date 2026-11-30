import os
from PIL import Image

raw = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\_raw"
img = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\img"
Image.open(os.path.join(raw, "street-day.png")).resize((960, 637), Image.Resampling.LANCZOS).save(
    os.path.join(img, "street-day-960.webp"), "WEBP", quality=30, method=6
)
print("day-960:", os.path.getsize(os.path.join(img, "street-day-960.webp")))

html_path = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\index.html"
html = open(html_path, encoding="utf-8").read()
idx = html.rfind("<script>")
if idx != -1:
    html = html[:idx] + '<script src="/main.min.js" defer></script>\n</body>\n</html>\n'
    open(html_path, "w", encoding="utf-8").write(html)
print("Restored deferred main.min.js, HTML len:", len(html))
