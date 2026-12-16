"""Compile locale/*/LC_MESSAGES/django.po -> .mo using polib (so gettext tools are not required)."""
import pathlib, polib
for po in pathlib.Path("locale").glob("*/LC_MESSAGES/django.po"):
    polib.pofile(str(po)).save_as_mofile(str(po.with_suffix(".mo")))
    print("compiled", po)
