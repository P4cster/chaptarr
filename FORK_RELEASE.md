# P4cster German-library test fork — release notes and reproduction

Modified September 2026. This is an experimental GPL-3.0-only fork of Chaptarr,
not an upstream release or an endorsed distribution. Existing Chaptarr, Readarr
and Servarr attribution, copyright notices, LICENSE and warranty disclaimer are
preserved. Fork changes, regression tests, release automation and this document
were developed with AI assistance. Prior feature review and native testing do
not constitute human approval of this packaging or a production deployment.
Independent review, exact-image CI evidence and human personal testing are gates.

## What changed, and what did not

German-language libraries can have correctly matched German editions but missing
work/edition descriptions. When both are missing, the optional existing Hardcover
integration requests a description by exact canonical work ID. That description
can be English. Existing nonempty descriptions, including German text, are
preserved. No translation, German original-blurb retrieval, matching expansion or
new cover-search feature is provided.

Newznab/Torznab book searches route only selected native categories using bounded
advertised semantics or explicit opt-in manual audiobook/ebook ranges. Invalid or
ambiguous ranges fail closed. RSS and author searches retain all-selected behavior.
Broad categories still require normal release matching.

Production feature source is unchanged from the reviewed combined candidate.
Release history starts at upstream fb1a55b2424206c1479f13b6a801a70ed2c14184,
with the combined changes applied without the original captured-fixture commits.
Both new fixtures are authored synthetic data. Numeric provider-shaped IDs are
regression identifiers, not proof of real catalog records or live provider calls.
No captured descriptions, author biographies, covers, personal data, private logs
or app databases are intentionally included in this fork's added material.

## Source and GPL access

The source of every image is the full commit in its OCI revision label:
https://github.com/P4cster/chaptarr/tree/COMMIT
The image embeds that exact tracked application source, including build/install
scripts and dependency manifests, as /usr/share/chaptarr/source/source.tar.gz,
and revision.txt alongside it. LICENSE, COPYRIGHT.md and this notice are in
/usr/share/doc/chaptarr. The archive can be extracted from a stopped container;
no application startup or credential is needed. Network source archive:
https://github.com/P4cster/chaptarr/archive/COMMIT.tar.gz
Replace COMMIT with the full revision label, not a moving branch. Keep the commit
and version tag public for as long as the image is distributed. Link the source
URL next to the image on the public GHCR package page. No Discord membership,
account request or private source offer is required for fork application source.

Bundled dependencies retain their own licenses, not a blanket GPL relicensing.
The digest-pinned runtime is Ubuntu 24.04 (not Debian). mp4v2 2.1.1 is now built
from checksum-pinned source against Ubuntu rather than copied from the old
Alpine binary image. Exact Ubuntu source packages, original managed/frontend
notices, TagLib/IPAddressRange source and editable PHAR vendor source/repacking
are collected into the image's source tree. See [BUNDLED_SOURCE.md](BUNDLED_SOURCE.md)
for the current inventory, source extraction/rebuild/retention instructions and
historical provenance. The manifest binds retained files to exact package and
runtime bytes; short-lived Actions artifacts are not the source delivery method.

Binary export/upload/publication remains fail-closed. The redundant
FluentMigrator.Runner umbrella reference has been removed; existing explicit
SQLite/Postgres providers remain 7.2.0 and supply Runner.Core transitively.
Fresh publish excludes IBM/Db2 and the other unused provider closures. Exact
Servarr22 Mono.Posix provenance, source archives/patches and complete original
notices are now retained and hash-verified; see BUNDLED_SOURCE.md for the basis
and finite exact-image checks. Package-specific blockers are resolved, not waived.
The final image still requires nonpublishing Actions and independent review;
native evidence does not replace those gates or constitute legal certainty.

## Reproducible release flow

Only .github/workflows/fork-release.yml is active in this branch. Inherited build,
release and DockerHub publishing workflows are removed. Nothing runs on branch
push, PR, schedule or a generic upstream tag. The explicit workflow_dispatch
requires the full expected SHA, an immutable fork version, and publish=false by
default. Publishing additionally requires an existing version tag at that exact
SHA, repository variable FORK_PUBLICATION_APPROVED=true and environment
fork-release. Configure that environment with a human required reviewer and
prevent self-review before enabling its publication gate. The workflow never
creates Git tags, GitHub releases or PRs and uses no personal access token.

The only image destination is ghcr.io/p4cster/chaptarr. Tags are
fork-v0.9.958-german.N and sha-FULL_COMMIT, never latest/main/develop. Registry
lookup failures block publication; existing tags are never overwritten by this
workflow. GHCR tags themselves are mutable to other authorized clients, so use
the resulting sha256 digest and prohibit manual tag reuse. The two tag pushes
are not transactional: if the second fails, inspect the first digest and resolve
manually rather than rerunning with overwrite permission.

Build/test has contents:read. A separate, gated publication job has packages:write
and uses only its built-in GITHUB_TOKEN for GHCR. Checkout credentials are not
persisted. Actions and image bases are pinned by SHA/digest; source checkout uses
github.sha with an independent expected-SHA guard. Linux/amd64 only; standard
ubuntu-24.04 GitHub-hosted runner, no larger/self-hosted runner or remote builder.
No remote cache is configured; tested-image transfer retention is one day and
small evidence retention seven days. Parent must review artifact/package storage
usage/budget even though standard-runner minutes for public repositories are free.

