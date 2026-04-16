"""
Run once to create the desktop icon and shortcut.
"""
import os
import sys
import subprocess
import math
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(BASE, "icon.ico")
DESKTOP   = os.path.join(os.path.expanduser("~"), "Desktop")
SHORTCUT  = os.path.join(DESKTOP, "IBKR AI Trader.lnk")


# ── Draw icon ─────────────────────────────────────────────────────────────────

def make_icon():
    SIZE = 256
    img  = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Background — dark rounded square
    margin = 12
    draw.rounded_rectangle(
        [margin, margin, SIZE - margin, SIZE - margin],
        radius = 48,
        fill   = (18, 22, 34),
    )

    # Outer ring
    ring_w = 6
    draw.ellipse(
        [40, 40, SIZE - 40, SIZE - 40],
        outline = (66, 155, 255),
        width   = ring_w,
    )

    # Three orbital dots around the ring
    cx, cy, r = SIZE // 2, SIZE // 2, 88
    for angle_deg in (90, 210, 330):
        angle = math.radians(angle_deg)
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        dot_r = 10
        draw.ellipse(
            [x - dot_r, y - dot_r, x + dot_r, y + dot_r],
            fill = (66, 155, 255),
        )

    # Inner circle — dark
    inner = 52
    draw.ellipse(
        [inner, inner, SIZE - inner, SIZE - inner],
        fill = (22, 28, 44),
    )

    # "AI" text in centre
    # Try to use a bold system font, fall back to default
    font = None
    font_size = 80
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                from PIL import ImageFont
                font = ImageFont.truetype(path, font_size)
                break
            except Exception:
                pass

    text = "AI"
    if font:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (SIZE - tw) // 2 - bbox[0]
        ty = (SIZE - th) // 2 - bbox[1] - 4
        # Subtle glow — draw slightly larger in dim blue first
        draw.text((tx - 1, ty + 1), text, font=font, fill=(30, 80, 160, 160))
        draw.text((tx, ty), text, font=font, fill=(220, 235, 255))
    else:
        # Fallback: plain default font
        draw.text((90, 85), text, fill=(220, 235, 255))

    # Export as multi-size ICO
    sizes = [256, 128, 64, 48, 32, 16]
    frames = []
    for s in sizes:
        frames.append(img.resize((s, s), Image.LANCZOS))

    frames[0].save(
        ICON_PATH,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=frames[1:],
    )
    print(f"Icon saved -> {ICON_PATH}")


# ── Create shortcut ───────────────────────────────────────────────────────────

def make_shortcut():
    python_exe = sys.executable.replace("python.exe", "pythonw.exe")
    if not os.path.exists(python_exe):
        python_exe = sys.executable   # fallback to python.exe

    main_py = os.path.join(BASE, "main.py")

    ps = f"""
$s = (New-Object -COM WScript.Shell).CreateShortcut('{SHORTCUT}')
$s.TargetPath     = '{python_exe}'
$s.Arguments      = '"{main_py}"'
$s.WorkingDirectory = '{BASE}'
$s.IconLocation   = '{ICON_PATH},0'
$s.Description    = 'IBKR AI Trader'
$s.Save()
"""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print(f"Shortcut created -> {SHORTCUT}")
    else:
        print("Shortcut error:", result.stderr.strip())


if __name__ == "__main__":
    make_icon()
    make_shortcut()
    print("Done. Double-click 'IBKR AI Trader' on your desktop to launch.")
