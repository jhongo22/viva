import os

root = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva"
html_path = os.path.join(root, "index.html")
sec_path = os.path.join(root, "sections.css")
html = open(html_path, encoding="utf-8").read()
sec_css = open(sec_path, encoding="utf-8").read()

preload_tag = '<link rel="preload" href="/sections.css" as="style" onload="this.onload=null;this.rel=\'stylesheet\'"><noscript><link rel="stylesheet" href="/sections.css"></noscript>'
assert preload_tag in html
html = html.replace("</style>\n  " + preload_tag, sec_css + "</style>")
open(html_path, "w", encoding="utf-8").write(html)
os.remove(sec_path)
print("Restored inline CSS cleanly, HTML len:", len(html))
