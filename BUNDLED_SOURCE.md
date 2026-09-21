# Bundled source delivery — exact-image acceptance pending

## Current packaging (supersedes the historical investigation below)

This bounded slice removes only the redundant FluentMigrator.Runner umbrella
reference; explicit SQLite/Postgres providers stay at 7.2.0, with Runner.Core
7.2.0 supplied transitively. Application feature semantics are unchanged. It does
not approve binary distribution. `publication-blockers.json` is enforced before
image export/upload; source integrity success is not legal clearance. The exact
new Docker image still requires nonpublishing Actions execution and independent
review. Native tests are not container tests.

### Finite delivered materials

Dockerfile.build now builds mp4v2 2.1.1 from revision
f95da887c8579623c3c6df0445ec6efea93f1433, archive SHA256
7a67993a82fbb9b472012f5df2309c7816e7d5ad62a636adcaa83a94317f83a8.
It no longer copies the unproven Alpine/musl/GCC binary set. MPL-1.1 source,
COPYING and the exact build recipe accompany the tools. No mp4v2 source patch.
The resulting tools use Ubuntu native libraries, covered by the runtime inventory.

The source tree at `/usr/share/chaptarr/source/` contains:

- `source.tar.gz`, `revision.txt`: exact tracked GPL application source and build
  scripts, not a working-directory dump. Existing attribution remains unchanged.
- `runtime-packages.txt`, `ffmpeg-build.txt`: exact final Ubuntu binary/source
  names and versions, build flags. Capture occurs BEFORE collector tools install.
- `ubuntu/`: exact `.dsc`, orig/debian tarballs or patches, preserved build rules,
  source identities, URLs, sizes and SHA256 members. A retained historical CI
  inventory has been collected locally; it is not the new final image inventory.
  The collector fails rather than silently substituting a newer source version.
- `runtime-notices.tar.gz`: actual runtime `/usr/share/doc` and common licenses;
  `dotnet/`: actual runtime LICENSE and ThirdPartyNotices. These are image-stage
  outputs, not claimed produced by the local native test.
- `mp4v2/`: preferred source, MPL notice and reproducible build script.
- `phar/`: exact checksum-pinned m4b-tool 0.5.2 PHAR, 821 integrity-checked editable
  PHP entries, source archives for 29 vendors, original notices and GPL/LGPL texts.
  Mp3Info is LGPL-3.0; flac-php's original header says GPL without a version.
  The supplied GPL-3.0 selection relies on the GPL version-selection provision,
  not a claim that its upstream header says GPL-3.0. Main m4b-tool is MIT, not
  every embedded vendor. Generated Composer/Box PHP is retained as actually shipped.
- `application/`: published .deps.json, 74 exact linux-x64 package identities,
  original nuspec and supplied notices, hash-pinned upstream notice supplements
  and documented provenance. IBM/Db2 and the umbrella are no longer included.
  Unknown package sets, versions or changed nupkg bytes fail closed via notice-lock.json.
  Runtime file hashes bind this build's output to the image's actual `/app` bytes.
- TagLibSharp-Lidarr 2.2.0.19 LGPL source revision
  a3fa86cabc7138a9bb00075c37778ffff34492d7: all 216 compiler-document hashes match
  after accounting for original CRLF. IPAddressRange 6.3.0 MPL-2.0 source is also
  pinned and retained. Their package hashes are checked against actual publish.
- `application/npm.json` and `npm-inputs.tar.gz`: actual frontend build-input
  metadata plus editable node_modules/package.json/yarn.lock, including original
  notices; not a claim that every build dependency ships in the minified UI.
- `source-manifest.json`: complete retained-file hashes and exact runtime inventory.
  Verification rejects missing/extra/altered files, symlinks, empty component
  indexes, missing/duplicate package coverage and mismatched publication records.

### Resolved package-specific conditions and verification boundaries

The former chain Core -> Runner -> Runner.Db2 -> Net.IBM.Data.Db2 is no longer
present. Removing only the umbrella reference removes 15 runtime packages:
Runner itself; Runner.Db2/Firebird/Hana/MySql/Oracle/Redshift/Snowflake/SqlServer;
Extensions.MySql/Oracle/Snowflake/SqlServer; FirebirdSql.Data.FirebirdClient;
Net.IBM.Data.Db2. No package was added or upgraded. Extensions.Postgres remains.
Fresh linux-x64 publish contains 220 files including UI, versus 358 before;
138 removed files total 88,397,446 bytes, including clidriver and TestConn tools.
No runtime files were manually deleted. Collectors and image verification reject
unexpected provider packages and stale IBM/Db2/umbrella files. The old IBM
contractual question is not reinterpreted or waived: those bytes are not conveyed
by this narrowed package set. Historical evidence/notices remain in prior history.

