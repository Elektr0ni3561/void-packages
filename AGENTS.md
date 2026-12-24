# Agent guide for void-packages

This repository is the XBPS source package collection for Void Linux. Each
source package is a Bash script called `template` placed in
`srcpkgs/<pkgname>/`, plus optional support files: `patches/`, `files/`,
`update`, `INSTALL`, `REMOVE`, and `*.INSTALL`/`*.REMOVE` scripts for
subpackages.

- `README.md` documents `xbps-src` usage, build targets, and repository
  layout.
- `Manual.md` is the authoritative reference for template variables,
  functions, phases, subpackages, triggers, and service/account conventions.
- `CONTRIBUTING.md` defines the contribution process, commit message
  formats, and testing requirements.

When the documentation and the code disagree, trust the code and `xbps-src`.
For example, `README.md` still mentions xbps `>= 0.56`, while `xbps-src`
requires xbps `>= 0.60`.

## Workspace state

Run all `xbps-src` commands from the repository root. Useful targets and
flags:

- `./xbps-src pkg <pkgname>` builds a package and its dependencies.
- `./xbps-src -Q pkg <pkgname>` builds and runs the check phase.
- `./xbps-src -K pkg <pkgname>` builds with full check coverage including
  dependencies.
- `./xbps-src -a armv6l pkg <pkgname>` cross-builds (recommended initial
  cross target).
- `./xbps-src update-check <pkgname>` checks for newer upstream versions.
- `./xbps-src show-options <pkgname>`, `./xbps-src show-files <pkgname>`.
- `./xbps-src clean`, `./xbps-src zap`, `./xbps-src binary-bootstrap`.

A `masterdir-<arch>` is created and bootstrapped automatically on first
build. Do not run `./xbps-src bootstrap` just to build packages; the source
bootstrap is slow and intended only for bootstrapping new systems. `xbps-src`
refuses to run as root. `hostdir/binpkgs` is the local binary repository.

## Formatting

- Templates use tabs, LF endings, UTF-8, and keep lines under 80 columns
  where practical; `short_desc` must fit 72 characters.
- Markdown and other files follow `.editorconfig`; Markdown uses four-space
  indentation, YAML two-space.
- `pkgname` and `version` are not quoted. `version` must not contain dashes
  or underscores and must contain at least one digit; shell substitution is
  not allowed in it.
- Do not add explanations or comments to template code unless they are
  required by a variable (for example, `make_check` requires an explanatory
  comment, and `nocross`/`broken` require a reason).

## Mandatory template fields

- `pkgname` matches `srcpkgs/<pkgname>`.
- `version`, `revision` (`1` for new packages or upstream updates).
- `short_desc` (72 characters maximum).
- `maintainer` as `Name <email>`; `users.noreply.github.com` emails are not
  accepted.
- `license` is an SPDX expression (`MIT OR Apache-2.0`, `GPL-3.0-or-later`,
  `custom:...`, or `Public Domain` for empty meta-packages). `AGPL`, `MIT`,
  `BSD`, `ISC`, `X11`, and custom licenses require the license file to be
  shipped.
- `homepage`.
- `distfiles` (full URLs, `>filename` overrides the saved name) and
  `checksum` (sha256 digests in the same order as `distfiles`).
- `build_style` when a supported style applies; otherwise define
  `do_install()` (at minimum) and any needed `do_*` phases.

## Dependencies

Use the four distinct variables; they are not interchangeable:

- `hostmakedepends`: tools run during the build on the host.
- `makedepends`: target-architecture libraries/headers needed to build.
- `checkdepends`: dependencies needed only by the check phase.
- `depends`: runtime dependencies not detected automatically, such as
  executables invoked as processes, `dlopen()` usage, script modules, or data
  files.

ELF linkage is detected automatically, so do not list linked libraries in
`depends` as plain names. Runtime SONAME-to-package mappings live in
`common/shlibs`. If an update bumps a SONAME, update `common/shlibs` and
revbump dependent packages with separate commits in the same pull request.

If a dependency does not change the build result, do not add it.

## Phases and build styles

The build phases are `setup`, `fetch`, `extract`, `patch`, `configure`,
`build`, `check`, `install`, `pkg`, and `clean`. Functions defined in the
template override the ones provided by the build style. Overriding
`do_configure()` for GNU configure still requires passing `${configure_args}`
or `--prefix=/usr` as appropriate. Define `do_fetch()`/`do_extract()` only
when there is no `distfiles` to handle.

