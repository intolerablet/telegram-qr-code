from __future__ import annotations

from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def find_cyrillic_font_path(bold: bool = False) -> Path | None:
    if bold:
        candidates = [
            _PROJECT_ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
            _PROJECT_ROOT / "assets" / "fonts" / "arialbd.ttf",
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            Path(r"C:\Windows\Fonts\segoeuib.ttf"),
            Path(r"C:\Windows\Fonts\tahomabd.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/Library/Fonts/Arial Bold.ttf"),
        ]
    else:
        candidates = [
            _PROJECT_ROOT / "assets" / "fonts" / "DejaVuSans.ttf",
            _PROJECT_ROOT / "assets" / "fonts" / "arial.ttf",
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\segoeui.ttf"),
            Path(r"C:\Windows\Fonts\tahoma.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/Library/Fonts/Arial.ttf"),
        ]

    for path in candidates:
        if path.is_file():
            return path

    if bold:
        return find_cyrillic_font_path(bold=False)
    return None