Both real migration runners resolve their processors/generators and execute
CREATE TABLE expressions in PreviewOnly mode from published binaries without
NuGet fallback. The probe uses the application's registration/selection pattern
and scans the actual Core migration assembly. SQLite uses SQLiteProcessor;
PostgreSQL uses Postgres15_0Processor. Local full Core and real SQLite
API/browser/two-refresh/restart smoke pass. PostgreSQL SERVER execution is not
claimed: the positive check covers runner setup and SQL generation, not a live
PostgreSQL database. Docker build runs the same binary-reference-only probe.

Exact Mono.Posix.NETStandard/5.20.1.34-servarr22 package SHA256:
`bef59a9514d33e5977bf0ea794fe3f7ee8ee9ef3385215d3d7e1a1dfe9977ea2`.
The Servarr Azure feed's package-version provenance identifies InternalBuild
1577, build number 5.20.1.34-servarr22, repository Servarr/Mono.Posix.NETStandard,
source commit `c8d52015ae1fde4b9924aef4a75267871f999772`. The original API record
is retained as `mono-servarr22-provenance.json` and hash-bound in the source lock.
That commit's azure-pipelines.yml pins Mono 5.20.1.34; get_mono.sh fetches that
tag and applies its archived architecture patch. The tag resolves to upstream
commit `feca91f7eb1b440a6520cf754370b98271339d1a`.

The image source collector retains BOTH complete checksum-pinned archives,
including fork patch, native/managed build recipes and nuspec. It also retains
original global license/patent/author notices and complete Mono.Posix, support
and eglib source subtrees byte-for-byte, not just generic LICENSE/SPDX templates.
This preserves file-level copyrights and permission text, including Jonathan
Pryor and Novell notices absent from the nuspec. Validation checks exact original
file coverage/bytes against the archived upstream source. The fork has no
standalone LICENSE file; none is invented, nor is a blanket license assigned to
its build scripts. Upstream's own mixed-license statement and file-specific
notices are retained without relabeling the entire Mono tree MIT or GPL.
This is documented package provenance/notice closure, not a reproducible binary
build attestation or legal certification.

The two former package-specific entries in publication-blockers.json are now
resolved on those grounds. The fail-closed integrity/publication checks remain;
independent review and the new exact-image CI/source-bundle checks below are
still required before binary publication.

### Finite next checks on the actual image (parent-owned)

1. Review this exact SHA; run standard nonpublishing Actions with `publish=false`,
   no image export/upload. Inspect the build-stage migration probe's concrete
   SQLite/PostgreSQL SQL results and keep NU1902 visible.
2. Build the complete final source stage: capture actual final dpkg inventory,
   FFmpeg flags, runtime-notices.tar.gz and .NET notices BEFORE collector installs.
   Historical local Ubuntu source material is reusable, not proof of this image.
3. Require source-manifest create and smoke verify against the extracted actual
   `/app`: exact 74-package lock, original notice coverage, all additional Mono
   sources/provenance hashes, no IBM/Db2/umbrella artifacts or stale copied tools.
4. Require full Core, media tools and complete actual-image API/Chromium,
   two-refresh/restart/SQLite checks. Native passes do not substitute for these.
5. Extract source without starting the app; compare source.tar.gz/revision.txt to
   the exact commit, check complete notices and practical PHAR/TagLib replacement
   instructions. Confirm source-stage completion fits standard-runner time/disk.
6. Keep binary publication gated until independent review and those exact-image
   results pass; verify durable public source directions adjacent to the eventual
   image offer. No digest, image acceptance or public availability is claimed here.

### Source access, rebuilding and retention

A recipient does not need to run Chaptarr or provide application credentials:

    docker create --name chaptarr-source IMAGE@sha256:DIGEST
    docker cp chaptarr-source:/usr/share/chaptarr/source ./chaptarr-source
    docker rm chaptarr-source

IMAGE/DIGEST mean the actual approved published image, not a value supplied by
this unpublishing build. No current public image/digest is asserted here. Extract
source.tar.gz, read Dockerfile.build and the source collectors; use .dsc members
with dpkg-source -x and the enclosed debian/rules for Ubuntu components. Build
mp4v2 with the enclosed build-mp4v2.sh. Extract editable-phar.tar.gz, edit PHP,
and run `php -d phar.readonly=0 repack-phar.php phar/m4b-tool.phar TREE OUTPUT.phar`; the resulting
PHAR may differ bytewise and is intentionally modifiable. Replace the PHAR in a
user-controlled image. TagLib's separate DLL can similarly be rebuilt/replaced;
application source/build instructions remain available for relinking. Nothing in
this fork's terms restricts debugging modifications permitted by applicable LGPL.

