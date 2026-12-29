"""Grade two test orders on the same editor and the same selected tasks."""
from . import study


def compare(libraries, selection, path, *, dated=False):
    return study.compare(libraries, selection, path, "order", dated=dated)


def main():
    study.main("order")


if __name__ == "__main__":
    main()
