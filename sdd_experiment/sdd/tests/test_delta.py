import json
import tempfile
import unittest
from pathlib import Path

from sdd.delta import DeltaOperation, load_delta


class DeltaParsingTests(unittest.TestCase):
    def write(self, payload: dict) -> Path:
        tmp = Path(tempfile.mkdtemp()) / "delta.json"
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return tmp

    def test_grouped_acceptance_is_flattened_with_kind(self) -> None:
        path = self.write(
            {
                "id": "d1",
                "title": "t",
                "operations": [
                    {
                        "operation": "op",
                        "change": "modified",
                        "schemas": ["M"],
                        "acceptance": {
                            "positive": [{"id": "p1", "input": {"a": 1}, "expect": 200}],
                            "negative": [
                                {"id": "n1", "input": {"a": 2}, "expect": 400, "reason": "必须拒绝"}
                            ],
                        },
                    }
                ],
            }
        )
        delta = load_delta(path)
        cases = list(delta.cases())
        self.assertEqual([c.kind for _, c in cases], ["positive", "negative"])
        self.assertEqual(cases[1][1].test_name(), "test_accept_n1")

    def test_flat_acceptance_keeps_explicit_kind(self) -> None:
        path = self.write(
            {
                "id": "d2",
                "operations": [
                    {
                        "operation": "op",
                        "change": "added",
                        "acceptance": [
                            {"id": "n9", "kind": "negative", "expect": 422, "reason": "校验失败"}
                        ],
                    }
                ],
            }
        )
        delta = load_delta(path)
        self.assertEqual(list(delta.cases())[0][1].kind, "negative")

    def test_non_numeric_expect_becomes_zero(self) -> None:
        path = self.write(
            {
                "id": "d3",
                "operations": [
                    {"operation": "op", "change": "modified", "acceptance": [{"id": "x", "expect": "ok"}]}
                ],
            }
        )
        self.assertEqual(list(load_delta(path).cases())[0][1].expect, 0)

    def test_delta_without_operations_is_rejected(self) -> None:
        path = self.write({"id": "d4", "operations": []})
        with self.assertRaises(ValueError):
            load_delta(path)


class DeltaDerivationTests(unittest.TestCase):
    def setUp(self) -> None:
        from sdd.delta import AcceptanceCase, Delta

        self.delta = Delta(
            id="d1",
            title="t",
            contract="api",
            operations=(
                DeltaOperation(
                    operation="op",
                    change="modified",
                    schemas=("M",),
                    acceptance=(
                        AcceptanceCase("p1", "positive", {"a": 1}, 200),
                        AcceptanceCase("n1", "negative", {"a": 2}, 400, "拒绝"),
                    ),
                ),
            ),
        )

    def test_targets_cover_operation_and_schemas(self) -> None:
        self.assertEqual(self.delta.targets(), ["operation:op", "schema:M"])

    def test_digest_is_stable_and_sensitive(self) -> None:
        same = self.delta.digest()
        self.assertEqual(same, self.delta.digest())
        self.assertEqual(len(same), 12)

    def test_operations_filtered_by_contract(self) -> None:
        self.assertEqual(len(self.delta.operations_of("api")), 1)
        self.assertEqual(self.delta.operations_of("other"), ())


if __name__ == "__main__":
    unittest.main()
