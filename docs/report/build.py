"""Build the Solution Design Report PDF from report.md.

Run from docs/report:  python build.py
Needs pandoc and xelatex. Table stripes are added to the generated .tex before it is compiled.
"""
import re
import subprocess

subprocess.run(["pandoc", "report.md", "-s", "-o", "report.tex",
                "--include-in-header=header-includes.tex", "--include-before-body=before-body.tex",
                "-V", "geometry:margin=1in", "-V", "fontsize=10pt"], check=True)
t = open("report.tex", encoding="utf-8").read()


def stripe(m):
    blk = m.group(0)
    i = blk.index("\\endhead") + len("\\endhead")
    j = blk.rindex("\\bottomrule")
    parts = blk[i:j].split("\\tabularnewline\n")
    out = []
    for k, p in enumerate(parts):
        if p.strip() == "":
            out.append(p)
            continue
        if k % 2 == 1:
            p = "\n\\rowcolor{gray!12}" + p if not p.startswith("\n") else "\\rowcolor{gray!12}" + p
        out.append(p)
    return blk[:i] + "\\tabularnewline\n".join(out) + blk[j:]


t = re.sub(r"\\begin\{longtable\}.*?\\end\{longtable\}", stripe, t, flags=re.S)
open("report.tex", "w", encoding="utf-8").write(t)
for _ in range(2):
    subprocess.run(["xelatex", "-interaction=nonstopmode", "report.tex"], check=True,
                   stdout=subprocess.DEVNULL)
