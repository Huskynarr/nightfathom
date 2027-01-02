"""Is the middle of a screenshot as light or dark as it should be? python brightness.py picture.png light|dark|contrast-dark"""

import sys

from PIL import Image

file, theme = sys.argv[1:]
picture = Image.open(file).convert("L")
third = (picture.width // 3, picture.height // 3)
value = picture.resize((1, 1), Image.Resampling.BOX, (*third, 2 * third[0], 2 * third[1])).getpixel((0, 0))
print(f"{file}: brightness {value} of 255")
sys.exit(0 if (value > 170 if theme == "light" else value < 90) else f"That is not {theme}.")
