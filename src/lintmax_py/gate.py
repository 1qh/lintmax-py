# Copyright (c) lintmax-py contributors. Licensed under the MIT License.
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import comments, config, dprint, rules, staleness, tools
from .paths import SKIP_DIRS, generated, generated_regex, skipped, sources
from .proc import DEFAULT_IO, Result, RunIO, run

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

DEV_EXTRA_NAMES = frozenset({"dev", "development", "docs", "lint", "test", "testing", "tests", "typing"})
"""Extras that name a development role rather than a runtime feature.

An extra is a shipped capability by default — a project declaring `receiver = ["flask"]` means the
receiver imports flask at runtime — so telling the dependency checker that every extra is
development-only makes each of those imports read as misplaced. PEP 735 `[dependency-groups]` is the
mechanism for development dependencies and the checker already recognises it unaided; only the
conventional development EXTRA names are forwarded, for projects that predate that section.
"""

SHELLCHECK_FLAGS = ("--enable=all", "--severity=style", "--external-sources")
SHFMT_FLAGS = ("-s", "-ci", "-bn", "-sr", "-i", "2")
SHELL_SHEBANG = re.compile(rb"^#![ \t]*(?:\S*/)?(?:env[ \t]+(?:-S[ \t]+)?(?:\S*/)?)?(sh|bash|zsh)(?=\s|$)")


@dataclass(frozen=True, slots=True)
class Finding:
    stage: str
    detail: str


def _stage(name: str, res: Result) -> list[Finding]:
    if res.code == 0:
        return []
    detail = res.out or f"exit {res.code} with no output"
    return [Finding(stage=name, detail=detail)]


def _python_stages(root: Path, cfg: Path, *, fix: bool, execute: Callable[..., Result] | None = None) -> list[Finding]:
    execute = execute or run
    found: list[Finding] = []
    ruff_common = ["--config", str(cfg / "ruff.toml"), "--no-cache"]
    cwd = str(root)
    if fix:
        found += _stage("ruff format", execute(["ruff", "format", *ruff_common, cwd], cwd=cwd))
        found += _stage(
            "ruff check",
            execute(["ruff", "check", "--fix", "--unsafe-fixes", *ruff_common, cwd], cwd=cwd),
        )
        found += _stage("ruff format", execute(["ruff", "format", *ruff_common, cwd], cwd=cwd))
    else:
        found += _stage("ruff format", execute(["ruff", "format", "--check", *ruff_common, cwd], cwd=cwd))
        found += _stage("ruff check", execute(["ruff", "check", *ruff_common, cwd], cwd=cwd))
    nested = nested_projects(root)
    excludes = [arg for sub in nested for arg in ("--exclude", f"{sub.relative_to(root).as_posix()}/")]
    excludes += [arg for pat in generated(root) for arg in ("--exclude", f"{pat}/", "--exclude", pat)]
    ty = ["ty", "check", "--error", "all", "--project"]
    found += _stage("ty", execute([*ty, cwd, *_environment(root), *excludes, cwd], cwd=cwd))
    for sub in nested:
        label = f"ty {sub.relative_to(root).as_posix()}"
        found += _stage(label, execute([*ty, str(sub), *_environment(sub), str(sub)], cwd=str(sub)))
    excluded = ",".join([
        *(f"*/{name}/*" for name in sorted(SKIP_DIRS)),
        *(glob for pat in generated(root) for glob in (str(root / pat), str(root / pat / "*"))),
    ])
    allowances = config.vulture_allowances(root)
    python_paths = sources(root)
    fields = config.typed_dict_fields(python_paths)
    allowances["ignore_names"] = sorted({*allowances.get("ignore_names", []), *fields, *RUNTIME_NAMES})
    allowances["ignore_decorators"] = sorted({*allowances.get("ignore_decorators", []), *RUNTIME_DECORATORS})
    vulture_args = ["vulture", "--config", str(root / "pyproject.toml"), "--exclude", excluded]
    for key, values in sorted(allowances.items()):
        vulture_args += [f"--{key.replace('_', '-')}", ",".join(values)]
    python_files = [str(p) for p in python_paths]
    if python_files:
        found += _stage("vulture", execute([*vulture_args, *python_files], cwd=cwd))
    return found


RUNTIME_NAMES = ("pytestmark",)
RUNTIME_DECORATORS = ("@pytest.fixture",)


def nested_projects(root: Path) -> list[Path]:
    """Every directory below the root that declares its own project, and so its own environment.

    A repository can hold a component whose dependencies cannot share the root environment — a
    pinned interpreter, a conflicting framework major. Type-checking it against the ROOT environment
    reports every one of its imports as unresolvable, which is a finding about the invocation rather
    than the code. A directory carrying its own `pyproject.toml` is checked against its own `.venv`
    and excluded from the root run, so each file is judged exactly once, against the environment
    it actually runs in. Manifests come from the same walk as every judged file, so one inside a
    declared generated path or a Git-ignored folder (output, a vendored tree, a scratch checkout)
    is no nested project.

    Returns:
        The nested project directories, outermost first.

    """
    return sorted(manifest.parent for manifest in sources(root, "pyproject.toml") if manifest.parent != root)


