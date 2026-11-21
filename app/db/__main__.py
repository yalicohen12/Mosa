"""python -m app.db migrate  ->  create or upgrade DATA_DIR/mosa.db."""
import sys

from app.core import db

if __name__ == "__main__":
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m app.db migrate")
    applied = db.init()
    print(f"{db.db_path()}: applied {applied}" if applied else f"{db.db_path()}: up to date")
