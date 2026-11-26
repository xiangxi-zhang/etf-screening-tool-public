import numpy as np

from scripts.suitability import (
    classify_volatility,
    classify_drawdown,
    classify_etf_risk,
    parse_client_risk_level,
    check_risk_mismatch,
    check_single_concentration,
    check_high_risk_concentration,
)

passed = 0
failed = 0


def check(name, func, args, expected):
    global passed, failed

    try:
        actual = func(*args)
        if actual == expected and type(actual) is type(expected):
            passed += 1
            print(f"PASS: {name}")
        else:
            failed += 1
            print(f"FAIL: {name}, expected={expected}, actual={actual}")
    except Exception as error:
        failed += 1
        print(f"FAIL: {name}, {error}")


def check_error(name, func, args, error_type):
    global passed, failed

    try:
        func(*args)
    except error_type:
        passed += 1
        print(f"PASS: {name}")
    except Exception as error:
        failed += 1
        print(f"FAIL: {name}, unexpected {type(error).__name__}")
    else:
        failed += 1
        print(f"FAIL: {name}, no exception")


print("\n=== A. Rating Regression ===")

for value, expected in [
    (0.04, 1), (0.05, 2), (0.10, 3),
    (0.20, 4), (0.30, 4), (0.31, 5)
]:
    check(
        f"Volatility {value}",
        classify_volatility, (value,), expected
    )

for value, expected in [
    (-0.04, 1), (-0.05, 2), (-0.10, 3),
    (-0.20, 4), (-0.35, 4), (-0.36, 5)
]:
    check(
        f"Drawdown {value}",
        classify_drawdown, (value,), expected
    )

check("Final rating", classify_etf_risk, (0.15, -0.40), 5)


print("\n=== B. Client Risk Parsing ===")

for level in range(1, 6):
    check(
        f"C{level} mapping",
        parse_client_risk_level,
        (f"C{level}",),
        level
    )

for value in ["C0", "C6", "c2", "R2", " C2 ", ""]:
    check_error(
        f"Invalid label {value!r}",
        parse_client_risk_level,
        (value,),
        ValueError
    )

for value in [None, 2, np.nan]:
    check_error(
        f"Invalid type {value!r}",
        parse_client_risk_level,
        (value,),
        TypeError
    )


print("\n=== C. Risk Mismatch ===")

for c in range(1, 6):
    for r in range(1, 6):
        check(
            f"R{r} vs C{c}",
            check_risk_mismatch,
            (r, c),
            r > c
        )

check(
    "NumPy integer compatibility",
    check_risk_mismatch,
    (np.int64(5), np.int64(2)),
    True
)

for args in [(6, 2), (3, 0)]:
    check_error(
        f"Invalid level {args}",
        check_risk_mismatch,
        args,
        ValueError
    )

for args in [
    ("R4", 2), (4, "C2"),
    (True, 1), (4, 2.0),
    (np.bool_(True), 2)
]:
    check_error(
        f"Invalid risk type {args}",
        check_risk_mismatch,
        args,
        TypeError
    )


print("\n=== D. Single Concentration ===")

for weight, expected in [
    (0, False),
    (0.25, False),
    (0.3999, False),
    (0.40, False),
    (0.4000000000000001, False),
    (0.4000001, True),
    (0.41, True),
    (0.50, True),
    (1.0, True)
]:
    check(
        f"Single weight {weight}",
        check_single_concentration,
        (weight,),
        expected
    )

for weight in [
    np.nan, float("inf"), float("-inf"), -0.01, 1.01
]:
    check_error(
        f"Invalid weight {weight}",
        check_single_concentration,
        (weight,),
        ValueError
    )

for weight in [None, True, "0.40", np.bool_(True)]:
    check_error(
        f"Invalid weight type {weight!r}",
        check_single_concentration,
        (weight,),
        TypeError
    )


print("\n=== E. High-Risk Concentration ===")

portfolios = [
    ("Exactly 30%",
     [(4, 0.20), (5, 0.10), (2, 0.70)], False),

    ("35% exposure",
     [(4, 0.20), (5, 0.15), (2, 0.65)], True),

    ("No high-risk holdings",
     [(1, 0.40), (2, 0.60)], False),

    ("100% high-risk",
     [(5, 1.0)], True),

    ("Floating-point boundary",
     [(4, 0.30000000000000004), (2, 0.70)], False),

    ("Real excess",
     [(4, 0.3000001), (2, 0.6999999)], True),

    ("Zero-weight high-risk",
     [(5, 0.0), (2, 1.0)], False)
]

for name, holdings, expected in portfolios:
    check(
        name,
        check_high_risk_concentration,
        (holdings,),
        expected
    )

invalid_portfolios = [
    ("Empty", [], ValueError),
    ("Incomplete portfolio", [(4, 0.20), (2, 0.70)], ValueError),
    ("Excess total weight", [(4, 0.50), (2, 0.60)], ValueError),
    ("Invalid risk level", [(6, 1.0)], ValueError),
    ("Invalid low-risk weight", [(4, 0.30), (2, np.nan)], ValueError),
    ("Negative weight", [(4, -0.1), (2, 1.0)], ValueError),
    ("Weight above 100%", [(4, 1.01)], ValueError),
    ("Malformed record", [(4,)], ValueError),
    ("Invalid record type", [4], TypeError),
    ("Invalid portfolio type", None, TypeError),
    ("Boolean rating", [(True, 1.0)], TypeError),
    ("Boolean weight", [(4, True)], TypeError)
]

for name, holdings, error_type in invalid_portfolios:
    check_error(
        name,
        check_high_risk_concentration,
        (holdings,),
        error_type
    )


print("\n=== F. Integration ===")

product = classify_etf_risk(0.25, -0.28)
client = parse_client_risk_level("C2")

check(
    "Integrated risk mismatch",
    check_risk_mismatch,
    (product, client),
    True
)

check(
    "Integrated single concentration",
    check_single_concentration,
    (0.50,),
    True
)

check(
    "Integrated high-risk concentration",
    check_high_risk_concentration,
    ([(product, 0.50), (2, 0.50)],),
    True
)

print("\n==========================")
print(f"PASSED: {passed}")
print(f"FAILED: {failed}")
print("==========================")

if failed:
    raise SystemExit(1)
