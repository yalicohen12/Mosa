"""The OpenAPI -> zod generator (scripts/api_codegen.py) maps pydantic's JSON Schema subset and refuses anything else."""
import pytest

from scripts.api_codegen import CodegenError, generate, zod


def test_scalars_nullable_optional_and_defaults():
    s = {"type": "object", "required": ["a"], "properties": {
        "a": {"type": "integer"},
        "b": {"anyOf": [{"type": "number"}, {"type": "null"}]},          # optional, nullable
        "c": {"type": "string", "default": "x"},                          # has a default: always sent -> required
        "d": {"type": "array", "prefixItems": [{"type": "string"}, {"type": "number"}]},
        "e": {"type": "object", "additionalProperties": {"type": "boolean"}},
        "f": {"enum": ["low", "high"]},
        "g": {"const": "ready"},
    }}
    out = zod(s)
    assert '"a": z.int()' in out
    assert '"b": z.optional(z.nullable(z.number()))' in out
    assert '"c": z.string()' in out
    assert '"d": z.optional(z.tuple([z.string(), z.number()]))' in out
    assert '"e": z.optional(z.record(z.string(), z.boolean()))' in out
    assert '"f": z.optional(z.enum(["low", "high"]))' in out
    assert '"g": z.optional(z.literal("ready"))' in out


def test_unknown_constructs_fail_loudly():
    with pytest.raises(CodegenError):
        zod({"type": "string", "pattern": "x", "not": {"type": "null"}, "if": {}})
    with pytest.raises(CodegenError):
        zod({"$ref": "#/definitions/Elsewhere"})


def test_components_ordered_and_cycles_rejected():
    spec = {"components": {"schemas": {"B": {"type": "object", "properties": {"a": {"$ref": "#/components/schemas/A"}}},
                                       "A": {"type": "integer"}}}, "paths": {}}
    out = generate(spec)
    assert out.index("export const A ") < out.index("export const B ")
    cyc = {"components": {"schemas": {"A": {"type": "object", "properties": {"b": {"$ref": "#/components/schemas/B"}}},
                                      "B": {"type": "object", "properties": {"a": {"$ref": "#/components/schemas/A"}}}}}, "paths": {}}
    with pytest.raises(CodegenError, match="recursive"):
        generate(cyc)


def test_operation_responses_named_after_operation_id():
    spec = {"components": {"schemas": {}}, "paths": {"/api/x": {"get": {"operationId": "get_thing", "responses": {
        "200": {"content": {"application/json": {"schema": {"type": "boolean"}}}}}}}}}
    out = generate(spec)
    assert "export const getThingResponse = z.boolean()" in out and "export type GetThingResponse" in out
    dup = {"components": {"schemas": {}}, "paths": {"/a": {"get": {"operationId": "x", "responses": {}}}, "/b": {"get": {"operationId": "x", "responses": {}}}}}
    with pytest.raises(CodegenError, match="duplicate"):
        generate(dup)
