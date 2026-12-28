"""Access immutable runtime assets shipped with :mod:`sdlc_engine`.

Package data is read through ``Traversable`` so the loaders do not require a checkout-relative filesystem layout.
The package's ``resources/`` is the only source: no other tree (a ``CLAUDE_PLUGIN_ROOT``) overrides it (0051).
"""

from importlib.resources import files
from pathlib import PurePosixPath


def resource(relative):
    """Return the packaged resource at a safe, package-relative POSIX path."""
    path = PurePosixPath(str(relative))
    if path.is_absolute() or not path.parts or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"invalid package resource path: {relative!r}")
    target = files("sdlc_engine").joinpath("resources")
    for part in path.parts:
        target = target.joinpath(part)
    return target


def read_text(relative, encoding="utf-8"):
    """Read a required UTF-8 package resource; absent files raise ``FileNotFoundError``."""
    return resource(relative).read_text(encoding=encoding)


def read_bytes(relative):
    """Read a required package resource as bytes."""
    return resource(relative).read_bytes()


def is_file(relative):
    """Whether a package-relative resource exists as a regular file."""
    return resource(relative).is_file()


def iter_files(relative):
    """Yield ``(relative_name, Traversable)`` pairs recursively below a package resource directory."""
    root = resource(relative)

    def walk(directory, prefix):
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            name = f"{prefix}/{child.name}" if prefix else child.name
            if child.is_dir():
                yield from walk(child, name)
            elif child.is_file():
                yield name, child

    yield from walk(root, "")
