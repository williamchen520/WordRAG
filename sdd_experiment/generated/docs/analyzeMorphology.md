<!-- SDD-PROVENANCE: delta=delta-001 digest=f969fe5cc1c1 generator=local-ref@v1 rules=CTX-001,SCOPE-001,PROV-001,SCH-001,ACC-001,ACC-002,DELTA-001,DELTA-002,IDEM-001 -->

# analyzeMorphology

- Method: `POST`
- Path: `/api/analyze_morphology`
- Summary: 基于分类槽的构词法分析

## Parameters

| Name | In | Required | Type |
| --- | --- | --- | --- |
| _none_ | | | |

## Responses

| Status | Schema |
| --- | --- |
| 200 | MorphologyAnalysis |
| 400 | ErrorResponse |
| 500 | ErrorResponse |
