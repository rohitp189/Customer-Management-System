from cms import auth


def test_hash_and_check():
    h = auth.hash_password("Secret@123")
    assert h != "Secret@123"
    assert auth.check_password("Secret@123", h)
    assert not auth.check_password("wrong", h)


def test_check_password_handles_missing_or_bad_hash():
    assert not auth.check_password("anything", None)
    assert not auth.check_password("anything", "not-a-hash")


def test_password_rules():
    assert auth.password_problems("Strong@123") == []
    assert set(auth.password_problems("weak")) >= {"at least 8 characters", "a number", "an uppercase letter"}


def test_temporary_password_is_strong():
    for _ in range(20):
        assert auth.password_problems(auth.temporary_password()) == []


def test_reset_codes():
    code = auth.new_reset_code()
    assert len(code) == 6 and code.isdigit()
    assert auth.code_matches(code, auth.hash_code(code))
    assert not auth.code_matches("000000" if code != "000000" else "111111", auth.hash_code(code))


def test_validators():
    assert auth.valid_email("a.b@example.com") and not auth.valid_email("nope@")
    assert auth.valid_phone("+91 98765 43210") and not auth.valid_phone("abc")
    assert auth.valid_username("rohit_1") and not auth.valid_username("a b")
    assert not auth.valid_username("x'; DROP TABLE users;--")
