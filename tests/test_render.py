"""Render: variaveis tipadas, Jinja2 sandboxed, PII em templates e entradas hostis (robustez)."""

import pytest

from promptops.errors import DomainError
from promptops.render.pii import detect_pii
from promptops.render.renderer import check_template, render_template
from promptops.render.variables import validate_declarations, validate_values

DECLS = validate_declarations(
    [
        {"name": "customer_message", "type": "string", "required": True},
        {"name": "order_status", "type": "string", "required": False},
        {"name": "attempts", "type": "integer", "required": False},
    ]
)


def test_missing_required_variable_fails_explicitly():
    with pytest.raises(DomainError) as info:
        validate_values(DECLS, {})
    assert info.value.code == "missing_variable"
    assert info.value.message == "missing_variable: customer_message"
    assert info.value.status == 422


def test_wrong_type_fails_explicitly_without_coercion():
    with pytest.raises(DomainError) as info:
        validate_values(DECLS, {"customer_message": 42})
    assert info.value.code == "invalid_variable_type"
    assert info.value.details["variable"] == "customer_message"


def test_integer_is_not_accepted_as_string_or_bool():
    with pytest.raises(DomainError):
        validate_values(DECLS, {"customer_message": "ok", "attempts": "3"})
    with pytest.raises(DomainError):
        validate_values(DECLS, {"customer_message": "ok", "attempts": True})


def test_optional_variable_may_be_omitted_or_null():
    values = validate_values(DECLS, {"customer_message": "ola", "order_status": None})
    assert values["customer_message"] == "ola"
    assert values["order_status"] is None


def test_undeclared_variable_in_template_is_rejected():
    with pytest.raises(DomainError) as info:
        check_template("Ola {{ nome }}", {"customer_message"})
    assert info.value.code == "undeclared_variable"


def test_sandboxed_render_blocks_attribute_escape():
    values = validate_values(DECLS, {"customer_message": "x"})
    with pytest.raises(DomainError):
        render_template("{{ ''.__class__.__mro__ }}", values)


def test_render_uses_strict_undefined_for_missing_names():
    with pytest.raises(DomainError) as info:
        render_template("{{ nao_existe }}", {})
    assert info.value.code == "render_failed"


def test_render_is_deterministic_for_same_values():
    values = validate_values(DECLS, {"customer_message": "Onde esta #AB-1000?"})
    first = render_template("Cliente: {{ customer_message }}", values)
    second = render_template("Cliente: {{ customer_message }}", values)
    assert first == second == "Cliente: Onde esta #AB-1000?"


@pytest.mark.parametrize(
    "template, kind",
    [
        ("Contacta cliente@example.com para ajuda", "email"),
        ("Liga para +351 912 345 678 hoje", "telefone"),
        ("O NIF e 123456789 do cliente", "nif"),
    ],
)
def test_pii_is_detected_in_templates(template, kind):
    kinds = [finding.kind for finding in detect_pii(template)]
    assert kind in kinds


def test_pii_detector_does_not_report_plain_order_ids():
    assert detect_pii("Encomenda AB-1000 em processamento") == []


def test_validate_declarations_rejects_hostile_shapes_with_domain_error():
    for raw in (
        None,
        "string",
        [1, 2],
        [{"name": "../x", "type": "string"}],
        [{"name": "a", "type": "exec"}],
        [{"name": "a", "type": "string", "required": "sim"}],
    ):
        with pytest.raises(DomainError) as info:
            validate_declarations(raw)
        assert info.value.code == "invalid_variables"


def test_detect_pii_never_raises_on_non_string_input():
    for value in (None, 12, ["a"], {"x": 1}):
        assert detect_pii(value) == []
