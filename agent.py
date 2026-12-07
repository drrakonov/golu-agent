import json
from groq import Groq, RateLimitError
from tools import run_tests, read_file, list_files, edit_file
from config import TARGET_REPO
import time

tools = [
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Use this tool ONLY when you want to get the current tests results",
            "parameters": {
                "type": "object",
                "properties": {
                    "dir_path": {"type": "string", "description": "absolute path of the target directory"}
                },
                "required": ["dir_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": """
                Use this tool ONLY when you want to read the content from a file.
                This tool takes two arguments 'file_path' and 'start_line', where start_line is 
                optional, this tool only reads upto 200 lines at once if content of file goes beyond that
                it returns the maximum content it can read at once with start_line and end_line. You
                can call this function multiple times.
                If you want to read the file from some specific line just pass the start_line argument also.
            """,
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "absolute path of the target file"},
                    "start_line": {"type": "integer", "description": "start line from where to start reading, default value is 1"},
                },
                "required": ["file_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": """
                Lists files in a given directory. Use this tool to explore the project structure or 
                find specific files before reading them
            """,
            "parameters": {
                "type": "object",
                "properties": {
                    "dir_path": {"type": "string", "description": "absolute path of the target directory"},
                    "recursive": {"type": "boolean", "description": "If True, searches through all subdirectories as well, default value is False"},
                    "extension": {"type": "array", "items": {"type": "string"}, "description": "Optional file extensions to filter by (e.g., '.py', '.md', '.json'), Omit this field to include all files."}
                },
                "required": ["dir_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": (
                "Insert, replace, or delete text in an existing source file. "
                "old_content must match the file verbatim (including indentation) and occur exactly once; "
                "include surrounding lines if it appears multiple times. "
                "Do NOT include line-number prefixes from read_file. Do NOT edit test files."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "absolute path of the target file"},
                    "old_content": {"type": "string", "description": "Old content which you want to replace it with the new content"},
                    "new_content": {"type": "string", "description": "New content which you want to add into the file"},
                    "replace_all": {"type": "boolean", "description": "If true, replaces all occurrences of old_content in the file. Defaults to false."}
                },
                "required": ["file_path", "old_content", "new_content"],
            }
        }
    },
]



available_tools = {
    "run_tests": run_tests,
    "list_files": list_files,
    "edit_file": edit_file,
    "read_file": read_file
}


system_prompt = f"""You are Golu, an autonomous software debugging agent.
Target directory: {TARGET_REPO}

Workflow:
1. Run tests first to see the exact failures.
2. List or read the relevant source and test files to diagnose the root cause.
3. Patch ONLY the source code using edit_file.
4. Re-run tests after every edit. Only provide a final answer once all tests pass (or if you are genuinely blocked).

Rules:
- If run_tests passes on the first run and the user did not describe a specific bug, report that all tests already pass and stop without browsing or editing files.
- Always use absolute paths rooted under {TARGET_REPO}. Never use relative paths.
- NEVER modify test files; fix the implementation code instead.
- For edit_file, old_content must match the file verbatim (exact indentation, no line-number prefixes) and appear only once.
- Never invent tool outputs or claim a fix works without verifying via run_tests.
- Decline requests unrelated to fixing bugs in the target directory.
- Keep your final response concise and factual."""




client = Groq()
MODEL="openai/gpt-oss-120b"
MAX_STEPS = 15

def run_agent(user_prompt: str):
    
    messages = [
        {
            "role": "system",
            "content": system_prompt
        },
        {
            "role": "user", 
            "content": user_prompt
        }
    ]

    last_call = None
    repeat_count = 0

    for step in range(1, MAX_STEPS + 1):
        # Ask LLM what to do next
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                temperature=0,
            )
        except RateLimitError:
            print(f"[Step {step}] Rate limit hit, waiting 5s...")
            time.sleep(5)
            continue
        except Exception as e:
            return f"Stopped due to API error: {e}"

        response_message = response.choices[0].message

        # If model did not call any tool, we have our final answer.
        if not response_message.tool_calls:
            return response_message.content


        messages.append({
            "role": "assistant",
            "content": response_message.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in response_message.tool_calls
            ],
        })

        # Execute every tool call the model requested
        for tool_call in response_message.tool_calls:
            fn_name = tool_call.function.name
            raw_args = tool_call.function.arguments or "{}"
            fn = available_tools.get(fn_name)
            args = {}

            try:
                if fn is None:
                    raise ValueError(f"Unknown tool: {fn_name}")
                
                args = json.loads(raw_args)
                result = fn(**args)
            
            except Exception as e:
                result = f"Error calling {tool_call.function.name}: {e}"

            print(f"[Step {step}] {tool_call.function.name}({args})")
            preview = str(result).splitlines()[0][:120] if result else ""
            print(f"    -> {preview}")

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": tool_call.function.name,
                "content": str(result),
            })

            if last_call and last_call[0] == tool_call.function.name and last_call[1] == tool_call.function.arguments:
                repeat_count += 1
            else:
                repeat_count = 1
                last_call = (tool_call.function.name, tool_call.function.arguments)

            if repeat_count >= 3:
                return f"Stopped: Golu repeated {fn_name} 3 times in a row."

    return f"Stopped: Reached max limit of {MAX_STEPS} steps without finishing."





