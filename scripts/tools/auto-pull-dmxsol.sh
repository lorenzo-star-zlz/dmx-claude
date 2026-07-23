#!/bin/bash

if [ $# -ne 1 ]; then
    echo "Usage: $0 build_id"
    echo -e "Example: $0 1866 : take build Id 1866"
    echo -e "Example: $0 latest : take the latest builds \n"
    exit 1
fi

S3_PATH="s3://rankyee-data-cfd1/dmxsol/"
ID_INPUT=$1

# 1. Identify which files to download
if [[ $ID_INPUT == "latest" ]]; then
    # Finds the latest file for standard AND the latest for u2004
    # We use sort/tail logic to identify the most recent entries
    FILES=$(aws s3 ls $S3_PATH | awk '{print $NF}' | grep "dmxsol-release" | sort -V | tail -n 1)
    FILES="$FILES $(aws s3 ls $S3_PATH | awk '{print $NF}' | grep "dmxsol-u2004-release" | sort -V | tail -n 1)"
else
    # Finds all files matching that specific build ID (could be one or both)
    FILES=$(aws s3 ls $S3_PATH | awk '{print $NF}' | grep -E "dmxsol-(u2004-)?release" | grep "\-${ID_INPUT}\.7z$")
fi

if [[ -z $FILES ]]; then
    echo -e "No builds found for ID: $ID_INPUT"
    echo -e "Available builds are:"
    aws s3 ls $S3_PATH | awk '{print $NF}' | grep "release" | sort -V
    exit 1
fi

# 2. Process each file found
for download_filename in $FILES; do
    echo "-----------------------------------------------"
    echo "Processing: $download_filename"

    # Determine Target Directory
    if [[ $download_filename == dmxsol-u2004-release* ]]; then
        TARGET_DIR="/nfs1/dmxsolver-U2004-releases"
    else
        TARGET_DIR="/nfs1/dmxsolver2023-releases"
    fi

    # Extract build_id from the filename (e.g., 1866)
    current_build_id=$(echo $download_filename | grep -oP '\d+(?=\.7z)')

    mkdir -p $TARGET_DIR
    cd $TARGET_DIR

    # Cleanup old version of this build in this directory
    rm -rf dmxsol-*${current_build_id}

    # Download
    echo "Downloading to $TARGET_DIR..."
    aws s3 cp $S3_PATH$download_filename .

    # Extract and Rename
    if [[ -f $download_filename ]]; then
        7z x -y $download_filename
        rm $download_filename

        # Find the directory name just created (usually has timestamp/commit info)
        extracted_dir=$(ls -d */ | grep "release" | grep "${current_build_id}" | sed 's/\///' | head -n 1)

        if [[ ! -z $extracted_dir ]]; then
            # Construct new name
            # Standard: dmxsol-release-v1-1866 -> dmxsol-1866
            # U2004: dmxsol-u2004-release-v1-1866 -> dmxsol-u2004-1866
            if [[ $extracted_dir == *"u2004"* ]]; then
                new_name="dmxsol-u2004-${current_build_id}"
            else
                new_name="dmxsol-${current_build_id}"
            fi

            echo "Renaming $extracted_dir to $new_name"
            mv "$extracted_dir" "$new_name"
        fi
    fi
done

echo "-----------------------------------------------"
echo "Done."
