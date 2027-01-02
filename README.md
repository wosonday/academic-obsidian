# academic-obsidian

An Obsidian vault and the `paper` CLI for writing research papers with Zotero and AI agents (Claude, Codex and `agy`). Each paper has its own workspace and passes quality gates before submission.

The guides are in Vietnamese. Start with [HUONG-DAN.md](HUONG-DAN.md).

<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset=".github/images/paper-gates-dark.svg">
  <source media="(prefers-reduced-motion: reduce)" srcset=".github/images/paper-gates-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset=".github/images/paper-gates-dark.gif">
  <img src=".github/images/paper-gates-light.gif" width="100%" alt="A paper moves from idea through gates G1 design, G2 data, G3 interpretation and G4 verification to submission. G1 and G3 need written approval from the principal investigator. G5, an HTML explanation, applies to every result.">
</picture>

Interactive version: clone the repository and open [`.github/visuals/paper-gates/page.html`](.github/visuals/paper-gates/page.html) in a browser.

## What is in this repository

| Path | Content |
|---|---|
| [`.harness/`](.harness/ACADEMIC.md) | The `paper` CLI, lab rules, gate templates and tests |
| [`HUONG-DAN.md`](HUONG-DAN.md) | Quick guide and command list |
| [`HOME-sample.md`](HOME-sample.md) | Sample progress board with made-up data |

Manuscripts, data and lab notes (`workspace/`) and the real `HOME.md` stay on the local machine.

## Main commands

Run from the vault root. In PowerShell, `paper` is `.\.harness\bin\paper.ps1`.

| Task | Command |
|---|---|
| Create a paper | `paper new <slug> --title "Title" --collection <KEY>` |
| Show status | `paper status` |
| Sync Zotero to `refs.bib` and reading notes | `paper sources <slug>` (add `--apply` to write) |
| Check the gates | `paper gate check <slug>` |
| Refresh the progress board | `paper home` |

Commands that write to Zotero or a notebook are dry runs unless you add `--apply`.

## Requirements

- Python 3.11 or later (standard library only) and Git
- Obsidian
- Zotero with Better BibTeX, for citations

## Check the harness

```powershell
Set-Location .harness
python -B scripts/lint_harness.py
python -B -m unittest discover -s tests
```

## Rebuild the figure

Edit [`page.html`](.github/visuals/paper-gates/page.html), then run this from the repository root to recreate the light and dark SVG and GIF files. It needs Chrome or Edge, Node 22 or later, and Pillow (`python -m pip install pillow`).

```bash
python .github/visuals/export_readme.py .github/visuals/paper-gates/page.html .github/images/paper-gates
```
