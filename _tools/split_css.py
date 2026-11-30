import os
from PIL import Image

root = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva"
html_path = os.path.join(root, "index.html")
html = open(html_path, encoding="utf-8").read()

s_start = html.index("<style>") + len("<style>")
s_end = html.index("</style>", s_start)
css = html[s_start:s_end]

split_tok = ".sec{"
idx = css.index(split_tok)
crit_css = css[:idx]
sec_css = css[idx:]

open(os.path.join(root, "sections.css"), "w", encoding="utf-8").write(sec_css)

preload_tag = '<link rel="preload" href="/sections.css" as="style" onload="this.onload=null;this.rel=\'stylesheet\'"><noscript><link rel="stylesheet" href="/sections.css"></noscript>'
new_html = html[:s_start] + crit_css + "</style>\n  " + preload_tag + html[s_end + len("</style>"):]
open(html_path, "w", encoding="utf-8").write(new_html)

# Re-save facade-960.webp at q=64
raw_fac = os.path.join(root, "_raw", "facade.png")
out_fac = os.path.join(root, "img", "facade-960.webp")
Image.open(raw_fac).resize((960, 640), Image.Resampling.LANCZOS).save(out_fac, "WEBP", quality=64, method=6)

print("crit_css:", len(crit_css), "sec_css:", len(sec_css), "facade-960:", os.path.getsize(out_fac))
