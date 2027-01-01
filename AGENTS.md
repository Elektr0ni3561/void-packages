# Agent guide for void-packages

This fork adds application packages and a signed x86_64 glibc repository on
GitHub Releases to the Void Linux XBPS source package collection. Each
source package is a Bash script called `template` placed in
`srcpkgs/<pkgname>/`, plus optional support files: `patches/`, `files/`,
`update`, `INSTALL`, `REMOVE`, and `*.INSTALL`/`*.REMOVE` scripts for
subpackages.

- `README.md` documents `xbps-src` usage, build targets, and repository
  layout.
- `Manual.md` is the authoritative reference for template variables,
  functions, phases, subpackages, triggers, and service/account conventions.
- `CONTRIBUTING.md` defines the upstream contribution process and testing
  requirements. Use the fork rules below for local development.

When the documentation and the code disagree, trust the code and `xbps-src`.
Check `XBPS_VERSION_REQ` in `xbps-src` when updating the minimum XBPS
version in `README.md`.

## Git workflow and AI agent rules

- Write documentation in English. Create documentation in another language
  only on explicit request. Use English for commit messages, code comments,
  workflow names and CI output. Reply in the user's language.
- Inspect the working tree and preserve unrelated changes. Work on a
  descriptive branch. Use `master` for integration.
- Each application has a permanent `packages/<pkgname>` branch. Check local
  and remote branches first. Track the existing branch when available; create
  it from current `master` for a new application. Return to this branch for
  every fix, update or removal. Merge `master` into it when needed.
- Integrate application branches with `git merge --no-ff`, directly into
  `master` or through a shared integration branch. Preserve ancestry. Keep
  the application branch locally and on GitHub after merging, including
  after removal. Never squash these merges or automatically delete branches.
- Use task branches such as `ci/optimize-void-repo` or `docs/update-agents`
  for infrastructure and documentation. Check `.github/xbps/packages.txt`
  whenever adding, renaming or removing an application.
  Update the application table in `README.md` in the same change.
- Create local commits without asking, one per completed logical task.
  Keep changes to different packages separate. Avoid empty, incidental and
  unrelated commits. Follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
  for all new fork commits, including merges. Use `type(scope): description`,
  e.g. `fix(happ-bin): ship upstream terms`, `ci(xbps): cache downloads`,
  `feat(deckcraft): merge application branch`. Explain removals in the body.
- Push only with permission or when the user explicitly designates the
  current task as automatic. An explicit prohibition always overrides
  automatic mode until lifted. A local commit grants no push permission.
  Require separate authorization to force-push, rewrite published history,
  delete branches, open pull requests or manually publish a repository.

## Local development

Run all `xbps-src` commands from the repository root. Useful targets and
flags:

- `./xbps-src pkg <pkgname>` builds a package and its dependencies.
- `./xbps-src -Q pkg <pkgname>` enables checks for the target package.
- `./xbps-src -K pkg <pkgname>` enables longer checks and checks for built
  dependencies. Templates can disable checks with a documented reason.
- `./xbps-src -a armv6l pkg <pkgname>` cross-builds (recommended initial
  cross target).
- `./xbps-src update-check <pkgname>` checks for newer upstream versions.
- `./xbps-src show-options <pkgname>`, `./xbps-src show-files <pkgname>`.
- `./xbps-src clean`, `./xbps-src zap`, `./xbps-src binary-bootstrap`.

A `masterdir-<arch>` is created and bootstrapped automatically on first
build. Do not run `./xbps-src bootstrap` just to build packages; the source
bootstrap is slow and intended only for bootstrapping new systems. `xbps-src`
refuses to run as root. `hostdir/binpkgs` is the local binary repository
on `master`. Other named branches use `hostdir/binpkgs/<branch>` by
default; `-r <repo>` overrides this. Use separate masterdirs for concurrent
builds. `zap` destroys the build environment.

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
- For downloaded sources, `distfiles` (full URLs, `>filename` overrides the
  saved name) and `checksum` (SHA-256 digests in the same order).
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
or `--prefix=/usr` as appropriate. Prefer the standard fetch and extraction
hooks. For nonstandard archives use `skip_extraction`, `build_style=fetch`
with `post_extract()`, or a custom `do_extract()` as appropriate. Keep
checksums for downloaded inputs. See `common/build-style/fetch.sh`.

