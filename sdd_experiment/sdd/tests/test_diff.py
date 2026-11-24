import copy
import unittest
from pathlib import Path

from sdd.contract import ContractModel
from sdd.diff import ADDITIVE, BREAKING, INFO, diff_contract, summarize


def _model(operations=None, schemas=None) -> ContractModel:
    return ContractModel(
        id="api",
        path=Path("openapi.json"),
        format="openapi",
        operations=operations or {},
        schemas=schemas or {},
        document={},
    )


class DiffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.op = {
            "method": "get",
            "path": "/words/{lemma}",
            "_summary": "Get word",
            "parameters": [
                {
                    "name": "lemma",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }
            ],
            "requestBody": None,
            "responses": {"200": {"description": "OK", "schema": {"type": "object"}}},
            "security": [],
        }
        self.schema = {
            "type": "object",
            "required": ["lemma"],
            "properties": {"lemma": {"type": "string"}},
        }
        self.model = _model({"getWord": self.op}, {"WordEntry": self.schema})

    def test_self_diff_is_empty(self) -> None:
        changes = diff_contract(
            "api",
            {"operations": self.model.operations, "schemas": self.model.schemas},
            self.model,
        )
        self.assertEqual(changes, [])

    def test_added_operation_is_additive(self) -> None:
        after = copy.deepcopy(self.model)
        after.operations["listWords"] = {**self.op, "method": "get", "path": "/words"}
        changes = diff_contract(
            "api", {"operations": self.model.operations, "schemas": {}}, after
        )
        self.assertTrue(any(c.level == ADDITIVE and c.kind == "operation.added" for c in changes))

    def test_removed_operation_is_breaking(self) -> None:
        after = _model({}, {})
        changes = diff_contract(
            "api", {"operations": {"getWord": self.op}, "schemas": {}}, after
        )
        self.assertTrue(any(c.level == BREAKING and c.kind == "operation.removed" for c in changes))

    def test_new_required_schema_field_is_breaking(self) -> None:
        after = copy.deepcopy(self.model)
        after.schemas["WordEntry"]["required"].append("language")
        changes = diff_contract(
            "api", {"operations": {}, "schemas": {"WordEntry": self.schema}}, after
        )
        self.assertTrue(any(c.level == BREAKING and c.kind == "schema.required_added" for c in changes))

    def test_removed_enum_value_is_breaking(self) -> None:
        before = {"type": "string", "enum": ["en", "zh"]}
        after_model = _model({}, {"Lang": {"type": "string", "enum": ["en"]}})
        changes = diff_contract("api", {"operations": {}, "schemas": {"Lang": before}}, after_model)
        self.assertTrue(any(c.kind == "schema.enum_value_removed" for c in changes))

    def test_description_only_change_is_informational(self) -> None:
        after = copy.deepcopy(self.model)
        after.operations["getWord"]["_summary"] = "Get word entry"
        after.schemas["WordEntry"]["_description"] = "A word"
        changes = diff_contract(
            "api",
            {
                "operations": {"getWord": self.op},
                "schemas": {"WordEntry": self.schema},
            },
            after,
        )
        self.assertTrue(changes)
        self.assertTrue(all(c.level == INFO for c in changes))
        self.assertEqual(summarize(changes)[BREAKING], 0)

    def test_new_required_parameter_is_breaking(self) -> None:
        after = copy.deepcopy(self.model)
        after.operations["getWord"]["parameters"].append(
            {
                "name": "token",
                "in": "query",
                "required": True,
                "schema": {"type": "string"},
            }
        )
        changes = diff_contract(
            "api", {"operations": {"getWord": self.op}, "schemas": {}}, after
        )
        self.assertTrue(any(c.kind == "operation.parameter_added" and c.level == BREAKING for c in changes))


if __name__ == "__main__":
    unittest.main()
