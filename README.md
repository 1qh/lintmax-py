# lintmax-py

Maximum-strictness Python quality gate in one command. Zero per-project config. Designed for coding agents, not humans.

## The lintmax family

| Variant                                             | Language                  | Command         |
| --------------------------------------------------- | ------------------------- | --------------- |
| [lintmax](https://github.com/1qh/lintmax)           | TypeScript and JavaScript | `lintmax`       |
| [lintmax-go](https://github.com/1qh/lintmax-go)     | Go                        | `lintmax-go`    |
| [**lintmax-py**](https://github.com/1qh/lintmax-py) | Python                    | `lintmax-py`    |
| [lintmax-rs](https://github.com/1qh/lintmax-rs)     | Rust                      | `cargo lintmax` |
| [lintmax-cs](https://github.com/1qh/lintmax-cs)     | C# and XAML               | `lintmax-cs`    |

Every variant is built to 1 contract: the same 4 commands, `ok` on success and detail only on failure, every rule at error or off, tools always at their latest release, and no per-project rule configuration. A variant that departs from it names the departure under Strictness policy.

## Why

The gate combines Python formatting, linting and type checks with dead-code, dependency, vulnerability and spelling checks.
It also formats supported repository files and checks selected shell scripts.
The source audit does not establish what Python's default toolchain leaves unchecked; the stages below describe what this wrapper invokes.

## Install

Requires Python `>=3.11`; the repository's CI installs from a checkout:

```sh
uv tool install --force . # checkout installation
```

Registry installation and package availability are unproven by the source audit.

## Commands

Syntax: `lintmax-py [command] [path]`; the path defaults to `.` and follows the command.

| Command                           | Does                                                                                                                                                 |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `lintmax-py fix [path]` (default) | Strip eligible comments, format, apply eligible safe and unsafe Ruff fixes, and run the full gate.                                                   |
| `lintmax-py check [path]`         | Report findings without intended target formatting edits; still install tools and write caches and temporary configs.                                |
| `lintmax-py version`              | Print the installed version, or `0+unknown` without distribution metadata.                                                                           |
| `lintmax-py rules`                | Summarize installed Ruff counts, base disables and resolved tools; requires installed Ruff and does not refresh tools or enumerate individual rules. |

Clean gate runs print `ok` and exit `0`; there is no cached-success output, findings print `{stage}: {detail}` to stderr and exit `1`, invalid directories or arguments exit `2`, and successful `version`/`rules` commands exit `0`.
Unhandled exceptions can bypass the finding format; their exact output and exit status are unproven.

## Automatic, never a command

- Tool refresh requests `@latest` through `uv` every 24 hours locally and retries missing executables on every gate run. A failed refresh can retain an existing executable.
- Runtime self-update is absent. This repository's CI installs its checkout separately.
- The shared refresh stamp under `~/.cache/lintmax-py/` uses a fixed key, independent of project contents or tool versions; a fresh stamp skips scheduled reinstalls. There is no gate-result cache, and Ruff receives `--no-cache`.
- The separate `dprint` plugin cache keys on the seed URL list and lasts 6 hours, including in CI. Hits skip latest-URL lookups, not formatting; failed lookups use concrete seed URLs. Resolved URLs go into the cache and temporary config.
- Staleness checks read only root `pyproject.toml` dependency declarations and `uv.lock`. Unequal locked/latest version strings, requirements excluding latest, undeclared holds and holds already matching latest fail. There is no advisory severity; failed upstream lookups silently skip comparisons. Dependencies are not upgraded automatically.
- Nonempty `CI` or `GITHUB_ACTIONS` forces tool-refresh attempts without selecting `check` or bypassing the plugin cache. Repository CI installs the checkout, syncs all groups and runs `lintmax-py check`; it does not explicitly run `pytest`.

## What runs

The native walker skips conventional cache, environment and build directories, declared generated paths and Git-ignored files.
External tools have their own discovery behavior; the gate does not guarantee whole-tree coverage.

| Stage                     | Tool                                           | Covers                                              | Enforces                                                                                                                                       |
| ------------------------- | ---------------------------------------------- | --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Preflight                 | `uv`, Ruff inventory, native config generation | 9 child tools and generated configs                 | Resolve/install tools, inventory installed Ruff and inspect Expat; missing Ruff stops the gate.                                                |
| Comments                  | Native `tokenize` filtering                    | Selected Python files                               | Strip comments except preserved directive, copyright, SPDX and reason prefixes; retain docstrings. Tokenization failures leave text unchanged. |
| Python format             | `ruff format`                                  | Root with generated exclusions                      | Width 123, preview and docstring-code formatting; `check` reports differences.                                                                 |
| Python lint               | `ruff check`                                   | Root with generated exclusions                      | `ALL` plus installed preview selectors, subject to disables; eligible unsafe fixes in `fix`.                                                   |
| Python format after fixes | `ruff format`                                  | Same scope, `fix` only                              | Format again; earlier findings remain.                                                                                                         |
| Root types                | `ty check --error all`                         | Root, excluding nested projects and generated paths | All diagnostics at error; optional root `.venv`.                                                                                               |
| Nested types              | `ty check --error all --project`               | Each sorted nested manifest directory               | Separate project and optional `.venv`; no generated or deeper-nested exclusions supplied.                                                      |
| Dead code                 | Vulture                                        | Selected Python files, when present                 | Project name/decorator allowances plus detected `TypedDict` fields, `pytestmark` and `@pytest.fixture`.                                        |
| Repository format         | `dprint`                                       | Files supported by resolved plugins                 | Width 123, 2-space indentation, LF; reject Markdown changes that alter inline-code content multisets.                                          |
| Spelling                  | `typos`                                        | Root files and filenames with generated exclusions  | Both checks enabled; report only, even in `fix`.                                                                                               |
| Shell format              | `shfmt`                                        | Selected `*.sh` files, when present                 | `-s -ci -bn -sr -i 2`; parse changed output with the shebang-selected shell and restore invalid fixes.                                         |
| Shell lint                | ShellCheck                                     | Same `*.sh` files after formatting                  | `--enable=all --severity=style --external-sources`.                                                                                            |
| Nested dependencies       | `deptry`                                       | Each sorted nested project                          | Dependency checks with derived first-party/development extras and optional site-packages; no deeper-nested exclusions supplied.                |
| Root dependencies         | `deptry`                                       | Root when `pyproject.toml` exists                   | Same checks, excluding nested and root-generated paths.                                                                                        |
| Vulnerabilities           | `pip-audit`                                    | Runs from root when `pyproject.toml` exists         | No explicit target dependency set, `.venv` or database selection supplied; target-project coverage is unproven.                                |
| Staleness                 | Native PyPI comparison                         | Root manifest, lock and holds                       | Version/specifier and hold checks; no rewriting.                                                                                               |

Seeded plugins target JSON, Markdown, TOML, Dockerfile, YAML, CSS/markup, GraphQL and SQL; exact extensions depend on resolved plugins.
Normal failures accumulate; exceptions can terminate the run.

## Project inputs

Native readers use root settings only; nested `ty` and `deptry` retain their own project discovery.

- `pyproject.toml` generated patterns remove matching paths from native discovery and generated/root exclusions. They do not change individual rule selection or exclude nested-project discovery, nested type/dependency runs, staleness or package-level auditing; generated status is not validated.

```toml
[tool.lintmax-py]
generated = ["results/"]
```

- Spelling vocabulary comes from the first qualifying `typos.toml`, `_typos.toml`, `.typos.toml` or `pyproject.toml` (`[tool.typos.default]`). Only dictionary-valued `extend-words` and `extend-identifiers` are copied; later files are not merged, and check switches cannot change.

```toml
[default.extend-words]
myproduct = "myproduct"
```

- Allowed confusables use the first nonempty list in `ruff.toml`, `.ruff.toml` or `pyproject.toml` (`[tool.ruff.lint]`). Only named characters are allowed; arbitrary Ruff switches are not copied.

```toml
[lint]
allowed-confusables = ["（", "）"]
```

- Copyright uses the same file precedence independently, selecting the first nonempty `notice-rgx` under `[lint.flake8-copyright]` or `[tool.ruff.lint.flake8-copyright]`. It enables `CPY001` within Ruff's covered scope; it does not override exclusions or suppression directives.

```toml
[lint.flake8-copyright]
notice-rgx = "Copyright Example Ltd"
```

- Vulture reads root `pyproject.toml` name/decorator lists and combines them with automatic allowances. These apply globally by name; other settings are not copied and cannot disable invocation through this reader.

```toml
[tool.vulture]
ignore_decorators = ["@app.route"]
ignore_names = ["model_config"]
```

- Holds map package names to nonempty reasons and suppress only their staleness comparisons. They do not exempt other stages; undeclared or unnecessary holds fail, and dates are not parsed.

```toml
[tool.lintmax-py.holds]
example = "Revisit when the required integration supports the latest release"
```

- Root dependency, dependency-group, optional-dependency and build-system declarations plus `uv.lock` supply staleness inputs. Requirements files, other lock formats and nested locks do not supply this scan; included-group tables are not expanded recursively.
- Nested `pyproject.toml` files outside skipped directories create separate `ty`/`deptry` projects, including in generated or Git-ignored directories. Deeper nesting can overlap; these inputs do not guarantee each file is checked once. Native `ty`/`deptry` settings remain discoverable; their external precedence is unproven.
- A project `.venv` supplies `ty`'s environment, Expat probing and `deptry` site-packages when available. Expat falls back to the gate interpreter; `pip-audit` receives no equivalent target-environment wiring.
- Immediate packages containing `__init__.py` under the project root or `src` inform `deptry` first-party names. Optional extras named `dev`, `development`, `docs`, `lint`, `test`, `testing`, `tests` or `typing` count as development extras; other extras remain runtime features.
- Git tracking/ignore rules constrain the native walker, not every external tool. Generated Ruff, `dprint` and `typos` configs do not copy arbitrary project rule switches.
- Python comment prefixes preserve source directives, copyright/SPDX and reason text; their syntax and reasons are not validated. Child tools interpret suppressions. Test filenames activate fixed exemptions, and shebangs choose parse validation only for selected `*.sh` files.

| Variable                               | Effect                                                                                                                  |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `CI`                                   | Any nonempty value forces tool-refresh attempts; does not select `check` or force plugin refresh.                       |
| `GITHUB_ACTIONS`                       | Same nonempty-value CI detection.                                                                                       |
| `LINTMAX_SKIP_STALENESS`               | Any nonempty value skips all staleness and hold validation.                                                             |
| `PATH`                                 | Standard executable lookup; tool resolution also checks the `uv` bin directory.                                         |
| `HOME`                                 | Standard-library home lookup locates shared caches; no explicit XDG override.                                           |
| `TMPDIR`, `TEMP`, `TMP`                | Python's temporary-directory defaults can consult these for generated-config placement.                                 |
| `PYTHONPATH`                           | Inherited normally; replaced with target site-packages for `deptry` when found. The remaining environment is forwarded. |
| `UV_PUBLISH_TOKEN`                     | Repository release automation only: enables publishing when nonempty; supplied from secret `PYPI_TOKEN`.                |
| `GH_TOKEN`                             | Repository cleanup automation only: authentication for `gh`.                                                            |
| `REPO`, `KEEP_RUN_ID`                  | Repository CI-run pruning inputs.                                                                                       |
| `GITHUB_REF_NAME`, `GITHUB_REPOSITORY` | Repository release-pruning inputs.                                                                                      |

## Strictness policy

- Error-or-off is the gate contract: every returned finding fails, and `ty` receives `--error all`. Universal child-tool severity configuration is unproven.
- Ruff selection derives from installed inventory using `ALL` and explicit preview selectors, subject to disables. New rules arrive with refreshed installations; refresh cadence and failures can delay them. Ruff resolves its own conflicts.
- Disables record conditions and available reasons below. Concrete incident evidence is absent for the base docstring/subprocess groups; the source does not establish a universal process for earning a disable. Project holds require nonempty reasons.

## Earned disables

| Rule                      | Reason                                                                                                    |
| ------------------------- | --------------------------------------------------------------------------------------------------------- |
| `D100`–`D107`             | Always ignored as the docstring-required family; no individual justification recorded in product source.  |
| `S404`, `S603`            | Always ignored under subprocess policy; no individual rationale recorded in product source.               |
| `S314`, `S405`            | Ignored only when project-interpreter Expat is at least `2.7.2`; unknown/failed probes keep them enabled. |
| `CPY001`                  | Ignored without a declared notice regex because the gate cannot infer the legal holder.                   |
| `S101`                    | Tests only: `assert` is pytest's assertion API.                                                           |
| `PLR2004`                 | Tests only: naming an expected literal merely restates the assertion.                                     |
| `INP001`                  | Tests only: test directories intentionally lack `__init__.py`.                                            |
| `PLC2701`, `SLF001`       | Tests only: tests need access to subject internals.                                                       |
| `T201`, `T203` fixes only | Withheld to preserve CLI output; rules remain checked.                                                    |
| `F401` fixes only         | Withheld to preserve side-effect imports; rule remains checked.                                           |
| `PIE794` fixes only       | Withheld to preserve the later assignment Python keeps; rule remains checked.                             |
| `RUF027` fixes only       | Withheld to avoid turning literal braces into interpolation; rule remains checked.                        |
| `PLR6104` fixes only      | Withheld to avoid in-place mutation of caller-held data; rule remains checked.                            |

Test exemptions apply to `**/tests/**/*.py`, `**/test_*.py`, `**/*_test.py` and `**/conftest.py`.
Vulture also allows project names/decorators, detected `TypedDict` fields, `pytestmark` and `@pytest.fixture` for runtime-consumed declarations and static reachability limits.

## License

The fact sheet does not establish a license, and the repository has no root `LICENSE` file.