Available styles live in `common/build-style/` (for example, `cargo`,
`cmake`, `configure`, `fetch`, `gnu-configure`, `gnu-makefile`, `go`, `meson`,
`python3-module`, `python3-pep517`, `qmake`, `zig-build`). The templates'
`hostmakedepends` must cover tools missing from the style's automatic
dependencies and the base build environment.

Build options: declare with `build_options`, `build_options_default`, and
`desc_option_<option>`; use the `vopt_*` helpers to wire options into
`configure_args` and dependencies. Per-package options in `etc/conf` replace
dashes in package names with underscores.

## Naming and subpackages

- Programs: upstream package name, keeping upstream capitalization.
- Libraries: the package is split into `<name>` and `<name>-devel`; a library
  subpackage of an application is prefixed with `lib`.
- Language modules: `<language>-<name>`; language bindings: `<name>-<language>`.
- Define each subpackage in a `foo_package()` function in the main
  template. Create `srcpkgs/foo` as a symlink to the main package directory.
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

- Update `version` and regenerate `checksum`; reset `revision` to `1` for
  upstream version changes. Increment it for changes to package contents or
  runtime metadata at the same version, including patches and files.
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
- Use GitHub Actions for package builds. Locally, run static checks and
  workflow helper tests by default. Merging existing application branches
  or changing the CI package list does not require local compilation.
- Only run local package builds, cross-builds or installation tests when
  explicitly requested. If pushes are prohibited, report pending CI checks
  and leave them for the next authorized run.
- When a developer has already tested a local binary, use `xbps-upload`
  with their authorization. Never compile a package just to populate CI
  caches. Uploading binaries and deleting release assets require permission.
- On SONAME bumps, run `common/scripts/lint-conflicts` and ensure
  `common/shlibs` and dependent revbumps are correct.
- `./xbps-src update-check <pkgname>` should agree with the submitted
  version or the divergence should be intentional.

## GitHub Actions

The fork's `.github/workflows/void-repo.yml` publishes the binary repository.
Keep upstream workflows separate:

- `build.yaml` lints and builds changes under `srcpkgs/` for pull requests
  and pushes to `ci-**` branches. `ci/name` does not match `ci-**`.
- `container.yaml` maintains upstream glibc and musl buildroot images on
  a monthly schedule, manual runs and changes to `common/container/`.
- `cycles.yaml` checks dependency cycles daily or on dispatch.
- `stale.yaml` manages inactive issues and pull requests daily or on dispatch.

### Package selection and triggers

`master` must be the default branch. Pushes touching `srcpkgs/`, `common/`,
`etc/`, `xbps-src`, `.github/xbps/` or the repository workflow trigger a
publishing run. A monthly rebuild runs at 03:17 UTC on the first day.
Only the default branch runs the jobs. New runs supersede older runs in the
same concurrency group; manual test runs have their own group.

Use **Actions → Void binary repository → Run workflow** on `master`:

- The default manual run builds and validates the whole list without signing.
- `package` forces one listed application to rebuild. With `publish` off,
  only that package runs. With `publish` on, the other packages are restored
  or built so publication always contains the complete list.
- `force_rebuild` bypasses package, download and Docker layer reuse for the
  selected build jobs. The resulting binaries can be reused by later runs.
- `publish` authorizes signing and deployment for that manual run. A push
  to the watched paths on `master` can also publish automatically.

List one independent main package directory per line in
`.github/xbps/packages.txt`. Blank lines and `#` comments are allowed.
Use literal `pkgname`, `version` and `revision` fields. The workflow exports
only the matching main `.x86_64.xbps` from the regular or nonfree repository.
Debug files, incidental dependencies, subpackages and old versions are
excluded. Extend selection, dependency ordering and artifact validation
before adding packages that require other local outputs. Review redistribution
terms for every package; restricted builds are disabled by default.

### Importing tested local packages

