"""Tiny paper toolkit: structured blocks -> HTML (IEEE-like, two columns), LaTeX (IEEEtran) and Word.

Inline markup in text: **bold**, *italic*, `code`, and {c:key} citations (numbered by first appearance).
"""
from __future__ import annotations

import html
import re
from pathlib import Path

TOKEN = re.compile(r"(\*\*.+?\*\*|\*.+?\*|`.+?`|\{c:[a-z0-9]+\})")


class Paper:
    def __init__(self, refs: dict, title: str, authors: str, affiliation: str):
        self.blocks: list[tuple] = []
        self.refs, self.title, self.authors, self.affiliation = refs, title, authors, affiliation
        self.order: list[str] = []

    # ---- building
    def add(self, kind, *args): self.blocks.append((kind, *args))
    def abstract(self, t): self.add("abstract", t)
    def keywords(self, t): self.add("keywords", t)
    def h1(self, t): self.add("h1", t)
    def h2(self, t): self.add("h2", t)
    def p(self, t): self.add("p", t)
    def ul(self, items): self.add("ul", items)
    def table(self, caption, header, rows): self.add("table", caption, header, rows)

    def num(self, key: str) -> int:
        if key not in self.refs or not self.refs[key]:
            raise KeyError(f"unverified reference: {key}")
        if key not in self.order:
            self.order.append(key)
        return self.order.index(key) + 1

    def _cites(self, text: str, fmt) -> str:
        return re.sub(r"\{c:([a-z0-9]+)\}", lambda m: fmt(self.num(m.group(1))), text)

    def ref_text(self, key: str) -> str:
        r = self.refs[key]
        a = r["authors"]
        names = ", ".join(a[:3]) + (", et al." if len(a) > 3 else "") if len(a) > 3 else ", ".join(a[:-1]) + (", and " if len(a) > 1 else "") + a[-1]
        vol = f", vol. {r['volume']}" if r["volume"] else ""
        pg = f", pp. {r['pages']}" if r["pages"] else ""
        doi = f", doi: {r['doi']}" if r["doi"] else ""
        return f"{names}, \"{r['title']},\" {r['venue']}{vol}{pg}, {r['year']}{doi}."

    # ---- inline renderers
    def _inline(self, text, bold, ital, code, esc, cite):
        out = []
        for part in TOKEN.split(self._cites(text, cite)):
            if not part:
                continue
            if part.startswith("**"):
                out.append(bold(esc(part[2:-2])))
            elif part.startswith("`"):
                out.append(code(esc(part[1:-1])))
            elif part.startswith("*") and len(part) > 2:
                out.append(ital(esc(part[1:-1])))
            else:
                out.append(esc(part))
        return "".join(out)

    # ---- HTML
    def html(self) -> str:
        I = lambda t: self._inline(t, lambda s: f"<b>{s}</b>", lambda s: f"<i>{s}</i>", lambda s: f"<code>{s}</code>", html.escape, lambda n: f"[{n}]")
        body, h1n, tn = [], 0, 0
        for b in self.blocks:
            k = b[0]
            if k == "abstract": body.append(f'<p class="abs"><b><i>Abstract</i>—</b>{I(b[1])}</p>')
            elif k == "keywords": body.append(f'<p class="abs"><b><i>Index Terms</i>—</b>{I(b[1])}</p>')
            elif k == "h1":
                h1n += 1; body.append(f"<h2 class='h1'>{roman(h1n)}. {html.escape(b[1].upper())}</h2>")
            elif k == "h2": body.append(f"<h3 class='h2'>{html.escape(b[1])}</h3>")
            elif k == "p": body.append(f"<p>{I(b[1])}</p>")
            elif k == "ul": body.append("<ul>" + "".join(f"<li>{I(x)}</li>" for x in b[1]) + "</ul>")
            elif k == "table":
                tn += 1
                head = "".join(f"<th>{I(c)}</th>" for c in b[2]); rows = "".join("<tr>" + "".join(f"<td>{I(str(c))}</td>" for c in r) + "</tr>" for r in b[3])
                body.append(f"<div class='tbl'><div class='cap'>TABLE {roman(tn)}<br>{I(b[1]).upper() if False else I(b[1])}</div><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>")
        refs = "".join(f"<li>{html.escape(self.ref_text(k))}</li>" for k in self.order)
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(self.title)}</title><style>{CSS}</style></head><body>
<div class="head"><h1>{html.escape(self.title)}</h1><div class="au">{html.escape(self.authors)}</div><div class="af">{html.escape(self.affiliation)}</div></div>
<div class="cols">{''.join(body)}<h2 class='h1'>REFERENCES</h2><ol class="refs">{refs}</ol></div></body></html>"""

    # ---- LaTeX
    def tex(self) -> str:
        def esc(s):
            for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}"), ("±", r"$\pm$"), ("≥", r"$\geq$"), ("≤", r"$\leq$"), ("→", r"$\rightarrow$"), ("−", "-"), ("×", r"$\times$"), ("·", r"$\cdot$")):
                s = s.replace(a, b)
            return s
        I = lambda t: self._inline(t, lambda s: rf"\textbf{{{s}}}", lambda s: rf"\textit{{{s}}}", lambda s: rf"\texttt{{{s}}}", esc, lambda n: rf"\cite{{r{n}}}")
        out = [r"\documentclass[conference]{IEEEtran}", r"\usepackage[utf8]{inputenc}", r"\usepackage{booktabs,cite}", r"\begin{document}",
               rf"\title{{{esc(self.title)}}}", rf"\author{{\IEEEauthorblockN{{{esc(self.authors)}}}\IEEEauthorblockA{{{esc(self.affiliation)}}}}}", r"\maketitle"]
        for b in self.blocks:
            k = b[0]
            if k == "abstract": out.append(rf"\begin{{abstract}}{I(b[1])}\end{{abstract}}")
            elif k == "keywords": out.append(rf"\begin{{IEEEkeywords}}{I(b[1])}\end{{IEEEkeywords}}")
            elif k == "h1": out.append(rf"\section{{{esc(b[1])}}}")
            elif k == "h2": out.append(rf"\subsection{{{esc(b[1])}}}")
            elif k == "p": out.append(I(b[1]) + "\n")
            elif k == "ul": out.append(r"\begin{itemize}" + "".join(rf"\item {I(x)}" + "\n" for x in b[1]) + r"\end{itemize}")
            elif k == "table":
                cols = "l" * len(b[2])
                out.append(rf"\begin{{table}}[t]\caption{{{I(b[1])}}}\footnotesize\centering\begin{{tabular}}{{{cols}}}\toprule " + " & ".join(I(c) for c in b[2]) + r" \\ \midrule " + " ".join(" & ".join(I(str(c)) for c in r) + r" \\ " for r in b[3]) + r"\bottomrule\end{tabular}\end{table}")
        out.append(rf"\begin{{thebibliography}}{{{len(self.order)}}}")
        out += [rf"\bibitem{{r{i+1}}} {esc(self.ref_text(k))}" for i, k in enumerate(self.order)]
        out += [r"\end{thebibliography}", r"\end{document}"]
        return "\n".join(out)

    # ---- Word
    def docx(self, path: Path) -> None:
        from docx import Document
        from docx.shared import Pt
        d = Document()
        d.styles["Normal"].font.name = "Times New Roman"; d.styles["Normal"].font.size = Pt(10)
        d.add_heading(self.title, 0); d.add_paragraph(self.authors); d.add_paragraph(self.affiliation)

        def runs(par, text):
            for part in TOKEN.split(self._cites(text, lambda n: f"[{n}]")):
                if not part: continue
                if part.startswith("**"): par.add_run(part[2:-2]).bold = True
                elif part.startswith("`"): par.add_run(part[1:-1]).font.name = "Courier New"
                elif part.startswith("*") and len(part) > 2: par.add_run(part[1:-1]).italic = True
                else: par.add_run(part)
        h1n = tn = 0
        for b in self.blocks:
            k = b[0]
            if k == "abstract": runs(d.add_paragraph(), "**Abstract—**" + b[1])
            elif k == "keywords": runs(d.add_paragraph(), "**Index Terms—**" + b[1])
            elif k == "h1": h1n += 1; d.add_heading(f"{roman(h1n)}. {b[1].upper()}", 1)
            elif k == "h2": d.add_heading(b[1], 2)
            elif k == "p": runs(d.add_paragraph(), b[1])
            elif k == "ul":
                for x in b[1]: runs(d.add_paragraph(style="List Bullet"), x)
            elif k == "table":
                tn += 1; runs(d.add_paragraph(), f"**TABLE {roman(tn)}.** " + b[1])
                t = d.add_table(rows=1, cols=len(b[2])); t.style = "Table Grid"
                for i, c in enumerate(b[2]): t.rows[0].cells[i].text = re.sub(r"[*`]", "", str(c))
                for r in b[3]:
                    cells = t.add_row().cells
                    for i, c in enumerate(r): cells[i].text = re.sub(r"[*`]", "", str(c))
                    for cell in cells:
                        for par in cell.paragraphs:
                            for run in par.runs: run.font.size = Pt(8)
        d.add_heading("REFERENCES", 1)
        for i, k in enumerate(self.order): d.add_paragraph(f"[{i+1}] {self.ref_text(k)}")
        d.save(path)


def roman(n: int) -> str:
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v: out += s; n -= v
    return out


CSS = """
@page { size: Letter; margin: 0.7in 0.6in; }
body { font-family: 'Times New Roman', Times, 'Liberation Serif', serif; font-size: 9.6pt; line-height: 1.22; margin: 0; color: #000; }
.head { text-align: center; margin-bottom: 8pt; }
.head h1 { font-size: 19pt; font-weight: bold; margin: 0 0 6pt; line-height: 1.1; }
.au { font-size: 11pt; } .af { font-size: 9pt; font-style: italic; margin-top: 2pt; }
.cols { column-count: 2; column-gap: 0.25in; text-align: justify; hyphens: auto; }
p { margin: 0 0 5pt; } p.abs { font-weight: bold; font-size: 9pt; }
h2.h1 { font-size: 9.6pt; text-align: center; font-weight: normal; margin: 9pt 0 4pt; letter-spacing: 0.3pt; break-after: avoid; }
h3.h2 { font-size: 9.6pt; font-style: italic; font-weight: normal; margin: 6pt 0 3pt; break-after: avoid; }
ul { margin: 0 0 5pt; padding-left: 14pt; } li { margin-bottom: 2pt; }
code { font-family: 'Courier New', 'Liberation Mono', monospace; font-size: 8.3pt; }
.tbl { break-inside: avoid; margin: 4pt 0 7pt; } .cap { font-size: 7.8pt; text-align: center; margin-bottom: 2pt; }
table { width: 100%; border-collapse: collapse; font-size: 7.1pt; line-height: 1.12; }
th, td { border-top: 0.4pt solid #000; padding: 1pt 2pt; text-align: left; vertical-align: top; }
thead th { border-bottom: 0.6pt solid #000; } tbody tr:last-child td { border-bottom: 0.6pt solid #000; }
ol.refs { font-size: 7.8pt; padding-left: 16pt; margin: 0; text-align: left; } ol.refs li { margin-bottom: 2pt; }
"""
