#!/usr/bin/python3
import argparse
import os
import json

# ------------------------------Usage Help ----------------------------------------
parser = argparse.ArgumentParser(description='format json script')

parser.add_argument('-f','--json-file',type=str, required=True, help='input file')
args = parser.parse_args()

json_file = args.json_file

with open(json_file, 'r') as f:
    json_data = json.load(f)

print(json.dumps(json_data, indent=4, sort_keys=True))

with open(json_file, 'w') as f:
	f.write(json.dumps(json_data, indent=4, sort_keys=True))
