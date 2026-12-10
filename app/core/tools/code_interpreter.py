import os
from typing import Type

from pydantic import BaseModel, Field

from app.core.tools.base_tool import BaseTool
from config.llm import tool_settings


class CodeInterpreterToolInput(BaseModel):
    code: str = Field(
        ...,
        description="Python code to execute in an isolated Floo sandbox. "
        "Print results to stdout so they can be read back.",
    )


class CodeInterpreterTool(BaseTool):
    """Code interpreter backed by a Floo sandbox.

    Each run creates a fresh, isolated Floo sandbox (https://getfloo.com),
    writes the code into it, executes it there, and terminates the sandbox,
    so assistant-generated code never runs on this server. Requires the
    ``floo-sandbox`` package (``pip install floo-sandbox``) and a Floo API
    key in the ``FLOO_KEY`` setting (or ``FLOO_API_KEY`` in the environment,
    which is what the SDK reads).
    """

    name: str = "code_interpreter"
    description: str = (
        "A tool for executing Python code in an isolated Floo sandbox and "
        "returning its stdout, stderr, and exit code. Use it for calculations, "
        "data analysis, or any task that benefits from running code. "
        "Input should be Python code that prints its results."
    )

    args_schema: Type[BaseModel] = CodeInterpreterToolInput

    def run(self, code: str) -> dict:
        # Imported lazily so the app still starts without floo-sandbox
        # installed when this tool is not used.
        import floo_sandbox

        if tool_settings.FLOO_KEY:
            os.environ.setdefault("FLOO_API_KEY", tool_settings.FLOO_KEY)

        app = floo_sandbox.App.lookup("open-assistant-api", create_if_missing=True)
        sandbox = floo_sandbox.Sandbox.create(
            app=app,
            image=floo_sandbox.Image.debian_slim(),
            timeout=tool_settings.CODE_INTERPRETER_TIMEOUT,
        )
        try:
            sandbox.filesystem.write_text(code, "/tmp/code_interpreter.py")
            process = sandbox.exec(
                "python3",
                "/tmp/code_interpreter.py",
                timeout=tool_settings.CODE_INTERPRETER_TIMEOUT,
            )
            return {
                "stdout": process.stdout.read(),
                "stderr": process.stderr.read(),
                "exit_code": process.wait(),
            }
        finally:
            sandbox.terminate()
