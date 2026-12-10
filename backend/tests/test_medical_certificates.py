from app.api.v1.endpoints.medical_certificates import _escape_html


def test_certificate_html_escapes_script_markup():
    assert _escape_html("<script>alert(1)</script>") == (
        "&lt;script&gt;alert(1)&lt;/script&gt;"
    )


def test_certificate_html_escapes_quotes_and_attribute_payloads():
    assert _escape_html('" onmouseover="alert(1)') == (
        "&quot; onmouseover=&quot;alert(1)"
    )


def test_certificate_html_escapes_ampersands():
    assert _escape_html("A & B") == "A &amp; B"
