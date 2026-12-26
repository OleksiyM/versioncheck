# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "requests",
# ]
# ///

import sys
import os
import platform
import subprocess
import requests
import re
import argparse
import tomllib
import time
import json
import tarfile
import shutil
import tempfile
import plistlib
import struct
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

# Maximum execution time for shell commands and network requests (GitHub API)
TIMEOUT_SECONDS = 10

# Logging setup
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "versioncheck.log"

def strip_ansi(text: str) -> str:
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    return ansi_escape.sub('', text)

def cprint(msg: str, end: str = "\n"):
    """Prints to console and logs to file with timestamp."""
    print(msg, end=end)
    clean_msg = strip_ansi(msg)
    timestamp = time.strftime("[%Y-%m-%d %H:%M:%S]")
    
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        if clean_msg.strip():
            for line in clean_msg.splitlines():
                f.write(f"{timestamp} {line}\n")
        else:
            f.write(f"{clean_msg}{end}")

def run_and_log_subprocess(cmd: str):
    """Runs a shell command, prints output in real-time, and logs it."""
    process = subprocess.Popen(
        cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    for line in process.stdout:
        print(line, end="")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('[%Y-%m-%d %H:%M:%S]')} [CMD] {strip_ansi(line)}")
    
    process.wait()
    if process.returncode != 0:
        raise subprocess.CalledProcessError(process.returncode, cmd)

class Colors:
    GRAY = "\033[90m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    BOLD = "\033[1m"

def get_script_version() -> str:
    """Reads the script version dynamically from pyproject.toml."""
    try:
        pyproject_path = Path(__file__).parent / "pyproject.toml"
        if pyproject_path.exists():
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)
                return data.get("project", {}).get("version", "0.2.1")
    except Exception:
        pass
    return "0.2.1"

def parse_version(v_str: str) -> tuple:
    """Parses a version string into a tuple of integers/strings for comparison."""
    parts = []
    for part in re.split(r'[\.\-]', v_str):
        if part.isdigit():
            parts.append(int(part))
        else:
            parts.append(part)
    return tuple(parts)

@dataclass
class AppConfig:
    """Configuration for an application to check."""
    name: str
    command: list[str]
    github_repo: str
    # Regex to extract the version number (e.g., matching "0.14.5" from "v0.14.5")
    version_regex: str = r"(\d+\.\d+(?:\.\d+[a-zA-Z0-9\-]*)?)"
    remote_version_regex: str = ""  # Optional regex specifically for parsing remote version
    
    # Update logic settings
    ignore_update: bool = False     # If True, ignore updates for this app
    auto_update: bool = False       # If True, prompt to run the update command
    update_cmd: str = ""            # Command to run for updating the app
    show_message: bool = False      # If True, show the prepared message for Eva
    version_url: str = ""           # Custom URL to fetch version from (instead of GitHub releases)
    short_name: str = ""            # Short name for compact/Telegram layout

