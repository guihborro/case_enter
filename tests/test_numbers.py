from src.qa.numbers import appears_in, numbers_in_text, readings


def test_brazilian_and_us_formats():
    assert readings("83.267,36") == {83267.36}
    assert readings("386,858.82") == {386858.82}
    assert readings("29,05") == {29.05}
    assert readings("8.91") == {8.91}
    assert readings("1642") == {1642.0}


def test_ambiguous_token_keeps_both_readings():
    assert readings("1,642") == {1.642, 1642.0}
    assert readings("30.000") == {30.0, 30000.0}


def test_numbers_in_text_ignores_currency_and_sign():
    numbers = numbers_in_text("Posição R$27,812.04 | Rentabilidade -41,7% | Qtd 1642")
    assert appears_in(27812.04, numbers)
    assert appears_in(-41.7, numbers)
    assert appears_in(1642, numbers)
    assert not appears_in(27812.4, numbers)
