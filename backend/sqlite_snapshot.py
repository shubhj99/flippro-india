import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def snapshot_database(source: Path, destination: Path):
    source = source.resolve(strict=True)
    destination = destination.resolve()
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
        # Exclusive creation prevents a backup or restore from replacing another database.
        destination.touch(exist_ok=False)
        with closing(sqlite3.connect(destination)) as snapshot:
            original.backup(snapshot)
            if snapshot.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                raise RuntimeError('The new database failed SQLite integrity_check.')
            if snapshot.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise RuntimeError('The new database failed SQLite foreign_key_check.')


def main():
    parser = argparse.ArgumentParser(description='Copy SQLite to a new file and verify the copy.')
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    snapshot_database(args.source, args.destination)
    print('SQLite copy passed integrity and foreign-key checks.')


if __name__ == '__main__':
    main()
