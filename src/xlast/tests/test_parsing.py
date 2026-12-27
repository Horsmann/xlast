import unittest

import pytest

from xlast import (
    Add,
    Boolean,
    Cell,
    Concatenate,
    Divide,
    Equal,
    FunctionCall,
    GreaterThan,
    Invoke,
    Lambda,
    LessThanOrEqual,
    Multiply,
    Name,
    Negate,
    NotEqual,
    Number,
    Percent,
    Power,
    Range,
    Subtract,
    Text,
    parse,
)

tc = unittest.TestCase()


def test_core_1() -> None:
    tc.assertEqual(Cell("A1"), parse("=A1"))


def test_core_2() -> None:
    formula = "=B3/B1"
    ast = parse(formula)
    tc.assertEqual(Divide(Cell("B3"), Cell("B1")), ast)


def test_core_3() -> None:
    formula = "=B3 * B1"
    ast = parse(formula)
    tc.assertEqual(Multiply(Cell("B3"), Cell("B1")), ast)


def test_core_4() -> None:
    formula = "=B3 - B1"
    ast = parse(formula)
    tc.assertEqual(Subtract(Cell("B3"), Cell("B1")), ast)


def test_core_5() -> None:
    formula = "=B3 + B1"
    ast = parse(formula)
    tc.assertEqual(Add(Cell("B3"), Cell("B1")), ast)


def test_core_6() -> None:
    ast = parse("=AA10 / b2 / C3")
    tc.assertEqual(Divide(Divide(Cell("AA10"), Cell("b2")), Cell("C3")), ast)


@pytest.mark.parametrize("formula", ["", "   ", "A1/B2"])
def test_missing_equals_sign(formula: str) -> None:
    with tc.assertRaises(ValueError) as error:
        parse(formula)
    tc.assertEqual("Expected '=' at the start of the formula", str(error.exception))


@pytest.mark.parametrize(
    "formula, operand",
    [
        ("=", ""),
        ("= /B2", ""),
        ("=A1/", ""),
        ("=A1//B2", ""),
        ("=A0", "A0"),
        ("=B", "B"),
        ("=1A", "1A"),
        ("=A1B2", "A1B2"),
    ],
)
def test_invalid_cell_reference(formula: str, operand: str) -> None:
    with tc.assertRaises(ValueError) as error:
        parse(formula)
    tc.assertEqual(f"Expected a cell reference, got {operand!r}", str(error.exception))


def test_addition_without_spaces() -> None:
    tc.assertEqual(Add(Cell("A1"), Cell("B2")), parse("=A1+B2"))


def test_multiplication_and_division_take_precedence() -> None:
    ast = parse("=A1+B2*C3-D4/E5")

    tc.assertEqual(
        Subtract(
            Add(Cell("A1"), Multiply(Cell("B2"), Cell("C3"))),
            Divide(Cell("D4"), Cell("E5")),
        ),
        ast,
    )


def test_equal_precedence_groups_left_to_right() -> None:
    ast = parse("=A1-B2+C3/D4*E5")

    tc.assertEqual(
        Add(
            Subtract(Cell("A1"), Cell("B2")),
            Multiply(Divide(Cell("C3"), Cell("D4")), Cell("E5")),
        ),
        ast,
    )


def test_complex_example_with_functions() -> None:
    ast = parse("=IF(B3/B1>0.5,SUM(C1:C5),0)")
    tc.assertEqual(
        FunctionCall(
            "IF",
            (
                GreaterThan(Divide(Cell("B3"), Cell("B1")), Number(0.5)),
                FunctionCall("SUM", (Range(Cell("C1"), Cell("C5")),)),
                Number(0),
            ),
        ),
        ast,
    )


def test_rounded_weighted_average() -> None:
    ast = parse("=ROUND(SUMPRODUCT(B2:B10,C2:C10)/SUM(C2:C10),2)")

    scores = Range(Cell("B2"), Cell("B10"))
    weights = Range(Cell("C2"), Cell("C10"))
    weighted_sum = FunctionCall("SUMPRODUCT", (scores, weights))
    total_weight = FunctionCall("SUM", (weights,))
    tc.assertEqual(
        FunctionCall("ROUND", (Divide(weighted_sum, total_weight), Number(2))),
        ast,
    )


def test_numeric_literal() -> None:
    tc.assertEqual(Number(1), parse("=1"))


def test_function_in_arithmetic() -> None:
    ast = parse("=SUM(A1 + 2, B2) * 3")
    tc.assertEqual(
        Multiply(
            FunctionCall("SUM", (Add(Cell("A1"), Number(2)), Cell("B2"))),
            Number(3),
        ),
        ast,
    )


