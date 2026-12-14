from datetime import date

import pytest

from run import parse_args


def test_parse_args_reads_client_and_date():
    args = parse_args(["--client", "albert", "--date", "2025-05-07"])
    assert args.client == "albert"
    assert args.date == date(2025, 5, 7)


def test_parse_args_rejects_bad_date():
    with pytest.raises(SystemExit):
        parse_args(["--client", "albert", "--date", "07/05/2025"])
