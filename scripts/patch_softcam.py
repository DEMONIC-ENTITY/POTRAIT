"""Renames the softcam DirectShow filter to 'DemonCam Portrait' and gives it its
own CLSID, so it shows under that name and never clashes with other softcam apps."""
import pathlib, sys
root = pathlib.Path(sys.argv[1])
NAME = "DemonCam Portrait"
edits = {
    root / "src/softcam/softcam.cpp": [
        ('L"DirectShow Softcam"', f'L"{NAME}"'),
        ("// {AEF3B972-5FA5-4647-9571-358EB472BC9E}", "// {C3B12BDC-174D-4922-A3D2-6E6DA479408F}"),
        ("0xaef3b972, 0x5fa5, 0x4647, 0x95, 0x71, 0x35, 0x8e, 0xb4, 0x72, 0xbc, 0x9e",
         "0xc3b12bdc, 0x174d, 0x4922, 0xa3, 0xd2, 0x6e, 0x6d, 0xa4, 0x79, 0x40, 0x8f"),
    ],
    root / "src/softcamcore/DShowSoftcam.cpp": [
        ('NAME("DirectShow Softcam")', f'NAME("{NAME}")'),
        ('L"DirectShow Softcam Stream"', f'L"{NAME} Stream"'),
    ],
}
for path, pairs in edits.items():
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"patch failed: {old!r} not found in {path}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
print("softcam patched ->", NAME)