def test_empty_argument_list() -> None:
    tc.assertEqual(FunctionCall("NOW", ()), parse("=NOW()"))


@pytest.mark.parametrize(
    "formula, message",
    [
        ("=SUM(A1", "Expected ')'"),
        ("=SUM(A1,)", "Expected a cell reference, got ''"),
        ("=A1:2", "Expected a cell reference, got '2'"),
        ("=A1)", "Unexpected token ')'"),
        ("=1.2.3", "Expected a cell reference, got '1.2.3'"),
    ],
)
def test_malformed_expression(formula: str, message: str) -> None:
    with tc.assertRaises(ValueError) as error:
        parse(formula)
    tc.assertEqual(message, str(error.exception))


def test_lambda_with_conditional_square_roots() -> None:
    ast = parse("=LAMBDA(x,IF(x>0,SQRT(1+x^2),-SQRT(-x)))(A1)")

    x = Name("x")
    positive = FunctionCall("SQRT", (Add(Number(1), Power(x, Number(2))),))
    otherwise = Negate(FunctionCall("SQRT", (Negate(x),)))
    body = FunctionCall("IF", (GreaterThan(x, Number(0)), positive, otherwise))
    tc.assertEqual(Invoke(Lambda((x,), body), (Cell("A1"),)), ast)


def test_lookup_with_absolute_sheet_references() -> None:
    ast = parse("=LOOKUP($S2,Rates!$A$2:$A$10,Rates!$B$2:$B$10)")

    thresholds = Range(Cell("Rates!$A$2"), Cell("$A$10"))
    rates = Range(Cell("Rates!$B$2"), Cell("$B$10"))
    tc.assertEqual(FunctionCall("LOOKUP", (Cell("$S2"), thresholds, rates)), ast)


# Intermediate analyst formulas


def test_sales_by_region_and_product() -> None:
    ast = parse(
        "=SUMIFS(Sales!$F$2:$F$5000,Sales!$B$2:$B$5000,$A2,Sales!$C$2:$C$5000,B$1)"
    )

    revenue = Range(Cell("Sales!$F$2"), Cell("$F$5000"))
    regions = Range(Cell("Sales!$B$2"), Cell("$B$5000"))
    products = Range(Cell("Sales!$C$2"), Cell("$C$5000"))
    tc.assertEqual(
        FunctionCall("SUMIFS", (revenue, regions, Cell("$A2"), products, Cell("B$1"))),
        ast,
    )


def test_missing_group_closing_parenthesis() -> None:
    with tc.assertRaises(ValueError) as error:
        parse("=2*(A1+B1")
    tc.assertEqual("Expected ')'", str(error.exception))


def test_compound_annual_growth_rate() -> None:
    ast = parse("=(F2/B2)^(1/(F$1-B$1))-1")

    growth_factor = Divide(Cell("F2"), Cell("B2"))
    years = Subtract(Cell("F$1"), Cell("B$1"))
    tc.assertEqual(
        Subtract(Power(growth_factor, Divide(Number(1), years)), Number(1)), ast
    )


def test_project_npv_with_initial_cash_flow_at_time_zero() -> None:
    ast = parse("=NPV($B$1,'Cash Flows'!C5:G5)+'Cash Flows'!B5")

    future_flows = Range(Cell("'Cash Flows'!C5"), Cell("G5"))
    present_value = FunctionCall("NPV", (Cell("$B$1"), future_flows))
    tc.assertEqual(Add(present_value, Cell("'Cash Flows'!B5")), ast)


# Advanced analyst formulas


def test_budget_lookup_by_department_and_month() -> None:
    ast = parse(
        "=INDEX(Budget!$B$2:$M$100,MATCH($A2,Budget!$A$2:$A$100,0),"
        "MATCH(B$1,Budget!$B$1:$M$1,0))"
    )

    budget = Range(Cell("Budget!$B$2"), Cell("$M$100"))
    departments = Range(Cell("Budget!$A$2"), Cell("$A$100"))
    months = Range(Cell("Budget!$B$1"), Cell("$M$1"))
    row = FunctionCall("MATCH", (Cell("$A2"), departments, Number(0)))
    column = FunctionCall("MATCH", (Cell("B$1"), months, Number(0)))
    tc.assertEqual(FunctionCall("INDEX", (budget, row, column)), ast)


