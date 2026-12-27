from pathlib import Path
from textwrap import dedent

import streamlit as st

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

LANGUAGES = {".py": "python", ".yml": "yaml", ".sql": "sql", ".json": "json"}


def show_code(file_name, text, count):
    """
    Show a few lines of a real project file, starting at the line that contains the text.
    """
    lines = (PROJECT_FOLDER / file_name).read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if text in line)

    st.caption(f"{file_name}, line {start + 1}")
    st.code(
        dedent("\n".join(lines[start:start + count])),
        language=LANGUAGES.get(Path(file_name).suffix, "docker"), wrap_lines=True
    )


def show_service(name):
    """
    Show the part of docker-compose.yml that describes one container.
    """
    lines = (PROJECT_FOLDER / "docker-compose.yml").read_text(encoding="utf-8").splitlines()
    start = lines.index(f"  {name}:")
    end = start + 1

    # The part ends at the next empty line
    while end < len(lines) and lines[end].strip():
        end += 1

    st.caption(f"docker-compose.yml, line {start + 1}")
    st.code(dedent("\n".join(lines[start:end])), language="yaml", wrap_lines=True)