Before publication, put these directions and the immutable application commit
URL next to the GHCR object-code offer. The complete source is co-delivered in
the image, not dependent on seven-day CI artifacts or transient upstream URLs.
Retain the source-bearing image/digest and an independently backed-up copy while
binaries are offered; preserve applicable license-specific retention periods
(including MPL-1.1 modification-source periods if modifications are later made).
Do not remove the source layer to save registry space. A source-only mirror may
be added by the authorized publisher, but no such upload occurred in this slice.

Reproducibility means executable recipes with pinned application/component
identities and fail-closed correspondence, not bit-identical global rebuilds:
apt resolution, toolchains and external availability remain environmental inputs.
Full Ubuntu source capture is a conservative bounded inventory policy; it is not
a claim every permissive package requires source redistribution. Original notices,
GPL/LGPL preferred source and replacement ability, MPL covered-file source, and
IBM-specific contractual conditions must not be conflated.

## Historical investigation at 0c67bef (retained for provenance)

The following describes the previous Dockerfile and is superseded by the current
packaging above. Its original missing-material findings must not be mistaken for
claims that the new exact image has already passed CI.

Read-only investigation of the digest-pinned inputs to Dockerfile.build; no Docker
daemon, container execution, image publication or dependency changes were used.
The fork application source archive is necessary, but does not by itself satisfy
all obligations of the other distributed components. Publication remains blocked
until the concrete items below are closed against the exact tested image.

## Application and distribution method

LICENSE and COPYRIGHT.md remain unchanged. Preserve upstream attribution,
modification notices and GPLv3 terms. The workflow embeds the exact tracked
application source and build/install scripts. Make the same immutable commit and
archive publicly downloadable next to the GHCR image, without a Discord request.
For network distribution, GPLv3 section 6(d) requires equivalent access to
Corresponding Source and clear directions next to the object-code offer. An
upstream homepage or version tag alone is not a complete source delivery system.
Keep that source available for the required distribution period; ensure linked
third-party source remains available or mirror it. GPLv3 sections 1 and 6 describe
Corresponding Source and system-library exclusions; do not treat every separately
bundled executable as an excluded system library.

Reference: https://www.gnu.org/licenses/gpl-3.0.html

## Exact runtime provenance: Ubuntu, not Debian

The pinned ASP.NET index
sha256:6a94333d37514e385650a3c81a55e5350b67253dbe136e9cf17e499c35606a8c
was resolved read-only to linux/amd64. Its checked layer os-release identifies
Ubuntu 24.04.5 LTS (noble); config reports .NET/ASP.NET 10.0.12. The Node build
stage is Debian bookworm, but it is not the runtime base. Earlier generic “Debian
runtime” wording was incorrect.

Dockerfile.build installs ffmpeg, PHP and extensions, wget, gosu and SQLite with
unversioned apt requests. Thus even a pinned base does not identify the eventual
full package set. smoke.py records actual binary/source package names/versions
with dpkg-query and ffmpeg -version, but that inventory does not yet exist for a
built release image here. Native host package versions must not be substituted.

Required closure:

- From the exact loaded image, retain the dpkg inventory, /etc/os-release, apt
  repository/suite provenance, package copyright notices and FFmpeg build flags.
- Resolve each relevant source package at its exact source version using Ubuntu
  archive/security/Launchpad source records, including .dsc, orig tarballs,
  Debian/Ubuntu patches and build rules. Verify checksums and preserve durable
  retrieval alongside the release. Capture sources for inherited base packages
  as well as newly installed packages; account for upgrades during apt install.
- Check actual FFmpeg configuration/license. Do not assume LGPL-only: enabled
  GPL components change requirements; a nonfree build cannot be redistributed
  on the usual GPL/LGPL terms. Include exact FFmpeg and applicable linked-library
  source and notices, not merely ffmpeg.org. Preserve PHP/permissive notices too.
- Review the published .NET and NuGet/npm third-party notice/source inventory
  for the actual output. No blanket GPL label re-licenses those components.

This is feasible using package source archives, but is not complete before the
exact build. No full corresponding-source bundle has been produced by this slice.
References: https://launchpad.net/ubuntu/+source/ffmpeg,
https://ffmpeg.org/legal.html,
https://github.com/dotnet/dotnet-docker/blob/main/README.aspnet.md

## mp4v2 and copied Alpine libraries

Pinned sandreas/mp4v2:2.1.1 input:
sha256:c186cccc63b69a428be6a60359c29aff84bfacbd8597a4237038c7ccd7628a2d.
Read-only manifest/config/layer inspection identifies Alpine 3.14 ancestry;
BuildKit metadata names alpine:3.14 at
sha256:1ab24b3b99320975cca71716a7475a65d263d0b6b604d9d14ce08f7a3f67595c.
The image has no application source revision label. Docker Hub's repository
metadata supplies no source field. Its build history shows binary COPY steps,
not the compiling stage's exact source hash.

