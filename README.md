# Zafran CLI

A command-line tool for managing Zafran customer onboarding.

## Quick Setup

```bash
# One-liner setup (creates venv, installs deps, browser)
./setup.sh

# Activate the virtual environment
source .venv/bin/activate

# Login and start using
./zafran-cli.py login
```

## Manual Installation

### Option 1: Poetry (recommended)

```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install with Poetry
poetry install

# Install browser
python -m playwright install chromium
```

### Option 2: pip

```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install requests beautifulsoup4 playwright

# Install browser
python -m playwright install chromium
```

## Commands

| Command | Description |
|---------|-------------|
| `login` | Login via browser (auto-captures cookies) |
| `configure` | Set up authentication manually |
| `verify` | Verify authentication is working |
| `create` | Create a new tenant |
| `list` | List all tenants |
| `search <query>` | Search for tenants by name |
| `set-active <tenant>` | Set a tenant as active |
| `set-inactive <tenant>` | Set a tenant as inactive |
| `delete <tenant>` | Delete a tenant (must be inactive) |

## Usage Examples

### Create a tenant
```bash
# Interactive
./zafran-cli.py create

# With flags
./zafran-cli.py create -n "Acme Corp" -s acme -i cybersecurity -y
```

### Search and manage tenants
```bash
# Search by name
./zafran-cli.py search acme

# Set inactive (by name or ID)
./zafran-cli.py set-inactive acme-corp

# Delete (must be inactive first)
./zafran-cli.py delete acme-corp
```

### List all tenants
```bash
./zafran-cli.py list
```

## Configuration

Auth tokens are stored in `~/.zafran-cli.json` with restricted permissions (600).

## Author

Domnick Eger (domnickeg@zafran.io)
