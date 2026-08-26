"""Generate PWA icons for Offshore FinTech.
Run: python generate_icons.py
"""

import os

SIZES = [72, 96, 128, 144, 152, 192, 384, 512]

SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" style="stop-color:#00A94F"/>
      <stop offset="100%" style="stop-color:#68b631"/>
    </linearGradient>
  </defs>
  <rect width="{size}" height="{size}" rx="{radius}" fill="url(#bg)"/>
  <text x="{center}" y="{text_y}"
        font-family="Arial, sans-serif" font-size="{font_size}"
        font-weight="bold" fill="white" text-anchor="middle">O</text>
</svg>"""


def generate_icons():
    icons_dir = os.path.dirname(os.path.abspath(__file__))

    for size in SIZES:
        svg_content = SVG_TEMPLATE.format(
            size=size,
            radius=int(size * 0.2),
            center=size // 2,
            text_y=int(size * 0.68),
            font_size=int(size * 0.55),
        )

        filename = os.path.join(icons_dir, f"icon-{size}.svg")
        with open(filename, "w", encoding="utf-8") as f:
            f.write(svg_content)
        print(f"Created {filename}")


if __name__ == "__main__":
    generate_icons()
    print("Done! Icons generated.")
