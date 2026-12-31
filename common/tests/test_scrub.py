import getpass
import os
import socket

from aisec_common.scrub import scrub

HOME_ROOT = "/" + "Users" + "/"


def test_home_path_becomes_tilde():
    home = os.path.expanduser("~")
    assert scrub(f"saved to {home}/x/y.txt") == "saved to ~/x/y.txt"


def test_other_user_path():
    assert scrub(f"open {HOME_ROOT}someone/file") == "open ~/file"


def test_account_id_and_arn():
    acct = "1234" + "5678" + "9012"
    arn = "arn" + ":aws:iam::" + acct + ":role/Demo"
    out = scrub(f"account {acct} role {arn} end")
    assert acct not in out and "arn" + ":aws" not in out
    assert "<ACCOUNT_ID>" in out and "<ARN>" in out


def test_longer_numbers_are_left_alone():
    n = "1234567890123"  # 13 digits
    assert scrub(n) == n


def test_hostname_and_user():
    host = socket.gethostname()
    user = getpass.getuser()
    out = scrub(f"host {host} user {user}")
    if len(host) > 2:
        assert host not in out
    if len(user) > 2:
        assert f" {user}" not in out
