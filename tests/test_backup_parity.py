"""Guard test ensuring backup export and restore cover every ORM table and column."""
from bot.db.models import Base
from bot.services.backup_export import _DECLARATIVE_EXPORT_SPECS
from bot.services.backup_restore import _BACKUP_SECTIONS


def test_backup_covers_all_orm_tables() -> None:
    model_tables = set(Base.metadata.tables.keys())
    restore_tables = {cls.__tablename__ for _, cls in _BACKUP_SECTIONS}
    assert model_tables == restore_tables, (
        f"Backup restore table mismatch: missing={sorted(model_tables - restore_tables)}, "
        f"extra={sorted(restore_tables - model_tables)}"
    )


def test_backup_export_covers_all_declarative_columns() -> None:
    restore_keys = {key for key, _ in _BACKUP_SECTIONS}
    export_keys = {spec[0] for spec in _DECLARATIVE_EXPORT_SPECS}
    assert export_keys <= restore_keys, f"Export keys missing from restore: {sorted(export_keys - restore_keys)}"

    for key, model_cls in _BACKUP_SECTIONS:
        spec = next((s for s in _DECLARATIVE_EXPORT_SPECS if s[0] == key), None)
        if spec is None:
            continue
        exported_cols = {c[0] if isinstance(c, tuple) else c for c in spec[2]}
        orm_cols = {c.name for c in model_cls.__table__.columns}
        missing = sorted(orm_cols - exported_cols)
        assert not missing, f"Backup export [{key}] is missing ORM columns: {missing}"
