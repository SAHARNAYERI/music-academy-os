import pytest

from academy_os.locale import MESSAGES, Translator, countries, country_defaults
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository


def test_round_trip_and_restart(tmp_path):
    path = tmp_path / "academy.db"
    db = Database(path)
    repo = Repository(db)
    assert repo.academy() is None
    academy = Academy(name="École Harmonie", working_days=[1, 3])
    theme = Theme(radius=28, accent="#abcdef")
    repo.save(academy, theme, "fr")
    db.close()
    db = Database(path)
    repo = Repository(db)
    assert repo.academy() == academy
    assert repo.theme() == theme
    assert repo.language() == "fr"
    db.close()


def test_failed_save_preserves_previous_state(tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Original"), Theme(), "en")
    with pytest.raises(ValueError):
        repo.save(Academy(name="Changed"), Theme(primary="invalid"), "fr")
    assert repo.academy().name == "Original"
    assert repo.language() == "en"
    db.close()


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", " "),
        ("country", "XX"),
        ("currency", "XYZ"),
        ("timezone", "invalid"),
        ("email", "invalid"),
        ("website", "example.com"),
        ("opens", "21:00"),
    ],
)
def test_validation(field, value):
    academy = Academy(name="Academy")
    setattr(academy, field, value)
    with pytest.raises(ValueError):
        academy.validate()


def test_optional_fields_and_complete_country_catalog():
    Academy(name="Academy").validate()
    assert len(countries("en")) == 249
    assert {code for _, code in countries("en")} == {code for _, code in countries("fr")}
    assert country_defaults("FR") == ("EUR", "Europe/Paris")
    assert country_defaults("US")[0] == "USD"


def test_localization_parity():
    for key in MESSAGES:
        assert Translator("en")(key)
        assert Translator("fr")(key)
    with pytest.raises(ValueError):
        Translator("de")


def test_newer_schema_is_rejected(tmp_path):
    db = Database(tmp_path / "db")
    db.connection.execute("PRAGMA user_version=99")
    db.close()
    with pytest.raises(RuntimeError):
        Database(tmp_path / "db")


def test_asset_is_managed_after_original_removed(tmp_path):
    source = tmp_path / "original.png"
    source.write_bytes(b"test-image")
    db = Database(tmp_path / "data" / "db")
    repo = Repository(db)
    repo.save(Academy(name="Academy"), Theme(logo=str(source)), "en")
    source.unlink()
    from pathlib import Path

    assert Path(repo.theme().logo).read_bytes() == b"test-image"
    repo.save(repo.academy(), repo.theme(), "fr")
    assert repo.language() == "fr"
    db.close()


def test_invalid_time_is_rejected():
    with pytest.raises(ValueError, match="hours_invalid"):
        Academy(name="Academy", opens="garbage").validate()
