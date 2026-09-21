# Bundled-source publication blockers (not a compliance certification)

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