# List of applications to monitor. You can easily expand this list.
APPS = [
    AppConfig(
        name="VersionCheck",
        command=["uv", "run", str(Path(__file__).resolve()), "--version"],
        github_repo="OleksiyM/versioncheck",
        auto_update=True,
        update_cmd="git pull origin main"
    ),
    AppConfig(
        name="Antigravity CLI",
        short_name="agy CLI",
        command=["agy", "--version"],
        github_repo="google-antigravity/antigravity-cli",
        version_url="https://antigravity-cli-auto-updater-974169037036.us-central1.run.app",
        auto_update=True,
        update_cmd="agy update"
    ),
    AppConfig(
        name="Antigravity IDE",
        short_name="agy IDE",
        command=["agy-ide", "--version"],
        github_repo="google-antigravity/antigravity-ide",
        version_url="https://antigravity-ide-auto-updater-974169037036.us-central1.run.app",
        ignore_update=True
    ),
    AppConfig(
        name="Antigravity 2",
        short_name="agy 2",
        command=[],  # No direct version command, custom parser reads app.asar
        github_repo="",
        version_url="https://antigravity-hub-auto-updater-974169037036.us-central1.run.app/manifest/latest-x64-linux.yml",
        version_regex=r"version:\s*(\d+\.\d+(?:\.\d+[a-zA-Z0-9\-]*)?)",
        ignore_update=True
    ),
    AppConfig(
        name="Grok",
        command=["grok", "--version"],
        github_repo="xai-org/grok-build",
        version_url="https://x.ai/cli/stable",
        auto_update=True,
        update_cmd="curl -fsSL https://x.ai/cli/install.sh | bash"
    ),
    AppConfig(
        name="LocalSend",
        command=[],
        github_repo="localsend/localsend",
        auto_update=True,
        update_cmd=f'"{sys.executable}" "{Path(__file__).resolve()}" --update-localsend'
    ),
    AppConfig(
        name="OpenCode",
        command=["opencode", "--version"],
        github_repo="anomalyco/opencode",
        auto_update=True,
        update_cmd="opencode upgrade"
    ),
    AppConfig(
        name="Codex",
        command=["codex", "--version"],
        github_repo="openai/codex",
        auto_update=True,
        update_cmd="codex update"
    ),
    AppConfig(
        name="Omawrite",
        command=[],
        github_repo="omacom/omawrite",
        auto_update=True,
        update_cmd=str(Path.home() / ".local/bin/omawrite-update")
    ),
    AppConfig(
        name="Claude Code",
        command=["claude", "--version"],
        github_repo="anthropics/claude-code",
        auto_update=True,
        update_cmd="claude update"
    ),
    AppConfig(
        name="OpenClaw",
        command=["openclaw", "--version"],
        github_repo="openclaw/openclaw",
        show_message=True
    ),
    AppConfig(
        name="Qwen",
        command=["qwen", "--version"],
        github_repo="QwenLM/qwen-code",
        version_url="https://registry.npmjs.org/@qwen-code/qwen-code/latest",
        remote_version_regex=r'"version"\s*:\s*"([^"]+)"',
        ignore_update=True
    ),
]

