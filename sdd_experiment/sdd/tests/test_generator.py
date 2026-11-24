import unittest
from pathlib import Path

from sdd.contract import ContractModel
from sdd.generator import render_builtin


class GeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.model = ContractModel(
            id="api",
            path=Path("openapi.json"),
            format="openapi",
            operations={
                "getWord": {
                    "method": "get",
                    "path": "/words/{lemma}",
                    "_summary": "Get word",
                    "parameters": [
                        {"name": "lemma", "in": "path", "required": True, "schema": {"type": "string"}}
                    ],
                    "responses": {"200": {"description": "OK", "schema": {"type": "object"}}},
                }
            },
            schemas={
                "WordEntry": {
                    "type": "object",
                    "required": ["lemma"],
                    "properties": {
                        "lemma": {"type": "string"},
                        "confidence": {"type": "number"},
                    },
                }
            },
            document={},
        )

    def test_operation_stub_contains_signature_and_route(self) -> None:
        text = render_builtin("operation_stub", self.model, {"operation_id": "getWord"})
        self.assertIsNotNone(text)
        self.assertIn("def getWord(lemma: str)", text)
        self.assertIn("GET /words/{lemma}", text)

    def test_schema_model_distinguishes_required_and_optional(self) -> None:
        text = render_builtin("schema_model", self.model, {"schema_name": "WordEntry"})
        self.assertIsNotNone(text)
        self.assertIn("lemma: str", text)
        self.assertIn("confidence: Optional[float] = None", text)

    def test_operation_doc_renders_tables(self) -> None:
        text = render_builtin("operation_doc", self.model, {"operation_id": "getWord"})
        self.assertIsNotNone(text)
        self.assertIn("| Name | In | Required | Type |", text)
        self.assertIn("lemma", text)

    def test_unknown_generator_returns_none(self) -> None:
        self.assertIsNone(render_builtin("nope", self.model, {}))


if __name__ == "__main__":
    unittest.main()
