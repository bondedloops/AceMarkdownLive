"""JSON-lines protocol between the package and the helper (ADR-003)."""
import json

PROTOCOL = 1

POSITIONS = ("free", "attach_right", "attach_left")


def encode(message):
    """One UTF-8 JSON object and one line feed."""
    text = json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    # Lone surrogates cannot be encoded. Replace them; do not lose the message.
    return (text + "\n").encode("utf-8", "replace")


def decode(line):
    """Return the message dict, or None if the line is not a protocol message."""
    try:
        message = json.loads(line.decode("utf-8", "replace"))
    except ValueError:
        return None
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        return None
    return message


def hello(package_version):
    return {"type": "hello", "protocol": PROTOCOL, "package_version": package_version}


def config(preview_position, block_remote_images):
    return {
        "type": "config",
        "preview_position": preview_position,
        "block_remote_images": block_remote_images,
    }


def render(rev, view_id, path, base_dir, title, text, line):
    return {
        "type": "render",
        "rev": rev,
        "view_id": view_id,
        "path": path,
        "base_dir": base_dir,
        "title": title,
        "text": text,
        "line": line,
    }


def scroll(view_id, line):
    return {"type": "scroll", "view_id": view_id, "line": line}


def show():
    return {"type": "show"}


def hide():
    return {"type": "hide"}


def quit_message():
    return {"type": "quit"}