def get_local_version(app: AppConfig) -> Optional[str]:
    """Retrieves the local version of the application using its CLI command."""
    if app.name == "Omawrite":
        repo_dir = Path.home() / "devapps/omawrite"
        if not (repo_dir / ".git").exists() or not shutil.which("git"):
            return None
        try:
            res = subprocess.run(
                ["git", "-C", str(repo_dir), "describe", "--tags", "--abbrev=0"],
                capture_output=True, text=True, timeout=TIMEOUT_SECONDS
            )
            if res.returncode == 0 and res.stdout.strip():
                match = re.search(app.version_regex, res.stdout.strip())
                if match:
                    return match.group(1)
        except Exception:
            pass
        return None

    if app.name == "Antigravity IDE":
        # Custom logic to read internal version from package.json or product.json
        # Prefer product.json ideVersion because that's what the update server reports (e.g. 2.1.1)
        paths = [
            "/usr/share/antigravity-ide/resources/app/product.json",
            "/usr/share/antigravity-ide/resources/app/package.json",
            "/Applications/Antigravity IDE.app/Contents/Resources/app/product.json",
            "/Applications/Antigravity IDE.app/Contents/Resources/app/package.json",
            str(Path.home() / "Applications/AntigravityIDE/resources/app/product.json"),
            str(Path.home() / "Applications/AntigravityIDE/resources/app/package.json"),
            str(Path.home() / "Applications/Antigravity IDE.app/Contents/Resources/app/product.json"),
            str(Path.home() / "Applications/Antigravity IDE.app/Contents/Resources/app/package.json"),
        ]
        for p in paths:
            path = Path(p)
            if path.exists():
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        # Prefer ideVersion first (from product.json) so it yields 2.1.1, else fallback to version
                        val = data.get("ideVersion") or data.get("version")
                        if val:
                            return val
                except Exception:
                    pass

    if app.name == "Antigravity 2":
        def _extract_version_from_asar_bytes(data: bytes) -> Optional[str]:
            # Fast & exact: parse ASAR pickle header and read root package.json
            try:
                if len(data) >= 16:
                    hdr_end = 8 + struct.unpack("<I", data[4:8])[0]
                    hdr_len = struct.unpack("<I", data[12:16])[0]
                    if 16 + hdr_len <= len(data):
                        hdr = json.loads(data[16:16 + hdr_len].decode("utf-8"))
                        pkg = hdr.get("files", {}).get("package.json")
                        if isinstance(pkg, dict) and "offset" in pkg and "size" in pkg:
                            off = hdr_end + int(pkg["offset"])
                            size = int(pkg["size"])
                            pkg_data = json.loads(data[off:off + size].decode("utf-8"))
                            val = pkg_data.get("version")
                            if val:
                                return str(val)
            except Exception:
                pass

            # Fallback: byte scan for package.json payload
            idx = 0
            while True:
                idx = data.find(b'"version"', idx)
                if idx == -1:
                    break
                chunk = data[idx:idx + 300].decode("utf-8", errors="ignore")
                if "antigravity" in chunk and "description" in chunk:
                    match = re.search(r'"version"\s*:\s*"([^"]+)"', chunk)
                    if match:
                        return match.group(1)
                idx += 9
            return None

        # 1. Try AppImage directly via squashfs offset + unsquashfs (no disk extraction)
        appimage_paths = [
            Path.home() / "Applications/Antigravity.AppImage",
        ]
        unsquashfs_bin = shutil.which("unsquashfs")
        if unsquashfs_bin:
            for appimage in appimage_paths:
                if appimage.exists() and os.access(appimage, os.X_OK):
                    try:
                        off_res = subprocess.run(
                            [str(appimage), "--appimage-offset"],
                            capture_output=True, text=True, timeout=TIMEOUT_SECONDS
                        )
                        offset = off_res.stdout.strip()
                        if off_res.returncode == 0 and offset.isdigit():
                            cat_res = subprocess.run(
                                [unsquashfs_bin, "-o", offset, "-cat", str(appimage), "resources/app.asar"],
                                capture_output=True, timeout=TIMEOUT_SECONDS
                            )
                            if cat_res.returncode == 0 and cat_res.stdout:
                                val = _extract_version_from_asar_bytes(cat_res.stdout)
                                if val:
                                    return val
                    except Exception:
                        pass

        # 2. Fallback: unpacked app.asar paths
        paths = [
            "/usr/share/antigravity/resources/app.asar",
            "/Applications/Antigravity.app/Contents/Resources/app.asar",
            str(Path.home() / "Applications/Antigravity/resources/app.asar"),
            str(Path.home() / "Applications/Antigravity.app/Contents/Resources/app.asar"),
        ]
        for p in paths:
            path = Path(p)
            if path.exists():
                try:
                    with open(path, "rb") as f:
                        val = _extract_version_from_asar_bytes(f.read())
                        if val:
                            return val
                except Exception:
                    pass
        return None

    if app.name == "LocalSend":
        # macOS Info.plist paths
        mac_paths = [
            Path("/Applications/LocalSend.app/Contents/Info.plist"),
            Path.home() / "Applications/LocalSend.app/Contents/Info.plist",
        ]
        for p in mac_paths:
            if p.exists():
                try:
                    with open(p, "rb") as f:
                        data = plistlib.load(f)
                        val = data.get("CFBundleShortVersionString") or data.get("CFBundleVersion")
                        if val:
                            return str(val)
                except Exception:
                    pass

        # Linux / portable paths
        linux_paths = [
            Path.home() / "Applications/LocalSend/data/flutter_assets/version.json",
            Path("/opt/LocalSend/data/flutter_assets/version.json"),
            Path("/usr/share/localsend/data/flutter_assets/version.json"),
        ]
        for p in linux_paths:
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        val = data.get("version")
                        if val:
                            return str(val)
                except Exception:
                    pass
        return None

    if not app.command:
        return None

    if not shutil.which(app.command[0]):
        return None

    try:
        result = subprocess.run(
            app.command, 
            capture_output=True, 
            text=True, 
            timeout=TIMEOUT_SECONDS
        )
        
        # Check both stdout and stderr (some apps print version to stderr)
        output = result.stdout.strip() or result.stderr.strip()
        
        # Attempt to parse version using regex
        match = re.search(app.version_regex, output)
        if match:
            return match.group(1)
        else:
            if "--compact" in sys.argv or "-c" in sys.argv:
                cprint(f"❌ {app.short_name or app.name} › parse error")
            else:
                cprint(f"❌ {app.name:<15} : Local version parse error")
            return None
            
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        if "--compact" in sys.argv or "-c" in sys.argv:
            cprint(f"❌ {app.short_name or app.name} › timeout")
        else:
            cprint(f"❌ {app.name:<15} : Local check timeout")
        return None
    except Exception as e:
        if "--compact" in sys.argv or "-c" in sys.argv:
            cprint(f"❌ {app.short_name or app.name} › failed")
        else:
            cprint(f"❌ {app.name:<15} : Local check failed")
        return None

