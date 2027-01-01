import pytest
from pydantic import ValidationError


def test_shared_dotenv_keeps_legacy_settings_validation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("API_PORT", raising=False)
    (tmp_path / ".env").write_text(
        "APP_NAME=Formata\nDEBUG=false\nAPI_HOST=localhost\nAPI_PORT=8000\n"
        "API_KEYS=test\nUPLOAD_DIR=uploads\nOUTPUT_DIR=outputs\nERROR_DIR=errors\n"
        "MAX_FILE_SIZE=100\nAPPWRITE_API_KEY=unused\nGOOGLE_API_KEY=unused\n",
        encoding="utf-8",
    )
    from app.config.settings import Settings

    settings = Settings()
    assert settings.api_port == 8000
    assert "appwrite_api_key" not in settings.model_dump()
    assert "google_api_key" not in settings.model_dump()
    with pytest.raises(ValidationError) as error:
        Settings(api_port="sensitive-invalid-value")
    assert "sensitive-invalid-value" not in str(error.value)
