# AETHER v4.1 reference / chapter 19

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 19. Original work, manuscript, citations and export

### 19.1 Analysis recipes, reproducibility and statistical checks

Implement registry of deterministic versioned analysis recipes with typed parameter models, expected schema and output metrics. No `eval`, `exec`, arbitrary notebook/script imports, untrusted pickle or LLM-generated code execution. Researchers may add new reviewed Python recipes as developer code, with tests and version hashes. For unsupported analysis, the agent proposes an analysis plan and asks for a reviewed recipe instead of fabricating output. Keep analysis execution in worker subprocess with bounded resources, no secrets or network. Read only registered files; never alter source datasets. Record raw input SHA-256, code commit/hash, parameters, seed, Python/library versions, unit definitions, exclusions, missing-data strategy, train/test split and timestamp. Results carry `value`, `units`, `n`, uncertainty if appropriate, and limitations. Use Decimal/explicit rounding policy for publication values; floating equality uses stated tolerances, not arbitrary matching.

Example recipe for labeled binary detection (CSI is a test case, not domain dependency):

```python
# src/aether/experiments/recipes/binary_detection.py
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score

# Input has already been validated and registered, threshold selected on independent calibration.
def binary_detection(df: pd.DataFrame, threshold: float, label: str, score: str):
    required = [label, score]
    if any(c not in df.columns for c in required):
        raise ValueError('Missing required columns')
    if df[required].isna().any().any() or df.empty:
        raise ValueError('Missing/empty evaluation data; choose explicit policy')
    y = df[label].to_numpy()
    x = pd.to_numeric(df[score], errors='raise').to_numpy()
    if not np.isin(y, [0, 1]).all() or not np.isfinite(x).all():
        raise ValueError('Invalid label or score')
    if len(np.unique(y)) != 2:
        raise ValueError('Both classes required for this evaluation recipe')
    pred = (x >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {'n': int(len(y)), 'threshold': float(threshold),
            'tn': int(tn), 'fp': int(fp), 'fn': int(fn), 'tp': int(tp),
            'precision': float(precision_score(y, pred, zero_division=0)),
            'recall': float(recall_score(y, pred, zero_division=0)),
            'f1': float(f1_score(y, pred, zero_division=0)),
            'specificity': float(tn / (tn + fp)),
            'warnings': ['Precision is set to 0 by policy when no positives are predicted']
                        if tp + fp == 0 else []}
```

Validate labels mean what the manuscript claims: motion vs occupancy cannot be substituted. Threshold calibrated on separate session, not test set. For multiple time-series sessions split by session/group/participant; avoid adjacent-window leakage. Report session-level variability and use appropriate clustered/bootstrap uncertainty when supported; don't pretend every overlapping window is independent. Recipe example doesn't compute confidence intervals; only report them when implemented/valid. For CSI first benchmark inventory empty room, entries/exits, occupied motionless/moving conditions, router band/channel, association/traffic configuration and calibration metadata; absent ground-truth time labels → descriptive plots only. Compare published work only under comparable metrics/conditions. Do not claim monostatic if transmitter/receiver topology not established. User may run this workflow for another topic without modifying domain core.

### 19.2 Manuscript AST, citations, editing and verification

Canonical manuscript is structured blocks, not free-form LaTeX from Gemini. Each `SectionRevision` stores `section_id`, `parent_revision_id`, title, ordered block list, content hash, author (`agent|human`), claim proposals, evidence/result links. Block types: paragraph, heading, equation (trusted reviewed), figure_ref, table_ref, list, limitation, citation_group. Inline fragments can be plain text, claim reference, result reference, citation reference, emphasis. Unknown node types rejected. Agent returns Pydantic AST with candidate claim texts; app registers IDs and attaches evidence. Numeric results should render via `result_ref` plus format rule when possible (e.g. fraction 0.812 → 81.2%); avoid copying metric strings that drift. Use citation keys generated from stable paper IDs or sanitized author/year plus short hash, not hallucinated `Smith2024`. Store DOI, authors, title, publication year/version, venue, pages, URL, verification source/date. DOI absent is allowed for verified legitimate works; never invent DOI. References only for actually cited sources unless venue bibliography policy explicitly includes others. Exact citation coverage is checked from AST, not regex alone.

