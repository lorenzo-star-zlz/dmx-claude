#!/usr/bin/python3

import os
import shutil
import argparse

# Define the source folder path

def re_organize_pic(dir_path):
# Initialize a dictionary to store the prefixes and their corresponding folders
    prefix_folders = {}
    # Loop through all files in the source folder
    for filename in os.listdir(dir_path):
        # Check if the file is a PNG image
        if filename.endswith('.png'):
            # Split the filename into prefix and suffix
            prefix = filename.split('.png')[0]
            prefix = ''.join(prefix.split('-')[1:])

            # If the prefix is not already in the dictionary, add it and create the corresponding folder
            if prefix not in prefix_folders:
                print (f'pic_{prefix}')
                folder_name = f'pic_{prefix}'
                os.makedirs(os.path.join(dir_path, folder_name), exist_ok=True)
                prefix_folders[prefix] = folder_name

            # Copy the file to the corresponding folder
            shutil.copy(os.path.join(dir_path, filename), os.path.join(dir_path, prefix_folders[prefix]))

    print("Files copied successfully!")

def main():
    parser = argparse.ArgumentParser(description='Parse post picture directory')
    parser.add_argument('-p', '--picture', dest='pic_dir', required=True, help='Path to the picture dir')
    args = parser.parse_args()
    re_organize_pic(args.pic_dir)

if __name__ == "__main__":
    main()
