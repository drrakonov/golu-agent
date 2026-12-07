import subprocess
from pathlib import Path
from typing import Optional
import os
from config import TARGET_REPO



def run_tests(dir_path: str) -> dict:
    """
    Runs all the tests and return its results back to an LLM agent.

    Args:
        dir_path: Absolute path to the target directory.
    
    Returns:
        The results of tests, or error message.
    """

    # Validate the dir_path
    # Although we are getting full path but for safety purpose we are resolving it.

    target_dir = Path(dir_path).resolve()

    if not target_dir.is_dir():
        return {
            "exit_code": -1,
            "status": "failed",
            "message": "Path doesn't exist or path doesn't leads to a root dir",
        }


    try:
        # Run the command & Capture the result
        result = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd = target_dir,
            capture_output = True,
            text = True,
            timeout = True
        )

        return {
            "exit_code": result.returncode,
            "dir_path": dir_path,
            "status": "passed",
            "message": f"This is the output of tests for the {target_dir}."
        }

    except subprocess.TimeoutExpired:
        return {
            "exit_code": -1,
            "status": "timeout",
            "message": "Test suite timed out after 30 seconds."
        }
    except Exception as e:
        return {
            "exit_code": -1,
            "status": "error",
            "message": f"error occured: {e}"
        }


def read_file(file_path: str, start_line: int = 1, max_lines: int = 200, ignore_trailing_empty: bool = True) -> dict:
    """
    Reads a range of lines from a text file for an LLM agent.

    Args:
        file_path: Absolute path to the target file.
        start_line: 1-based line number to start reading from.
        max_lines: Maximum number of lines to return in one call.
        ignore_trailing_empty: Stop before trailing blank lines.
    
    Returns:
        The content of file from start_line to end_line, or error message.
    """

    # Validate the file_path
    
    target_file = Path(file_path).resolve();

    if not target_file.is_file():
        return {
            "status": "failed",
            "message": f"This given path is wrong: {file_path}"
        }

    # get the corrent start_line and end_line value

    if start_line < 1:
        start_line = 1

    total_lines = 0
    last__line_content = 0
    selected_lines = []


    try:
        with target_file.open("r", encoding="utf-8", errors="replace") as f:
            for line_num, line in enumerate(f, start=1):
                total_lines = line_num
                if line.strip():
                    last__line_content = line_num

                if start_line <= line_num < start_line + max_lines:
                    selected_lines.append((line_num, line.rstrip("\r\n")))

    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to read file[{file_path}]: {e}"
        }


    # trim trailing blank lines if requested
    if last__line_content and selected_lines:
        selected_lines = [
            (num, text) for num, text in selected_lines if num <= last__line_content
        ]

    # Format the content of file from start_line to end_line
    formatted_content = "\n".join(
        f"{num:>4} | {text}" for num, text in selected_lines
    )

    effective_end = last__line_content if ignore_trailing_empty else total_lines

    # return the content & feedback
    return {
        "status": "passed",
        "file_path": str(file_path),
        "start_line": start_line,
        "end_line": selected_lines[-1][0] if selected_lines else start_line,
        "last_line_content": last__line_content,
        "total_lines": total_lines,
        "has_more": (selected_lines[-1][0] < effective_end) if selected_lines else False,
        "content": formatted_content,
        "message": f"This is the content of a file: {file_path}"
    }


def list_files(
        dir_path: str, 
        recursive: bool = False,
        extension: Optional[str] = None
    ) -> dict:
    """
    Lists files in a given directory. Use this tool to explore the project structure 
    or find specific files before reading them.
    
    Args:
        dir_path: Absolute path to the target directory.
        recursive: If True, searches through all subdirectories as well.
        extensions: Optional file extenstions to filter by (e.g., '.py', '.md', '.json')

    Returns:
        A formatted string listing the matching file paths, or  an error message.
    """

    # Validate the dir_path
    target_dir = Path(dir_path).resolve()

    if not target_dir.exists():
        return {
            "status": "failed",
            "message": f"This directory does not exist: {dir_path}"
        }
    if not target_dir.is_dir():
        return {
            "status": "failed",
            "message": f"The given path is not a directory: {dir_path}"
        }

    
    # Common folders to ignore so you don't waste the LLM's context window
    IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".idea", ".vscode"}

    # Get all the paths
    found_files = []

    try:
        if recursive:
            for root, dirs, files in os.walk(target_dir):
                # Modify dirs in-place to skip ignored folders

                dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]

                for file in files:
                    if extension and not file.endswith(extension):
                        continue
                    
                    full_path = Path(root) / file
                    # Paths related to the requested directory
                    found_files.append(str(full_path))

        else:
            for item in target_dir.iterdir():
                if item.is_file():
                    if extension and not item.name.endswith(extension):
                        continue
                    found_files.append(item.name)

        if not found_files:
            return {
                "status": "passed",
                "message": f"No matching files found in '{dir_path}'."
            }

        # Cap the output for blowing up the LLMs token limit
        MAX_FILES = 200
        output = "\n".join(sorted(found_files)[:MAX_FILES])

        if len(found_files) > MAX_FILES:
            output += f"\n... (truncated, {len(found_files) - MAX_FILES} more files)"

        return {
            "status": "passed",
            "message": f"These are the files in the given directory: '{dir_path}'.",
            "result": output
        }

    except PermissionError as pe:
        return {
            "status": "error",
            "message": f"Error: Permission denied accessing '{dir_path}'."
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Error: {e} in '{dir_path}'."
        }



def edit_file(file_path: str, old_content: str, new_content: str, replace_all: bool = False,) -> dict:
    """Edit an existing non-test file inside SANDBOX_ROOT using exact string replacement."""
    if not old_content:
        return {
            "status": "failed",
            "message": "Error: old_content cannot be empty."
        }

    if old_content == new_content:
        return {
            "status": "failed",
            "message": "Error: old_content and new_content are identical. No changes made."
        }

    target_file = Path(file_path).resolve()

    if not target_file.is_relative_to(TARGET_REPO):
        return {
            "status": "error",
            "message": f"Error: Path '{file_path}' is outside the allowed workspace."
        }

    if not target_file.is_file():
        return {
            "status": "failed",
            "message": f"Error: File '{file_path}' does not exist."
        }

    is_test_file = (
        "tests" in target_file.parts
        or target_file.name.startswith("test_")
        or target_file.name.endswith("_test.py")
    )
    if is_test_file:
        return {
            "status": "error",
            "message": "Error: Test files cannot be modified."
        }

    try:
        content = target_file.read_text(encoding="utf-8")
        count = content.count(old_content)

        if count == 0:
            return {
                "status": "failed",
                "message": "Error: old_content not found. Read the file and pass verbatim text without line numbers."
            }
        if count > 1 and not replace_all:
            return {
                "status": "failed",
                "message": f"Error: old_content matched {count} times. Include more surrounding lines."
            }

        updated = (
            content.replace(old_content, new_content)
            if replace_all
            else content.replace(old_content, new_content, 1)
        )
        target_file.write_text(updated, encoding="utf-8")

        return {
            "status": "passed",
            "message": f"Successfully updated {file_path}"
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Error: Something went wrong: {e}"
        }