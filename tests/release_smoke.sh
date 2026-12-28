#!/bin/bash
# Run on the build Mac after tools/release.sh. Requires the fixtures from bench/setup.sh.
# heavy -- tests/release_smoke.sh [path/to/tests/data]
set -euo pipefail
# Set LINUX_IMAGE=fedora:26 to exercise glibc 2.25.
image=${LINUX_IMAGE:-ubuntu:20.04}
data=${1:-.upstream/tests/data}
data=$(cd "$data" && pwd)
cd "$(dirname "$0")/.."
release="$PWD/build/release"
(cd "$release" && shasum -a 256 -c SHA256SUMS.txt)
tested=$(cd "$release" && shasum -a 256 SHA256SUMS.txt)
mkdir -p .local-out
work=$(mktemp -d "$PWD/.local-out/smoke.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 1' INT TERM HUP
cd "$work"
mkdir inputs
cp "$data"/{docx/sources/word_tables.docx,pptx/sources/powerpoint_comments.pptx,xlsx/sources/xlsx_01.xlsx,html/sources/formatting.html,csv/sources/csv-comma.csv} inputs/

# Exercise the renderer protocol without installing PDFium. Check the helper's stdin
# and the resulting embedded bitmap, since a failed helper leaves just a placeholder.
cp "$data/latex/sources/1706.03762/vis/attending_to_head2_new.pdf" inputs/figure.pdf
cp "$data/html/sources/example_image_01.png" inputs/figure.png
cat > inputs/paper.tex <<'TEX'
\documentclass{article}
\begin{document}
\includegraphics{figure.pdf}
\end{document}
TEX
cat > renderer <<'HELPER'
#!/bin/sh
cd "$(dirname "$0")/inputs"
cmp figure.pdf - && cat figure.png
HELPER
chmod +x renderer
for target in macos-arm64 linux-arm64 linux-x86_64; do
    mkdir "$target"
    tar -xzf "$release/bloodling-0.1.0-beta.1-$target.tar.gz" -C "$target"
    exe="./$target/bloodling"
    args=(inputs --to md --to json --to html --to text --output "$target/out")
    if [[ $target == macos-arm64 ]]; then
        sw_vers
        test "$("$exe" --version)" = "bloodling 0.1.0-beta.1"
        DOCLING_PDF_RENDERER="$PWD/renderer" "$exe" "${args[@]}"
        grep -q 'data:image/png;base64,' "$target/out/paper.md"
        test "$(find "$target/out" -type f | wc -l)" -eq 24
    else
        arch=arm64
        if [[ $target == linux-x86_64 ]]; then arch=amd64; fi
        docker run --rm --platform "linux/$arch" --memory 2g --cpus 2 --network none \
            --label blood-rewrite=bloodling -v "$PWD:/work" -w /work \
            -e DOCLING_PDF_RENDERER=/work/renderer "$image" sh -ec '
                getconf GNU_LIBC_VERSION
                test "$("$1" --version)" = "bloodling 0.1.0-beta.1"
                exec "$@"
            ' sh "$exe" "${args[@]}"
        diff -qr macos-arm64/out "$target/out"
        echo "$target on $image matches macOS"
    fi
done
# tools/release.sh --upload asks for this.
(cd "$release" && shasum -a 256 -c SHA256SUMS.txt)
echo "$tested" > "$release/TESTED.txt"
