#!/usr/bin/python3

import json
import argparse

def remove_substring(data, case_name):
    if isinstance(data, str) and f"/cases/{case_name}/simulations" in data:
        return data.replace(f"/cases/{case_name}/simulations", "")
    elif isinstance(data, dict):
        return {k: remove_substring(v, case_name) for k, v in data.items()}
    elif isinstance(data, list):
        return [remove_substring(x, case_name) for x in data]
    else:
        return data

def main():
    parser = argparse.ArgumentParser(description="Remove cases/case_name/simualtions prefix")
    parser.add_argument("-j", "--json_file", required=True, help="Input JSON file")
    args = parser.parse_args()

    with open(args.json_file) as f:
        data = json.load(f)

    case_name = data["control"]["case_name"]
    modified_data = remove_substring(data, case_name)

    # Get the filename without extension
    filename_without_ext = args.json_file.rsplit('.', 1)[0]
    output_filename = f"{filename_without_ext}-{case_name}-mod.json"

    with open(output_filename, "w") as f:
        json.dump(modified_data, f, indent=4)  # Keep original indentation

    print(f"Modified JSON saved to {output_filename}")

if __name__ == "__main__":
    main()
