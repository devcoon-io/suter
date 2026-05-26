#!/usr/bin/env python3
"""
Script to update all test files to include test_case_number in their JSON output.
This adds the import and modifies the test_metadata to include the test case ID.
"""

import os
import re
from pathlib import Path

def update_test_file(test_file_path):
    """
    Update a test file to include test case ID functionality.
    
    Args:
        test_file_path: Path to the test file
    
    Returns:
        True if updated, False if skipped or error
    """
    try:
        with open(test_file_path, 'r') as f:
            content = f.read()
        
        # Check if already has the import
        if 'from utils.test_case_id import get_test_case_id' in content:
            print(f"  Skipped {test_file_path.name} (already updated)")
            return False
        
        # Find the import section (after sys.path.insert)
        import_pattern = r'(sys\.path\.insert\(0, str\(Path\(__file__\)\.parent.*?\)\)\n)'
        match = re.search(import_pattern, content)
        
        if not match:
            print(f"✗ Could not find sys.path.insert in {test_file_path.name}")
            return False
        
        # Add the import after sys.path.insert
        insert_pos = match.end()
        new_import = '\nfrom utils.test_case_id import get_test_case_id\n'
        content = content[:insert_pos] + new_import + content[insert_pos:]
        
        # Find test_metadata section and add test_case_number
        metadata_pattern = r'(test_metadata = \{[^}]*?"started_at": test_start_time\.strftime\([^)]+\))\n(\s*\})'
        
        def add_test_case_id(match):
            before = match.group(1)
            closing = match.group(2)
            indent = closing.strip('}')
            return f'{before},\n{indent}"test_case_number": get_test_case_id(__file__)\n{closing}'
        
        content = re.sub(metadata_pattern, add_test_case_id, content)
        
        # Write back
        with open(test_file_path, 'w') as f:
            f.write(content)
        
        print(f"✓ Updated {test_file_path.name}")
        return True
        
    except Exception as e:
        print(f"✗ Error updating {test_file_path.name}: {e}")
        return False

def process_all_tests():
    """Process all test files in the tests directory."""
    tests_dir = Path(__file__).parent / "tests"
    
    updated_count = 0
    skipped_count = 0
    error_count = 0
    
    print("Updating all test files with test case IDs...\n")
    
    # Walk through all test files
    for root, dirs, files in os.walk(tests_dir):
        for file in files:
            if file.startswith('test_') and file.endswith('.py'):
                test_file_path = Path(root) / file
                result = update_test_file(test_file_path)
                
                if result:
                    updated_count += 1
                elif result is False:
                    skipped_count += 1
                else:
                    error_count += 1
    
    print(f"\n{'='*60}")
    print(f"Summary:")
    print(f"  Updated: {updated_count}")
    print(f"  Skipped: {skipped_count}")
    print(f"  Errors:  {error_count}")
    print(f"{'='*60}")

if __name__ == "__main__":
    process_all_tests()