def test_top_ten_invoices_over_threshold_by_amount() -> None:
    ast = parse("=TAKE(SORT(FILTER(A2:D5000,D2:D5000>$G$2),4,-1),10)")

    invoices = Range(Cell("A2"), Cell("D5000"))
    amounts = Range(Cell("D2"), Cell("D5000"))
    qualifying = FunctionCall("FILTER", (invoices, GreaterThan(amounts, Cell("$G$2"))))
    ranked = FunctionCall("SORT", (qualifying, Number(4), Negate(Number(1))))
    tc.assertEqual(FunctionCall("TAKE", (ranked, Number(10))), ast)


def test_gross_margin_on_net_sales_after_returns() -> None:
    ast = parse(
        "=LET(netSales,SUM(B2:B100)-SUM(C2:C100),IFERROR((netSales-SUM(D2:D100))/netSales,0))"
    )

    sales = FunctionCall("SUM", (Range(Cell("B2"), Cell("B100")),))
    returns = FunctionCall("SUM", (Range(Cell("C2"), Cell("C100")),))
    costs = FunctionCall("SUM", (Range(Cell("D2"), Cell("D100")),))
    net_sales = Name("netSales")
    margin = Divide(Subtract(net_sales, costs), net_sales)
    result = FunctionCall("IFERROR", (margin, Number(0)))
    tc.assertEqual(
        FunctionCall("LET", (net_sales, Subtract(sales, returns), result)), ast
    )


def test_let_bindings_are_visible_in_later_values() -> None:
    ast = parse("=LET(base,A1,total,BASE+B1,total)")

    total = Name("total")
    value = Add(Name("BASE"), Cell("B1"))
    tc.assertEqual(
        FunctionCall("LET", (Name("base"), Cell("A1"), total, value, total)), ast
    )


@pytest.mark.parametrize(
    "formula, message",
    [
        ("=LET(1)", "Expected a LET binding"),
        ("=LET(A1,1,A1)", "Invalid LET name 'A1'"),
        ("=LET(x,1)", "Expected ',' after LET value"),
        ("=LET(x,1,x", "Expected ')'"),
    ],
)
def test_invalid_let_arguments(formula: str, message: str) -> None:
    with tc.assertRaises(ValueError) as error:
        parse(formula)
    tc.assertEqual(message, str(error.exception))


@pytest.mark.parametrize("formula", ["=LET(x,x,1)", "=LET(x,1,x)+x"])
def test_let_name_outside_scope(formula: str) -> None:
    with tc.assertRaises(ValueError) as error:
        parse(formula)
    tc.assertEqual("Expected a cell reference, got 'x'", str(error.exception))


def test_customer_name_with_missing_id_fallback() -> None:
    ast = parse(
        '=XLOOKUP(A2,Customers!$A$2:$A$5000,Customers!$B$2:$B$5000,"Unknown customer")'
    )

    ids = Range(Cell("Customers!$A$2"), Cell("$A$5000"))
    names = Range(Cell("Customers!$B$2"), Cell("$B$5000"))
    args = (Cell("A2"), ids, names, Text("Unknown customer"))
    tc.assertEqual(FunctionCall("XLOOKUP", args), ast)


def test_volume_discount_by_minimum_order_quantity() -> None:
    ast = parse("=VLOOKUP(B2,Tiers!$A$2:$B$8,2,TRUE)")

    tiers = Range(Cell("Tiers!$A$2"), Cell("$B$8"))
    tc.assertEqual(
        FunctionCall("VLOOKUP", (Cell("B2"), tiers, Number(2), Boolean(True))), ast
    )


def test_unpaid_invoices_due_before_cutoff() -> None:
    ast = parse('=COUNTIFS(C2:C5000,">0",C2:C5000,"<"&$H$1,D2:D5000,"")')

    due_dates = Range(Cell("C2"), Cell("C5000"))
    paid_dates = Range(Cell("D2"), Cell("D5000"))
    cutoff = Concatenate(Text("<"), Cell("$H$1"))
    criteria = (due_dates, Text(">0"), due_dates, cutoff, paid_dates, Text(""))
    tc.assertEqual(FunctionCall("COUNTIFS", criteria), ast)


def test_average_order_value_for_online_channels() -> None:
    ast = parse('=AVERAGEIFS(F2:F5000,B2:B5000,"Online*",D2:D5000,"<>Cancelled")')

    amounts = Range(Cell("F2"), Cell("F5000"))
    channels = Range(Cell("B2"), Cell("B5000"))
    statuses = Range(Cell("D2"), Cell("D5000"))
    args = (amounts, channels, Text("Online*"), statuses, Text("<>Cancelled"))
    tc.assertEqual(FunctionCall("AVERAGEIFS", args), ast)


