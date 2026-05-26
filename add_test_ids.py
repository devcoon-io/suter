#!/usr/bin/env python3
"""
Script to add test_case_number to all test result JSON files.
This script can be run after tests to ensure all JSON files have their unique test case IDs.
"""

import json
import os
from pathlib import Path

# Load test case ID mapping
TEST_CASE_IDS_PATH = Path(__file__).parent / "test_case_ids.json"

def load_test_id_mapping():
    """Load the test case ID mapping from JSON file."""
    with open(TEST_CASE_IDS_PATH, 'r') as f:
        return json.load(f)

def get_test_id(test_file_path, mapping):
    """
    Get the test case ID for a given test file path.
    
    Args:
        test_file_path: Path to the test file (e.g., tests/pricelist_validation/dehumidification/test_pricing_ad10_set.py)
        mapping: The test_ids mapping dictionary
    
    Returns:
        Test case ID string (e.g., "09-01-01") or None if not found
    """
    # Normalize path
    path_parts = Path(test_file_path).parts
    
    # Find tests/ in path
    if 'tests' not in path_parts:
        return None
    
    tests_idx = path_parts.index('tests')
    relative_parts = path_parts[tests_idx + 1:]
    
    if len(relative_parts) == 0:
        return None
    
    folder = relative_parts[0]
    filename = relative_parts[-1]
    
    # Check if folder exists in mapping
    if folder not in mapping['test_ids']:
        return None
    
    folder_data = mapping['test_ids'][folder]
    
    # Check if there are subfolders
    if 'subfolders' in folder_data and len(relative_parts) > 2:
        subfolder = relative_parts[1]
        if subfolder in folder_data['subfolders']:
            subfolder_data = folder_data['subfolders'][subfolder]
            if 'tests' in subfolder_data and filename in subfolder_data['tests']:
                return subfolder_data['tests'][filename]
    
    # Check direct tests (no subfolder)
    if 'tests' in folder_data and filename in folder_data['tests']:
        return folder_data['tests'][filename]
    
    return None

def add_test_id_to_json(json_path, test_id):
    """
    Add test_case_number to a JSON result file.
    
    Args:
        json_path: Path to the JSON result file
        test_id: The test case ID to add
    """
    try:
        with open(json_path, 'r') as f:
            data = json.load(f)
        
        # Add test_case_number if not already present
        if 'test_case_number' not in data:
            data['test_case_number'] = test_id
            
            with open(json_path, 'w') as f:
                json.dump(data, f, indent=2)
            
            print(f"✓ Added test_case_number '{test_id}' to {json_path}")
            return True
        else:
            print(f"  Skipped {json_path} (already has test_case_number: {data['test_case_number']})")
            return False
    except Exception as e:
        print(f"✗ Error processing {json_path}: {e}")
        return False

def process_artifacts_directory(artifacts_dir, mapping):
    """
    Process all JSON files in the artifacts directory.
    
    Args:
        artifacts_dir: Path to the artifacts directory
        mapping: The test case ID mapping
    """
    artifacts_path = Path(artifacts_dir)
    
    if not artifacts_path.exists():
        print(f"Artifacts directory not found: {artifacts_dir}")
        return
    
    updated_count = 0
    skipped_count = 0
    error_count = 0
    
    # Iterate through all subdirectories in artifacts
    for test_dir in artifacts_path.iterdir():
        if not test_dir.is_dir():
            continue
        
        # Look for JSON files in the test directory
        for json_file in test_dir.glob("*.json"):
            # Skip pricing_data.json or other non-result files
            if json_file.name == "pricing_data.json":
                continue
            
            # Extract test slug from directory name
            test_slug = test_dir.name
            
            # Try to find matching test file
            # Search for test files with this slug
            test_file = None
            for root, dirs, files in os.walk(Path(__file__).parent / "tests"):
                for file in files:
                    if file.endswith('.py') and test_slug in file:
                        test_file = os.path.join(root, file)
                        break
                if test_file:
                    break
            
            if test_file:
                test_id = get_test_id(test_file, mapping)
                if test_id:
                    if add_test_id_to_json(json_file, test_id):
                        updated_count += 1
                    else:
                        skipped_count += 1
                else:
                    print(f"✗ No test ID found for {test_file}")
                    error_count += 1
            else:
                print(f"✗ Could not find test file for slug: {test_slug}")
                error_count += 1
    
    print(f"\n{'='*60}")
    print(f"Summary:")
    print(f"  Updated: {updated_count}")
    print(f"  Skipped: {skipped_count}")
    print(f"  Errors:  {error_count}")
    print(f"{'='*60}")

def main():
    """Main function to process all test result JSON files."""
    print("Loading test case ID mapping...")
    mapping = load_test_id_mapping()
    
    artifacts_dir = Path(__file__).parent / "artifacts"
    print(f"Processing artifacts directory: {artifacts_dir}\n")
    
    process_artifacts_directory(artifacts_dir, mapping)

if __name__ == "__main__":
    main()
