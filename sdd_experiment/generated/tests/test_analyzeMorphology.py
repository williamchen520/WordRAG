"""SDD-PROVENANCE: delta=delta-001 digest=f969fe5cc1c1 generator=local-ref@v1 rules=CTX-001,SCOPE-001,PROV-001,SCH-001,ACC-001,ACC-002,DELTA-001,DELTA-002,IDEM-001

Generated contract test skeleton for analyzeMorphology."""

from generated.contracts.analyzeMorphology import analyzeMorphology


def test_analyzeMorphology_contract_shape() -> None:
    """Keep this in sync with the operation contract."""
    assert callable(analyzeMorphology)
