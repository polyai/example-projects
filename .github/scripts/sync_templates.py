"""Mirror the studio template catalogue into this repo, one folder per template.

Each template is loaded with `poly template load`, which reads it through the template API, so
the key needs no access to the account that owns the templates. Every template loads before
anything is deleted, and if one fails the script stops with an error, so nothing is committed.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REGION = "studio"
ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
TABLE_START = "<!-- templates:start -->"
TABLE_END = "<!-- templates:end -->"


def poly(*args: str) -> dict:
    """Run a poly command with --json and return its output, exiting if it failed."""
    result = subprocess.run(
        ["poly", *args, "--json"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    try:
        output = json.loads(result.stdout)
    except json.JSONDecodeError:
        output = {}
    if result.returncode != 0 or output.get("success") is False:
        sys.exit(
            f"poly {' '.join(args)} failed: {output.get('error') or result.stderr.strip()}"
        )
    return output


def folder_name(display_name: str) -> str:
    """The template's folder: its display name in lowercase, words joined by underscores."""
    return re.sub(r"[^a-z0-9]+", "_", display_name.lower()).strip("_")


def write_project_yaml(folder: Path, template: dict) -> None:
    """Point the folder at the template's own project, so the files say where they came from."""
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text(
        f"project_id: {template['genaiProjectId']}\n"
        f"account_id: {template['genaiAccountId']}\n"
        f"region: {REGION}\n"
        f"project_name: {json.dumps(template['displayName'])}\n",
        encoding="utf-8",
    )


def table_cell(text: str) -> str:
    """Text made safe for one Markdown table cell."""
    return " ".join(text.split()).replace("|", "\\|")


def readme_table(templates: dict[str, dict]) -> str:
    """The README's template table, one row per folder."""
    rows = [
        f"| [`{name}`]({name}) | {table_cell(t['displayName'])} | "
        f"{table_cell(t.get('description') or '')} |"
        for name, t in templates.items()
    ]
    return "\n".join(["| Folder | Template | What it does |", "|---|---|---|", *rows])


def main() -> None:
    catalogue = poly("template", "list", "--region", REGION).get("templates") or []
    if not catalogue:
        sys.exit("The template catalogue is empty; leaving the repo as it is.")

    templates: dict[str, dict] = {}
    for template in sorted(catalogue, key=lambda t: t["displayName"].lower()):
        name = folder_name(template["displayName"])
        if name in templates:
            sys.exit(f"Two templates map to the folder {name!r}.")
        templates[name] = template

    for name, template in templates.items():
        folder = ROOT / name
        write_project_yaml(folder, template)
        poly(
            "template",
            "load",
            template["displayName"],
            "--region",
            REGION,
            "--path",
            str(folder),
            "--force",
        )
        # Lint findings in a template aren't a reason to stop the sync.
        subprocess.run(["poly", "format", "--path", str(folder)], cwd=ROOT, check=False)
        print(f"Loaded {template['displayName']} into {name}/")

    for project_yaml in sorted(ROOT.glob("*/project.yaml")):
        if project_yaml.parent.name not in templates:
            print(f"Removing {project_yaml.parent.name}/, which isn't in the catalogue")
            shutil.rmtree(project_yaml.parent)

    readme = README.read_text(encoding="utf-8")
    start, end = readme.index(TABLE_START), readme.index(TABLE_END)
    README.write_text(
        readme[: start + len(TABLE_START)]
        + "\n"
        + readme_table(templates)
        + "\n"
        + readme[end:],
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