The full backend solution, full Core tests, TypeScript, webpack and a complete
baseline-aware ESLint comparison run. NU1902 for Microsoft.Build.Tasks.Git 8.0.0
(GHSA-23fw-v26w-5fgq) remains unresolved and visible. Only those build/restore
commands use WarningsNotAsErrors=NU1902; NuGetAudit is NOT disabled. Other warnings
retain repository policy. Baseline lint is not clean; equality is checked across
complete diagnostic records under the same toolchain, not just matching counts.
This is not a vulnerability waiver or a mass-lint repair.

Dockerfile.build builds the real frontend/backend once and loads the result.
The exact image ID is tested with the normal entrypoint and disposable config,
network=none, no published ports, no media/downloader/indexer access. A separate
Playwright test container shares only its network namespace and disposable test
config. Browser interaction checks both indexer dialogs, invalid/reversed/overlap
feedback, toggles and save/reopen. The app is stopped cleanly, SQLite is checked,
then the same container is restarted and checked again. Synthetic V5 metadata is
looked up, added, explicitly edition-pinned, refreshed twice and checked after
restart; this is not a fresh authenticated Hardcover integration test. It creates
no media files. Test data/config/DB/logs are not uploaded. Network access during
build/dependency acquisition is distinct from isolated runtime smoke execution.

The image is saved only after smoke passes. Publication downloads and verifies
the tar checksum, source/version labels and image ID, then loads and pushes that
same artifact without rebuilding. Each remote manifest config digest must equal
the tested ID; both tags must resolve to one digest. Pull-by-digest and label/ID
readback are required. A source archive check is part of the smoke. Docker/CI
execution was not performed locally; native checks are not container evidence.

Pinned base images do not make this bit-for-bit reproducible: apt package
repositories and NuGet resolution remain inherited moving inputs. Retain the
exact built image digest and package inventory. No claim of reproducible binary
hashes, supply-chain attestation or vulnerability-free dependencies is made.

## Parent-owned publication checklist (not executed by Builder)

GitHub requires a workflow_dispatch workflow to be on the repository's default
branch. The fork initially defaults to develop. While Actions remain disabled:

1. Review the sanitized branch and its full reachable history. Never push --all,
   --mirror, or --tags; private original feature/integration refs are not release
   inputs. Confirm production equivalence, secret/privacy/license checks and this
   workflow's write boundaries. Record independent review in the private project.
2. Push ONLY release/german-library-sanitized to P4cster/chaptarr, with an explicit
   source:destination refspec and push.followTags=false. Verify the remote SHA.
3. Change ONLY the own fork's default branch to release/german-library-sanitized;
   read it back. This does not require or authorize an upstream PR. Retain develop
   as upstream history, but never dispatch its inherited Release workflow. Parent
   should disable those inherited workflow IDs repository-wide before enabling
   Actions, since deleting YAML here does not delete YAML on other branches.
4. Review GitHub usage/storage policy and runner selection. Enable Actions only
   after that review; configure the protected fork-release environment. Leave
   FORK_PUBLICATION_APPROVED unset/false. Dispatch with publish=false, version
   fork-v0.9.958-german.1 and the exact full SHA. Inspect all tests and smoke evidence.
5. Review exact-image dependency/license/source inventory. Keep the reviewed SHA
   fixed, create/push ONLY its exact version tag after approval. Set the publication
   variable only when all gates are satisfied. Dispatch publish=true on the same
   branch/SHA. This builds/tests once for that run, then publishes that run's exact
   tested artifact; it does not silently reuse a previous run's artifact.
6. Independently read back run conclusion, source/tag refs, both manifest digests,
   package visibility and source links. First GHCR publication may be private;
   making it public is a separate parent-owned service write requiring approval.
   Test by digest personally in an isolated environment before any production Go.
   No upstream PR (even draft) or production deployment is authorized by this flow.

Reference documentation:
https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow
https://docs.github.com/en/billing/concepts/product-billing/github-actions

Local validation: python3 -m unittest discover -s build-tools/fork-release -p 'test_*.py'
Workflow lint: actionlint .github/workflows/fork-release.yml

Native regression (not a replacement for the container gate): build the backend
and frontend above, copy _output/UI into _output/net10.0/UI, provide a local
loopback-only connect guard and installed Playwright/Chromium, and run twice with
different new output directories:

    python3 build-tools/fork-release/native_smoke.py --runtime /ABS/runtime --guard /ABS/loopback-only.so --output /ABS/new-evidence

Set HOME/TMPDIR/tool caches and PLAYWRIGHT_BROWSERS_PATH on the artifact volume;
make dotnet/Node available and set NODE_PATH to the installed Playwright directory
parent when it is not under this checkout's node_modules. Never use production
config or keys. The native launcher and container launcher share write_config:
a fresh random key is provisioned in a mode-0600 disposable config before startup,
never printed, then removed with disposable data. This avoids racing the product's
lazy default-key generation. API readiness validates the configured port and exact
appData identity; missing/wrong keys must still return 401. It does not accept /ping
as readiness or bypass API authentication. The native runner also checks key
stability, process ownership/liveness, both clean exits, closed port and unchanged
runtime hashes. Its loopback guard is a process-level precaution, not an OS sandbox.
Native application tests do not exercise Docker build, GHCR authentication,
registry immutability checks or the standard runner. Those remain real CI gates.
