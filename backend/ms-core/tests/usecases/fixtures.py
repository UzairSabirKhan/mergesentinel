"""A generated repository with planted bug introducers (via one `git fast-import` stream)."""

import subprocess
from datetime import datetime, timedelta
from pathlib import Path

START = datetime.fromisoformat("2022-01-03T00:00:00+00:00")
ROUNDS = 80


def _func(i: int, fixed: bool) -> str:
    cond = f"x > {i}" if fixed else f"x >= {i}"
    ret = f"x - {i}" if fixed else f"x + {i}"
    return (
        f"def f{i}(x):\n    if {cond}:\n        y = {ret}\n        return y\n"
        f"    z = x * {i}\n    return z\n"
    )


def planted_repository(path: Path, rounds: int = ROUNDS) -> list[str]:
    """Builds the repository; returns the commit message of every first-parent commit."""
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    stream: list[bytes] = []
    messages: list[str] = []
    mark = 0
    util = "util = 0\n"

    def commit(when: datetime, author: str, message: str, files: dict[str, str]) -> None:
        nonlocal mark
        mark += 1
        stamp = f"{int(when.timestamp())} +0000"
        body = message.encode()
        stream.append(f"commit refs/heads/main\nmark :{mark}\n".encode())
        stream.append(f"author {author} {stamp}\ncommitter {author} {stamp}\n".encode())
        stream.append(f"data {len(body)}\n".encode() + body + b"\n")
        if mark > 1:
            stream.append(f"from :{mark - 1}\n".encode())
        for name, text in files.items():
            data = text.encode()
            stream.append(f"M 100644 inline {name}\ndata {len(data)}\n".encode() + data + b"\n")
        stream.append(b"\n")
        messages.append(message)

    for i in range(rounds):
        day = START + timedelta(days=4 * i)
        dev = f"dev{i % 5} <dev{i % 5}@example.invalid>"
        commit(day, dev, f"Add f{i}", {f"pkg/f{i}.py": _func(i, fixed=False)})
        util += f"u{i} = {i}\n"
        commit(day + timedelta(hours=6), dev, "Tweak util", {"pkg/util.py": util})
        commit(day + timedelta(days=1), dev, f"Update g{i}", {"pkg/g.py": f"g = {i}\n"})
        commit(day + timedelta(days=3), "fixer <fixer@example.invalid>", f"Fix bug in f{i}",
               {f"pkg/f{i}.py": _func(i, fixed=True)})  # fmt: skip
    subprocess.run(["git", "-C", str(path), "fast-import", "--quiet"], input=b"".join(stream),
                   check=True)  # fmt: skip
    return messages
