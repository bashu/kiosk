from pathlib import Path

from sqlalchemy import inspect, text

from shopgame.storage.database import Database


def test_creating_database_object_does_not_touch_disk(tmp_path: Path):
    path = tmp_path / "missing" / "game.sqlite3"

    Database(path).dispose()

    assert not path.parent.exists()


def test_prepare_creates_schema_and_applies_pragmas(database: Database):
    table_names = set(inspect(database.engine).get_table_names())

    with database.begin() as session:
        journal_mode = session.execute(text("PRAGMA journal_mode")).scalar_one()
        foreign_keys = session.execute(text("PRAGMA foreign_keys")).scalar_one()
        busy_timeout = session.execute(text("PRAGMA busy_timeout")).scalar_one()

    assert table_names >= {"game", "store", "store_item", "operation", "operation_line", "event", "restock_rule"}
    assert (journal_mode, foreign_keys, busy_timeout) == ("wal", 1, 5000)


def test_prepare_replaces_schema_of_older_version(tmp_path: Path):
    path = tmp_path / "game.sqlite3"
    old_database = Database(path)

    with old_database.engine.begin() as connection:
        connection.execute(text("CREATE TABLE game (id INTEGER PRIMARY KEY, seed INTEGER)"))
        connection.execute(text("INSERT INTO game (id, seed) VALUES (1, 7)"))

    old_database.dispose()
    database = Database(path)
    database.prepare()

    with database.begin() as session:
        game_count = session.execute(text("SELECT count(*) FROM game")).scalar_one()

    assert not database.is_schema_outdated()
    assert game_count == 0
    database.dispose()
