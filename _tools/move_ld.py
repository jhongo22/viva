p = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\index.html"
h = open(p, encoding="utf-8").read()
s = "  <!-- Structured Data -->"
e = "  </script>"
i0 = h.index(s)
i1 = h.index(e, i0) + len(e)
ld = h[i0:i1]
h2 = h[:i0] + h[i1:]
target = '<script src="/main.min.js" defer></script>'
assert target in h2
h2 = h2.replace(target, ld + "\n  " + target)
open(p, "w", encoding="utf-8").write(h2)
print("Moved JSON-LD to bottom of body, len:", len(h2))
