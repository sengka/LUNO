"""Migration 0013 (#388): proje rolü eklenir, mevcut veri kayıpsız taşınır."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic(db_path: Path, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
    )


def test_mevcut_uyeler_sistem_rolune_gore_tasinir_ve_geri_alinabilir(tmp_path):
    db_path = tmp_path / "migration.db"
    _alembic(db_path, "upgrade", "0012")

    con = sqlite3.connect(db_path)
    con.executescript(
        """
        INSERT INTO users (id, full_name, email, hashed_password, role, theme, created_at)
        VALUES (1, 'Yönetici', 'y@example.com', 'x', 'YONETICI', 'LIGHT', '2026-01-01'),
               (2, 'Üye', 'u@example.com', 'x', 'EKIP_UYESI', 'LIGHT', '2026-01-01');
        INSERT INTO projects (id, name, start_date, end_date, created_by_id, created_at, updated_at)
        VALUES (1, 'Proje', '2026-01-01', '2026-02-01', 1, '2026-01-01', '2026-01-01');
        INSERT INTO project_members (project_id, user_id, technical_role, joined_at)
        VALUES (1, 1, 'PM', '2026-01-01'), (1, 2, 'Geliştirici', '2026-01-01');
        """
    )
    con.commit()
    con.close()

    _alembic(db_path, "upgrade", "0013")
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT user_id, project_role, technical_role FROM project_members ORDER BY user_id"
    ).fetchall()
    assert rows == [(1, "YONETICI", "PM"), (2, "EKIP_UYESI", "Geliştirici")]

    # Yeni satırda rol verilmezse varsayılan EKIP_UYESI; geçersiz değer CHECK ile reddedilir.
    con.execute("INSERT INTO users (id, full_name, email, hashed_password, role, theme, created_at) "
                "VALUES (3, 'Yeni', 'n@example.com', 'x', 'EKIP_UYESI', 'LIGHT', '2026-01-01')")
    con.execute("INSERT INTO project_members (project_id, user_id, joined_at) VALUES (1, 3, '2026-01-01')")
    assert con.execute(
        "SELECT project_role FROM project_members WHERE user_id = 3"
    ).fetchone() == ("EKIP_UYESI",)
    try:
        con.execute("UPDATE project_members SET project_role = 'PATRON' WHERE user_id = 3")
        raised = False
    except sqlite3.IntegrityError:
        raised = True
    assert raised
    con.commit()
    con.close()

    _alembic(db_path, "downgrade", "0012")
    con = sqlite3.connect(db_path)
    columns = [row[1] for row in con.execute("PRAGMA table_info(project_members)")]
    assert "project_role" not in columns
    assert con.execute("SELECT COUNT(*) FROM project_members").fetchone() == (3,)
    con.close()
