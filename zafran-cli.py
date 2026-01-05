#!/usr/bin/env python3
"""
Zafran Customer Onboarding CLI Tool

Usage:
    zafran-cli login              # Login via browser (auto-captures cookies)
    zafran-cli create             # Create a new tenant
    zafran-cli list               # List all tenants
    zafran-cli search <query>     # Search for tenants
"""

import argparse
import json
import os
import sys
import warnings
from pathlib import Path

# Suppress urllib3 OpenSSL warning
warnings.filterwarnings("ignore", message=".*OpenSSL.*")

import re

try:
    import requests
except ImportError:
    print("Error: 'requests' library is required. Install with: pip install requests")
    sys.exit(1)

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

CONFIG_FILE = Path.home() / ".zafran-cli.json"
BASE_URL = "https://devui.zafran.cc"

INDUSTRIES = [
    "cybersecurity",
    "finance",
    "healthcare",
    "technology",
    "retail",
    "manufacturing",
    "education",
    "government",
    "other"
]


def load_config():
    """Load configuration from config file."""
    if not CONFIG_FILE.exists():
        return None
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_config(config):
    """Save configuration to config file."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)
    os.chmod(CONFIG_FILE, 0o600)  # Restrict permissions
    print(f"Configuration saved to {CONFIG_FILE}")


def get_session():
    """Get a requests session with auth cookies."""
    config = load_config()
    if not config:
        print("Error: Not configured. Run 'zafran-cli configure' first.")
        sys.exit(1)

    session = requests.Session()
    session.cookies.set("CF_AppSession", config.get("cf_app_session", ""))
    session.cookies.set("CF_Authorization", config.get("cf_authorization", ""))
    session.headers.update({
        "User-Agent": "zafran-cli/1.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    return session


def cmd_configure(args):
    """Configure authentication credentials."""
    print("Zafran CLI Configuration")
    print("=" * 40)
    print("\nYou can find these values in your browser's developer tools")
    print("under Application > Cookies after logging into devui.zafran.cc\n")

    cf_app_session = input("CF_AppSession: ").strip()
    cf_authorization = input("CF_Authorization: ").strip()

    config = {
        "cf_app_session": cf_app_session,
        "cf_authorization": cf_authorization
    }
    save_config(config)
    print("\nConfiguration complete! Run 'zafran-cli verify' to test authentication.")


def cmd_login(args):
    """Login via browser and capture cookies automatically."""
    if not HAS_PLAYWRIGHT:
        print("Error: Playwright is required for browser login.")
        print("Install with: pip install playwright && python -m playwright install chromium")
        sys.exit(1)

    print("Opening browser for Cloudflare Access login...")
    print("Please complete the login process in the browser window.")
    print()

    cf_app_session = None
    cf_authorization = None

    with sync_playwright() as p:
        # Launch browser with GUI
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        # Navigate to the login page
        page.goto(f"{BASE_URL}/dev")

        # Wait for successful authentication (cookies will be set)
        print("Waiting for authentication...")
        try:
            # Wait until we're on the dev page with cookies set
            # Poll for the cookies
            max_wait = 120  # 2 minutes max
            waited = 0
            while waited < max_wait:
                cookies = context.cookies()
                cookie_dict = {c['name']: c['value'] for c in cookies}

                if 'CF_Authorization' in cookie_dict:
                    cf_authorization = cookie_dict['CF_Authorization']
                    cf_app_session = cookie_dict.get('CF_AppSession', '')
                    break

                page.wait_for_timeout(1000)  # Wait 1 second
                waited += 1

            if not cf_authorization:
                print("\nTimeout: Could not capture authentication cookies.")
                print("Please try again or use 'zafran-cli configure' for manual setup.")
                browser.close()
                sys.exit(1)

        except Exception as e:
            print(f"\nError during login: {e}")
            browser.close()
            sys.exit(1)

        browser.close()

    # Save the cookies
    config = {
        "cf_app_session": cf_app_session,
        "cf_authorization": cf_authorization
    }
    save_config(config)

    # Show who's logged in
    try:
        import base64
        payload = cf_authorization.split(".")[1]
        payload += "=" * (4 - len(payload) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(payload))
        print(f"\nLogged in as: {decoded.get('email', 'Unknown')}")
    except Exception:
        print("\nLogin successful!")

    print("You can now use other commands.")


def cmd_verify(args):
    """Verify authentication is working."""
    session = get_session()

    try:
        response = session.get(f"{BASE_URL}/dev")

        if response.status_code == 200:
            print("Authentication successful!")
            # Try to show who's logged in from the JWT
            config = load_config()
            if config and config.get("cf_authorization"):
                try:
                    import base64
                    token = config["cf_authorization"]
                    payload = token.split(".")[1]
                    # Add padding if needed
                    payload += "=" * (4 - len(payload) % 4)
                    decoded = json.loads(base64.urlsafe_b64decode(payload))
                    print(f"Logged in as: {decoded.get('email', 'Unknown')}")
                except Exception:
                    pass
        elif response.status_code == 403:
            print("Authentication failed: Access denied (token may be expired)")
            sys.exit(1)
        elif response.status_code == 401:
            print("Authentication failed: Invalid credentials")
            sys.exit(1)
        else:
            print(f"Unexpected response: {response.status_code}")
            sys.exit(1)

    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def cmd_create(args):
    """Create a new tenant."""
    session = get_session()

    # Interactive prompts if not provided via args
    name = args.name
    if not name:
        name = input("Tenant name: ").strip()
        if not name:
            print("Error: Tenant name is required")
            sys.exit(1)

    subdomain = args.subdomain
    if not subdomain:
        default_subdomain = name.lower().replace(" ", "-").replace("_", "-")
        subdomain = input(f"Subdomain [{default_subdomain}]: ").strip() or default_subdomain

    industry = args.industry
    if not industry:
        print(f"\nAvailable industries: {', '.join(INDUSTRIES)}")
        industry = input("Industry [cybersecurity]: ").strip() or "cybersecurity"

    sfid = args.sfid or ""
    if not args.sfid:
        sfid = input("Salesforce ID (optional): ").strip()

    # Confirm
    print(f"\nCreating tenant:")
    print(f"  Name:      {name}")
    print(f"  Subdomain: {subdomain}")
    print(f"  Industry:  {industry}")
    print(f"  SFID:      {sfid or '(none)'}")

    if not args.yes:
        confirm = input("\nProceed? [Y/n]: ").strip().lower()
        if confirm and confirm != 'y':
            print("Cancelled.")
            sys.exit(0)

    # Make request
    data = {
        "name": name,
        "subdomain": subdomain,
        "industry": industry,
        "sfid": sfid
    }

    try:
        response = session.post(
            f"{BASE_URL}/dev/tenants/create",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            allow_redirects=False
        )

        if response.status_code in (200, 201, 302, 303):
            print(f"\nTenant '{name}' created successfully!")
            print(f"URL: https://{subdomain}.zafran.cc")
            if response.headers.get("Location"):
                print(f"Redirected to: {response.headers['Location']}")
        else:
            print(f"\nError: Received status code {response.status_code}")
            print(response.text[:500] if response.text else "No response body")
            sys.exit(1)

    except requests.RequestException as e:
        print(f"\nError: {e}")
        sys.exit(1)


def cmd_set_active(args):
    """Set a tenant as active."""
    session = get_session()

    # Resolve tenant name/id
    print(f"Looking up tenant '{args.tenant}'...")
    tenant = resolve_tenant(session, args.tenant)
    if not tenant:
        print(f"Error: Tenant '{args.tenant}' not found.")
        sys.exit(1)

    tenant_id = tenant['id']
    tenant_name = tenant['name']
    status = "active" if tenant.get('is_active') else "inactive"

    print(f"Found: {tenant_name} (ID: {tenant_id}, currently {status})")

    if not args.yes:
        confirm = input(f"Set tenant '{tenant_name}' as ACTIVE? [y/N]: ").strip().lower()
        if confirm != 'y':
            print("Cancelled.")
            sys.exit(0)

    try:
        response = session.get(f"{BASE_URL}/dev/tenant/{tenant_id}/set_is_active/true")
        if response.status_code == 200:
            print(f"Tenant '{tenant_name}' (ID: {tenant_id}) set to ACTIVE")
        else:
            print(f"Error: {response.status_code} - {response.text}")
            sys.exit(1)
    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def cmd_set_inactive(args):
    """Set a tenant as inactive."""
    session = get_session()

    # Resolve tenant name/id
    print(f"Looking up tenant '{args.tenant}'...")
    tenant = resolve_tenant(session, args.tenant)
    if not tenant:
        print(f"Error: Tenant '{args.tenant}' not found.")
        sys.exit(1)

    tenant_id = tenant['id']
    tenant_name = tenant['name']
    status = "active" if tenant.get('is_active') else "inactive"

    print(f"Found: {tenant_name} (ID: {tenant_id}, currently {status})")

    if not args.yes:
        confirm = input(f"Set tenant '{tenant_name}' as INACTIVE? [y/N]: ").strip().lower()
        if confirm != 'y':
            print("Cancelled.")
            sys.exit(0)

    try:
        response = session.get(f"{BASE_URL}/dev/tenant/{tenant_id}/set_is_active/false")
        if response.status_code == 200:
            print(f"Tenant '{tenant_name}' (ID: {tenant_id}) set to INACTIVE")
        else:
            print(f"Error: {response.status_code} - {response.text}")
            sys.exit(1)
    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def cmd_delete(args):
    """Delete a tenant."""
    session = get_session()

    # Resolve tenant name/id
    print(f"Looking up tenant '{args.tenant}'...")
    tenant = resolve_tenant(session, args.tenant)
    if not tenant:
        print(f"Error: Tenant '{args.tenant}' not found.")
        sys.exit(1)

    tenant_id = tenant['id']
    tenant_name = tenant['name']
    is_active = tenant.get('is_active')

    print(f"\nFound: {tenant_name} (ID: {tenant_id})")

    # Check if tenant is active
    if is_active:
        print(f"\nError: Tenant '{tenant_name}' is currently ACTIVE.")
        print("You must set the tenant to INACTIVE before deleting.")
        print(f"\nRun: ./zafran-cli.py set-inactive {tenant_name}")
        sys.exit(1)

    print(f"\nWARNING: This will DELETE tenant '{tenant_name}' and ALL its data!")
    print("This action cannot be undone.")

    if not args.yes:
        confirm = input(f"\nType '{tenant_name}' to confirm deletion: ").strip()
        if confirm != tenant_name:
            print("Name does not match. Cancelled.")
            sys.exit(0)

    try:
        response = session.delete(f"{BASE_URL}/dev/tenant/{tenant_id}/delete")
        if response.status_code == 200:
            print(f"\nTenant '{tenant_name}' (ID: {tenant_id}) deletion initiated.")
            print("Note: Deletion happens via Kafka and may take a while.")
        else:
            print(f"Error: {response.status_code} - {response.text}")
            sys.exit(1)
    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def parse_tenants_html(html):
    """Extract tenant info from HTML response."""
    tenants = []

    if HAS_BS4:
        soup = BeautifulSoup(html, 'html.parser')
        # Parse table rows - structure is: ID, Name, IsActive, IsCustomer, Links
        for row in soup.find_all('tr', class_='tenant-row'):
            cells = row.find_all('td')
            if len(cells) >= 3:
                tenant_id = cells[0].get_text(strip=True)
                # Name is in second cell, might be a link
                name_cell = cells[1]
                link = name_cell.find('a')
                name = link.get_text(strip=True) if link else name_cell.get_text(strip=True)
                is_active = cells[2].get_text(strip=True) if len(cells) > 2 else 'unknown'

                if tenant_id.isdigit():
                    tenants.append({
                        'id': int(tenant_id),
                        'name': name,
                        'is_active': is_active.lower() == 'true'
                    })
    else:
        # Regex fallback - parse table rows
        # Pattern: <td>ID</td> followed by name in link
        pattern = r'<tr[^>]*class="tenant-row"[^>]*>.*?<td>(\d+)</td>.*?<td>.*?(?:<a[^>]*>([^<]+)</a>|([^<]+)).*?</td>.*?<td>(true|false)</td>'
        for match in re.finditer(pattern, html, re.DOTALL):
            tenant_id = match.group(1)
            name = match.group(2) or match.group(3)
            is_active = match.group(4)
            if name:
                tenants.append({
                    'id': int(tenant_id),
                    'name': name.strip(),
                    'is_active': is_active.lower() == 'true'
                })

    return tenants


def resolve_tenant(session, name_or_id):
    """Resolve a tenant name or ID to tenant info. Returns dict with id, name, is_active."""
    # If it's a number, search for it
    try:
        tenant_id = int(name_or_id)
        # Still search to get the name for confirmation
        response = session.get(f"{BASE_URL}/dev", params={"search": str(tenant_id)})
        if response.status_code == 200:
            tenants = parse_tenants_html(response.text)
            for t in tenants:
                if t['id'] == tenant_id:
                    return t
        # If not found by search, just return the ID
        return {'id': tenant_id, 'name': f'Tenant {tenant_id}', 'is_active': None}
    except ValueError:
        pass

    # It's a name, search for it
    response = session.get(f"{BASE_URL}/dev", params={"search": name_or_id})
    if response.status_code != 200:
        return None

    tenants = parse_tenants_html(response.text)

    # Look for exact match first
    for t in tenants:
        if t['name'].lower() == name_or_id.lower():
            return t

    # If only one result, use it
    if len(tenants) == 1:
        return tenants[0]

    # Multiple matches - ask user to choose
    if len(tenants) > 1:
        print(f"Multiple tenants match '{name_or_id}':")
        for i, t in enumerate(tenants, 1):
            status = "active" if t['is_active'] else "inactive"
            print(f"  {i}. {t['name']} (ID: {t['id']}, {status})")

        choice = input("Enter number to select (or 'q' to cancel): ").strip()
        if choice.lower() == 'q':
            return None
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(tenants):
                return tenants[idx]
        except ValueError:
            pass
        print("Invalid selection.")
        return None

    # No matches
    return None


def cmd_list(args):
    """List all tenants."""
    session = get_session()

    try:
        response = session.get(f"{BASE_URL}/dev/tenants")

        if response.status_code == 200:
            content = response.text

            # If it's JSON
            try:
                data = response.json()
                print("Tenants:")
                print("-" * 40)
                for tenant in data:
                    print(f"  {tenant.get('name', 'Unknown')} ({tenant.get('subdomain', 'N/A')})")
                return
            except json.JSONDecodeError:
                pass

            # Parse HTML
            tenants = parse_tenants_html(content)
            if tenants:
                print("Tenants:")
                print("-" * 60)
                print(f"  {'ID':<6} {'Name':<30} {'Status':<10}")
                print("-" * 60)
                for t in tenants:
                    status = "active" if t.get('is_active') else "inactive"
                    print(f"  {t['id']:<6} {t['name']:<30} {status:<10}")
                print(f"\nTotal: {len(tenants)} tenants")
            else:
                # Couldn't parse - save to temp file for debugging
                print("Could not parse tenant list from HTML.")
                print(f"Hint: Install beautifulsoup4 for better parsing: pip install beautifulsoup4")
                print(f"Open in browser: {BASE_URL}/dev/tenants")
        else:
            print(f"Error: Received status code {response.status_code}")
            sys.exit(1)

    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def cmd_search(args):
    """Search for tenants."""
    session = get_session()
    query = args.query

    if not query:
        query = input("Search query: ").strip()
        if not query:
            print("Error: Search query is required")
            sys.exit(1)

    try:
        response = session.get(f"{BASE_URL}/dev", params={"search": query})

        if response.status_code == 200:
            content = response.text

            # Try JSON
            try:
                data = response.json()
                print(f"Search results for '{query}':")
                print("-" * 40)
                if isinstance(data, list):
                    for tenant in data:
                        print(f"  {tenant.get('name', 'Unknown')} ({tenant.get('subdomain', 'N/A')})")
                else:
                    print(json.dumps(data, indent=2))
                return
            except json.JSONDecodeError:
                pass

            # Parse HTML
            tenants = parse_tenants_html(content)
            if tenants:
                print(f"Search results for '{query}':")
                print("-" * 60)
                print(f"  {'ID':<6} {'Name':<30} {'Status':<10}")
                print("-" * 60)
                for t in tenants:
                    status = "active" if t.get('is_active') else "inactive"
                    print(f"  {t['id']:<6} {t['name']:<30} {status:<10}")
                print(f"\nFound: {len(tenants)} tenants")
            else:
                print(f"No results found for '{query}'")
                print(f"Open in browser: {BASE_URL}/dev?search={query}")
        else:
            print(f"Error: Received status code {response.status_code}")
            sys.exit(1)

    except requests.RequestException as e:
        print(f"Error: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        prog="zafran-cli",
        description="Zafran Customer Onboarding CLI Tool"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Login command
    subparsers.add_parser("login", help="Login via browser (auto-captures cookies)")

    # Configure command
    subparsers.add_parser("configure", help="Set up authentication manually")

    # Verify command
    subparsers.add_parser("verify", help="Verify authentication is working")

    # Create command
    create_parser = subparsers.add_parser("create", help="Create a new tenant")
    create_parser.add_argument("-n", "--name", help="Tenant name")
    create_parser.add_argument("-s", "--subdomain", help="Subdomain")
    create_parser.add_argument("-i", "--industry", choices=INDUSTRIES, help="Industry")
    create_parser.add_argument("--sfid", help="Salesforce ID")
    create_parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")

    # List command
    subparsers.add_parser("list", help="List all tenants")

    # Search command
    search_parser = subparsers.add_parser("search", help="Search for tenants")
    search_parser.add_argument("query", nargs="?", help="Search query")

    # Set active command
    set_active_parser = subparsers.add_parser("set-active", help="Set a tenant as active")
    set_active_parser.add_argument("tenant", help="Tenant name or ID")
    set_active_parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")

    # Set inactive command
    set_inactive_parser = subparsers.add_parser("set-inactive", help="Set a tenant as inactive")
    set_inactive_parser.add_argument("tenant", help="Tenant name or ID")
    set_inactive_parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")

    # Delete command
    delete_parser = subparsers.add_parser("delete", help="Delete a tenant (destructive!)")
    delete_parser.add_argument("tenant", help="Tenant name or ID")
    delete_parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation (dangerous!)")

    args = parser.parse_args()

    if args.command == "login":
        cmd_login(args)
    elif args.command == "configure":
        cmd_configure(args)
    elif args.command == "verify":
        cmd_verify(args)
    elif args.command == "create":
        cmd_create(args)
    elif args.command == "list":
        cmd_list(args)
    elif args.command == "search":
        cmd_search(args)
    elif args.command == "set-active":
        cmd_set_active(args)
    elif args.command == "set-inactive":
        cmd_set_inactive(args)
    elif args.command == "delete":
        cmd_delete(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
