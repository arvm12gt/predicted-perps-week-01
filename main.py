"""Sandbox entrypoint: copy PREDICTED.json to /output/PREDICTED.json."""
import os
import shutil

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
DST = "/output/PREDICTED.json"


def main() -> None:
    os.makedirs("/output", exist_ok=True)
    shutil.copyfile(SRC, DST)


if __name__ == "__main__":
    main()
