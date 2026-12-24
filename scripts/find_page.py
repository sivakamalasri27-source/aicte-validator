import sys
import pymupdf as fitz

pdf = fitz.open("data/handbook/APH_2024-27.pdf")
kw = " ".join(sys.argv[1:]).lower()
for n, page in enumerate(pdf, start=1):
    text = page.get_text().lower()
    i = text.find(kw)
    if i != -1:
        print(n, "...", text[max(0, i - 60): i + 120].replace("\n", " "))