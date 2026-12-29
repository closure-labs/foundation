#!/usr/bin/env python3
"""Install, migrate and update a personal consumer of Foundation."""
import argparse
import contextlib
import copy
import datetime
import errno
import fcntl
import hashlib
import json
import os
import re
import signal
import shutil
import selectors
import shlex
import time
import subprocess
import sys
import tempfile
import termios
import urllib.request
import urllib.parse
from pathlib import Path

REPOSITORY = "closure-labs/foundation"
NIX_STORE_DIRECTORY = Path("/nix/store")
COMPATIBILITY = 1
BUILD_TIMEOUT_SECONDS = 60 * 60
MAIN_BRANCH = "main"
MAIN_WORKFLOW = ".github/workflows/check.yml"
RELEASE_WORKFLOW = ".github/workflows/release.yml"
NUMBER = r"(?:0|[1-9][0-9]*)"
SERIES = rf"{NUMBER}\.{NUMBER}"
VERSION = rf"{SERIES}\.{NUMBER}"
RELEASE_BRANCH = re.compile("release-" + SERIES)
RELEASE_TAG = re.compile(r"v" + VERSION)
# Legacy template inputs to retire during migration. These include obsolete providers.
CORE = {"den", "gen", "devenv", "nixpkgs", "nixpkgs-weekly", "nixpkgs-unstable", "nixpkgs-desktop", "home-manager", "determinate", "nix-flatpak", "nixGL"}
EXCLUDED = {".git", ".jj", ".agents", ".aws", ".codex", ".direnv", ".devenv", "result"}
REFERENCE = re.compile(r'^(\s*(?:inputs\.)?foundation\.url = ")github:closure-labs/foundation/'
                       rf'(main|latest-release|{RELEASE_BRANCH.pattern}|[a-f0-9]{{40}}|{RELEASE_TAG.pattern})(";)$', re.MULTILINE)
SOFTWARE_ATTRIBUTE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_+'-]*(?:\.[A-Za-z0-9_][A-Za-z0-9_+'-]*)*")
# Cross-provider matches require a known application ID, not a package display name.
SOFTWARE_FLATPAKS = {
    "damask": "app.drey.Damask",
    "firefox": "org.mozilla.firefox",
    "flatseal": "com.github.tchx84.Flatseal",
    "google-chrome": "com.google.Chrome",
    "heroic": "com.heroicgameslauncher.hgl",
    "lutris": "net.lutris.Lutris",
    "steam": "com.valvesoftware.Steam",
}
SOFTWARE_IMAGE_BIN = Path("/usr/bin")
SOFTWARE_BREW_OPT = Path("/home/linuxbrew/.linuxbrew/opt")
SOFTWARE_HOST_BINARIES = {
    "devcontainer": Path("/home/linuxbrew/.linuxbrew/bin/devcontainer"),
    "ghostty": Path("/usr/bin/ghostty"),
    "just": Path("/usr/bin/just"),
    "lutris": Path("/usr/bin/lutris"),
    "steam": Path("/usr/bin/steam"),
}


sys.path.insert(0, str(Path(__file__).resolve().parent))
from foundation_observations import timing, NixActivities, Resources, activation_observations
from password_manager_requirements import check_host_requirements, select_browser_helper


def run(command, **kwargs):
    return subprocess.run(command, check=True, text=True, **kwargs)


def capture(command):
    return run(command, stdout=subprocess.PIPE).stdout.strip()



def download_retryable(output):
    """416 is transient only after this command interrupted the same URL."""
    if '@nix ' in output:
        messages = []
        for line in output.splitlines():
            if line.startswith('@nix '):
                try:
                    record = json.loads(line[5:])
                    if record.get('action') == 'msg' and isinstance(record.get('msg'), str):
                        messages.append(record['msg'])
                    elif record.get('action') not in ('start', 'stop', 'result'):
                        return False
                except (ValueError, TypeError, AttributeError):
                    return False
            else:
                messages.append(line)
        output = '\n'.join(messages)
    output = re.sub(r"\x1b\[[0-9;]*m", "", output)
    terminal = (r"HTTP (?:error |response:? )?4(?!(?:08|16|29)\b)[0-9]{2}\b|"
                r"hash mismatch|NAR hash mismatch|signature.*(?:invalid|failed)|does not match expected hash|"
                r"error:[^\n]*\b(?:signature|hash|authentication)\b|"
                r"(?:not signed|no signatures|untrusted public key)|"
                r"unauthorized|forbidden|permission denied|"
                r"\b(?:SIGKILL|SIGTERM|SIGINT|Killed|Out of memory|oom-kill(?:ed)?|terminated by signal)\b|"
                r"syntax error|undefined variable|attribute .* missing|infinite recursion|assertion .* failed|"
                r"evaluation (?:aborted|failed)|cannot evaluate|Reason: builder failed|"
                r"builder (?:for .*? failed|failed) with exit code")
    if re.search(terminal, output, re.I):
        return False
    interrupted = re.compile(r"unable to download '([^'\n]+)': [^\n]*"
                             r"(?:partial file|receiving data|sending data)[^\n]*"
                             r"retrying from offset [1-9][0-9]*", re.I)
    ranges = list(re.finditer(r"unable to download '([^'\n]+)': HTTP error 416\b", output, re.I))
    transient = (r"HTTP (?:error |response:? )?(?:408|429|500|502|503|504)\b|"
                 r"(?:could not|couldn't) resolve (?:host|hostname)|"
                 r"(?:connection|network) (?:reset|timed out|is unreachable)|"
                 r"Transferred a partial file|Failure when receiving data|"
                 r"Temporary failure in name resolution|TLS connect error")
    # A transient transfer elsewhere in the log must not hide an evaluation,
    # local-store or unrelated build error. Permit only transfer diagnostics and
    # Nix's known substitute/dependency cascade; unknown root errors fail closed.
    for error in re.finditer(r"^[ \t]*error: ([^\n]*(?:\n[ \t]+(?![ \t]*error:)[^\n]*)*)", output, re.M | re.I):
        message = error[1]
        if re.match(r"unable to download\b", message, re.I):
            if re.search(transient, message, re.I) or re.search(r"HTTP error 416\b", message, re.I):
                continue
        elif (re.fullmatch(r"path '[^'\n]+' is required, but there is no substituter that can build it", message)
              or re.fullmatch(r"some substitutes for the outputs of derivation '[^'\n]+' failed \(usually happens due to networking issues\); try '--fallback' to build derivation from source", message)
              or (re.match(r"Cannot build '[^'\n]+\.drv'\.\n", message)
                  and re.search(r"^\s+Reason: [1-9][0-9]* dependenc(?:y|ies) failed\.$", message, re.M))):
            continue
        return False
    if re.search(r"HTTP (?:error |response:? )?416\b", output, re.I):
        return bool(ranges) and all(any(previous[1] == failure[1]
            for previous in interrupted.finditer(output[:failure.start()])) for failure in ranges)
    return bool(re.search(transient, output, re.I))


def build_attempt(command, timeout):
    """Stream diagnostics and bound the whole process group, including nested retries."""
    captured = {"stdout": bytearray(), "stderr": bytearray()}
    activities = NixActivities()
    resources = Resources()
    # nh selects its monitor from stdout and renders live progress on stderr.
    # Keep a terminal on both while retaining the diagnostics for retries.
    interactive = "nh" in command and sys.stdout.isatty() and sys.stderr.isatty()
    with contextlib.ExitStack() as stack:
        if interactive:
            master, slave = os.openpty()
            diagnostics = stack.enter_context(os.fdopen(master, "rb"))
            terminal = stack.enter_context(os.fdopen(slave, "wb"))
            termios.tcsetwinsize(slave, termios.tcgetwinsize(sys.stderr))
        process = stack.enter_context(subprocess.Popen(
            command, stdout=sys.stdout if interactive else subprocess.PIPE,
            stderr=terminal if interactive else subprocess.PIPE, start_new_session=True))
        if interactive:
            terminal.close()
        else:
            diagnostics = process.stderr
        with selectors.DefaultSelector() as ready:
            if process.stdout is not None:
                ready.register(process.stdout, selectors.EVENT_READ, "stdout")
            ready.register(diagnostics, selectors.EVENT_READ, "stderr")
            deadline = time.monotonic() + timeout
            try:
                while ready.get_map():
                    resources.sample(process.pid)
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    for key, _ in ready.select(min(remaining, 1)):
                        try:
                            chunk = os.read(key.fileobj.fileno(), 65536)
                        except OSError as error:
                            if not interactive or error.errno != errno.EIO:
                                raise
                            chunk = b""  # Linux PTY EOF after the last slave closes.
                        if not chunk:
                            ready.unregister(key.fileobj)
                            continue
                        name = key.data
                        captured[name].extend(chunk)
                        if name == "stderr":
                            activities.feed(chunk)
                            sys.stderr.write(chunk.decode("utf-8", errors="replace"))
                            sys.stderr.flush()
                            # Lack of retained proof makes an old 416 terminal.
                            del captured[name][:-8 * 1024 * 1024]
                        elif len(captured[name]) > 65536:
                            raise ValueError("Oversized realization output")
                status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
            except BaseException:
                # systemd-run --scope and its Nix descendants share this new
                # process group. Never leave inner download retries running.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
                raise
    resources.finish()
    activities.finish()
    return subprocess.CompletedProcess(command, status,
        captured["stdout"].decode("utf-8", errors="replace"),
        captured["stderr"].decode("utf-8", errors="replace"))


@timing("home-manager-realisation")
def capture_build(command, *, clock=None, sleep=None, execute=None):
    """Retry realization only; configuration generation and activation run once."""
    clock, sleep, execute = clock or time.monotonic, sleep or time.sleep, execute or build_attempt
    deadline = clock() + BUILD_TIMEOUT_SECONDS
    for attempt in range(1, 4):
        remaining = deadline - clock()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, BUILD_TIMEOUT_SECONDS)
        result = execute(command, remaining)
        if clock() > deadline:
            raise subprocess.TimeoutExpired(command, BUILD_TIMEOUT_SECONDS)
        if result.returncode == 0:
            return result.stdout.strip()
        if result.returncode != 1 or attempt == 3 or not download_retryable(result.stderr):
            raise subprocess.CalledProcessError(result.returncode, command, result.stdout, result.stderr)
        delay = 2 * attempt
        if clock() + delay >= deadline:
            raise subprocess.TimeoutExpired(command, BUILD_TIMEOUT_SECONDS)
        print(f"Foundation: transient realization download failure; retry {attempt + 1}/3 in {delay}s", file=sys.stderr)
        sleep(delay)
    raise AssertionError("Unreachable realization retry state")


