"""Render the entire offline checker table from the exposure warning matrix."""
import argparse
import html
import re

from skilllib import REPO_ROOT

MATRIX = REPO_ROOT / "assets/species-drug-safety-matrix.md"
DEMO = REPO_ROOT / "demo/safety-checker.html"
START = "<!-- Begin generated warnings -->"
END = "<!-- End generated warnings -->"


def render(matrix, demo):
    if demo.count(START) != 1 or demo.count(END) != 1 or demo.index(START) > demo.index(END):
        raise ValueError("Expected one generated warning table")
    rows = [[cell.strip() for cell in line[1:-1].split("|")]
            for line in matrix.splitlines() if line.startswith("|") and line.endswith("|")]
    species = re.findall(r'<option value="[a-z]+">([A-Za-z]+)</option>', demo)
    choices = re.findall(r'<option value="([^"]+)" data-key="[^"]+">', demo)
    if (not species or len(set(species)) != len(species) or not choices
            or len(set(choices)) != len(choices) or len(rows) != len(choices) + 2
            or rows[0] != ["Substance", *species] or [r[0] for r in rows[2:]] != choices):
        raise ValueError("The warning matrix must cover every species and preset once, in order")
    # A table header group lets print engines repeat the species on later pages.
    columns = "".join(f'<th scope="col">{html.escape(s)}</th>' for s in rows[0])
    lines = [f"<thead><tr>{columns}</tr></thead>", "<tbody>"]
    for name, *cells in rows[2:]:
        if len(cells) != len(species):
            raise ValueError(f"Missing or extra species for {name}")
        lines.append(f'<tr><th scope="row">{html.escape(name)}</th>')
        for cell in cells:
            level, _, detail = cell.partition(". ")
            if level not in {"Pending", "Caution", "Emergency"}:
                raise ValueError(f"Invalid warning status for {name}")
            warning = f'<span class="detail">{html.escape(detail)}</span>' if detail else ""
            lines.append(f'<td data-level="{level}">{level}{warning}</td>')
        lines.append("</tr>")
    lines.append("</tbody>")
    table = "\n      ".join(lines)
    return demo.split(START)[0] + START + "\n      " + table + "\n      " + END + demo.split(END)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    current = DEMO.read_text(encoding="utf-8")
    updated = render(MATRIX.read_text(encoding="utf-8"), current)
    if opts.check and current != updated:
        raise SystemExit("Safety demo is stale. Run python3 scripts/sync_safety_warnings.py")
    if not opts.check:
        DEMO.write_text(updated, encoding="utf-8")