```python
# src/aether/manuscript/schema.py — minimal AST block example
from typing import Annotated, Literal, Union
from pydantic import BaseModel, Field, ConfigDict

class TextRun(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['text'] = 'text'
    text: str

class CitationRun(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['citation'] = 'citation'
    evidence_ids: list[str] = Field(min_length=1)

class ResultRun(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['result'] = 'result'
    result_id: str
    format: Literal['integer', 'decimal_2', 'percent_1']

Inline = Annotated[Union[TextRun, CitationRun, ResultRun], Field(discriminator='kind')]

class Paragraph(BaseModel):
    model_config = ConfigDict(extra='forbid')
    block_id: str
    kind: Literal['paragraph'] = 'paragraph'
    runs: list[Inline] = Field(min_length=1)
    claim_ids: list[str] = Field(default_factory=list)
```

Extend union for headings, captions, figures, equations and tables. Enforce `claim_ids` for substantive factual blocks via verification. AST renderers create human Markdown and LaTeX. Citation mapping is deterministic: evidence -> source/version -> verified paper -> citation key. A `result_ref` belongs to original experiment registry and never produces literature citation unless independently required. Rejected/unverified references cannot enter final renderer. Human editor stores AST revision via optimistic concurrency (`expected_revision_id`), server validates and generates new immutable revision, invalidates all affected claims/approvals. A simultaneous agent update must fail conflict, not overwrite user work. Draft suggestions show diff and require accept/reject; no direct update of user-authored revision without policy. Export preview matches actual compiled content; stale PDF clearly labeled and regenerate action available.

### 19.3 Safe LaTeX, bibliography and compilation

Use trusted IEEEtran/other user-approved templates with explicit metadata. No fabricated authors or affiliations, no model-generated acknowledgments/funding/ethics approval. Allow authorship entries only from user input. Generate proper journal-specific AI assistance disclosure when required; surface applicable policy URL/version and ask author to confirm. Do not claim journal acceptance. Escape text using a vetted renderer; prohibit raw TeX commands except trusted templates/approved math with restricted grammar. Sanitize bibliography fields and all paths; do not insert arbitrary `\\input`, `\\write18`, package imports or file references. Store references with a supported BibTeX library and test roundtrip. Compile in controlled scratch containing only approved assets; use restricted process environment with no secrets; shell escape disabled; network/package auto-install disabled unless explicit user action; resource limits and timeouts. Shell-escape disable alone is not sandboxing: TeX can read accessible files, so isolate from sensitive paths, validate generated input, use OS-level restrictions where available and disclose residual risk. Use trusted local compiler with allowlisted command and argument list, no shell.

```python
# src/aether/manuscript/latex.py — escaping plain text, not arbitrary math/commands
ESCAPE = {'\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '$': r'\$',
          '&': r'\&', '#': r'\#', '%': r'\%', '_': r'\_',
          '^': r'\textasciicircum{}', '~': r'\textasciitilde{}'}

def latex_text(text: str) -> str:
    return ''.join(ESCAPE.get(ch, ch) for ch in text)
```

```python
# Compiler orchestration example (only trusted files generated by AST renderer)
import subprocess
from pathlib import Path

def compile_tex(compiler: Path, workdir: Path, restricted_env: dict[str, str]):
    # Validate compiler absolute path against installation config, workdir is isolated scratch.
    command = [str(compiler), '-no-shell-escape', '-halt-on-error',
               '-interaction=nonstopmode', 'paper.tex']
    completed = subprocess.run(command, cwd=workdir, env=restricted_env,
                               shell=False, timeout=120, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError('TeX compilation failed; see sanitized compile log')
    # Production: run trusted bibliography step (BibTeX/Biber as template requires)
    # and repeat LaTeX until references resolve, with a bounded pass count.
    pdf = workdir / 'paper.pdf'
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise RuntimeError('Compiler did not create PDF')
    return pdf
```

This is a single compiler pass example; implement bibliography passes, aux/log inspection for unresolved citations/references, actual PDF parse and page count, and archive all necessary sources. Never use a shell command generated by model. User-facing export includes `draft|verified` mode, source/compiled status, approved hash, review report and limitations; if missing compiler, source bundle valid and PDF not available. Output ZIP paths sanitized, no absolute paths/zip-slip. Verify before package publication. No raw original PDFs distributed unless authorized.
