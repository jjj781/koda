"""沙箱检测测试。"""
import subprocess
from pathlib import Path

from koda.permissions.sandbox import detect_sandbox_root


def test_env_override(tmp_path):
    root = detect_sandbox_root(env_override=str(tmp_path))
    assert root == tmp_path.resolve()


def test_git_root(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    root = detect_sandbox_root(cwd=tmp_path)
    assert root == tmp_path.resolve()


def test_falls_back_to_cwd(tmp_path):
    root = detect_sandbox_root(cwd=tmp_path)
    assert root == tmp_path.resolve()