def read_json(path):
    return json.loads(Path(path).read_text())


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def write_staged_profile(stage, profile):
    # Replace the directory entry so a copied symlink cannot write into live data.
    with tempfile.NamedTemporaryFile(prefix=".profile-", dir=stage, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        write_json(temporary, profile)
        temporary.replace(stage / "profile.json")
    finally:
        temporary.unlink(missing_ok=True)


def replace_file_entry(source, destination):
    """Copy a file or symlink as an entry, without following either live path."""
    with tempfile.NamedTemporaryFile(prefix=".foundation-entry-", dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
    temporary.unlink()
    try:
        shutil.copy2(source, temporary, follow_symlinks=False)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def path_flake(path):
    """Encode a local path as a flake reference without interpreting # or ?."""
    return "path:" + urllib.parse.quote(str(path), safe="/")


def config_root():
    # Match NH's evaluated XDG default without freezing the runtime XDG value.
    # NH_HOME_FLAKE/NH_FLAKE may be remote flake references, not writable paths.
    explicit = os.environ.get("FINITE_HOME_FLAKE_PATH")
    if explicit:
        return Path(explicit)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return (Path(xdg) if xdg else Path.home() / ".config") / "home-manager"


def source_root():
    return Path(os.environ.get("FINITE_FOUNDATION_SOURCE", Path(__file__).resolve().parents[1]))


def validate_capabilities(value):
    fields = ("initializeSchemas", "normalizeSchemas", "catalogSchemas")
    if (not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != 1
            or any(not isinstance(value.get(field), list) or not value[field]
                   or any(type(item) is not int or item < 1 for item in value[field])
                   or len(set(value[field])) != len(value[field]) for field in fields)
            or type(value.get("writeSchema")) is not int
            or value["writeSchema"] not in value["initializeSchemas"]
            or value["writeSchema"] not in value["normalizeSchemas"]):
        raise ValueError("Invalid Foundation profile capabilities")
    if "editSchemas" in value:
        supported = value["editSchemas"]
        if (not isinstance(supported, list) or not supported
                or any(type(item) is not int or item not in value["normalizeSchemas"] for item in supported)
                or len(set(supported)) != len(supported)):
            raise ValueError("Invalid Foundation profile editing capabilities")
    return value


def profile_capabilities():
    # Describe the running helper, never a source selected through environment.
    return validate_capabilities(read_json(Path(__file__).resolve().parents[1] / "lib/profile-capabilities.json"))


def require_helper_schema(profile, field="normalizeSchemas"):
    if (not isinstance(profile, dict) or type(profile.get("schema")) is not int
            or profile["schema"] not in profile_capabilities()[field]):
        raise ValueError("The installed Foundation helper does not support this profile schema; recreate the selection with foundation home profile (schema 4) and review it before applying")


def version(value):
    if not re.fullmatch(VERSION, value):
        raise ValueError(f"Invalid release version: {value}")
    return tuple(map(int, value.split(".")))


def validate_metadata(info):
    if info.get("schema") != 1 or info.get("compatibility") != COMPATIBILITY:
        raise ValueError("Unsupported Foundation consumer compatibility version")
    version(info["version"])
    if "upstreamBranch" in info and (
            "releaseTag" in info or "upstreamRelease" in info
            or info["upstreamBranch"] != "release-" + info["version"].rsplit(".", 1)[0]):
        raise ValueError("Foundation release branch differs from its source version or conflicts with a tag")
    if not re.fullmatch(r"[a-f0-9]{40}", info.get("rev") or ""):
        raise ValueError("Foundation must be pinned to an immutable Git commit")
    if not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", info.get("narHash") or ""):
        raise ValueError("Foundation source content hash is missing or invalid")


def foundation_reference(reference):
    key = "rev" if re.fullmatch(r"[a-f0-9]{40}", reference) else "ref"
    return {"type": "github", "owner": "closure-labs", "repo": "foundation", key: reference}


def consumer_lock(lock, info, reference=MAIN_BRANCH):
    """Re-root a source's committed graph; follows paths belong to its old root."""
    validate_metadata(info)
    old_root = lock["root"]
    names = {name: "foundation" if name == old_root else "foundation-" + name for name in lock["nodes"]}
    def rebase_reference(ref):
        return ["foundation", *ref] if isinstance(ref, list) else names[ref]
    nodes = {}
    for name, node in lock["nodes"].items():
        node = copy.deepcopy(node)
        if "inputs" in node:
            node["inputs"] = {key: rebase_reference(ref) for key, ref in node["inputs"].items()}
        nodes[names[name]] = node
    nodes["foundation"].update({
        "locked": {"type": "github", "owner": "closure-labs", "repo": "foundation",
                   **{key: info[key] for key in ("rev", "narHash", "lastModified") if key in info}},
        "original": foundation_reference(reference),
    })
    nodes["root"] = {"inputs": {"foundation": "foundation"}}
    return {"version": 7, "root": "root", "nodes": nodes}


def locked_graph(lock, reference, ancestors=()):
    if isinstance(reference, list):
        return {"follows": reference}
    if reference in ancestors:
        return {"cycle": ancestors.index(reference)}
    node = lock["nodes"][reference]
    return {"locked": node.get("locked"), "flake": node.get("flake", True),
            "inputs": {name: locked_graph(lock, child, (*ancestors, reference))
                       for name, child in sorted(node.get("inputs", {}).items())}}


def verify_update_lock(old, new, release_lock, info):
    old_inputs = old["nodes"][old["root"]]["inputs"]
    new_inputs = new["nodes"][new["root"]]["inputs"]
    expected = consumer_lock(release_lock, info)
    if set(old_inputs) != set(new_inputs):
        raise ValueError("An update added or removed a personal input")
    if locked_graph(new, new_inputs["foundation"]) != locked_graph(expected, "foundation"):
        raise ValueError("Foundation dependency pins differ from its committed source lock")
    for name in old_inputs.keys() - {"foundation"}:
        if locked_graph(old, old_inputs[name]) != locked_graph(new, new_inputs[name]):
            raise ValueError(f"An update changed the personal input {name}")


def nix_value(value):
    if isinstance(value, dict):
        return "{ " + " ".join(json.dumps(k) + " = " + nix_value(v) + ";" for k, v in value.items()) + " }"
    if isinstance(value, list):
        return "[ " + " ".join(nix_value(v) for v in value) + " ]"
    if isinstance(value, str):
        return json.dumps(value).replace("${", r"\${")
    return json.dumps(value)


def migrate_input_declarations(inputs):
    """Keep custom pins whose dependencies can resolve independently of Tack."""
    if "nixGL" in inputs:
        raise ValueError("A legacy input named nixGL requires manual migration to preserve its personal pin and followers")
    extras = {name: copy.deepcopy(value) for name, value in inputs.items() if name not in CORE}
    if "foundation" in extras:
        raise ValueError("A pre-existing personal input named foundation requires manual migration")
    def check_follows(value):
        if not isinstance(value, dict):
            return
        follows = value.get("follows")
        if isinstance(follows, str) and follows.split("/")[0] in CORE:
            raise ValueError(f"Personal input follows {follows}; give it an explicit personal pin before migration")
        for child in value.values():
            check_follows(child)
    for value in extras.values():
        check_follows(value)
    return extras


def consumer_flake(info, extras=None, reference=MAIN_BRANCH):
    extra_text = "\n".join("    " + json.dumps(k) + " = " + nix_value(v) + ";" for k, v in (extras or {}).items())
    return '''{
  # Run foundation home update to advance just the Foundation input with Tack.
  inputs = {
    foundation.url = "github:closure-labs/foundation/REVISION";
EXTRAS
  };
  outputs = inputs: let
    profile = builtins.fromJSON (builtins.readFile ./profile.json);
  in {
    homeConfigurations.${profile.identity.username} = inputs.foundation.lib.mkHomeConfiguration {
      inherit profile;
      modules = [./customize.nix ./modules/local.nix];
      extraInputs = builtins.removeAttrs inputs ["self" "foundation"];
    };
  };
}
'''.replace("REVISION", reference).replace("EXTRAS", extra_text)


def make_template(source, info, output, lock=None, extras=None, *, seed_state_version=True):
    validate_metadata(info)
    reference = info.get("releaseTag", info.get("upstreamBranch", MAIN_BRANCH))
    if "releaseTag" in info and reference != "v" + info["version"]:
        raise ValueError("Foundation release tag differs from its source version")
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    (output / "modules").mkdir(mode=0o700, exist_ok=True)
    (output / "flake.nix").write_text(consumer_flake(info, extras, reference))
    write_json(output / "flake.lock", consumer_lock(lock or read_json(source / "flake.lock"), info, reference))
    write_json(output / "foundation.json", info)
    # Keep this compatibility marker for callers that identify generated configurations.
    write_json(output / "finite-template.json", {"schema": 1, "generator": "finite-home-init", "version": info["version"]})
    sources = {
        "profile.json": "profile.json",
        "customize.nix": "templates/default/customize.nix",
        "modules/local.nix": "templates/default/modules/local.nix" if seed_state_version else "modules/local.nix",
    }
    for relative, template in sources.items():
        destination = output / relative
        if not destination.exists() and not destination.is_symlink():
            shutil.copy2(source / template, destination)
            # Store sources are read-only; personal configuration must be editable.
            destination.chmod(destination.stat().st_mode | 0o200)


def tree_digest(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if relative.parts[0] in EXCLUDED or relative.parts[0].startswith("result-"):
            continue
        if path.is_symlink():
            digest.update(str(relative).encode() + b"\0link\0" + os.readlink(path).encode())
        elif path.is_file():
            digest.update(str(relative).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


class EditorConflict(ValueError):
    """The editor can offer a new review without repeating a build or activation."""


class EditorDownloadFailure(ValueError):
    """A reviewed build failed before any activation or helper installation."""


def lock_now(fd, mode):
    try:
        fcntl.flock(fd, mode | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise EditorConflict("Another Foundation configuration operation is running") from error


def check_editor_available(root):
    # Admission hint only. Never create a file for a preview or hold a lock
    # across a dialog. Apply still takes the exclusive lock and verifies the token.
    try:
        fd = os.open(root.parent / ".foundation.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    try:
        lock_now(fd, fcntl.LOCK_SH)
    finally:
        os.close(fd)


@contextlib.contextmanager
def locked(root):
    root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root.parent / ".foundation.lock").open("a") as stream:
        lock_now(stream, fcntl.LOCK_EX)
        yield


def copy_configuration(source, target):
    try:
        shutil.copytree(source, target, symlinks=True, ignore=lambda _p, entries: [
            name for name in entries if name in EXCLUDED or name.startswith("result-")
        ])
    except (PermissionError, shutil.Error) as error:
        raise ValueError(
            f"Could not copy the Home Manager configuration as the current user: {error}. "
            "Inspect the affected path and any symlink target. "
            "Foundation's pinned .tack files can stay read-only; do not modify /nix/store."
        ) from error


FINITE_IMAGE_BASES = {
    "finite": "bluefin",
    "finite-dev": "bluefin-dx",
    "finite-native": "bluefin",
    "finite-native-dev": "bluefin-dx",
}


def read_os_release(path=Path("/etc/os-release")):
    """Read the host's identity keys as data."""
    try:
        lines = path.read_text().splitlines()
    except (OSError, UnicodeError):
        return {}
    fields = {}
    for line in lines:
        key, separator, value = line.partition("=")
        if separator and key in {"ID", "VARIANT_ID"}:
            try:
                tokens = shlex.split(value, comments=True)
            except ValueError:
                continue
            if len(tokens) == 1:
                fields[key] = tokens[0].lower()
    return fields


def observed_workstation():
    release = read_os_release()
    image = release.get("VARIANT_ID")
    platform = release.get("ID")
    if platform == "bluefin-dakota":
        return "bluefin-gnomeos"
    if platform == "bazzite" or image in {"bazzite", "bazzite-dx"}:
        return "bazzite"
    if platform == "bluefin" or image in {"bluefin", "bluefin-dx"}:
        return "bluefin"
    if platform == "fedora" and image == "silverblue":
        return "silverblue"
    return None


def validate_runtime_profile(profile, catalog):
    """Account and running-image checks belong to the invoking machine."""
    identity = profile["identity"]
    import pwd
    if identity["username"] != pwd.getpwuid(os.getuid()).pw_name or Path(identity["homeDirectory"]).resolve() != Path.home().resolve():
        raise ValueError("Profile identity must match the invoking desktop user")
    running = Path(os.environ.get("FINITE_RUNNING_PROFILE_PATH", "/usr/share/finite/profile.json"))
    foundation = profile["foundation"]
    if running.exists():
        image = read_json(running)
        legacy = FINITE_IMAGE_BASES.get(image.get("profile"))
        compatible = {image["foundation"]}
        if legacy and image["foundation"] in {legacy, "finite"}:
            compatible = {legacy, "finite"}
        if foundation not in compatible or image["hardware"] not in catalog["hardware"][profile["hardware"]]["imageHardware"]:
            raise ValueError("Profile is incompatible with the running Finite image")
    else:
        platform = observed_workstation()
        requested = "bluefin" if foundation == "bluefin-dx" else foundation
        if platform and requested != platform:
            print(f"Foundation: profile targets {foundation}; the detected host is {platform}.", file=sys.stderr)
    desktop = profile.get("host", {}).get("desktop")
    observed_desktops = set(os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")) & {"gnome", "kde"}
    if desktop and observed_desktops and desktop not in observed_desktops:
        print(f"Foundation: profile targets {desktop}; the current desktop is {', '.join(sorted(observed_desktops))}.", file=sys.stderr)


@timing("profile-validation")
def validate_staged_profile(stage, data=None):
    # Read the profile from the same staged flake as its locked Foundation.
    # Selected sources must provide the schema-4 normalizer and capabilities.
    submitted = read_json(stage / "profile.json")
    require_helper_schema(submitted)
    expression = 'let root = builtins.getFlake ' + nix_value(path_flake(stage)) + ''';
      target = root.inputs.foundation or root;
      submitted = builtins.fromJSON (builtins.readFile (root.outPath + "/profile.json"));
      hasNormalizer = target.lib ? normalizeProfile;
      hasCapabilities = target.lib ? profileCapabilities;
    in {
      inherit hasNormalizer;
      catalog = if target.lib ? homeCatalogForSchema then target.lib.homeCatalogForSchema submitted.schema else target.lib.homeCatalog;
      profile = if !hasCapabilities
        then throw "Schema 4 requires explicit selected Foundation capabilities"
        else if hasCapabilities && !(builtins.elem submitted.schema target.lib.profileCapabilities.normalizeSchemas)
        then throw "Selected Foundation does not support this profile schema"
        else if hasNormalizer then target.lib.normalizeProfile submitted
        else throw "Selected Foundation lacks a profile normalizer; update Foundation first";
    } // (if hasCapabilities then { capabilities = target.lib.profileCapabilities; } else {})'''
    if data is None:
        data = json.loads(capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
    if "capabilities" not in data:
        raise ValueError("Schema 4 requires explicit selected Foundation capabilities")
    profile = data["profile"]
    require_helper_schema(profile)
    if profile.get("schema") != submitted["schema"]:
        raise ValueError("Selected Foundation changed the profile schema during normalization")
    if (type(data["catalog"].get("schema")) is not int
            or data["catalog"]["schema"] not in profile_capabilities()["catalogSchemas"]):
        raise ValueError("The installed Foundation helper does not support this catalog schema")
    if "capabilities" in data:
        capabilities = validate_capabilities(data["capabilities"])
        if submitted["schema"] not in capabilities["normalizeSchemas"] or data["catalog"]["schema"] not in capabilities["catalogSchemas"]:
            raise ValueError("Selected Foundation capabilities do not support this profile or catalog schema")
    if not data["hasNormalizer"]:
        raise ValueError("Selected Foundation lacks a profile normalizer; update Foundation first")
    validate_runtime_profile(profile, data["catalog"])
    return profile


def editor_target(stage, schema, change=None):
    """Resolve editor data from the staged locked target, never the caller catalog."""
    require_helper_schema(read_json(stage / "profile.json"))
    if schema not in profile_capabilities().get("editSchemas", []):
        raise ValueError("The installed Foundation helper does not support editing this profile schema")
    request = {"schema": schema, "change": change}
    expression = 'let root = builtins.getFlake ' + nix_value(path_flake(stage)) + ''';
      target = root.inputs.foundation or root;
      submitted = builtins.fromJSON (builtins.readFile (root.outPath + "/profile.json"));
      request = builtins.fromJSON REQUEST;
      hasNormalizer = target.lib ? normalizeProfile;
      hasCapabilities = target.lib ? profileCapabilities;
      hasEditor = (target.lib.profileChanges.schema or 0) == 1;
      supported = if hasCapabilities then target.lib.profileCapabilities.editSchemas or [] else [];
      canEdit = hasEditor && builtins.elem request.schema supported;
      catalogFor = schema: if target.lib ? homeCatalogForSchema then target.lib.homeCatalogForSchema schema else target.lib.homeCatalog;
      # Use the locked composition for this host, including direct role apps
      # and hardware defaults. The picker never has to infer dependencies.
      defaults = roles: let
        resolved = target.lib.resolveProfile (submitted // { inherit roles; capabilities = []; packages = []; });
      in { inherit (resolved) effectiveCapabilities applicationIds; };
      editor = catalogFor request.schema;
    in {
      inherit hasNormalizer;
      catalog = catalogFor submitted.schema;
      profile = if !hasCapabilities then throw "Schema 4 requires explicit selected Foundation capabilities"
        else if hasCapabilities && !(builtins.elem submitted.schema target.lib.profileCapabilities.normalizeSchemas)
        then throw "Selected Foundation does not support this profile schema"
        else if hasNormalizer then target.lib.normalizeProfile submitted
        else throw "Selected Foundation lacks a profile normalizer; update Foundation first";
      editorCatalog = if (!canEdit || !(target.lib ? homeCatalogForSchema))
        then throw "Selected Foundation does not support schema-4 editing; update Foundation first"
        else if request.change != null || !(target.lib ? resolveProfile) then editor
        else editor // {
          # Includes OS-owned apps outside the selected feature closure.
          defaults.hostApplications = target.lib.profileDrafts.contract.hostApplications.${submitted.foundation} or [];
          defaults.base = defaults [];
          defaults.roles = builtins.mapAttrs (name: _: defaults [name]) editor.roles;
        };
      source = { path = toString target.outPath; narHash = target.narHash or null; rev = target.rev or null; };
      editorSchema = if hasEditor then 1 else 0;
      preview = if request.change == null then null
        else if !canEdit then throw "Selected Foundation does not support profile change previews"
        else target.lib.profileChanges.preview ({ profile = submitted; } // request.change);
    } // (if hasCapabilities then { capabilities = target.lib.profileCapabilities; } else {})'''
    expression = expression.replace("REQUEST", nix_value(json.dumps(request)))
    data = json.loads(capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
    normalized = validate_staged_profile(stage, data)
    if change is not None and data.get("editorSchema") != 1:
        raise ValueError("Selected Foundation does not support this profile preview API")
    if schema not in profile_capabilities().get("editSchemas", []):
        raise ValueError("The installed Foundation helper does not support editing this profile schema")
    if data.get("editorSchema") != 1 or schema not in data.get("capabilities", {}).get("editSchemas", []):
        raise ValueError("Selected Foundation does not advertise schema-4 editing")
    catalog = data["editorCatalog"]
    if type(catalog.get("schema")) is not int or catalog["schema"] not in profile_capabilities()["catalogSchemas"]:
        raise ValueError("The installed Foundation helper does not support this editor catalog")
    return {**data, "profile": normalized}


def profile_hash(root):
    # tree_digest records a symlink's destination, not the linked profile bytes.
    return hashlib.sha256((root / "profile.json").read_bytes()).hexdigest()


def selection_change(roles, packages, capabilities):
    return {"roles": None if roles is None else (roles.split(",") if roles else []),
            "packages": None if packages is None else (packages.split(",") if packages else []),
            "capabilities": None if capabilities is None else (capabilities.split(",") if capabilities else [])}


def preview_summary(preview):
    if preview["status"] == "blocked":
        return preview["reason"]
    changes = preview["changes"]
    candidate = preview["candidate"]
    lines = [f"Profile format: {preview['source']['schema']} → {candidate['schema']}",
             "Roles: " + (", ".join(candidate["roles"]) or "none"),
             "Additional capabilities: " + (", ".join(candidate.get("capabilities", [])) or "none"),
             "Optional packages: " + (", ".join(candidate["packages"]) or "none")]
    for label, field in (("Applications added", "addedApplications"), ("Applications no longer declared", "removedApplications")):
        lines.append(label + ": " + (", ".join(changes[field]) or "none"))
    host_apps = [declaration.removeprefix("host:") for declaration in changes.get("addedDeclarations", [])
                 if declaration.startswith("host:")]
    if host_apps:
        lines.append("Applications supplied by the OS image: " + ", ".join(host_apps))
    if "host" in candidate:
        host = candidate["host"]
        desktop = f"; desktop: {host['desktop']}" if "desktop" in host else ""
        lines.insert(1, f"Host: {host['formFactor']}{desktop}; CPU: {host['cpu']}; GPUs: {', '.join(host['gpus']) or 'none declared'}; model: {host['model']}")
    if changes["providerChanges"]:
        providers = {"flatpak": "Flathub", "host": "OS image", "nix": "Nixpkgs",
                     "nami": "Nami", "homebrew": "Homebrew", "formula": "Homebrew"}
        lines.append("Application source changes:")
        for row in changes["providerChanges"]:
            before = providers.get(row["before"].split(":", 1)[0], "Other")
            after = providers.get(row["after"].split(":", 1)[0], "Other")
            lines.append(f"  {row['application']}: {before} ({row['before'].split(':')[-1]}) → {after} ({row['after'].split(':')[-1]})")
    if changes["graphics"]["after"] == "nix-system-graphics":
        lines.append("Nami applies the selected packages through user.nami. Graphical apps use nix-system-graphics on the host.")
    lines.append("Apps from different sources do not automatically import one another’s data.")
    return "\n\n".join(lines)


def prepare_profile_change(stage, root, original, raw_profile_hash, change):
    submitted = read_json(stage / "profile.json")
    require_helper_schema(submitted)
    schema = submitted["schema"]
    data = editor_target(stage, schema, change)
    preview = data["preview"]
    if not isinstance(preview, dict) or preview.get("status") not in ("preview", "blocked") or preview.get("activationAllowed") is not False:
        raise ValueError("Invalid selected Foundation profile preview")
    if preview.get("source") != data["profile"]:
        raise ValueError("Selected Foundation preview does not match the source profile")
    if preview["status"] == "preview":
        candidate = preview["candidate"]
        require_helper_schema(candidate)
        if candidate["schema"] != schema:
            raise ValueError("Selected Foundation preview changed the requested schema")
        for key, value in data["profile"].items():
            if key not in ("schema", "roles", "packages", "capabilities") and candidate.get(key) != value:
                raise ValueError("Selected Foundation preview changed a preserved profile field")
    result = {"schema": 1, "preview": preview, "source": data["source"], "summary": preview_summary(preview)}
    binding = {"root": str(root.resolve()), "tree": original, "profileHash": raw_profile_hash,
               "lockHash": hashlib.sha256((stage / "flake.lock").read_bytes()).hexdigest(),
               "change": change, "result": result}
    result["approvalToken"] = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return result


def read_editor(root, *, preview=False, roles=None, packages=None, capabilities=None):
    """Read-only commands use /tmp staging and never create a consumer lock file."""
    original = tree_digest(root)
    raw_hash = profile_hash(root)
    with tempfile.TemporaryDirectory(prefix="foundation-profile-preview-") as temporary:
        stage = Path(temporary) / "home-manager"
        copy_configuration(root, stage)
        submitted = read_json(stage / "profile.json")
        require_helper_schema(submitted)
        if preview:
            result = prepare_profile_change(stage, root, original, raw_hash, selection_change(roles, packages, capabilities))
        else:
            schema = submitted["schema"]
            data = editor_target(stage, schema)
            result = {"schema": 1, "profile": data["profile"], "catalog": data["editorCatalog"]}
        if tree_digest(root) != original or profile_hash(root) != raw_hash:
            raise EditorConflict("Configuration changed while reading the editor; try again")
        return result


def build(stage, *, normalize=True, update_foundation=False):
    memory_max = os.environ.get("FOUNDATION_BUILD_MEMORY_MAX", "5G")
    if not re.fullmatch(r"[1-9][0-9]*[MG]", memory_max):
        raise ValueError("FOUNDATION_BUILD_MEMORY_MAX must be a positive M or G budget, such as 5G")
    submitted = read_json(stage / "profile.json")
    profile = validate_staged_profile(stage)
    if normalize and profile != submitted:
        write_staged_profile(stage, profile)
    # nh validates path: references before Nix decodes URL escapes. Run from
    # the stage so spaces, # and ? in the configuration root remain literal.
    installable = f"path:.#{profile['identity']['username']}"
    # The staging tree can be renamed during activation. Keep its generation
    # rooted beside it until the caller finishes preparation and activation.
    out_link = stage.absolute().parent / "activation"
    command = ["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=" + memory_max, "-p", "MemorySwapMax=512M", "-p", "CPUQuota=100%",
               "--working-directory=" + str(stage.absolute()), "nh", "home", "build", "--max-jobs", "1", "--cores", "1", "--no-specialisation",
               "--no-update-lock-file", "--out-link", str(out_link), installable]
    if os.environ.get("FOUNDATION_TIMINGS") == "1":
        command.insert(4, "--unit=foundation-realisation-" + str(os.getpid()) + ".scope")
        command.insert(-1, "--log-format")
        command.insert(-1, "internal-json")
    if update_foundation:
        # Tack has already selected the revision. Never refresh it during a build.
        reviewed = read_json(stage / "flake.lock")
    try:
        capture_build(command)
    except subprocess.CalledProcessError as error:
        if error.returncode != -signal.SIGKILL:
            raise
        raise ValueError(
            f"The Nix client was killed (SIGKILL) with its scope MemoryMax={memory_max}. "
            "Check the user journal for an out-of-memory event in that scope; if confirmed, "
            "retry with a larger FOUNDATION_BUILD_MEMORY_MAX budget. Nothing was activated."
        ) from error
    if update_foundation and read_json(stage / "flake.lock") != reviewed:
        raise ValueError("Foundation lock changed during the nh build")
    if not out_link.is_symlink() or not (out_link / "activate").is_file():
        raise ValueError("nh did not retain a valid Home Manager activation package")
    return out_link.resolve(strict=True)


def previous_generation():
    import pwd

    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    nix_state = Path(os.environ.get("NIX_STATE_DIR") or "/nix/var/nix")
    username = pwd.getpwuid(os.getuid()).pw_name
    # Home Manager updates current-home only after the activation DAG succeeds.
    # Older installations may still keep the generation in a legacy location.
    for link in (
        state / "home-manager/gcroots/current-home",
        state / "nix/profiles/home-manager",
        nix_state / "gcroots/per-user" / username / "current-home",
        nix_state / "profiles/per-user" / username / "home-manager",
        state / "home-manager/profiles/home-manager",
    ):
        try:
            generation = link.resolve(strict=True)
            activate = generation / "activate"
            if generation.parent == NIX_STORE_DIRECTORY and activate.is_file() and os.access(activate, os.X_OK):
                return generation
        except (OSError, RuntimeError):
            continue
    return None


@timing("preparation")
def prepare_generation(activation):
    """Run an optional executable supplied by this one realized generation."""
    check_host_requirements(activation)
    executable = activation / "foundation-prepare"
    if not executable.exists() and not executable.is_symlink():
        return
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("Generation preparation entry is not executable")
    run([str(executable)])


@timing("commit-and-activation")
def commit_stage(root, stage, original, activation, replace_tree=False, expected_profile_hash=None, replace_customization=False, *, profile_only=False):
    if (tree_digest(root) if root.exists() else None) != original:
        raise ValueError("Configuration changed during the build; nothing installed")
    if expected_profile_hash is not None and profile_hash(root) != expected_profile_hash:
        raise ValueError("Profile changed during the build; nothing installed")
    previous = previous_generation()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = root.with_name(root.name + ".previous." + stamp)
    consumer = root.exists() and not replace_tree
    committed_files = ("flake.nix", "flake.lock", "foundation.json", "finite-template.json", "profile.json")
    if profile_only:
        committed_files = ("profile.json",)
    # An explicitly reviewed workstation conversion can include its GUI bindings.
    # Ordinary updates and role edits leave this user-owned module untouched.
    if replace_customization:
        committed_files += ("customize.nix",)
    if consumer:
        # Keep personal Git metadata and the configuration directory in place.
        copy_configuration(root, backup)
    else:
        if root.exists():
            root.rename(backup)
        stage.rename(root)
    try:
        if consumer:
            for relative in committed_files:
                replace_file_entry(stage / relative, root / relative)
        with timing("activation"), activation_observations():
            run(["nh", "home", "switch", "--no-specialisation", "--diff", "never", str(activation)])
    except BaseException:
        failed = root.with_name(root.name + ".failed." + stamp)
        if consumer:
            copy_configuration(root, failed)
            for relative in committed_files:
                if (backup / relative).exists() or (backup / relative).is_symlink():
                    replace_file_entry(backup / relative, root / relative)
                else:
                    (root / relative).unlink(missing_ok=True)
        else:
            root.rename(failed)
            if backup.exists():
                backup.rename(root)
        if previous is not None:
            try:
                with timing("rollback-activation"):
                    # A failed upgrade must not trigger a second upgrade on rollback.
                    run([str(previous / "activate")], env={**os.environ, "FOUNDATION_NAMI_UPGRADE": "0"})
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                print(f"Previous-generation activation also failed: {error}", file=sys.stderr)
        raise
    finite = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "finite"
    finite.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.copy2(root / "profile.json", finite / "profile.json")
    print(f"Foundation activated. Previous configuration: {backup if backup.exists() else 'none (first installation)'}")


def github_api(path):
    request = urllib.request.Request(f"https://api.github.com/repos/{REPOSITORY}/{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Foundation-home-update"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def require_main_ci(rev):
    return require_ci(rev)


def require_ci(rev, tag=None, *, branch=MAIN_BRANCH):
    """No stale-success fallback: the latest canonical run/attempt must pass."""
    path, ref, gate = ((RELEASE_WORKFLOW, tag, "Release validation / CI gate")
                       if tag else (MAIN_WORKFLOW, branch, "CI gate"))
    selected_source = f"Foundation {tag}" if tag else f"Latest Foundation {branch} commit"
    workflow = github_api("actions/workflows/" + path.rsplit("/", 1)[-1])
    if (type(workflow.get("id")) is not int or workflow["id"] <= 0
            or workflow.get("path") != path or workflow.get("state") != "active"):
        raise ValueError("Foundation CI workflow identity differs")
    result = github_api(f"actions/workflows/{workflow['id']}/runs?branch={ref}&event=push&head_sha={rev}&per_page=100")
    runs = result.get("workflow_runs")
    if not isinstance(runs, list) or type(result.get("total_count")) is not int or result["total_count"] != len(runs):
        raise ValueError("Foundation CI run inventory is incomplete")
    if not runs:
        raise ValueError(f"{selected_source} has not passed canonical CI; retry after CI succeeds")
    for run in runs:
        if type(run.get("run_number")) is not int or type(run.get("id")) is not int:
            raise ValueError("Foundation CI run identity is malformed")
    selected = max(runs, key=lambda run: (run["run_number"], run["id"]))
    run = github_api(f"actions/runs/{selected['id']}")
    if (run.get("id") != selected["id"] or run.get("workflow_id") != workflow["id"]
            or run.get("path") != path or run.get("head_sha") != rev
            or run.get("head_branch") != ref or run.get("event") != "push"
            or run.get("repository", {}).get("full_name") != REPOSITORY
            or run.get("head_repository", {}).get("full_name") != REPOSITORY
            or type(run.get("run_attempt")) is not int or run["run_attempt"] <= 0):
        raise ValueError(f"Foundation CI run is not the canonical push for {ref}")
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise ValueError(f"{selected_source} has not passed canonical CI; retry after CI succeeds")
    jobs = github_api(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
    if not isinstance(jobs.get("jobs"), list) or jobs.get("total_count") != len(jobs["jobs"]):
        raise ValueError("Foundation CI job inventory is incomplete")
    gates = [job for job in jobs["jobs"] if job.get("name") == gate]
    if (len(gates) != 1 or gates[0].get("status") != "completed"
            or gates[0].get("conclusion") != "success" or gates[0].get("head_sha") != rev):
        raise ValueError("Foundation CI gate did not qualify this revision")
    # Attempt-specific jobs remain readable after a rerun starts. Re-read the
    # current run so an old successful attempt cannot authorize installation.
    current = github_api(f"actions/runs/{run['id']}")
    identity = ("id", "workflow_id", "path", "head_sha", "head_branch", "event",
                "repository", "head_repository", "run_attempt", "status", "conclusion")
    if any(current.get(key) != run.get(key) for key in identity):
        raise ValueError("Foundation CI qualification changed while checking jobs")
    return {"workflow": path, "runId": run["id"], "runAttempt": run["run_attempt"],
            "url": f"https://github.com/{REPOSITORY}/actions/runs/{run['id']}"}


def main_data():
    return branch_data(MAIN_BRANCH)


def tack_source(reference):
    """Resolve a single source without reading personal pins or evaluating its flake."""
    if reference != MAIN_BRANCH and not RELEASE_BRANCH.fullmatch(reference) and not RELEASE_TAG.fullmatch(reference):
        raise ValueError("Invalid Foundation update reference")
    url = f"github:{REPOSITORY}/{reference}"
    with tempfile.TemporaryDirectory(prefix="foundation-tack-") as temporary:
        project = Path(temporary)
        pins = project / ".tack"
        pins.mkdir()
        (pins / "pins.toml").write_text(f'[inputs.foundation]\nurl = "{url}"\nflake = false\n')
        # A fresh pin is always "NEW" to Tack. Report actual drift below,
        # keep diagnostics on stderr and discard the temporary undo history.
        run(["tack", "update", "foundation"], cwd=project, stdout=subprocess.DEVNULL,
            env={**os.environ, "XDG_STATE_HOME": str(project / "state")})
        lock = read_json(pins / "pins.lock.json")
    source = lock.get("foundation") if isinstance(lock, dict) else None
    if (not isinstance(source, dict) or lock.get("$declared") != {"foundation": url}
            or source.get("type") != "github" or source.get("owner") != "closure-labs"
            or source.get("repo") != "foundation" or source.get("ref", reference) != reference
            or not isinstance(source.get("rev"), str) or not re.fullmatch(r"[a-f0-9]{40}", source["rev"])
            or not isinstance(source.get("narHash"), str)
            or not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", source["narHash"])
            or type(source.get("lastModified")) is not int or source["lastModified"] < 0):
        raise ValueError(f"Tack did not resolve {reference} to an immutable Foundation source")
    return source


def branch_data(branch):
    # Resolve once; never evaluate/build a moving ref or accept cached branch metadata.
    if branch != MAIN_BRANCH and not RELEASE_BRANCH.fullmatch(branch):
        raise ValueError("Invalid Foundation release branch")
    resolved = tack_source(branch)
    rev = resolved["rev"]
    evidence = require_main_ci(rev) if branch == MAIN_BRANCH else require_ci(rev, branch=branch)
    info, lock = immutable_data(rev, resolved, branch)
    if branch != MAIN_BRANCH:
        info = {**info, "upstreamBranch": branch}
        validate_metadata(info)
    return {**info, "upstreamCI": evidence}, lock


def immutable_data(rev, expected, reference):
    expression = '''let f = builtins.getFlake REF; in {
      metadata = builtins.fromJSON (builtins.readFile (f.outPath + "/foundation.json"));
      lock = builtins.fromJSON (builtins.readFile (f.outPath + "/flake.lock"));
      rev = f.rev; narHash = f.narHash; lastModified = f.lastModified;
    }'''.replace("REF", json.dumps(f"github:{REPOSITORY}/{rev}"))
    data = json.loads(capture(["nix", "eval", "--json", "--expr", expression]))
    # Check the immutable Nix source against the independent Tack pin.
    if (data.get("rev") != rev or not isinstance(data.get("narHash"), str)
            or not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", data["narHash"])
            or type(data.get("lastModified")) is not int or data["lastModified"] < 0
            or any(data.get(key) != expected[key]
                   for key in ("narHash", "lastModified"))):
        raise ValueError(f"Selected Foundation differs from the resolved {reference} source")
    if (not isinstance(data.get("metadata"), dict)
            or {"releaseTag", "upstreamRelease", "upstreamBranch", "upstreamCI"} & data["metadata"].keys()):
        raise ValueError("Foundation source metadata cannot select its own update channel or CI evidence")
    info = {**data["metadata"], **{key: data[key] for key in ("rev", "narHash", "lastModified")}}
    validate_metadata(info)
    return info, data["lock"]


def release_selection(tag):
    if not isinstance(tag, str) or not RELEASE_TAG.fullmatch(tag):
        raise ValueError("Use an exact Foundation release tag in vX.Y.Z form")
    url = f"https://github.com/{REPOSITORY}/releases/tag/{tag}"
    release = github_api(f"releases/tags/{tag}")
    if (not isinstance(release, dict) or release.get("tag_name") != tag
            or type(release.get("id")) is not int or release["id"] <= 0
            or release.get("draft") is not False or release.get("prerelease") is not False
            or release.get("immutable") is not True or release.get("html_url") != url
            or not isinstance(release.get("published_at"), str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", release["published_at"])):
        raise ValueError(f"Foundation {tag} is not a published immutable stable release")
    reference = github_api(f"git/ref/tags/{tag}")
    target = reference.get("object") or {}
    if reference.get("ref") != f"refs/tags/{tag}" or not re.fullmatch(r"[a-f0-9]{40}", target.get("sha") or ""):
        raise ValueError(f"Unexpected Foundation release tag ref for {tag}")
    if target.get("type") == "tag":
        annotated = github_api(f"git/tags/{target['sha']}")
        if annotated.get("sha") != target["sha"] or annotated.get("tag") != tag:
            raise ValueError(f"Unexpected Foundation annotated tag for {tag}")
        target = annotated.get("object") or {}
    if target.get("type") != "commit" or not re.fullmatch(r"[a-f0-9]{40}", target.get("sha") or ""):
        raise ValueError(f"Foundation release tag {tag} must resolve to a commit")
    return target["sha"], {"id": release["id"], "url": url}


def release_data(tag):
    rev, release = release_selection(tag)
    resolved = tack_source(tag)
    if resolved["rev"] != rev:
        raise ValueError("Tack resolved a different commit from the published Foundation release")
    evidence = require_ci(rev, tag)
    info, lock = immutable_data(rev, resolved, tag)
    if tag != "v" + info["version"]:
        raise ValueError("Foundation release tag differs from its source version")
    if type(info.get("releasePins")) is not int or info["releasePins"] != 1:
        raise ValueError(f"Foundation {tag} predates release-aware home updates; use a manual flake pin for that release")
    return {**info, "releaseTag": tag, "upstreamRelease": release, "upstreamCI": evidence}, lock


def revalidate_candidate(info):
    """Keep the frozen source; require its original CI proof to remain current."""
    evidence = info.get("upstreamCI")
    if not isinstance(evidence, dict):
        raise ValueError("Foundation CI qualification changed during preparation; retry the update")
    if tag := info.get("releaseTag"):
        if release_selection(tag) != (info["rev"], info["upstreamRelease"]):
            raise ValueError("Foundation release changed during preparation; retry the update")
        current = require_ci(info["rev"], tag)
    elif branch := info.get("upstreamBranch"):
        current = require_ci(info["rev"], branch=branch)
    else:
        current = require_main_ci(info["rev"])
    if current != evidence:
        raise ValueError("Foundation CI qualification changed during preparation; retry the update")


def local_foundation_source(source):
    if source.get("type") != "git" or not isinstance(source.get("url"), str):
        return False
    url = urllib.parse.urlsplit(source["url"])
    return (url.scheme == "file" and not url.netloc and url.path.startswith("/")
            and not url.query and not url.fragment)


def foundation_node(root):
    lock = read_json(root / "flake.lock")
    reference = lock["nodes"][lock["root"]]["inputs"]["foundation"]
    return lock["nodes"][reference]


def locked_release_tag(root):
    reference = foundation_node(root).get("original", {}).get("ref")
    return reference if isinstance(reference, str) and RELEASE_TAG.fullmatch(reference) else None


def foundation_source(root):
    node = foundation_node(root)
    source = node["locked"]
    published = (source.get("type") == "github" and source.get("owner") == "closure-labs"
                 and source.get("repo") == "foundation")
    if not published and not local_foundation_source(source):
        raise ValueError("Personal Foundation input points to another repository or unsupported source")
    if local_foundation_source(source) and node.get("original", {}).get("rev") != source.get("rev"):
        raise ValueError("Local Foundation input must explicitly pin its locked Git revision")
    return source


def installed_info(root):
    # nh/nix can update the lock without rewriting our cached provenance file.
    # Always identify the selected source from the consumer lock first.
    source = foundation_source(root)
    provenance = {key: source[key] for key in ("rev", "narHash", "lastModified") if key in source}
    # Validate the revision before constructing a reference from it.
    if not re.fullmatch(r"[a-f0-9]{40}", provenance.get("rev") or ""):
        raise ValueError("Foundation lock must contain an immutable Git commit")
    if local_foundation_source(source):
        if not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", provenance.get("narHash") or ""):
            raise ValueError("Local Foundation lock must contain a content hash")
        expression = 'let root = builtins.getFlake ' + nix_value(path_flake(root.resolve())) + ''';
          target = root.inputs.foundation;
        in {
          metadata = builtins.fromJSON (builtins.readFile (target.outPath + "/foundation.json"));
          rev = target.rev; narHash = target.narHash; lastModified = target.lastModified or 0;
        }'''
        selected = json.loads(capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
        if any(selected.get(key) != value for key, value in provenance.items()):
            raise ValueError("Selected local Foundation differs from its locked source")
        installed = {**selected["metadata"], **{key: selected[key] for key in ("rev", "narHash", "lastModified")}}
        validate_metadata(installed)
        return installed
    installed = read_json(root / "foundation.json") if (root / "foundation.json").exists() else {}
    if any(installed.get(key) != value for key, value in provenance.items()):
        expression = 'let f = builtins.getFlake ' + json.dumps(f"github:{REPOSITORY}/{source['rev']}") + '; in builtins.fromJSON (builtins.readFile (f.outPath + "/foundation.json"))'
        installed = json.loads(capture(["nix", "eval", "--json", "--expr", expression]))
    installed = {**installed, **provenance}
    # Older Finite templates kept the delivery branch only in the exact
    # source receipt while declaring main. New locks retain it independently
    # even if a subsequent nh refresh invalidates that cached receipt.
    original = foundation_node(root).get("original", {})
    ref = original.get("ref")
    if isinstance(ref, str) and ref.startswith("release-"):
        if original != foundation_reference(ref) or installed.get("upstreamBranch", ref) != ref:
            raise ValueError("Locked Foundation release branch disagrees with the source receipt")
        installed["upstreamBranch"] = ref
    validate_metadata(installed)
    return installed


def delivery_data(info):
    if "upstreamBranch" in info:
        return branch_data(info["upstreamBranch"])
    return main_data()


def migration_data():
    # Before a personal lock exists, use the image's template policy.
    metadata = os.environ.get("FINITE_FOUNDATION_METADATA")
    info = read_json(metadata) if metadata else {}
    if "upstreamBranch" in info or "releaseTag" in info:
        validate_metadata(info)
    if "releaseTag" in info:
        return release_data(info["releaseTag"])
    return delivery_data(info)


def available(root, selected_release=None):
    installed = installed_info(root)
    if local_foundation_source(foundation_source(root)):
        if selected_release is not None:
            raise ValueError("Select a published Foundation input manually before switching a local pin to a release")
        return installed, None, None
    current_tag = locked_release_tag(root)
    if current_tag and selected_release is None:
        return installed, None, None
    info, lock = release_data(selected_release) if selected_release is not None else delivery_data(installed)
    if current_tag and current_tag == selected_release and info["rev"] != installed["rev"]:
        raise ValueError(f"Locked Foundation {current_tag} differs from its published release revision")
    if info["rev"] == installed["rev"]:
        if info["narHash"] != installed["narHash"]:
            raise ValueError("Foundation content hash changed for the installed revision")
        # An explicit update can repair the legacy main declaration even
        # when the release branch still points at the shipped commit.
        repair = ("upstreamBranch" in installed
                  and foundation_node(root).get("original") == foundation_reference(MAIN_BRANCH))
        if (selected_release is None and not repair) or (current_tag and selected_release == current_tag):
            return installed, None, None
        return installed, info, lock
    candidate = selected_release or installed.get("upstreamBranch", MAIN_BRANCH)
    if version(info["version"]) < version(installed["version"]):
        raise ValueError(f"Foundation {candidate} would downgrade the installed version")
    if selected_release is None:
        comparison = github_api(f"compare/{installed['rev']}...{info['rev']}")
        if comparison.get("status") != "ahead" or comparison.get("merge_base_commit", {}).get("sha") != installed["rev"]:
            raise ValueError(f"Foundation {candidate} is not a forward update of the installed revision; review manually")
    return installed, info, lock


def update(root, check=False, selected_release=None):
    require_helper_schema(read_json(root / "profile.json"))
    with locked(root):
        installed, info, lock = available(root, selected_release)
        if info is None:
            if local_foundation_source(foundation_source(root)):
                print(f"Foundation {installed['version']} is pinned to a local checkout ({installed['rev'][:12]}). "
                      "Advance the foundation input explicitly, then run foundation home apply. No main update applied.")
            elif tag := locked_release_tag(root):
                print(f"Foundation is pinned to {tag} ({installed['rev'][:12]}). "
                      "Use foundation home update --version vX.Y.Z to select a release.")
            else:
                channel = f" on {installed['upstreamBranch']}" if "upstreamBranch" in installed else ""
                print(f"Foundation {installed['version']} is current{channel}")
            return
        target = info.get("releaseTag", info["version"])
        if "upstreamBranch" in info:
            target += " on " + info["upstreamBranch"]
        print(f"Foundation {installed['version']} ({installed['rev'][:12]}) -> {target} ({info['rev'][:12]})")
        if check:
            return
        original = tree_digest(root)
        with tempfile.TemporaryDirectory(prefix=".foundation-update-", dir=root.parent) as temp:
            stage = Path(temp) / "home-manager"
            copy_configuration(root, stage)
            text = (stage / "flake.nix").read_text()
            matches = list(REFERENCE.finditer(text))
            current_tag = locked_release_tag(root)
            current_branch = installed.get("upstreamBranch")
            if len(matches) != 1 or matches[0][2] not in (MAIN_BRANCH, "latest-release", installed["rev"], current_tag, current_branch):
                raise ValueError("The Foundation input was customized; update it manually")
            if current_branch and foundation_node(root).get("original") != foundation_reference(matches[0][2]):
                raise ValueError("The Foundation input differs from its locked release branch; review manually")
            tracking = matches[0][2] in (MAIN_BRANCH, "latest-release", current_branch)
            reference = info.get("releaseTag", info.get("upstreamBranch", MAIN_BRANCH) if tracking else info["rev"])
            # Let Nix project only the Tack-selected commit into the consumer's
            # existing graph. Never ask Nix to resolve a moving branch or tag.
            def declaration(ref):
                return REFERENCE.sub(lambda m: m[1] + f"github:{REPOSITORY}/{ref}" + m[3], text)

            (stage / "flake.nix").unlink()  # Do not write through copied symlinks.
            (stage / "flake.nix").write_text(declaration(info["rev"]))
            staged_lock = read_json(stage / "flake.lock")
            del staged_lock["nodes"][staged_lock["root"]]["inputs"]["foundation"]
            (stage / "flake.lock").unlink()
            write_json(stage / "flake.lock", staged_lock)
            run(["nix", "flake", "lock", path_flake(stage)])
            new_lock = read_json(stage / "flake.lock")
            verify_update_lock(read_json(root / "flake.lock"), new_lock, lock, info)
            selected = new_lock["nodes"][new_lock["nodes"][new_lock["root"]]["inputs"]["foundation"]]
            if (selected["locked"]["rev"] != info["rev"] or selected["locked"]["narHash"] != info["narHash"]
                    or selected.get("original") != foundation_reference(info["rev"])):
                raise ValueError("Resolved Foundation source differs from the reviewed revision")
            # Restore the user's tracking policy while keeping the exact pin.
            selected["original"] = foundation_reference(reference)
            (stage / "flake.nix").write_text(declaration(reference))
            write_json(stage / "flake.lock", new_lock)
            for receipt in ("foundation.json", "finite-template.json"):
                (stage / receipt).unlink(missing_ok=True)
            write_json(stage / "foundation.json", info)
            write_json(stage / "finite-template.json", {"schema": 1, "generator": "finite-home-init", "version": info["version"]})
            activation = build(stage, update_foundation=True)
            revalidate_candidate(info)
            activation = select_browser_helper(activation)
            prepare_generation(activation)
            revalidate_candidate(info)
            commit_stage(root, stage, original, activation)


def migrate(root, info, lock, check=False):
    require_helper_schema(read_json(root / "profile.json"))
    with locked(root):
        if root.is_symlink() or (root / ".git").exists() or (root / ".jj").exists():
            raise ValueError("Migrate a personal configuration directory, not a Git checkout or symlink; keep the checkout for manual review")
        if (root / "foundation.json").exists():
            raise ValueError("Already a Foundation consumer; use foundation home update")
        manifest = read_json(source_root() / "legacy-managed.json")
        for relative, hashes in manifest["files"].items():
            path = root / relative
            if path.exists() and (path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() not in hashes):
                raise ValueError(f"Locally modified upstream file requires review: {relative}")
        flake = (root / "flake.nix").read_text()
        normalized = re.sub(r"\s+", "", flake[flake.index("  outputs ="):])
        if hashlib.sha256(normalized.encode()).hexdigest() not in manifest["outputs"]:
            raise ValueError("Custom flake outputs require manual migration")
        inputs = json.loads(capture(["nix", "eval", "--json", "--file", str(root / "flake.nix"), "--apply", "flake: flake.inputs"]))
        extras = migrate_input_declarations(inputs)
        original = tree_digest(root)
        with tempfile.TemporaryDirectory(prefix=".foundation-migrate-", dir=root.parent) as temp:
            stage = Path(temp) / "home-manager"
            copy_configuration(root, stage)
            for relative in manifest["files"]:
                (stage / relative).unlink(missing_ok=True)
            make_template(source_root(), info, stage, lock, extras, seed_state_version=False)
            if extras:
                # Seed original custom nodes so lock completion retains their exact pins.
                old_lock = read_json(root / "flake.lock")
                new_lock = read_json(stage / "flake.lock")
                for name, node in old_lock["nodes"].items():
                    if name != old_lock["root"]:
                        if name in new_lock["nodes"]:
                            raise ValueError("Custom input lock-node collision requires manual migration")
                        new_lock["nodes"][name] = node
                old_inputs = old_lock["nodes"][old_lock["root"]]["inputs"]
                new_lock["nodes"]["root"]["inputs"].update({name: old_inputs[name] for name in extras})
                write_json(stage / "flake.lock", new_lock)
                run(["nix", "flake", "lock", path_flake(stage)])
            activation = build(stage)
            if not check:
                revalidate_candidate(info)
                activation = select_browser_helper(activation)
                prepare_generation(activation)
                revalidate_candidate(info)
                commit_stage(root, stage, original, activation, replace_tree=True)


@timing("initialization")
def initialize(root, profile_path, check=False):
    if root.exists():
        raise ValueError("Configuration already exists; use foundation home migrate or foundation home apply")
    metadata = os.environ.get("FINITE_FOUNDATION_METADATA")
    info = read_json(metadata) if metadata else {}
    profile = json.loads(capture(["yq", "-o=json", ".", str(profile_path)]))
    if (not isinstance(profile, dict) or type(profile.get("schema")) is not int
            or profile["schema"] not in profile_capabilities()["initializeSchemas"]):
        raise ValueError("Unsupported profile schema for this initializer; recreate the selection with foundation home profile (schema 4) and review it before applying")
    import pwd
    account = pwd.getpwuid(os.getuid())
    supplied = profile.get("identity", {})
    if not isinstance(supplied, dict):
        raise ValueError("Invalid provisioned identity")
    identity = {"username": account.pw_name, "homeDirectory": account.pw_dir}
    if any(supplied.get(key) and supplied[key] != value for key, value in identity.items()):
        raise ValueError("Provisioned identity differs from the current account")
    profile["identity"] = {**supplied, **identity}
    with locked(root):
        with tempfile.TemporaryDirectory(prefix=".foundation-init-", dir=root.parent) as temp:
            stage = Path(temp) / "home-manager"
            make_template(source_root(), info, stage)
            write_staged_profile(stage, profile)
            activation = build(stage)
            if not check:
                activation = select_browser_helper(activation)
                prepare_generation(activation)
                commit_stage(root, stage, None, activation)


@contextlib.contextmanager
def configure_progress(enabled, message):
    """Report a phase without piping build output or tying the transaction to a window."""
    zenity = os.environ.get("FOUNDATION_DIALOG_ZENITY")
    if not (enabled and zenity and os.environ.get("FOUNDATION_CONFIGURE_DIALOG") == "1"):
        yield
        return
    try:
        progress = subprocess.Popen(
            [zenity, "--progress", "--pulsate", "--auto-close", "--no-cancel", "--no-markup",
             "--title=Configure Foundation", "--text=" + message],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    except OSError:
        yield
        return
    try:
        yield
    finally:
        # EOF ends pulsate mode. A closed or unresponsive dialog must not
        # cancel an activation, hide a build error or keep the lock forever.
        progress.stdin.close()
        try:
            progress.wait(timeout=2)
        except subprocess.TimeoutExpired:
            progress.kill()
            progress.wait()


def apply(root, roles=None, packages=None, check=False, capabilities=None, preview=False, approve_preview=None):
    require_helper_schema(read_json(root / "profile.json"))
    if preview:
        return read_editor(root, preview=True, roles=roles, packages=packages, capabilities=capabilities)
    if approve_preview is not None and not re.fullmatch(r"[a-f0-9]{64}", approve_preview):
        raise ValueError("Invalid preview token; request a fresh --preview")
    lock = read_json(root / "flake.lock")
    importing = "foundation" in lock["nodes"][lock["root"]].get("inputs", {})
    if not importing and not (root / "foundation.json").exists():
        raise ValueError("Legacy configuration: run foundation home migrate first")
    with locked(root):
        original = tree_digest(root)
        raw_hash = profile_hash(root)
        with tempfile.TemporaryDirectory(prefix=".foundation-apply-", dir=root.parent) as temp:
            stage = Path(temp) / "home-manager"
            copy_configuration(root, stage)
            if importing:
                info = installed_info(root)
                write_json(stage / "foundation.json", info)
                write_json(stage / "finite-template.json", {"schema": 1, "generator": "finite-home-init", "version": info["version"]})
            profile = read_json(stage / "profile.json")
            change = selection_change(roles, packages, capabilities)
            if approve_preview is not None or any(value is not None for value in change.values()):
                result = prepare_profile_change(stage, root, original, raw_hash, change)
                if result["preview"]["status"] == "blocked":
                    raise ValueError(result["preview"]["reason"])
                if approve_preview is not None and approve_preview != result["approvalToken"]:
                    raise EditorConflict("Preview is stale or selections changed; request a fresh --preview")
                profile = result["preview"]["candidate"]
            if tree_digest(root) != original or profile_hash(root) != raw_hash:
                raise EditorConflict("Configuration changed while preparing the profile; nothing built")
            write_staged_profile(stage, profile)
            configure = approve_preview is not None
            with configure_progress(configure, "Building your profile. Downloading and compiling apps can take several minutes. "
                                    "Keep this session open. If you started in a terminal, check it for any 1Password prompt."):
                try:
                    activation = build(stage)
                except subprocess.CalledProcessError as error:
                    if (configure and os.environ.get("FOUNDATION_CONFIGURE_DIALOG") == "1"
                            and isinstance(error.stderr, str) and re.search(r"error:\s+unable to download\b", error.stderr, re.I)):
                        raise EditorDownloadFailure("Download failed during the build. Nothing was activated.") from error
                    raise
            if tree_digest(root) != original or profile_hash(root) != raw_hash:
                raise ValueError("Configuration changed during the build; nothing installed")
            if not check:
                activation = select_browser_helper(activation, configure=configure)
                with configure_progress(configure, "Activating your profile. Keep this session open until setup finishes."):
                    prepare_generation(activation)
                    commit_stage(root, stage, original, activation, expected_profile_hash=raw_hash)


def valid_software_attribute(name):
    return isinstance(name, str) and len(name) <= 255 and SOFTWARE_ATTRIBUTE.fullmatch(name) is not None


def software_packages(root):
    profile = read_json(root / "profile.json")
    require_helper_schema(profile)
    packages = profile.get("softwarePackages", [])
    if (not isinstance(packages, list) or not all(map(valid_software_attribute, packages))
            or len(packages) != len(set(packages))):
        raise ValueError("Invalid Foundation softwarePackages list: use unique Nixpkgs attribute paths")
    return profile, sorted(packages)


def software_eval(root, value, *, arguments):
    expression = "let root = builtins.getFlake " + nix_value(path_flake(root.resolve())) + ''';
      target = root.inputs.foundation or root;
      source = toString target.lib.inputs.nixpkgs.outPath;
    in if (target.lib.profileCapabilities.softwarePackages or 0) != 1
    then throw "Update the consumer's Foundation input to manage softwarePackages"
    else ''' + value
    return capture(["nix", "eval", "--impure", *arguments, "--no-update-lock-file", "--expr", expression])


def validate_software_source(source, catalog_source):
    if not Path(source).is_absolute() or "\n" in source:
        raise ValueError("The locked Foundation input did not return a Nixpkgs source path")
    if catalog_source is not None and source != catalog_source:
        raise ValueError("The Nixpkgs catalog changed. Refresh the source path and try again.")


def software_source(root):
    # Match the consumer's lock, even if the installed helper is newer.
    source = software_eval(root, "source", arguments=["--raw"])
    validate_software_source(source, None)
    return source


def installed_flatpaks():
    binary = Path("/usr/bin/flatpak")
    apps = {"user": set(), "system": set()}
    if not binary.is_file():
        return apps
    for scope in apps:
        try:
            output = subprocess.run([str(binary), "list", f"--{scope}", "--app", "--columns=application:full"],
                                    capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if output.returncode == 0:
            apps[scope].update(line.strip() for line in output.stdout.splitlines())
    return apps


def installed_nami():
    """Read both scopes. Older Foundation homes can have no Nami installation."""
    try:
        result = subprocess.run(["nami", "list", "--json"], capture_output=True, text=True, timeout=10, check=True)
        items = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return items if isinstance(items, list) else []


def image_command_present(command):
    if not valid_software_attribute(command):
        return False
    binary = SOFTWARE_IMAGE_BIN / command
    return binary.is_file() and binary.resolve().is_relative_to(SOFTWARE_IMAGE_BIN.parent) and os.access(binary, os.X_OK)


def software_inventory(root, catalog_source=None, *, installing=None):
    _, selected = software_packages(root)
    # Read the locked composition once. Inspect only existing Home Manager
    # packages on install, leaving package resolution to Nami.
    expression = '''let
      profile = builtins.fromJSON (builtins.readFile (root.outPath + "/profile.json"));
      homeConfig = root.homeConfigurations.${profile.identity.username}.config or null;
      applications = target.lib.profileDrafts.contract.applications or {};
      matches = @CATALOG_SOURCE@ == null || @CATALOG_SOURCE@ == source;
      installing = @INSTALLING@;
    in {
      inherit source;
      declarations = if matches && target.lib ? softwareInventory
        then target.lib.softwareInventory { inherit profile homeConfig; } else {};
      flatpakIds = if matches then builtins.mapAttrs (_: app: app.id or null) applications else {};
      inHome = matches && installing != null &&
        builtins.any (pkg: (pkg.pname or null) == installing) (homeConfig.home.packages or []);
    }'''.replace("@INSTALLING@", nix_value(installing)).replace("@CATALOG_SOURCE@", nix_value(catalog_source))
    data = json.loads(software_eval(root, expression, arguments=["--json"]))
    validate_software_source(data["source"], catalog_source)
    declarations = data["declarations"]
    stock = declarations.get("stockPackages", {})
    if installing in stock:
        raise ValueError(f"'{installing}' is supplied by the selected OS image; manage it through its host provider")
    packages = {}

    def add(attribute, provider):
        if valid_software_attribute(attribute) and provider not in packages.setdefault(attribute, []):
            packages[attribute].append(provider)

    uses_nami = "nami" in declarations
    for attribute in selected:
        if attribute not in stock:
            # Preserve the original provider identifier for older locked homes.
            add(attribute, "nami-selection" if uses_nami else "software-center")
    for field, provider in (("nix", "foundation-profile"), ("nami", "foundation-nami"),
                            ("formula", "foundation-homebrew")):
        for attribute in sorted(set(declarations.get(field, []))):
            if not (uses_nami and field == "nix" and attribute in selected):
                add(attribute, provider)
    if data.get("inHome"):
        add(installing, "home-manager")
    for attribute in sorted((set(declarations.get("host", [])) - stock.keys()) & SOFTWARE_HOST_BINARIES.keys()):
        binary = SOFTWARE_HOST_BINARIES[attribute]
        if binary.is_file() and os.access(binary, os.X_OK):
            add(attribute, "host")
    flatpaks = SOFTWARE_FLATPAKS.copy()
    for attribute, app_id in data.get("flatpakIds", {}).items():
        if app_id:
            flatpaks[attribute] = app_id
    for attribute, provider in stock.items():
        if "binary" in provider and image_command_present(provider["binary"]):
            add(attribute, "host")
        if "brew" in provider and valid_software_attribute(provider["brew"]):
            if (SOFTWARE_BREW_OPT / provider["brew"] / "INSTALL_RECEIPT.json").is_file():
                add(attribute, "host")
        if "brewCommand" in provider and valid_software_attribute(provider["brewCommand"]):
            command = SOFTWARE_BREW_OPT.parent / "bin" / provider["brewCommand"]
            if command.is_file() and os.access(command, os.X_OK):
                add(attribute, "host")
        if "flatpak" in provider:
            flatpaks[attribute] = provider["flatpak"]
    if uses_nami:
        # Match exact Nami attributes, including pinned versions. Never use
        # display names to guess which Flatpak corresponds to a package.
        by_id = {app_id: attribute for attribute, app_id in flatpaks.items()}
        for row in installed_nami():
            if not isinstance(row, dict) or not isinstance(row.get("attr"), str):
                continue
            attr = row["attr"]
            if attr.startswith("flathub:"):
                attr = by_id.get(attr.removeprefix("flathub:"))
            elif attr.startswith("formula:"):
                attr = attr.removeprefix("formula:")
            else:
                attr = re.sub(r"@[0-9].*$", "", attr.removeprefix("nixpkgs:"))
            add(attr, "system-nami" if row.get("for") == "everyone" else "user-nami")
    installed = installed_flatpaks()
    for attribute, app_id in flatpaks.items():
        declared = app_id in declarations.get("flatpak", [])
        if uses_nami and declared:
            add(attribute, "foundation-flatpak")
        if app_id in installed["user"]:
            add(attribute, "foundation-flatpak" if declared else "user-flatpak")
        if app_id in installed["system"]:
            add(attribute, "system-flatpak")
    return {"source": data["source"], "packages": packages}


def edit_software(root, action, name, *, check=False, catalog_source=None):
    if action not in ("install", "remove") or not valid_software_attribute(name):
        raise ValueError("Expected a Nixpkgs attribute path, such as ripgrep or kdePackages.kate")
    with locked(root):
        original = tree_digest(root)
        raw_hash = profile_hash(root)
        with tempfile.TemporaryDirectory(prefix=".foundation-software-", dir=root.parent) as temp:
            stage = Path(temp) / "home-manager"
            copy_configuration(root, stage)
            profile, installed = software_packages(stage)
            selected = set(installed)
            if action == "install" and name not in selected:
                inventory = software_inventory(stage, catalog_source, installing=name)
                if name in inventory["packages"]:
                    raise ValueError(f"'{name}' is already supplied by the current profile, Nami or host")
            elif catalog_source is not None:
                validate_software_source(software_source(stage), catalog_source)
            if action == "install":
                selected.add(name)
            else:
                selected.discard(name)
            updated = sorted(selected)
            if updated == installed:
                return
            if action == "remove" and catalog_source is None:
                software_source(stage)
            write_staged_profile(stage, {**profile, "softwarePackages": updated})
            activation = build(stage, normalize=False)
            if tree_digest(root) != original or profile_hash(root) != raw_hash:
                raise ValueError("Configuration changed during the build; nothing installed")
            if not check:
                activation = select_browser_helper(activation)
                prepare_generation(activation)
                commit_stage(root, stage, original, activation, expected_profile_hash=raw_hash, profile_only=True)


def status(root, machine=False, notify=False, review=False):
    lock = read_json(root / "flake.lock")
    if "foundation" not in lock["nodes"][lock["root"]].get("inputs", {}):
        result = {"migration_required": True, "update_available": False}
        print(json.dumps(result) if machine else "Legacy Home Manager configuration: run foundation home migrate to adopt Foundation")
        return
    installed, candidate, _ = available(root)
    result = {"migration_required": False, "installed_version": installed["version"], "installed_rev": installed["rev"],
              "update_available": candidate is not None, "available_version": candidate["version"] if candidate else None,
              "available_rev": candidate["rev"] if candidate else None}
    branch = installed.get("upstreamBranch", MAIN_BRANCH)
    channel = f" on {branch}" if branch != MAIN_BRANCH else ""
    text = f"Installed Foundation: {installed['version']}\n" + (
        f"Available Foundation: {candidate['version']} ({candidate['rev'][:12]}){channel}\n"
        "Run ujust update or foundation home update to build and apply it." if candidate
        else f"No newer qualified Foundation {branch} revision is available.")
    if local_foundation_source(foundation_source(root)):
        result.update(source="local-git", update_policy="manual-pin")
        text = (f"Installed Foundation: {installed['version']} ({installed['rev'][:12]})\n"
                "Pinned local checkout. Advance the foundation input explicitly, then run foundation home apply. "
                "Upstream main was not checked.")
    elif tag := locked_release_tag(root):
        result.update(source="github-release", update_policy="explicit-release", release_tag=tag)
        text = (f"Installed Foundation: {tag} ({installed['rev'][:12]})\n"
                "Use foundation home update --version vX.Y.Z to select a release.")
    elif branch != MAIN_BRANCH:
        result.update(source="github-branch", update_policy="release-branch", upstream_branch=branch)
    print(json.dumps(result) if machine else text)
    if notify and candidate:
        state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "foundation"
        marker = state / "notified-release"
        if marker.exists() and marker.read_text().strip() == candidate["rev"]:
            return
        selected = capture(["notify-send", "--app-name=Foundation", "--action=default=Review update", "--action=review=Review update", "--wait", "--expire-time=0", "Foundation update available", text])
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        marker.write_text(candidate["rev"] + "\n")
        review = selected in ("default", "review")
    if review:
        result = subprocess.run(["zenity", "--text-info", "--title=Foundation updates", "--width=700", "--height=400"], input=text, text=True)
        if result.returncode not in (0, 1):
            raise ValueError("Could not display the Foundation update review")


def generate_profile(args):
    """Generate data through the bundled pure validator; no consumer or flake evaluation."""
    import pwd
    account = pwd.getpwuid(os.getuid())
    def csv(value):
        return value.split(",") if value else []
    submitted = {"schema": profile_capabilities()["writeSchema"], "foundation": args.foundation,
                 "roles": csv(args.roles), "packages": csv(args.packages), "capabilities": csv(args.capabilities),
                 "identity": {"username": account.pw_name, "homeDirectory": account.pw_dir}}
    if args.hardware is not None:
        submitted["hardware"] = args.hardware
    host = {field: getattr(args, field) for field in ("system", "desktop", "cpu", "model", "camera", "fingerprint")
            if getattr(args, field) is not None}
    if args.form_factor is not None:
        host["formFactor"] = args.form_factor
    if args.gpus is not None:
        host["gpus"] = csv(args.gpus)
    bundled = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="foundation-profile-") as temporary:
        profile_file = Path(temporary) / "profile.json"
        host_file = Path(temporary) / "host.json"
        write_json(profile_file, submitted)
        write_json(host_file, host)
        checked = json.loads(capture(["nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", str(bundled / "lib/generate-profile.nix"),
                                      "--argstr", "profileFile", str(profile_file), "--argstr", "hostFile", str(host_file)]))
    if os.environ.get("FINITE_SKIP_FOUNDATION_CHECK") != "true":
        validate_runtime_profile(checked["profile"], {"hardware": checked["hardware"]})
    return checked["profile"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    item = sub.add_parser("profile", help="Generate a schema-4 Home Manager profile")
    item.add_argument("--foundation", required=True)
    for name in ("roles", "packages", "capabilities"):
        item.add_argument("--" + name, default="", help="Comma-separated selections")
    for name in ("hardware", "system", "desktop", "form-factor", "cpu", "gpus", "model"):
        item.add_argument("--" + name)
    for name in ("camera", "fingerprint"):
        item.add_argument("--" + name, action=argparse.BooleanOptionalAction, default=None)
    item.add_argument("--format", choices=("json", "yaml"), default="yaml")
    for command in ("update", "migrate", "init", "apply"):
        item = sub.add_parser(command)
        item.add_argument("--check", action="store_true")
        if command == "update":
            item.add_argument("--version", metavar="vX.Y.Z", help="Select an exact published Foundation release")
        if command == "init":
            selection = item.add_mutually_exclusive_group(required=True)
            selection.add_argument("--profile", type=Path)
            selection.add_argument("--capabilities", action="store_true")
        if command == "apply":
            item.add_argument("--roles")
            item.add_argument("--packages")
            item.add_argument("--capabilities")
            mode = item.add_mutually_exclusive_group()
            mode.add_argument("--preview", action="store_true")
            mode.add_argument("--editor-context", action="store_true")
            item.add_argument("--approve-preview")
    item = sub.add_parser("status")
    for flag in ("json", "notify", "review"):
        item.add_argument("--" + flag, action="store_true")
    item = sub.add_parser("template")
    for field in ("source", "metadata", "output"):
        item.add_argument("--" + field, required=True, type=Path)
    software = sub.add_parser("software", help="Manage extra Nixpkgs selections for Nami")
    software_commands = software.add_subparsers(dest="software_command", required=True)
    software_commands.add_parser("list", help="List softwarePackages from the profile as JSON")
    software_commands.add_parser("source", help="Print the locked Foundation Nixpkgs path for legacy catalog clients")
    inventory = software_commands.add_parser("inventory", help="List known installed software providers as JSON")
    inventory.add_argument("--catalog-source", help="Require a specific locked Nixpkgs source path")
    for action in ("install", "remove"):
        operation = software_commands.add_parser(action)
        operation.add_argument("attribute")
        operation.add_argument("--catalog-source", help="Require a specific locked Nixpkgs source path")
        operation.add_argument("--check", action="store_true", help="Build the candidate generation without activating")
    args = parser.parse_args()
    dialog = args.command == "apply" and os.environ.get("FOUNDATION_CONFIGURE_DIALOG") == "1"
    try:
        if args.command == "profile":
            payload = json.dumps(generate_profile(args), indent=2, sort_keys=True) + "\n"
            if args.format == "yaml":
                payload = run(["yq", "-P"], input=payload, stdout=subprocess.PIPE).stdout
            print(payload, end="")
            return 0
        if args.command == "init" and args.capabilities:
            print(json.dumps(profile_capabilities(), sort_keys=True))
            return 0
        if args.command == "template":
            make_template(args.source, read_json(args.metadata), args.output)
            return 0
        if args.command != "status" and os.geteuid() == 0:
            raise ValueError("Run Foundation configuration commands as the desktop user, not root")
        root = config_root()
        if args.command == "update":
            update(root, args.check, args.version)
        elif args.command == "migrate":
            require_helper_schema(read_json(root / "profile.json"))
            info, lock = migration_data()
            migrate(root, info, lock, args.check)
        elif args.command == "init":
            initialize(root, args.profile, args.check)
        elif args.command == "apply":
            if dialog and (args.editor_context or args.preview):
                check_editor_available(root)
            if args.editor_context:
                if args.roles is not None or args.packages is not None or args.capabilities is not None or args.approve_preview or args.check:
                    raise ValueError("--editor-context cannot be combined with selection or apply options")
                print(json.dumps(read_editor(root), sort_keys=True))
            else:
                if args.preview and (args.approve_preview is not None or args.check):
                    raise ValueError("--preview cannot be combined with --approve-preview or --check")
                result = apply(root, args.roles, args.packages, args.check, args.capabilities, args.preview, args.approve_preview)
                if args.preview:
                    print(json.dumps(result, sort_keys=True))
        elif args.command == "software":
            if args.software_command == "list":
                print(json.dumps(software_packages(root)[1]))
            elif args.software_command == "source":
                print(software_source(root))
            elif args.software_command == "inventory":
                print(json.dumps(software_inventory(root, args.catalog_source), sort_keys=True))
            else:
                edit_software(root, args.software_command, args.attribute, check=args.check, catalog_source=args.catalog_source)
        else:
            status(root, args.json, args.notify, args.review)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f"Foundation: {error}", file=sys.stderr)
        if dialog and isinstance(error, EditorConflict):
            return os.EX_TEMPFAIL
        if dialog and isinstance(error, EditorDownloadFailure):
            return os.EX_UNAVAILABLE
        return 2


if __name__ == "__main__":
    sys.exit(main())
