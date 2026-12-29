#!/bin/sh
# Starts Halo with a double click on macOS, and installs it before if needed.

cd "$(dirname "$0")" || exit 1
PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

if ! command -v uv >/dev/null; then
    echo "Installing uv ..."
    installer=$(curl -LsSf https://astral.sh/uv/install.sh) && printf '%s\n' "$installer" | sh
fi

# --inexact keeps optional packages such as OpenVINO.
echo "Checking the packages. The first time, this takes several minutes ..."
if ! uv sync --frozen --inexact --no-dev; then
    if ! .venv/bin/python -c "import halo.app"; then
        echo
        echo "Halo could not be installed. The first start needs internet."
        echo "The messages above say what went wrong."
        exit 1
    fi
    echo "The packages could not be checked. Starting what is installed."
fi

exec .venv/bin/python -m halo
