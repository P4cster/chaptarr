# Static license inputs

GPL-3.0.txt and LGPL-3.0.txt retain the exact original bytes from:

- https://www.gnu.org/licenses/gpl-3.0.txt
- https://www.gnu.org/licenses/lgpl-3.0.txt

Their SHA256 values remain locked under those provenance URLs in
../source-lock.json. phar_sources.py verifies these local inputs before copying
them to the existing PHAR source-bundle paths; missing or changed text fails
closed without a network fallback. Original copyright and vendor notices remain
unchanged. Dockerfile.build copies this directory with the existing recursive
COPY build-tools/fork-release/ ./ instruction in the corresponding-source stage.
