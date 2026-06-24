from koda.tools.permissions import is_dangerous


def test_detects_dangerous_commands():
    assert is_dangerous("rm -rf /tmp/*")
    assert is_dangerous("git push --force origin main")
    assert is_dangerous("DROP TABLE users")


def test_allows_safe_commands():
    assert not is_dangerous("ls -la")
    assert not is_dangerous("echo hello")
    assert not is_dangerous("git status")