def test_visible_sales_excluding_hidden_rows() -> None:
    ast = parse("=SUBTOTAL(109,F2:F5000)")

    sales = Range(Cell("F2"), Cell("F5000"))
    tc.assertEqual(FunctionCall("SUBTOTAL", (Number(109), sales)), ast)


def test_distinct_customers_with_nonblank_ids() -> None:
    ast = parse('=ROWS(UNIQUE(FILTER(A2:A5000,A2:A5000<>"")))')

    ids = Range(Cell("A2"), Cell("A5000"))
    nonblank = FunctionCall("FILTER", (ids, NotEqual(ids, Text(""))))
    distinct = FunctionCall("UNIQUE", (nonblank,))
    tc.assertEqual(FunctionCall("ROWS", (distinct,)), ast)


def test_last_day_of_reporting_month() -> None:
    ast = parse("=EOMONTH(DATE($B$1,C$2,1),0)")

    first_day = FunctionCall("DATE", (Cell("$B$1"), Cell("C$2"), Number(1)))
    tc.assertEqual(FunctionCall("EOMONTH", (first_day, Number(0))), ast)


def test_working_days_to_resolve_ticket() -> None:
    ast = parse("=NETWORKDAYS(B2,C2,Holidays!$A$2:$A$20)")

    holidays = Range(Cell("Holidays!$A$2"), Cell("$A$20"))
    tc.assertEqual(FunctionCall("NETWORKDAYS", (Cell("B2"), Cell("C2"), holidays)), ast)


def test_monthly_loan_payment() -> None:
    ast = parse("=PMT($B$2/12,$B$3*12,-$B$4)")

    rate = Divide(Cell("$B$2"), Number(12))
    periods = Multiply(Cell("$B$3"), Number(12))
    principal = Negate(Cell("$B$4"))
    tc.assertEqual(FunctionCall("PMT", (rate, periods, principal)), ast)


def test_commission_on_sales_above_quota() -> None:
    ast = parse("=MAX(0,C2-B2)*5%")

    excess = Subtract(Cell("C2"), Cell("B2"))
    eligible = FunctionCall("MAX", (Number(0), excess))
    tc.assertEqual(Multiply(eligible, Percent(Number(5))), ast)


def test_reorder_flag_for_active_products() -> None:
    ast = parse('=IF(AND(B2<=C2,D2="Active"),"Reorder","")')

    low_stock = LessThanOrEqual(Cell("B2"), Cell("C2"))
    active = Equal(Cell("D2"), Text("Active"))
    condition = FunctionCall("AND", (low_stock, active))
    tc.assertEqual(FunctionCall("IF", (condition, Text("Reorder"), Text(""))), ast)


def test_standardize_imported_product_codes() -> None:
    ast = parse('=UPPER(TRIM(SUBSTITUTE(A2,CHAR(160)," ")))')

    nonbreaking_space = FunctionCall("CHAR", (Number(160),))
    replaced = FunctionCall("SUBSTITUTE", (Cell("A2"), nonbreaking_space, Text(" ")))
    trimmed = FunctionCall("TRIM", (replaced,))
    tc.assertEqual(FunctionCall("UPPER", (trimmed,)), ast)


def test_invoice_id_with_padded_sequence() -> None:
    ast = parse('="INV-"&TEXT(B2,"yyyymm")&"-"&TEXT(C2,"0000")')

    month = FunctionCall("TEXT", (Cell("B2"), Text("yyyymm")))
    sequence = FunctionCall("TEXT", (Cell("C2"), Text("0000")))
    prefix = Concatenate(Concatenate(Text("INV-"), month), Text("-"))
    tc.assertEqual(Concatenate(prefix, sequence), ast)


def test_flag_repeat_transactions_after_first_occurrence() -> None:
    ast = parse("=COUNTIF($A$2:A2,A2)>1")

    transactions = Range(Cell("$A$2"), Cell("A2"))
    occurrences = FunctionCall("COUNTIF", (transactions, Cell("A2")))
    tc.assertEqual(GreaterThan(occurrences, Number(1)), ast)


def test_full_cartons_needed_for_order() -> None:
    ast = parse("=ROUNDUP(B2/C2,0)")

    cartons = Divide(Cell("B2"), Cell("C2"))
    tc.assertEqual(FunctionCall("ROUNDUP", (cartons, Number(0))), ast)
