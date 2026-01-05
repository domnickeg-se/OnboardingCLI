#!/bin/bash
# Zafran CLI Setup Script

set -e

echo "Setting up Zafran CLI..."

# Create virtual environment
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source .venv/bin/activate

# Install dependencies
if command -v poetry &> /dev/null; then
    echo "Installing dependencies with Poetry..."
    poetry install --no-root
else
    echo "Installing dependencies with pip..."
    pip install requests beautifulsoup4 playwright
fi

# Install Playwright browser
echo "Installing Chromium browser..."
python -m playwright install chromium

echo ""
echo "Setup complete!"
echo ""
echo "To activate the virtual environment, run:"
echo "  source .venv/bin/activate"
echo ""
echo "Then run the CLI:"
echo "  ./zafran-cli.py login"