def _environment(root: Path) -> list[str]:
    """Point the type checker at the TARGET project's environment rather than the gate's own.

    A checker resolving imports against whatever venv the gate happens to run from reports every
    third-party import in the project as unresolvable — a wall of findings about the invocation,
    identical in shape to a project with no dependencies installed, and it appears only when the
    gate is run from a different checkout than the one it is checking.

    Returns:
        The environment flag, or nothing when the project has no environment of its own.

    """
    venv = root / ".venv"
    return ["--python", str(venv)] if venv.is_dir() else []


def _deptry_args(root: Path) -> list[str]:
    """Tell deptry what the project's OWN packages and dev groups are, derived from the project.

    Without them every import of the package under test reads as an undeclared dependency and every
    test-only import of a dev tool reads as a misplaced one — findings about the invocation rather
    than about the tree. The sets come from the manifest and the source layout, never a hand-kept
    list, so a package or group added tomorrow is covered without touching this.

    Returns:
        The arguments deptry is invoked with.

    """
    args: list[str] = [".", "--config", str(root / "pyproject.toml")]
    packages = sorted({
        entry.name
        for parent in (root, root / "src")
        for entry in (parent.iterdir() if parent.is_dir() else [])
        if entry.is_dir() and (entry / "__init__.py").is_file() and not skipped(entry)
    })
    for name in packages:
        args += ["--known-first-party", name]
    dev_extras = [name for name in _groups(root, "project", "optional-dependencies") if name in DEV_EXTRA_NAMES]
    if dev_extras:
        args += ["--optional-dependencies-dev-groups", ",".join(dev_extras)]
    return args


def _nested_excludes(root: Path) -> list[str]:
    patterns = [f"{sub.relative_to(root).as_posix()}/" for sub in nested_projects(root)]
    declared = generated(root)
    if declared:
        patterns.append(generated_regex(declared))
    return ["--extend-exclude", "|".join(patterns)] if patterns else []


def _groups(root: Path, *path: str) -> list[str]:
    """Names of the dependency groups at the given manifest path.

    PEP 735 `[dependency-groups]` are recognised as development dependencies without being named,
    so passing them to the flag that reads `[project.optional-dependencies]` finds nothing and
    warns about groups that do not exist there.

    Returns:
        The group names, or nothing when the section is absent.

    """
    try:
        manifest = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return []
    node: object = manifest
    for key in path:
        if not isinstance(node, dict):
            return []
        node = node.get(key)
    return sorted(node) if isinstance(node, dict) else []


def _deptry_env(root: Path) -> dict[str, str] | None:
    """Show deptry the TARGET project's installed packages, as its documentation requires.

    deptry maps a distribution to the modules it provides by reading installed metadata, and "should
    be run within the virtual environment of the project to be scanned". Run from the gate's own
    environment it sees none of the project's packages, guesses `pyannote-audio` provides
    `pyannote_audio`, and reports every namespace-package import as undeclared. Putting the
    project's site-packages on the path lets it read the real metadata without installing anything
    into the project.

    Returns:
        The environment to run deptry in, or None when the project has no environment of its own.

    """
    found = sorted((root / ".venv" / "lib").glob("python*/site-packages"))
    if not found:
        return None
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(str(p) for p in found)
    return env


def _dprint_stage(root: Path, cfg: Path, *, fix: bool, execute: Callable[..., Result] | None = None) -> list[Finding]:
    execute = execute or run
    cwd = str(root)
    options = ["--config", str(cfg / "dprint.json")]
    paths = execute(["dprint", "file-paths", *options, cwd], cwd=cwd, io=RunIO(raw_output=True))
    if paths.code:
        return _stage("dprint", paths)

    markdown: list[Path] = []
    other: list[str] = []
    for name in paths.out.splitlines():
        if not name:
            continue
        path = root / name
        if path.suffix.lower() in dprint.MARKDOWN_SUFFIXES:
            markdown.append(path)
        else:
            other.append(name)

    command = ["dprint", "fmt" if fix else "check", *options]
    if not markdown:
        return _stage("dprint", execute([*command, cwd], cwd=cwd))

    found: list[Finding] = []
    if other:
        file_list = "\n".join(other).encode("utf-8", "surrogateescape")
        found += _stage(
            "dprint",
            execute([*command, "--stdin-files"], cwd=cwd, io=RunIO(input_bytes=file_list)),
        )
    for path in markdown:
        found += _format_markdown(path, cwd, options, execute, fix=fix)
    return found


def _format_markdown(
    path: Path,
    cwd: str,
    options: list[str],
    execute: Callable[..., Result],
    *,
    fix: bool,
) -> list[Finding]:
    original = path.read_bytes()
    result = execute(
        ["dprint", "fmt", *options, "--stdin", str(path)],
        cwd=cwd,
        io=RunIO(input_bytes=original, raw_output=True),
    )
    if result.code:
        return _stage("dprint", Result(code=result.code, out=f"{path}: {result.out}"))
    formatted = result.out.encode("utf-8", errors="surrogateescape")
    if formatted == original:
        return []
    changed = dprint.changed_code_span(original, formatted)
    if changed is not None:
        return [Finding(stage="dprint", detail=f"{path}: {changed}")]
    if fix:
        path.write_bytes(formatted)
        return []
    return [Finding(stage="dprint", detail=f"{path}: needs formatting (run fix)")]