_GITHUB_TOKEN = None
_TOKEN_CHECKED = False

def get_github_token() -> Optional[str]:
    """Retrieves GitHub token from env or gh CLI to avoid API rate limits."""
    global _GITHUB_TOKEN, _TOKEN_CHECKED
    if not _TOKEN_CHECKED:
        _TOKEN_CHECKED = True
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if token:
            _GITHUB_TOKEN = token
        else:
            try:
                res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=2)
                if res.returncode == 0 and res.stdout.strip():
                    _GITHUB_TOKEN = res.stdout.strip()
            except Exception:
                pass
    return _GITHUB_TOKEN

def get_github_version(app: AppConfig) -> Optional[str]:
    """Retrieves the latest version of the application from GitHub Releases API or a custom URL."""
    url = app.version_url if app.version_url else f"https://api.github.com/repos/{app.github_repo}/releases/latest"
    accept_header = "application/json, text/plain, */*" if app.version_url else "application/vnd.github.v3+json"
    headers = {
        "Accept": accept_header,
        "User-Agent": "VersionChecker-Script/1.0"
    }
    token = get_github_token()
    if token and not app.version_url:
        headers["Authorization"] = f"Bearer {token}"
    
    try:
        response = requests.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
        
        if response.status_code == 404:
            source_name = "Custom URL" if app.version_url else "GitHub repo"
            if "--compact" in sys.argv or "-c" in sys.argv:
                cprint(f"❌ {app.short_name or app.name} › not found")
            else:
                cprint(f"❌ {app.name:<15} : {source_name} not found")
            return None
            
        response.raise_for_status()
        
        regex = app.remote_version_regex or app.version_regex
        if app.version_url:
            # Custom parsing for raw text response
            text = response.text
            match = re.search(regex, text)
            if match:
                return match.group(1)
            else:
                if "--compact" in sys.argv or "-c" in sys.argv:
                    cprint(f"❌ {app.short_name or app.name} › parse error")
                else:
                    cprint(f"❌ {app.name:<15} : Custom URL version parse error")
                return None
        else:
            data = response.json()
            tag = data.get("tag_name", "")
            
            # Parse the tag using regex to ensure we just compare numeric version parts
            match = re.search(regex, tag)
            if match:
                return match.group(1)
            else:
                if "--compact" in sys.argv or "-c" in sys.argv:
                    cprint(f"❌ {app.short_name or app.name} › parse error")
                else:
                    cprint(f"❌ {app.name:<15} : GitHub version parse error")
                return None
            
    except requests.exceptions.Timeout:
        if "--compact" in sys.argv or "-c" in sys.argv:
            cprint(f"❌ {app.short_name or app.name} › API timeout")
        else:
            cprint(f"❌ {app.name:<15} : API/URL request timeout")
        return None
    except requests.exceptions.RequestException as e:
        if "--compact" in sys.argv or "-c" in sys.argv:
            cprint(f"❌ {app.short_name or app.name} › API error")
        else:
            cprint(f"❌ {app.name:<15} : API/URL request failed")
        return None

