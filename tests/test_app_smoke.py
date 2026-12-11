"""End-to-end Streamlit smoke test using temporary CI-only credentials."""
import base64
import hashlib
import json
import secrets
from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_dashboard_starts_and_renders_for_admin(tmp_path, monkeypatch):
    project_root = Path(__file__).resolve().parents[1]
    secrets_dir = project_root / ".streamlit"
    secrets_file = secrets_dir / "secrets.toml"
    secrets_dir.mkdir(exist_ok=True)
    previous_secrets = secrets_file.read_text(encoding="utf-8") if secrets_file.exists() else None

    salt = secrets.token_bytes(16)
    iterations = 100_000
    digest = hashlib.pbkdf2_hmac("sha256", b"ci-smoke-only-password", salt, iterations)
    secrets_file.write_text(
        "[auth]\n"
        'username = "be2rosh"\n'
        f"password_salt = {json.dumps(base64.b64encode(salt).decode('ascii'))}\n"
        f"password_hash = {json.dumps(base64.b64encode(digest).decode('ascii'))}\n"
        f"iterations = {iterations}\n",
        encoding="utf-8",
    )

    try:
        monkeypatch.chdir(project_root)
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'dashboard-smoke.db').as_posix()}")
        app = AppTest.from_file(str(project_root / "app.py"), default_timeout=30)
        app.session_state["authenticated"] = True
        app.session_state["user"] = {"username": "be2rosh", "name": "Admin"}
        assert (project_root / "assets" / "style.css").is_file()
        assert (project_root / "assets" / "login_header.html").is_file()
        assert (project_root / "assets" / "sidebar_brand.html").is_file()
        assert (project_root / "assets" / "page_context.html").is_file()
        app.run()

        assert not app.exception, "\n".join(str(error.value) for error in app.exception)
        assert any(element.value == "Sales Overview" for element in app.title)
        assert 'render_html_fragment("page_context.html"' not in (project_root / "app.py").read_text(encoding="utf-8")
        assert any(element.label == "WORKSPACE" for element in app.sidebar.radio)
        assert any(element.label == "Select Date Range" for element in app.date_input)
        rendered_filter_labels = {element.label for element in app.selectbox}
        assert {
            "Division", "Zone", "State", "City", "Employee Designation",
            "Employee Name", "Employee Code", "Client Type", "Sub Type",
        }.issubset(rendered_filter_labels)
        assert any("Import File" in element.label for element in app.sidebar.button)
        assert "Purchase Orders" in app.sidebar.radio[0].options

        app.session_state["workspace_page"] = "Purchase Orders"
        app.run()
        assert not app.exception, "\\n".join(str(error.value) for error in app.exception)
        assert any(element.label == "Upload Purchase Order / Cost Sheet Workbook (CSV or XLSX)" for element in app.file_uploader)
        assert any(element.label == "Download CSV Template" for element in app.download_button)
        assert any(
            element.label == "Enter PO Number or Logistics Vendor PO Number"
            for element in app.text_input
        )
    finally:
        if previous_secrets is None:
            secrets_file.unlink(missing_ok=True)
        else:
            secrets_file.write_text(previous_secrets, encoding="utf-8")