def _shell_format(
    scripts: list[Path],
    *,
    cwd: str,
    fix: bool,
    execute: Callable[..., Result] | None = None,
) -> list[Finding]:
    execute = execute or run
    originals = {path: path.read_bytes() for path in scripts}
    found: list[Finding] = []
    if fix:
        found += _stage("shfmt", execute(["shfmt", "-w", *SHFMT_FLAGS, *map(str, scripts)], cwd=cwd))
    for path, original in originals.items():
        if fix:
            formatted = path.read_bytes()
        else:
            preview = execute(["shfmt", *SHFMT_FLAGS, str(path)], cwd=cwd, io=RunIO(raw_output=True))
            if preview.code:
                found += _stage("shfmt", preview)
                continue
            formatted = preview.out.encode("utf-8", errors="surrogateescape")
        if formatted == original:
            continue
        shebang = SHELL_SHEBANG.match(original)
        shell = shebang[1].decode("ascii") if shebang else "sh"
        parsed = run([shell, "-n"], cwd=cwd, io=RunIO(input_bytes=formatted))
        if parsed.code:
            if fix:
                path.write_bytes(original)
            found.append(Finding(stage="shfmt", detail=f"{path}: {parsed.out or f'{shell} exited {parsed.code}'}"))
        elif not fix:
            found.append(Finding(stage="shfmt", detail=f"{path}: needs formatting (run fix)"))
    return found


def _repo_stages(root: Path, cfg: Path, *, fix: bool, execute: Callable[..., Result] | None = None) -> list[Finding]:
    execute = execute or run
    found = _dprint_stage(root, cfg, fix=fix, execute=execute)
    declared = generated(root)
    typos_excludes = [arg for pat in declared for arg in ("--exclude", f"/{pat}")]
    typos_args = ["typos", "--config", str(cfg / "typos.toml"), *typos_excludes, "."]
    found += _stage("typos", execute(typos_args, cwd=str(root)))
    scripts = [path for path in sources(root, "*.sh") if path.is_file()]
    if scripts:
        found += _shell_format(scripts, cwd=str(root), fix=fix, execute=execute)
        shellcheck = ["shellcheck", *SHELLCHECK_FLAGS]
        for name in (".shellcheckrc", "shellcheckrc"):
            if (root / name).is_file():
                shellcheck += ["--rcfile", str(root / name)]
                break
        found += _stage("shellcheck", execute([*shellcheck, *map(str, scripts)], cwd=str(root)))
    for sub in nested_projects(root):
        label = f"deptry {sub.relative_to(root).as_posix()}"
        found += _stage(label, execute(["deptry", *_deptry_args(sub)], cwd=str(sub), env=_deptry_env(sub)))
    if (root / "pyproject.toml").is_file():
        deptry = ["deptry", *_deptry_args(root), *_nested_excludes(root)]
        found += _stage("deptry", execute(deptry, cwd=str(root), env=_deptry_env(root)))
        found += _stage("pip-audit", execute(["pip-audit", "--progress-spinner", "off"], cwd=str(root)))
    return found


def run_gate(root: Path, *, fix: bool) -> list[Finding]:
    resolved, missing = tools.ensure(str(root))
    findings = [Finding(stage="toolchain", detail=m) for m in missing]
    ruff = resolved.get("ruff")
    if ruff is None:
        return findings

    def execute(
        argv: list[str],
        *,
        cwd: str,
        env: dict[str, str] | None = None,
        io: RunIO = DEFAULT_IO,
    ) -> Result:
        name, *args = argv
        executable = resolved.get(name)
        if executable is None:
            return Result(code=127, out=f"{name}: not installed")
        return run([executable, *args], cwd=cwd, env=env, io=io)

    inventory = rules.inventory(ruff, str(root))
    cfg, _digest = config.materialize(inventory, root)

    if fix:
        comments.strip_tree(root)
    else:
        findings += [
            Finding(stage="comments", detail=f"{path}: strippable comment (run fix)") for path in comments.offenders(root)
        ]

    findings += _python_stages(root, cfg, fix=fix, execute=execute)
    findings += _repo_stages(root, cfg, fix=fix, execute=execute)
    findings += [Finding(stage="staleness", detail=d) for d in staleness.behind(root)]

    return findings


def rules_text() -> str:
    uv_bin = tools.uv_bin_dir()
    active = {name: tools.resolve(name, uv_bin) for name in tools.executables()}
    ruff = active.get("ruff")
    if ruff is None:
        msg = "ruff rule --all failed: ruff: not installed"
        raise RuntimeError(msg)
    inventory = rules.inventory(ruff)
    extra = [name for name, path in active.items() if path is not None]
    return rules.summary(inventory) + "\nactive tools: " + ", ".join(extra)