def update_localsend():
    """Cross-platform updater for LocalSend (Linux & macOS)."""
    current_os = platform.system().lower()
    
    print("🔍 Fetching latest LocalSend release info from GitHub...")
    resp = requests.get(
        "https://api.github.com/repos/localsend/localsend/releases/latest",
        headers={"Accept": "application/vnd.github.v3+json", "User-Agent": "VersionChecker/1.0"},
        timeout=TIMEOUT_SECONDS
    )
    resp.raise_for_status()
    release_data = resp.json()
    assets = release_data.get("assets", [])
    
    if current_os == "darwin":
        # Check if installed via Homebrew first
        brew_check = subprocess.run(["brew", "list", "--cask", "localsend"], capture_output=True, text=True)
        if brew_check.returncode == 0:
            print("📦 Updating LocalSend via Homebrew Cask...")
            subprocess.run(["brew", "upgrade", "--cask", "localsend"], check=True)
            return

        # Standalone .dmg update on macOS
        dmg_url = None
        for asset in assets:
            name = asset.get("name", "")
            if name.endswith(".dmg") and "CLI" not in name:
                dmg_url = asset.get("browser_download_url")
                break
        
        if not dmg_url:
            raise RuntimeError("Could not find LocalSend .dmg in latest GitHub release.")
        
        print(f"⬇️ Downloading {dmg_url}...")
        with tempfile.NamedTemporaryFile(suffix=".dmg", delete=False) as tmp_file:
            tmp_dmg = tmp_file.name
            with requests.get(dmg_url, stream=True, timeout=60) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=8192):
                    tmp_file.write(chunk)
        
        try:
            print("🛑 Closing running LocalSend...")
            subprocess.run(["pkill", "-x", "LocalSend"], capture_output=True)
            time.sleep(1)
            
            mount_point = tempfile.mkdtemp(prefix="localsend_mount_")
            print("💿 Mounting DMG...")
            subprocess.run(["hdiutil", "attach", tmp_dmg, "-mountpoint", mount_point, "-nobrowse", "-quiet"], check=True)
            try:
                src_app = Path(mount_point) / "LocalSend.app"
                target_dir = Path("/Applications") if os.access("/Applications", os.W_OK) else (Path.home() / "Applications")
                target_app = target_dir / "LocalSend.app"
                print(f"📂 Installing to {target_app}...")
                if target_app.exists():
                    shutil.rmtree(target_app)
                shutil.copytree(src_app, target_app)
            finally:
                subprocess.run(["hdiutil", "detach", mount_point, "-quiet"], check=True)
                shutil.rmtree(mount_point, ignore_errors=True)
        finally:
            if os.path.exists(tmp_dmg):
                os.remove(tmp_dmg)
                
    elif current_os == "linux":
        arch = platform.machine().lower()
        tar_url = None
        arch_keyword = "arm-64" if "arm" in arch or "aarch64" in arch else "x86-64"
        for asset in assets:
            name = asset.get("name", "")
            if name.endswith(".tar.gz") and arch_keyword in name and "CLI" not in name:
                tar_url = asset.get("browser_download_url")
                break
        
        if not tar_url:
            for asset in assets:
                name = asset.get("name", "")
                if "linux" in name and name.endswith(".tar.gz") and "CLI" not in name:
                    tar_url = asset.get("browser_download_url")
                    break

        if not tar_url:
            raise RuntimeError("Could not find LocalSend tar.gz for Linux in latest release.")

        print(f"⬇️ Downloading {tar_url}...")
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp_file:
            tmp_tar = tmp_file.name
            with requests.get(tar_url, stream=True, timeout=60) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=8192):
                    tmp_file.write(chunk)

        try:
            print("🛑 Closing running LocalSend...")
            subprocess.run(["pkill", "-x", "localsend_app"], capture_output=True)
            time.sleep(1)

            install_dir = Path.home() / "Applications/LocalSend"
            install_dir.mkdir(parents=True, exist_ok=True)
            print(f"📦 Extracting to {install_dir}...")
            with tarfile.open(tmp_tar, "r:gz") as tar:
                try:
                    tar.extractall(path=install_dir, filter='data')
                except TypeError:
                    tar.extractall(path=install_dir)

            app_bin = install_dir / "localsend_app"
            if app_bin.exists():
                os.chmod(app_bin, 0o755)
        finally:
            if os.path.exists(tmp_tar):
                os.remove(tmp_tar)
    else:
        raise RuntimeError(f"Unsupported OS for LocalSend auto-update: {current_os}")
        
    print("✅ LocalSend update completed successfully!")