Available styles live in `common/build-style/` (for example, `cargo`,
`cmake`, `configure`, `fetch`, `gnu-configure`, `gnu-makefile`, `go`, `meson`,
`python3-module`, `python3-pep517`, `qmake`, `zig-build`). The templates'
`hostmakedepends` must provide what a style requires.

Build options: declare with `build_options`, `build_options_default`, and
`desc_option_<option>`; use the `vopt_*` helpers to wire options into
`configure_args` and dependencies. Per-package options in `etc/conf` replace
dashes in package names with underscores.

## Naming and subpackages

- Programs: upstream package name, keeping upstream capitalization.
- Libraries: the package is split into `<name>` and `<name>-devel`; a library
  subpackage of an application is prefixed with `lib`.
- Language modules: `<language>-<name>`; language bindings: `<name>-<language>`.
- Each additional binary package is a `foo_package()` function in the
  template and `srcpkgs/<pkgname>` includes symlinks to the subpackage
  template so dependencies can find it.
- Development packages take headers, static archives, `.so` symlinks,
  pkg-config/CMake metadata, and API docs. Split large architecture-
  independent data into `-data` and documentation into `-doc` when sensible.
- For Python, prefer `python3-module`; use `python3-pep517` when there is no
  `setup.py`. Map setup requirements to `hostmakedepends` and install
  requirements to `depends`.

## Installation files and runtime conventions

- Use global helpers: `vbin`, `vman`, `vdoc`, `vconf`, `vsconf`, `vlicense`,
  `vsv`, `vinstall`, `vcopy`, `vmove`, `vmkdir`, `vcompletion`, `vsed`.
- Install to `/usr`; binaries to `/usr/bin`, manuals to `/usr/share/man`.
- Never let upstream strip binaries; `xbps-src` strips so debug packages
  retain symbols.
- runit services come from `files/` and use `vsv`; source an `OPTS` conf file
  next to the daemon when supported, create `/run` directories in the run
  script, and use template `make_dirs` for persistent directories.
- `INSTALL`/`REMOVE` scripts must use relative paths (absolute paths break
  inside chroot), branch on `$UPDATE`, and must not print user-facing
  messages; use `INSTALL.msg`/`REMOVE.msg` instead, keeping lines under 80
  characters.
- Runtime accounts and groups start with `_`; configure them with
  `system_accounts`, `system_groups`, and the `_homedir`, `_shell`,
  `_descr`, `_groups`, `_pgroup` variables.
- New fonts use `font_dirs` and depend on `font-util`. Most content-based
  triggers (AppStream, desktop db, icon cache, mimedb, schemas, etc.) are
  selected automatically from installed paths; only declare `triggers` for
  what is not automatic. Do not use deprecated `gtk-pixbuf-loaders` or
  `pango-modules`.

## Update workflow

- Update `version` and regenerate `checksum`; `revision` resets to `1` for
  upstream version changes and only increments for template changes.
- `xgensum -i <pkgname>` regenerates checksums (in `xtools`).
- Customize upstream version detection via an `update` file (`site`,
  `pattern`, `ignore`, `version`, `disabled`, etc.) next to the template.
- Inspect files before pushing an update when a SONAME change is possible:
  `./xbps-src show-files <pkgname>`. Resolve new dependencies, patches, or
  build changes from the upstream release notes.

## Validation before finishing

- `xlint srcpkgs/<pkg>/template` (from the repository root). `xlint` and
  `xgensum` come from `xtools`; they are not vendored in this repository.
  Resolve every issue it reports.
- Build for the native architecture, preferably with `-Q` for x86 to run
  tests. Cross-build (`./xbps-src -a armv6l pkg <pkgname>`) when feasible.
- New packages and updates should be runtime tested by installing and running
  the package.
- On SONAME bumps, run `common/scripts/lint-conflicts` and ensure
  `common/shlibs` and dependent revbumps are correct.
- `./xbps-src update-check <pkgname>` should agree with the submitted
  version or the divergence should be intentional.

## Git and contributions

- Work on a descriptive branch, never `master`; keep the fork rebased on
  upstream.
- One commit per package (all its subpackages included). Commit formats:
  - New package: `New package: <pkgname>-<version>`
  - Update: `<pkgname>: update to <version>.`
  - Other template change: `<pkgname>: <reason>`
  - Removal: `<pkgname>: remove package` with the reason in the body
  - Other file: `<filename>: <reason>`
- Each dependent revbump on a SONAME bump is its own commit.
- Do not commit, amend, push, or open pull requests unless explicitly asked.
- If CI is skipped `[ci skip]` is used, expand local native and cross builds
  to glibc/musl, 64-bit and 32-bit, and report results in the pull request.