Use Python 3.11+, GNU tar with zstd, Git and OpenSSH with `ssh-keygen -Y`.
For GitHub API access use `gh auth login` or supply `GH_TOKEN` through a
secret manager (fine-grained token for this fork with Contents: write).
The utility derives the GitHub repository from `origin`; check it before
uploading. `GITHUB_REPOSITORY=OWNER/REPO` overrides that selection.

1. On a trusted infrastructure branch, run `./xbps-upload --init-key`
   once. Choose a passphrase. Keep `~/.config/xbps-upload/ed25519`
   private and backed up. `XBPS_UPLOAD_KEY` can select an alternate path
   outside the checkout. Use a dedicated key separate from SSH login and
   XBPS repository signing keys.
2. Verify the public fingerprint with `ssh-keygen -lf
   ~/.config/xbps-upload/ed25519.pub`. Review and commit the public entry
   in `.github/xbps/allowed_signers`. Protect changes to this file: every
   listed signer can supply binaries that the repository will sign.
   Merge the entry into `master` before or alongside the first import.
   Remove a compromised signer immediately and force a trusted rebuild.
3. Sync the application branch with `master` to obtain the helper and
   current build inputs. After testing, commit the package files and run
   `./xbps-upload --dry-run vectorcraft` followed by
   `./xbps-upload vectorcraft` before switching branches or merging.
   Uploading alone does not push, dispatch the workflow or publish a site.
4. Merge normally. For a manual import leave `package` blank and
   `force_rebuild` off. Both a selected package and a forced rebuild bypass
   imports for the affected jobs. The monthly rebuild bypasses all imports.

Multiple names are accepted. `--all` skips missing, ambiguous or stale
packages. `--directory PATH` narrows the recursive search from
`hostdir/binpkgs` to one repository. `--list` lists draft assets;
`--delete NAME` removes all uploads for that application. The explicit
`--build NAME` mode runs `xlint` and `xbps-src -Q -G -f -r upload pkg`
before uploading. Prefer the normal upload command for existing binaries.

The signer attests that the exact binary was built from the committed
inputs with compatible x86_64 glibc settings. XBPS metadata and file times
alone cannot prove this. A checkout can make source files appear newer
than a valid binary. Check the original build directory before proceeding.
Review local `etc/conf`, custom flags and the toolchain: local overrides
and remote mirror state are outside the Git fingerprint.

`imports` reads the `local-builds` draft with a dedicated write-capable
job. It verifies the SSH signature, repository, age, package Git tree,
shared inputs, version, revision, architecture, size, SHA-256 and embedded
XBPS properties. The source commit is recorded for auditing; a merge can
change its ID without changing the package. Until a signer is enrolled,
or if an upload fails verification, CI uses the normal cache/build path.
The read-only matrix prefers verified uploads, then binary cache hits,
then builds. Imported binaries enter the same cache as server builds.
The job summary reports `local`, `cached` or `built`.

Keep the draft unpublished. After successful deployment, `cleanup` removes
only the imported asset IDs, preserving newer uploads. Failed or test-only
runs leave assets available for retry. A daily cleanup at 02:47 UTC removes
uploads at least 14 days old without building or publishing packages.

### Build environment and caches

`prepare` tests `.github/xbps/repository.py` and generates a matrix from
the checked-out commit. `build` runs up to three jobs in parallel on separate
Ubuntu runners. Each binary cache miss uses Buildx and `.github/xbps/Dockerfile`
to prepare a Void glibc image. `builder` uses the runner UID, the `xbuilder`
group and setuid `xbps-uchroot`. `.github/xbps/build.sh` uses `etc/conf.ci`
and `-r actions` for a fresh binary bootstrap and package build.

- Binary cache keys include architecture, UTC month, application name,
  its complete Git tree, shared build inputs and potential dependencies
  outside the list. A change to another listed application alone leaves
  independent applications reusable. A run-specific suffix lets forced
  rebuilds supersede immutable entries. Publication-only changes do not
  invalidate builds. During migration, `previous_cache()` can reuse the
  exact prefixes from run `52999390711` while its commit is in the shallow
  history and package sources, build scripts and base image are unchanged.
