#!/usr/bin/env python3
"""Checks index.json the way TerminalCode reads it: the format, every entry's fields,
the hosts the URLs point at, the bundles and, with --download, that each module has the SHA-256
the entry promises."""

import hashlib
import json
import re
import sys
import urllib.request

FORMAT = 1
ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
VERSION = re.compile(r"^\d+(\.\d+){0,2}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
HOSTS = {
    "github.com",
    "raw.githubusercontent.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
REQUIRED = ["id", "name", "version", "manifest", "module", "sha256", "abi"]
# The tags TerminalCode knows (`src/plugins/tags.rs`): the editor leaves out any other, so a
# plugin tagged with one would not be found by it. Keep in step with that file.
TAGS = {
    "syntax", "git", "test", "language-server", "debugger",
    "bend", "c", "c++", "c#", "css", "dockerfile", "go", "html", "java", "javascript", "json",
    "kotlin", "lua", "markdown", "nix", "ocaml", "php", "powershell", "python", "ruby", "rust",
    "shell", "sol", "sql", "swift", "toml", "typescript", "xml", "yaml", "zig",
}


def bundle_problems(index):
    """The `bundles` of the index: a language's plugins that the plugin manager installs together
    (a name, and the ids of two or more plugins of the index; the editor forgets the bundle once
    the members are installed). A bundle id is not the id of a plugin."""
    bundles = index.get("bundles", [])
    if not isinstance(bundles, list):
        return ["`bundles` is not a list"]
    plugins = {entry.get("id") for entry in index.get("plugins", [])}
    found = []
    seen = set()
    for n, bundle in enumerate(bundles):
        if not isinstance(bundle, dict):
            found.append(f"bundle #{n} is not an object")
            continue
        name = f"bundle {bundle.get('id', f'#{n}')}"
        for key in ("id", "name"):
            if not isinstance(bundle.get(key), str) or not bundle[key]:
                found.append(f"{name}: `{key}` is missing")
        if "description" in bundle and not isinstance(bundle["description"], str):
            found.append(f"{name}: `description` is not text")
        bundle_id = bundle.get("id")
        if isinstance(bundle_id, str) and bundle_id:
            if not ID.match(bundle_id):
                found.append(f"{name}: the id is not lower case letters, digits, - and _")
            if bundle_id in plugins:
                found.append(f"{name}: the id is the id of a plugin")
            if bundle_id in seen:
                found.append(f"{name}: listed twice")
            seen.add(bundle_id)
        members = bundle.get("members")
        if not isinstance(members, list) or not all(isinstance(m, str) for m in members):
            found.append(f"{name}: `members` is not a list of plugin ids")
            continue
        if len(set(members)) != len(members):
            found.append(f"{name}: a member is listed twice")
        if len(set(members)) < 2:
            found.append(f"{name}: a bundle has two or more members (one plugin is a plain row)")
        for member in members:
            if member not in plugins:
                found.append(f"{name}: member `{member}` is not a plugin of the index")
    found.extend(languages_without_a_bundle(index))
    return found


# Tags that say what a plugin is, not which language it is for (the editor's `Kind::Purpose`).
PURPOSES = {"syntax", "git", "test", "language-server", "debugger"}


def languages_without_a_bundle(index):
    """A language with two or more plugins has a bundle that has them all, so that the manager
    offers them together (a plugin is added to a language's bundle when it is added to the
    index). The plugins of a language are those tagged with it, and the tester of the Tests
    pane (a `test` plugin for no language) when a test adapter is tagged with it."""
    plugins = {}
    for entry in index.get("plugins", []):
        plugins.setdefault(entry.get("id"), set()).update(entry.get("tags", []))
    testers = {i for i, tags in plugins.items() if "test" in tags and not tags - PURPOSES}
    languages = {tag for tags in plugins.values() for tag in tags - PURPOSES}
    bundled = [
        set(bundle.get("members", []))
        for bundle in index.get("bundles", [])
        if isinstance(bundle, dict) and isinstance(bundle.get("members"), list)
    ]
    found = []
    for language in sorted(languages):
        wanted = {i for i, tags in plugins.items() if language in tags}
        if any("test" in plugins[i] for i in wanted):
            wanted |= testers
        if len(wanted) >= 2 and not any(wanted <= members for members in bundled):
            found.append(
                f"language {language}: {', '.join(sorted(wanted))} are not all in one bundle "
                f"(add a bundle for them to `bundles`)"
            )
    return found


def problems(index, download):
    found = bundle_problems(index)
    if index.get("format") != FORMAT:
        found.append(f"format must be {FORMAT}")
    seen = set()
    for n, entry in enumerate(index.get("plugins", [])):
        name = entry.get("id", f"#{n}")
        for key in REQUIRED:
            if not isinstance(entry.get(key), str) or not entry[key]:
                found.append(f"{name}: `{key}` is missing")
        if found and any(f.startswith(f"{name}:") for f in found):
            continue
        if not ID.match(entry["id"]):
            found.append(f"{name}: the id is not lower case letters, digits, - and _")
        for key in ("version", "abi"):
            if not VERSION.match(entry[key]):
                found.append(f"{name}: `{key}` is not a version such as 1.4")
        if "requires" in entry and not VERSION.match(entry["requires"]):
            found.append(f"{name}: `requires` is not a version such as 0.8.0")
        if "tags" in entry:
            tags = entry["tags"]
            if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                found.append(f"{name}: `tags` is not a list of names")
            else:
                unknown = [tag for tag in tags if tag not in TAGS]
                if unknown:
                    found.append(f"{name}: tags TerminalCode does not know: {', '.join(unknown)}")
        if not HASH.match(entry["sha256"]):
            found.append(f"{name}: sha256 is not 64 lower case hex digits")
        if "source" in entry:
            found.append(f"{name}: `source` is set by the editor, leave it out")
        for key in ("manifest", "module", "readme"):
            if key not in entry:
                continue
            url = entry[key]
            host = url.split("/")[2] if url.startswith("https://") else None
            if host not in HOSTS:
                found.append(f"{name}: `{key}` must be an https address of GitHub: {url}")
        pair = (entry["id"], entry["version"])
        if pair in seen:
            found.append(f"{name}: {entry['version']} is listed twice")
        seen.add(pair)
        if download and not found and "readme" in entry:
            if not urllib.request.urlopen(entry["readme"], timeout=60).read():
                found.append(f"{name} {entry['version']}: the readme is empty")
        if download and not found:
            body = urllib.request.urlopen(entry["module"], timeout=60).read()
            actual = hashlib.sha256(body).hexdigest()
            if actual != entry["sha256"]:
                found.append(f"{name} {entry['version']}: the module has sha256 {actual}")
    return found


def main():
    download = "--download" in sys.argv[1:]
    with open("index.json", encoding="utf-8") as file:
        index = json.load(file)
    found = problems(index, download)
    for line in found:
        print(f"error: {line}")
    print(
        f"{len(index.get('plugins', []))} plugins, {len(index.get('bundles', []))} bundles, "
        f"{len(found)} problems"
    )
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
