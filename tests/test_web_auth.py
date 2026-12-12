from src.web_auth import auth_required, password_matches


def test_password_matches_only_the_configured_password():
    assert password_matches(
        "correct horse battery staple", "correct horse battery staple"
    )
    assert not password_matches("wrong", "correct horse battery staple")
    assert not password_matches("", None)
    assert not password_matches("", "")


def test_auth_is_opt_in_and_ignores_legacy_render_flags():
    assert not auth_required({"RENDER": "true"})
    assert not auth_required({})
    assert not auth_required(
        {
            "CARTSENSE_REQUIRE_AUTH": "true",
            "CARTSENSE_ACCESS_PASSWORD": "sample secret",
        }
    )
    assert auth_required({"CARTSENSE_ENABLE_AUTH": "true"})
