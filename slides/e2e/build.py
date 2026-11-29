"""Build slides/index.html from src/deck.html with fonts inlined (offline, one file)."""
import base64, pathlib, sys
here = pathlib.Path(__file__).parent
fonts = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else here.parent / "src" / "fonts"
faces = [("Inter", 400, "inter-latin-400-normal.woff2"), ("Inter", 600, "inter-latin-600-normal.woff2"),
         ("Inter", 800, "inter-latin-800-normal.woff2"), ("JetBrains Mono", 400, "jetbrains-mono-latin-400-normal.woff2"),
         ("JetBrains Mono", 700, "jetbrains-mono-latin-700-normal.woff2")]
css = "".join(
    f"@font-face{{font-family:'{n}';font-weight:{w};font-style:normal;font-display:block;"
    f"src:url(data:font/woff2;base64,{base64.b64encode((fonts / f).read_bytes()).decode()}) format('woff2')}}\n"
    for n, w, f in faces)
src = (here / "src" / "deck.html").read_text()
(here / "index.html").write_text(src.replace("/*@FONTS@*/", css))
print("wrote", here / "index.html", len(css) // 1024, "KB of fonts")
