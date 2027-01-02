from pathlib import Path

from photomanager.data.connection import get_write_connection
from photomanager.data.schema import ensure_schema


def test_ensure_schema_adds_border_columns_to_a_pre_existing_table(tmp_path: Path) -> None:
    """Simulates an install created before border_width_mm/border_color
    existed: CREATE TABLE IF NOT EXISTS alone can't add columns to an
    already-created table, so ensure_schema must ALTER TABLE them in."""
    conn = get_write_connection(tmp_path / "test.db")
    conn.executescript(
        """
        CREATE TABLE print_album (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            source_album_id INTEGER,
            paper_size TEXT NOT NULL,
            cut_guides INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            render_fingerprint TEXT,
            last_viewed_page INTEGER
        );
        """
    )
    conn.execute(
        "INSERT INTO print_album(id, name, paper_size, created_at, updated_at) "
        "VALUES (1, 'Old Book', 'A4', 0, 0)"
    )
    conn.commit()

    ensure_schema(conn)

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(print_album)").fetchall()}
    assert "border_width_mm" in columns
    assert "border_color" in columns

    row = conn.execute(
        "SELECT border_width_mm, border_color FROM print_album WHERE id = 1"
    ).fetchone()
    assert row["border_width_mm"] == 0.0
    assert row["border_color"] == "#FFFFFF"


def test_ensure_schema_is_idempotent(tmp_path: Path) -> None:
    conn = get_write_connection(tmp_path / "test.db")
    ensure_schema(conn)
    ensure_schema(conn)  # must not raise (duplicate column, etc.)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(print_album)").fetchall()}
    assert "border_width_mm" in columns
