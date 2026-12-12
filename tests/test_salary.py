from radar_vagas.salary import parse_salary


def test_usd_annual_range_with_k() -> None:
    salary = parse_salary("$60k - $75k")
    assert salary.min_value == 60_000
    assert salary.max_value == 75_000
    assert salary.currency == "USD"
    assert salary.period == "year"


def test_usd_monthly_range() -> None:
    salary = parse_salary("$3.5k–$5k/month")
    assert salary.min_value == 3_500
    assert salary.max_value == 5_000
    assert salary.currency == "USD"
    assert salary.period == "month"


def test_hourly_usd() -> None:
    salary = parse_salary("$14 - $20/hour")
    assert (salary.min_value, salary.max_value) == (14, 20)
    assert salary.period == "hour"
    assert salary.currency == "USD"


def test_brl_monthly_thousands() -> None:
    salary = parse_salary("R$ 4.500 - R$ 6.000")
    assert salary.min_value == 4_500
    assert salary.max_value == 6_000
    assert salary.currency == "BRL"
    assert salary.period == "month"


def test_brl_with_cents() -> None:
    salary = parse_salary("R$ 4.500,00")
    assert salary.min_value == 4_500
    assert salary.currency == "BRL"


def test_salary_without_number_does_not_count_as_value() -> None:
    salary = parse_salary("a combinar")
    assert salary.text == "a combinar"
    assert salary.min_value is None


def test_empty_salary() -> None:
    salary = parse_salary("  ")
    assert salary.text is None
    assert salary.min_value is None