A matching public recipe was found at:
https://github.com/sandreas/dockerhub-builds/blob/c94417a0da42291ff0ff9a991729d678cb79e312/mp4v2/2.1.1/Dockerfile
It downloads enzo1982/mp4v2 v2.1.1 without a source checksum, then autoreconf,
configure, make and install. This supports source feasibility but is not proof
that these exact binaries were built from those exact unmodified bytes.
https://github.com/enzo1982/mp4v2/tree/v2.1.1 provides the candidate source;
COPYING is MPL-1.1. MPL 1.1 sections 3.2/3.6 require the applicable source
availability and executable-distribution notice; section 3.2 specifies the
source-availability period. Preserve the MPL text and contributor notices.
Dockerfile.build copies binaries/libraries only, not these mp4v2 notices/source.
Resolve the binary/source provenance gap and add the required source access and
notices before distribution; do not call the bare generic COPYRIGHT link enough.

The copied runtime dependencies are also outside Ubuntu's dpkg inventory:

- musl 1.2.2-r3, MIT; Alpine aports revision
  1e9cba35059e3bb4635f12ee7e10dfe687df31ad (main/musl/APKBUILD).
- libgcc and libstdc++ 10.3.1_git20210424-r2; Alpine aports revision
  9a63416183087f223b7c63eb6319e9d3481816c0 (main/gcc/APKBUILD).
  Actual paths include libgcc_s.so.1 and libstdc++.so.6.0.28.

Both immutable APKBUILD URLs were retrieved successfully from
https://github.com/alpinelinux/aports . They provide source/patch checksums and
build recipes. Preserve musl's notice. For GCC runtime libraries, retain exact
source/patch/build access and GPL/runtime-exception notices as applicable. The GCC
Runtime Library Exception permits eligible linking; it is not a blanket waiver
for redistributing the library itself. The APK license field is coarse and does
not replace inspection of the individual copied libraries' license/exception.
The current COPY instructions omit Alpine package documentation. No unnecessary
Alpine BusyBox/apk executable is copied by this recipe; do not inflate the final
inventory with every package in the intermediate stage.
Reference: https://www.gnu.org/licenses/gcc-exception-3.1.html

## m4b-tool PHAR: exact bytes inspected without executing PHP

v0.5.2 artifact SHA256:
a3ea9b81a4e8ce10ecc85c1fc712c982ba2622f2ed0318fb558dadfad4a590fa.
Its checksum was verified and its PHAR manifest parsed as data (821 files).
The embedded composer installed metadata names application revision
d0baca0b2e4f902920c07f380f0865acd8837fd5. The main MIT LICENSE is present.
However, “m4b-tool is MIT” does not describe all bundled vendor code:

- Packaged wapmorgan/mp3info 0.1.0 at
  f4e3b0d606732f667729c116e1baa4f845a65f9d is LGPL-3.0 in the tag's lockfile;
  its source LICENSE was retrieved. It needs LGPL/GPL notices and the applicable
  source/modification/recombination route, including preferred source/build
  instructions. Do not assume a compressed PHAR alone proves compliance.
- Other packaged vendors include MIT libraries and BSD-3-Clause Twig; their
  notice requirements still apply. bluemoehre/flac-php v1.0.2 has no license
  field in the lockfile and needs source-level license clarification.
- The archive's license-named files are only top-level LICENSE,
  vendor/composer/LICENSE, .box/vendor/composer/LICENSE and
  .box/vendor/composer/semver/LICENSE. This proves missing separate vendor
  license files, not that every source header lacks a notice. The release must
  inventory retained headers and supply any missing complete required notices.
  The public box.json's PHP-only vendor finder explains the omission risk.

Exact tag source, composer.lock and box.json were retrieved successfully:
https://github.com/sandreas/m4b-tool/tree/v0.5.2
https://github.com/wapmorgan/Mp3Info/tree/f4e3b0d606732f667729c116e1baa4f845a65f9d
https://github.com/bluemoehre/flac-php/tree/0194a5090124983d5dd8e72440d04955da0abc42

Feasibility is substantially better than an unknown binary: preferred PHP source,
lockfile revisions and the build recipe are available. Remaining work is exact
vendor/reference reconciliation, complete notices and a usable LGPL modification
and repackaging route. No dependency replacement/upgrade or new PHAR build was
attempted in this bounded packaging recovery.

## Release decision

Local harness readiness is separate from redistribution readiness. Leave
FORK_PUBLICATION_APPROVED unset/false. Parent review must close the exact-image
execution and concrete source/notice/provenance items above before permitting
publication. A general legal signoff, upstream's own distribution, or a green
native smoke cannot substitute for those deliverables.
