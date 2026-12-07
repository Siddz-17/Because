"""Python 3.10 support."""
try:
    import tomllib  # noqa: F401  (3.11+)
except ImportError:  # pragma: no cover
    import tomli as tomllib  # noqa: F401
