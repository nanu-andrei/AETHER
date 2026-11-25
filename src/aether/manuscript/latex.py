"""Safe escaped LaTeX rendering and isolated zero-shell-escape compiler orchestration (Ch. 19.3)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from aether.domain.errors import SecurityBoundaryError, ValidationError
from aether.manuscript.renderer import render_inline_runs
from aether.manuscript.schema import (
    FigureRefBlock,
    Heading,
    LimitationBlock,
    Paragraph,
    SectionDocument,
    TableRefBlock,
)

_LATEX_ESCAPE = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
}
_FORBIDDEN_RAW_TEX_RE = re.compile(
    r"\\(?:write18|immediate|openout|openin|input|include|catcode|newwrite)(?![a-zA-Z])",
    re.IGNORECASE,
)


def latex_text(text: str) -> str:
    """Escape untrusted prose safely for LaTeX output."""
    if _FORBIDDEN_RAW_TEX_RE.search(text):
        raise SecurityBoundaryError(
            "Prohibited raw TeX primitive sequence detected in manuscript text",
            code="unsafe_latex_rejected",
        )
    return "".join(_LATEX_ESCAPE.get(ch, ch) for ch in text)


def render_manuscript_latex(
    *,
    title: str,
    sections: list[SectionDocument],
    evidence_citations: dict[str, str],
    result_values: dict[str, float | int],
    figure_filenames: dict[str, str] | None = None,
    bib_filename: str = "references",
    draft_watermark: bool = False,
) -> str:
    """Render validated AST sections into safe escaped IEEE/article LaTeX source."""
    fig_map = figure_filenames or {}
    safe_title = latex_text(title)
    is_syn = any(sec.is_synthetic for sec in sections)

    body_lines: list[str] = [
        r"\documentclass[11pt]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{graphicx}",
        r"\usepackage{booktabs}",
        r"\usepackage[colorlinks=true]{hyperref}",
        rf"\title{{{safe_title}}}",
        r"\author{User Author Record Required Prior to Publication}",
        r"\date{\today}",
        r"\begin{document}",
        r"\maketitle",
    ]
    if draft_watermark:
        body_lines.append(
            r"\begin{quote}\textbf{DRAFT EXPORT}: Unverified or pending final human approval gate.\end{quote}"
        )
    if is_syn:
        body_lines.append(
            r"\begin{quote}\textbf{Notice}: Sample workspace synthetic research fixture (not original physical research).\end{quote}"
        )

    for sec in sections:
        body_lines.append(rf"\section{{{latex_text(sec.title)}}}")
        for block in sec.blocks:
            if isinstance(block, Heading):
                body_lines.append(rf"\subsection{{{latex_text(block.text)}}}")
            elif isinstance(block, Paragraph):
                # Render runs carefully preserving \cite{keys} outside escaped prose
                parts: list[str] = []
                for run in block.runs:
                    if run.kind == "text":
                        parts.append(latex_text(run.text))
                    elif run.kind == "citation":
                        cite_keys = [evidence_citations[eid] for eid in run.evidence_ids]
                        parts.append(r"\cite{" + ",".join(cite_keys) + "}")
                    elif run.kind == "result":
                        val = render_inline_runs([run], evidence_citations=evidence_citations, result_values=result_values)
                        parts.append(latex_text(val))
                body_lines.append("".join(parts) + "\n")
            elif isinstance(block, FigureRefBlock):
                fname = fig_map.get(block.artifact_id)
                if fname:
                    safe_name = Path(fname).name
                    body_lines.extend(
                        [
                            r"\begin{figure}[htbp]",
                            r"\centering",
                            rf"\includegraphics[width=0.85\linewidth]{{figures/{safe_name}}}",
                            rf"\caption{{{latex_text(block.caption)}}}",
                            r"\end{figure}",
                        ]
                    )
                else:
                    body_lines.append(rf"\noindent\textbf{{{latex_text(block.label)}:}} {latex_text(block.caption)}\par")
            elif isinstance(block, TableRefBlock):
                cols_spec = "l" * len(block.headers)
                body_lines.extend(
                    [
                        r"\begin{table}[htbp]",
                        r"\centering",
                        rf"\caption{{{latex_text(block.caption)}}}",
                        rf"\begin{{tabular}}{{{cols_spec}}}",
                        r"\toprule",
                        " & ".join(latex_text(h) for h in block.headers) + r" \\",
                        r"\midrule",
                    ]
                )
                for row in block.rows:
                    body_lines.append(" & ".join(latex_text(cell) for cell in row) + r" \\")
                body_lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
            elif isinstance(block, LimitationBlock):
                body_lines.append(rf"\begin{{quote}}\textbf{{Limitation:}} {latex_text(block.text)}\end{{quote}}")

    if evidence_citations:
        body_lines.extend([r"\bibliographystyle{plain}", rf"\bibliography{{{bib_filename}}}"])
    body_lines.append(r"\end{document}")
    return "\n".join(body_lines) + "\n"


def detect_tex_compiler() -> Path | None:
    """Locate allowlisted local TeX compiler executable cleanly without guessing."""
    for exe in ("xelatex", "pdflatex"):
        found = shutil.which(exe)
        if found:
            return Path(found).resolve()
    return None


def compile_tex_sandboxed(*, workdir: Path, compiler: Path | None = None) -> tuple[str, Path | None, str]:
    """Run controlled TeX build with -no-shell-escape and minimal env; report honestly if unavailable."""
    resolved = compiler or detect_tex_compiler()
    if resolved is None or not resolved.is_file():
        return "compiler_unavailable", None, "No local TeX compiler (xelatex/pdflatex) found on host PATH."

    restricted_env = {
        "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32;" + str(resolved.parent),
        "TEMP": str(workdir),
        "TMP": str(workdir),
    }
    tex_file = workdir / "paper.tex"
    if not tex_file.is_file():
        raise ValidationError("Missing paper.tex for LaTeX compilation", code="missing_tex_source")

    cmd = [
        str(resolved),
        "-no-shell-escape",
        "-halt-on-error",
        "-interaction=nonstopmode",
        "paper.tex",
    ]
    try:
        for _pass in range(2):
            completed = subprocess.run(  # noqa: S603
                cmd,
                cwd=workdir,
                env=restricted_env,
                shell=False,
                timeout=90,
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                return "compile_failed", None, "TeX compiler exited non-zero (see local output directory)."
    except Exception as exc:
        return "compile_failed", None, f"TeX compiler execution failed cleanly: {type(exc).__name__}"

    pdf_path = workdir / "paper.pdf"
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        return "compile_failed", None, "TeX compiler completed without generating a non-empty paper.pdf."
    return "compiled_pdf", pdf_path, f"Compiled PDF cleanly via {resolved.name}."


def temporary_tex_workdir() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(prefix="aether-tex-")