def main():
    script_version = get_script_version()
    parser = argparse.ArgumentParser(
        description="A compact and elegant script to compare local CLI tool versions against the latest GitHub releases."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {script_version}", help="Show the version of this script and exit")
    parser.add_argument("-y", "--yes", action="store_true", help="Auto-approve all updates without prompting")
    parser.add_argument("-i", "--info", action="store_true", help="Show versions only, skip all updates and prompts")
    parser.add_argument("-c", "--compact", action="store_true", help="Compact output format (ideal for Telegram/EvaClaw)")
    parser.add_argument("--update-localsend", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.update_localsend:
        update_localsend()
        return

    # Configure styling based on compact mode
    # "✔️  VersionCheck    : 0.1.8 (Up to " -> 15 chars for name, 2 chars for emoji, 2 spaces, colon, spaces.
    # Total width target is around 32-35 chars
    name_w = 12 if args.compact else 15

    if not args.compact:
        cprint(f"\n{Colors.BOLD}🔍 Checking software versions...{Colors.RESET}\n{Colors.GRAY}{'-'*48}{Colors.RESET}")
    else:
        cprint(f"{Colors.BOLD}🔍 Checking versions...{Colors.RESET}")
    
    # Store apps that have updates as a list of dicts
    updates = []
    
    for app in APPS:
        local_version = get_local_version(app)
        # If we can't find the local version, skip checking GitHub to save API requests
        if not local_version:
            continue
            
        github_version = get_github_version(app)
        if not github_version:
            continue
            
        # Determine name to display based on compact flag
        app_name = app.short_name if (args.compact and app.short_name) else app.name

        if args.compact:
            # Compact rendering: No alignment spaces, single emoji space, streamlined output
            if parse_version(local_version) >= parse_version(github_version):
                cprint(f"✔️ {app_name} › {Colors.GRAY}{local_version}{Colors.RESET}")
            else:
                if app.ignore_update:
                    cprint(f"⏸️ {app_name} › {Colors.GRAY}{local_version}->{github_version} (Ign){Colors.RESET}")
                else:
                    cprint(f"🆙 {app_name} › {local_version}->{Colors.GREEN}{github_version}{Colors.RESET}")
            updates.append({
                "app": app,
                "local": local_version,
                "github": github_version
            }) if not (parse_version(local_version) >= parse_version(github_version) or app.ignore_update) else None
        else:
            # Normal desktop rendering
            sep = " :"
            if parse_version(local_version) >= parse_version(github_version):
                # Gray text for up-to-date
                cprint(f"✔️  {app_name:<15}{sep} {Colors.GRAY}{local_version} (Up to date){Colors.RESET}")
            else:
                if app.ignore_update:
                    # Show the update exists, but mark as ignored and skip further actions
                    cprint(f"⏸️  {app_name:<15}{sep} {Colors.GRAY}{local_version} -> {github_version} (Ignored){Colors.RESET}")
                    continue
                    
                # Green text for new available version
                cprint(f"🚀  {app_name:<15}{sep} {local_version} -> {Colors.GREEN}{github_version}{Colors.RESET}")
                updates.append({
                    "app": app,
                    "local": local_version,
                    "github": github_version
                })

    if not args.compact:
        cprint(f"{Colors.GRAY}{'-' * 48}{Colors.RESET}\n")

    if args.info:
        return

    # Prompt to update apps that have auto_update enabled
    for info in updates:
        app = info["app"]
        if app.auto_update and app.update_cmd:
            if args.yes:
                ans = 'y'
            else:
                # Default Yes on Enter
                ans = input(f"Update {app.name}? [Y/n]: ").strip().lower()
                # Log the user's input so it is recorded
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(f"{time.strftime('[%Y-%m-%d %H:%M:%S]')} Update {app.name}? [Y/n]: {ans}\n")
                
            if ans in ('', 'y', 'yes'):
                cprint(f"⚙️  Updating {app.name}...")
                try:
                    start_time = time.time()
                    run_and_log_subprocess(app.update_cmd)
                    duration = int(time.time() - start_time)
                    cprint(f"✅ {Colors.GREEN}Successfully updated {app.name} in {duration} sec!{Colors.RESET}\n")
                except subprocess.CalledProcessError:
                    cprint(f"❌ {Colors.RED}Failed to update {app.name}.{Colors.RESET}\n")
            else:
                cprint(f"⏩ Update for {app.name} skipped.\n")

    # Display custom messages for applications that require manual intervention
    for info in updates:
        app = info["app"]
        if app.show_message:
            msg = f"Эва, у {app.name} обновление: {info['local']} -> {info['github']}. Проверь пожалуйста"
            cprint(f"{Colors.YELLOW}💡 Message for Eva (copy this):{Colors.RESET}")
            cprint(f"{Colors.BLUE}{msg}{Colors.RESET}\n")

if __name__ == "__main__":
    main()
