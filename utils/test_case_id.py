"""Look up a test's case ID from its file path against test_case_ids.json."""

import json
from pathlib import Path

TEST_CASE_IDS_PATH = Path(__file__).parent.parent / "test_case_ids.json"


def get_test_case_id(test_file_path):
    """Return the test case ID for `test_file_path` (typically `__file__`).

    Format: `<group>.<sub>.<NNN>` (e.g. "1.01.001"). Returns None if no
    mapping exists, with a warning printed to stderr — tests should still
    run even without an ID assigned.
    """
    try:
        with open(TEST_CASE_IDS_PATH, "r") as f:
            mapping = json.load(f)

        path_parts = Path(test_file_path).parts
        if "tests" not in path_parts:
            return None

        tests_idx = path_parts.index("tests")
        relative_parts = path_parts[tests_idx + 1:]
        if not relative_parts:
            return None

        folder = relative_parts[0]
        filename = relative_parts[-1]

        if folder not in mapping["test_ids"]:
            return None
        folder_data = mapping["test_ids"][folder]

        if "subfolders" in folder_data and len(relative_parts) > 2:
            subfolder = relative_parts[1]
            if subfolder in folder_data["subfolders"]:
                sub = folder_data["subfolders"][subfolder]
                if "tests" in sub and filename in sub["tests"]:
                    return sub["tests"][filename]

        if "tests" in folder_data and filename in folder_data["tests"]:
            return folder_data["tests"][filename]

        return None
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: Could not load test case ID: {exc}")
        return None
