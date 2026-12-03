import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from demo_support import prepare


def main():
    with tempfile.TemporaryDirectory(prefix="stress-smoke-") as directory:
        root = Path(directory)
        request = prepare(root)

        def call(value, expected=0):
            path = root / "request.json"
            path.write_text(json.dumps(value))
            process = subprocess.run(  # noqa: S603 — fixed installed CLI, no shell
                [
                    str(Path(sys.executable).parent / "stress-testing-engine"),
                    "run",
                    "--file",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )  # noqa: S603 — fixed installed CLI, no shell
            assert process.returncode == expected, process.stderr
            return json.loads(process.stdout) if expected == 0 else process.stderr

        first = call(request)
        assert first == call(request)
        assert first["component_id"] == 63
        result = first["result"]
        assert (
            Decimal(result["scenarios"][0]["stressed_nav"]) == 1765
            and Decimal(result["scenarios"][0]["capital_shortfall"]) == 35
        )
        assert "must-not-leak" not in call({"private_secret": "must-not-leak"}, 2)
    print(
        "PASS: component 63 actual installed CLI, independent expected values, exact reproduction and redacted invalid input"
    )


if __name__ == "__main__":
    main()
