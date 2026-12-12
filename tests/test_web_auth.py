from src.web_auth import password_matches


def test_password_matches_only_the_configured_password():
    assert password_matches(
        "correct horse battery staple", "correct horse battery staple"
    )
    assert not password_matches("wrong", "correct horse battery staple")
    assert not password_matches("", None)
    assert not password_matches("", "")
