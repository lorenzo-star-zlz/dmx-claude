#!/usr/bin/env bash
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "Usage: $0 build_id"
    echo -e "Example: $0 1866 : take build Id 1866"
    echo -e "Example: $0 latest : take the latest builds \n"
    exit 1
fi

REMOTE_USER="ps"
REMOTE_HOST="58.251.212.42"
REMOTE_PORT="20024"
REMOTE="${REMOTE_USER}@${REMOTE_HOST}"
REMOTE_WORKDIR="${DMXSOL_REMOTE_WORKDIR:-/tmp/dmxsol_auto_pull_$(id -un)}"
S3_PREFIX="s3://rankyee-data-cfd1/dmxsol"
ID_INPUT="$1"

cleanup_remote_file() {
    local remote_file="$1"

    echo -e "Removing $remote_file from Shenhen server ... \n"
    ssh -p "$REMOTE_PORT" "$REMOTE" "bash -s" -- "$remote_file" <<'REMOTE_CLEANUP'
set -euo pipefail

rm -f -- "$1"
REMOTE_CLEANUP
}

echo -e "Connecting to Shenhen server ${REMOTE} ... \n"
remote_result=$(
    ssh -p "$REMOTE_PORT" "$REMOTE" "bash -s" -- "$ID_INPUT" "$REMOTE_WORKDIR" "$S3_PREFIX" <<'REMOTE_SCRIPT'
set -euo pipefail

id_input="$1"
remote_workdir="$2"
s3_prefix="$3"

mkdir -p "$remote_workdir"
cd "$remote_workdir"

s3_files=$(aws s3 ls "${s3_prefix}/" | awk '{print $NF}' | sort -V)

if [[ "$id_input" == "latest" ]]; then
    standard_file=$(printf "%s\n" "$s3_files" | grep "^dmxsol-release" | tail -n 1 || true)
    u2004_file=$(printf "%s\n" "$s3_files" | grep "^dmxsol-u2004-release" | tail -n 1 || true)
    files=$(printf "%s\n%s\n" "$standard_file" "$u2004_file" | sed '/^$/d')
else
    files=$(printf "%s\n" "$s3_files" | grep -E "^dmxsol-(u2004-)?release" | grep "\-${id_input}\.7z$" || true)
fi

if [[ -z "$files" ]]; then
    echo -e "No builds found for ID: $id_input" >&2
    echo -e "Available builds are:" >&2
    printf "%s\n" "$s3_files" | grep "release" >&2 || true
    exit 1
fi

while IFS= read -r download_filename; do
    [[ -z "$download_filename" ]] && continue

    echo "-----------------------------------------------" >&2
    echo "Downloading $download_filename on Shenzhen server ..." >&2
    rm -f "$download_filename"
    aws s3 ls "${s3_prefix}/${download_filename}" >&2
    aws s3 cp "${s3_prefix}/${download_filename}" . >&2

    printf "%s\n" "${remote_workdir}/${download_filename}"
done <<< "$files"
REMOTE_SCRIPT
)

mapfile -t remote_tarballs < <(printf "%s\n" "$remote_result" | sed '/^$/d')

if [[ ${#remote_tarballs[@]} -eq 0 ]]; then
    echo "Failed to get remote download result from Shenzhen server."
    exit 1
fi

for remote_tarball in "${remote_tarballs[@]}"; do
    download_filename=$(basename "$remote_tarball")

    echo "-----------------------------------------------"
    echo "Processing: $download_filename"

    if [[ "$download_filename" == dmxsol-u2004-release* ]]; then
        target_dir="/nfs1/dmxsolver-U2004-releases"
    else
        target_dir="/nfs1/dmxsolver2023-releases"
    fi

    current_build_id=$(printf "%s" "$download_filename" | sed -E 's/^.*-([0-9]+)\.7z$/\1/')
    if [[ ! "$current_build_id" =~ ^[0-9]+$ ]]; then
        echo "Could not extract build ID from filename: $download_filename"
        exit 1
    fi

    mkdir -p "$target_dir"
    cd "$target_dir"

    rm -rf dmxsol-*"$current_build_id"
    rm -f "$download_filename"

    echo -e "Copying $download_filename back to $target_dir ... \n"
    scp -P "$REMOTE_PORT" "${REMOTE}:${remote_tarball}" "$target_dir/"

    if [[ ! -f "$download_filename" ]]; then
        echo "Copy failed: $download_filename was not found in $target_dir."
        exit 1
    fi

    cleanup_remote_file "$remote_tarball"

    7z x -y "$download_filename"
    rm "$download_filename"

    extracted_dir=$(find . -maxdepth 1 -mindepth 1 -type d -printf "%f\n" | grep "release" | grep "${current_build_id}" | head -n 1 || true)
    if [[ -z "$extracted_dir" ]]; then
        echo "Could not find extracted directory for build ID: $current_build_id"
        exit 1
    fi

    if [[ "$extracted_dir" == *"u2004"* ]]; then
        new_name="dmxsol-u2004-${current_build_id}"
    else
        new_name="dmxsol-${current_build_id}"
    fi

    echo "Renaming $extracted_dir to $new_name"
    mv "$extracted_dir" "$new_name"
done

echo "-----------------------------------------------"
echo "Done."