- Docker layers use BuildKit's `gha` backend and a monthly refresh argument.
  `VOID_IMAGE` uses a floating tag; pin a reviewed digest when required.
  Remote mirror changes alone do not change a binary key. Force a rebuild
  for urgent toolchain, ABI or security updates.
- `hostdir/sources` is cached per application and template. XBPS downloads
  in `hostdir/repocache-x86_64` and Cargo registry archives, index and Git
  databases in `hostdir/cargo` are shared by build group and month.
  A cache miss or eviction must allow a clean build. Never cache `masterdir`,
  the entire `hostdir/binpkgs`, signing keys or signed repository data.

### Signing and deployment

Publish binary packages, repository indexes and signatures together in
GitHub Releases. Do not use GitHub Pages for XBPS distribution or re-enable
the old site: the complete repository already exceeds the Pages site limit.
Keep the old URL in migration instructions only. Correct release titles and
notes in place, preserving the tag, assets and signing key.

`collect` compares the downloaded artifacts against the manifest. Each
release asset must be smaller than 2 GiB. A separate `sign` runner has no
checkout and receives
`XBPS_PRIVATE_KEY` only from the `xbps-signing` environment. Keep the
dedicated unencrypted RSA PEM key backed up offline. Never print it, include
it in Git, use a personal SSH key or expose it to build jobs. The signing
container receives the key on stdin with networking disabled. It creates
the index, checks for staged data, signs the index and packages, and the job
generates `SHA256SUMS` and checks each `.xbps.sig2` signature file exists.

Protect `master` and restrict `xbps-signing` and the existing deployment
environment `github-pages` to that branch. This environment only controls
deployment permissions. Keep its protection rules when disabling the Pages
site. Use trusted templates on disposable runners:
the build container requires `SYS_ADMIN` and relaxed seccomp/AppArmor profiles.

`deploy` uses `contents: write` to create a draft named by tag
`xbps-<run-id>-<attempt>` containing the entire signed repository. It checks
the uploaded names and sizes and rechecks the branch head before marking
the release latest. Failed or superseded runs can leave unpublished drafts.
Keep `local-builds` private and reserve the latest release for XBPS. Previous
releases remain available by tag.

### Validation and troubleshooting

- Run `python3 .github/xbps/test_repository.py`,
  `python3 .github/xbps/test_local_builds.py`, `shellcheck xbps-upload`, `actionlint
  .github/workflows/void-repo.yml`, `hadolint .github/xbps/Dockerfile`,
  `bash -n .github/xbps/build.sh` and `shellcheck .github/xbps/build.sh`.
  `python3 .github/xbps/repository.py plan` reads Git objects from `HEAD`;
  validate committed inputs before relying on its cache keys.
- Inspect the job summary for versions, sizes, cache reuse and timings.
  Check UID, group, setuid permissions and container capabilities on
  bootstrap errors. Use a manual clean build to investigate stale caches.
- Verify the signing fingerprint from the signing job through a trusted
  channel before accepting it during `xbps-install -S`. Configure clients
  with `repository=https://github.com/OWNER/FORK/releases/latest/download`
  in an `/etc/xbps.d/` file, replacing the former Pages URL after the first
  successful release. Inspect `xbps-query -L` and
  `xbps-query -R -p repository <pkgname>` for repository precedence.
  Resync the index if a release changed during installation. Never
  bypass signature verification.

## Upstream contributions

For submissions to Void Linux, prepare a separate upstream-facing branch
following `CONTRIBUTING.md`. Keep the fork's permanent branch history intact.

- One commit per package (all its subpackages included). Upstream formats:
  - New package: `New package: <pkgname>-<version>`
  - Update: `<pkgname>: update to <version>.`
  - Other template change: `<pkgname>: <reason>`
  - Removal: `<pkgname>: remove package` with the reason in the body
  - Other file: `<filename>: <reason>`
- Each dependent revbump on a SONAME bump is its own commit.
- For upstream `[ci skip]` submissions, confirm authorization for local
  native and cross-builds covering glibc/musl and 64-bit and 32-bit targets.
  Report results in the pull request.
