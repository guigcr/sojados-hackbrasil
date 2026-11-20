"""Unpack and execute one strategy inside the disposable container."""
import base64
import io
import json
import pathlib
import stat
import subprocess
import sys
import tempfile
import zipfile

LIMIT = 8 * 1024 * 1024


def extract(data, directory):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 128 or sum(item.file_size for item in entries) > LIMIT:
            raise ValueError("ZIP exceeds the file count or extracted size limit")
        for entry in entries:
            relative = pathlib.PurePosixPath(entry.filename)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if relative.is_absolute() or ".." in relative.parts or "\\" in entry.filename:
                raise ValueError("ZIP contains an invalid path")
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("ZIP entries must be regular files or directories")
            target = directory.joinpath(*relative.parts)
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as output:
                    output.write(archive.read(entry))


def main():
    spec = json.loads(sys.stdin.buffer.readline())
    directory = pathlib.Path(tempfile.mkdtemp())
    language = spec["language"]
    entry = "strategy.py" if language == "python" else "strategy.cpp"
    data = base64.b64decode(spec["source"], validate=True)
    if spec["archive"]:
        extract(data, directory)
    else:
        (directory / entry).write_bytes(data)
    candidates = [directory / entry]
    candidates += [item / entry for item in directory.iterdir() if item.is_dir()]
    candidates = [item for item in candidates if item.is_file()]
    if len(candidates) != 1:
        raise ValueError(f"Include exactly one {entry} at the root or inside one top-level folder")
    source = candidates[0]
    if language == "python":
        command = ["python3", "-u", source.name]
    else:
        binary = str(directory / "compiled-strategy")
        compilation = subprocess.run(
            ["g++", "-std=c++20", "-O2", source.name, "-o", binary],
            cwd=source.parent, stdout=subprocess.DEVNULL, timeout=12, check=False,
        )
        if compilation.returncode != 0:
            raise ValueError("C++ compilation failed")
        command = [binary]
    with subprocess.Popen(command, cwd=source.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            print("READY", flush=True)
            for row in sys.stdin.buffer:
                child.stdin.write(row)
                child.stdin.flush()
                result = child.stdout.readline(129)
                if not result or not result.endswith(b"\n") or len(result) > 128:
                    raise ValueError("Expected one short, flushed target-weight line per candle")
                print(result.decode().strip(), flush=True)
        finally:
            child.kill()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(str(error), file=sys.stderr, flush=True)
        sys.exit(1)
