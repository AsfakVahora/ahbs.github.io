"""List UI strings that have no Hindi/Gujarati translation yet (no gettext tools needed)."""
import pathlib, re, polib
pat = [re.compile(r'{%\s*trans\s+"((?:[^"\\]|\\.)*)"'), re.compile(r"{%\s*trans\s+'((?:[^'\\]|\\.)*)'"),
       re.compile(r'\b_\(\s*"((?:[^"\\]|\\.)*)"'), re.compile(r'\bgettext(?:_lazy)?\(\s*"((?:[^"\\]|\\.)*)"')]
found = set()
for f in list(pathlib.Path("templates").rglob("*.html")) + list(pathlib.Path("apps").rglob("*.py")):
    if f.name.startswith("tests"): continue
    t = f.read_text(encoding="utf-8")
    for p in pat: found.update(p.findall(t))
    found.update(re.findall(r"{% blocktrans[^%]*%}(.*?){% endblocktrans %}", t, re.S))
for lang in ("hi", "gu"):
    have = {e.msgid for e in polib.pofile(f"locale/{lang}/LC_MESSAGES/django.po")}
    miss = sorted(m.strip() for m in found if m.strip() not in have)
    print(lang, "missing:", len(miss))
    if lang == "gu":
        for m in miss: print("  ", m)
