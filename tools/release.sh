#!/bin/bash
# On Apple silicon with Blood 0.0.25 and the arm64 blood-dev:0.0.25 image:
# heavy --timeout 20 -- tools/release.sh
# Then test the files with tests/release_smoke.sh, push the commit, and run tools/release.sh --upload to create a draft.
# The build and the smoke test write down the commit, and the upload checks both and what GitHub has.
set -euo pipefail
cd "$(dirname "$0")/.."
version=0.1.0-beta.2
out="$PWD/build/release"
targets=(macos-arm64 linux-arm64 linux-x86_64)
archives=()
for target in "${targets[@]}"; do archives+=("bloodling-$version-$target.tar.gz"); done
if [[ $# == 1 && ${1:-} == --upload ]]; then
    # Upload the exact archives tested by release_smoke.sh. No rebuild here.
    commit=$(git rev-parse HEAD)
    cd "$out"
    shasum -a 256 "${archives[@]}" | diff - SHA256SUMS.txt
    built=$(cat COMMIT.txt)
    # Commits after the build may only change files that are not part of the archives.
    if ! git diff --quiet "$built" "$commit" -- :/src :/package.blood :/package.lock :/LICENSE :/NOTICE.md :/docs/licenses :/tools/release.sh; then
        echo "The archives were built from $built, and the sources have changed since. Build and test them again." >&2
        exit 1
    fi
    if ! shasum -a 256 SHA256SUMS.txt | diff -q - TESTED.txt >/dev/null; then
        echo "tests/release_smoke.sh has not passed for these archives." >&2
        exit 1
    fi
    if [[ $(gh api "repos/{owner}/{repo}/commits/$commit" --jq .sha) != "$commit" ]]; then
        echo "Push $commit first." >&2
        exit 1
    fi
    gh release create "v$version" --draft --prerelease --target "$commit" \
        --title "Bloodling $version" --notes-file ../../CHANGELOG.md \
        "${archives[@]}" SHA256SUMS.txt
    exit
elif [[ $# != 0 ]]; then
    echo "usage: tools/release.sh [--upload]" >&2
    exit 2
fi

if [[ -n $(git status --porcelain -- src package.blood package.lock LICENSE NOTICE.md docs/licenses tools/release.sh) ]]; then
    echo "Commit the changes first, so that the archives belong to a commit." >&2
    exit 1
fi
commit=$(git rev-parse HEAD)
mkdir -p "$out"
stage=$(mktemp -d "$out/.build.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
trap 'exit 1' INT TERM HUP

blood pkg fetch
MACOSX_DEPLOYMENT_TARGET=15.0 blood build docling.cli.main --release --target macos-arm64 -o "$stage/macos-arm64"
strip "$stage/macos-arm64"
codesign --force --sign - "$stage/macos-arm64"
codesign --verify "$stage/macos-arm64"
otool -l "$stage/macos-arm64" | grep -A5 LC_BUILD_VERSION

# Cross-compile both Linux executables on arm64. The Mac lacks the ELF linker and target CRTs.
docker run --rm --platform linux/arm64 --label blood-rewrite=bloodling --memory 6g --cpus 2 \
    -v "$PWD:/project:ro" -v "$stage:/out" -i blood-dev:0.0.25 bash -seu <<'LINUX'
cp -R /project/{src,package.blood,package.lock} .
blood pkg fetch
# Use Ubuntu 20.04 headers and libraries to avoid a dependency on the build host's glibc.
dpkg --add-architecture amd64
cat >/etc/apt/sources.list.d/ubuntu.sources <<'APT'
Types: deb
Architectures: arm64
URIs: https://ports.ubuntu.com/ubuntu-ports/
Suites: noble noble-updates focal
Components: main

Types: deb
Architectures: amd64
URIs: https://archive.ubuntu.com/ubuntu/
Suites: focal
Components: main
APT
apt-get update -o Acquire::Languages=none
apt-get install -y --no-install-recommends binutils-x86-64-linux-gnu
# Native arm64 builds otherwise inherit the new loader's packed relocations.
export BLOOD_NO_RELR=1
# Blood builds for processors with AVX2 or dot products unless told otherwise. A Raspberry Pi 4 has neither.
export BLOOD_CPU=generic
build_linux() {
    arch=$1
    triple=$2-unknown-linux-gnu
    sysroot=/tmp/$arch
    mkdir -p "$sysroot"
    (
        cd "$sysroot"
        apt-get download libc6:$arch/focal libc6-dev:$arch/focal libgcc-9-dev:$arch/focal libgcc-s1:$arch/focal
        for file in *.deb; do dpkg-deb -x "$file" .; done
    )
    # Before glibc 2.34, threads and dlopen live in separate shared libraries.
    cat >"$sysroot/clang" <<CC
#!/bin/sh
exec /usr/bin/clang-18 --target=$triple --sysroot=$sysroot --gcc-toolchain=$sysroot/usr -Qunused-arguments -Wl,--no-as-needed,-l:libpthread.so.0,-l:libdl.so.2 "\$@"
CC
    chmod +x "$sysroot/clang"
    BLOOD_CC="$sysroot/clang" blood build docling.cli.main --release --target "$triple" -o "/out/linux-$3"
}
build_linux arm64 aarch64 arm64
build_linux amd64 x86_64 x86_64
strip /out/linux-arm64
x86_64-linux-gnu-strip /out/linux-x86_64
for exe in /out/linux-*; do
    readelf -h "$exe" | grep Machine
    readelf -d "$exe" | grep NEEDED
    if readelf -d "$exe" | grep RELR; then exit 1; fi
    readelf --version-info "$exe" | grep -oE 'GLIBC_[0-9.]+' | sort -Vu | tail -1
done
LINUX

export COPYFILE_DISABLE=1
for i in "${!targets[@]}"; do
    cp "$stage/${targets[i]}" "$stage/bloodling"
    # Without the account name of this Mac and its metadata files.
    tar --uid 0 --gid 0 --uname root --gname root --no-xattrs --no-mac-metadata \
        -czf "$stage/${archives[i]}" LICENSE NOTICE.md docs/licenses -C "$stage" bloodling
    if tar -tvzf "$stage/${archives[i]}" | grep -E "/?\._| $(id -un) "; then exit 1; fi
done
(cd "$stage" && shasum -a 256 "${archives[@]}" > SHA256SUMS.txt)
echo "$commit" > "$stage/COMMIT.txt"
for file in "${archives[@]}" SHA256SUMS.txt COMMIT.txt; do mv "$stage/$file" "$out/"; done
(cd "$out" && shasum -a 256 -c SHA256SUMS.txt)
