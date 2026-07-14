# Converge Archive Index

## Decision

- value: 可执行
- type: reviewer-verdict
- event: [event](evidence/events/00000018-41fafab0-bb96-422a-93aa-3a06a5e54d5d.json)

## Integrity & Threat Boundary

- schema: `converge.archive 1.0`
- status: archived only when this directory is under the canonical done root and `check` reports valid
- guarantee: archive-time internal consistency, structural integrity, and traceable declared provenance
- does not guarantee: historical truth or resistance to a same-permission writer rewriting the whole archive and Git history

## Degradations

- model-provenance:inherited
- model-provenance:unavailable
- permissions:acl-confidentiality-not-verified

## Revision Timeline

- current: r1

## Event Timeline

- 0001 `invocation-started` [2ee4006b-5b10-4562-a0e6-4f83bc0733cd](evidence/events/00000001-2ee4006b-5b10-4562-a0e6-4f83bc0733cd.json)
- 0002 `invocation-terminal` [8038b18e-b328-4bb2-a895-984db0cff896](evidence/events/00000002-8038b18e-b328-4bb2-a895-984db0cff896.json)
- 0003 `invocation-started` [3929f0a9-a11e-462c-aede-ea5e6536fd45](evidence/events/00000003-3929f0a9-a11e-462c-aede-ea5e6536fd45.json)
- 0004 `invocation-terminal` [a655030a-403f-4943-b464-66ffa32a8090](evidence/events/00000004-a655030a-403f-4943-b464-66ffa32a8090.json)
- 0005 `invocation-started` [1e607278-e284-4ac8-b6ed-bef034537197](evidence/events/00000005-1e607278-e284-4ac8-b6ed-bef034537197.json)
- 0006 `invocation-terminal` [a267f81c-8a46-4a33-8434-0d312895519e](evidence/events/00000006-a267f81c-8a46-4a33-8434-0d312895519e.json)
- 0007 `invocation-started` [517cd8ec-a8b8-47d9-bced-2c071de14ba1](evidence/events/00000007-517cd8ec-a8b8-47d9-bced-2c071de14ba1.json)
- 0008 `invocation-started` [316b06ac-1a6f-4fba-be21-8d01ed24385a](evidence/events/00000008-316b06ac-1a6f-4fba-be21-8d01ed24385a.json)
- 0009 `invocation-terminal` [39a7f9a9-d50f-4415-ad69-8ca426a79041](evidence/events/00000009-39a7f9a9-d50f-4415-ad69-8ca426a79041.json)
- 0010 `invocation-started` [88a47a99-0a6f-4fb8-af15-a746ed28a8d8](evidence/events/00000010-88a47a99-0a6f-4fb8-af15-a746ed28a8d8.json)
- 0011 `invocation-started` [47a6b98a-cddb-4d16-979c-9636a5c74b39](evidence/events/00000011-47a6b98a-cddb-4d16-979c-9636a5c74b39.json)
- 0012 `invocation-terminal` [fbab2240-cdae-46d7-b9c3-57399d5a89b4](evidence/events/00000012-fbab2240-cdae-46d7-b9c3-57399d5a89b4.json)
- 0013 `invocation-started` [b44cde81-9f61-4658-8465-184e7a6433dc](evidence/events/00000013-b44cde81-9f61-4658-8465-184e7a6433dc.json)
- 0014 `invocation-terminal` [ba98bded-62ff-4f81-8471-8a7e55fe5b62](evidence/events/00000014-ba98bded-62ff-4f81-8471-8a7e55fe5b62.json)
- 0015 `invocation-terminal` [a7e2b933-183b-49e9-9d29-cf91c9f11393](evidence/events/00000015-a7e2b933-183b-49e9-9d29-cf91c9f11393.json)
- 0016 `invocation-terminal` [5e4eec59-2f92-44e2-bc77-7c62dfbb6fc4](evidence/events/00000016-5e4eec59-2f92-44e2-bc77-7c62dfbb6fc4.json)
- 0017 `terminal-decision` [1ef923b2-3bca-4419-a150-a71331a9d646](evidence/events/00000017-1ef923b2-3bca-4419-a150-a71331a9d646.json)
- 0018 `terminal-decision` [41fafab0-bb96-422a-93aa-3a06a5e54d5d](evidence/events/00000018-41fafab0-bb96-422a-93aa-3a06a5e54d5d.json)

## Model Provenance

- `2ee4006b-5b10-4562-a0e6-4f83bc0733cd` invocation-started: requested=xiaomi/mimo-v2.5-pro; resolved=unavailable; evidence=pending; source=pending; reason=none
- `8038b18e-b328-4bb2-a895-984db0cff896` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=unavailable; source=none; reason=invocation-failed-before-resolution
- `3929f0a9-a11e-462c-aede-ea5e6536fd45` invocation-started: requested=xiaomi/mimo-v2.5-pro; resolved=unavailable; evidence=pending; source=pending; reason=none
- `a655030a-403f-4943-b464-66ffa32a8090` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=unavailable; source=none; reason=invocation-failed-before-resolution
- `1e607278-e284-4ac8-b6ed-bef034537197` invocation-started: requested=xiaomi/mimo-v2.5-pro; resolved=unavailable; evidence=pending; source=pending; reason=none
- `a267f81c-8a46-4a33-8434-0d312895519e` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=unavailable; source=none; reason=backend-does-not-expose
- `517cd8ec-a8b8-47d9-bced-2c071de14ba1` invocation-started: requested=anthropic/inherit; resolved=unavailable; evidence=pending; source=pending; reason=none
- `316b06ac-1a6f-4fba-be21-8d01ed24385a` invocation-started: requested=xiaomi/mimo-v2.5-pro; resolved=unavailable; evidence=pending; source=pending; reason=none
- `39a7f9a9-d50f-4415-ad69-8ca426a79041` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=unavailable; source=none; reason=backend-does-not-expose
- `88a47a99-0a6f-4fb8-af15-a746ed28a8d8` invocation-started: requested=anthropic/inherit; resolved=unavailable; evidence=pending; source=pending; reason=none
- `47a6b98a-cddb-4d16-979c-9636a5c74b39` invocation-started: requested=deepseek/deepseek-v4-pro; resolved=unavailable; evidence=pending; source=pending; reason=none
- `fbab2240-cdae-46d7-b9c3-57399d5a89b4` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=unavailable; source=none; reason=backend-does-not-expose
- `b44cde81-9f61-4658-8465-184e7a6433dc` invocation-started: requested=anthropic/inherit; resolved=unavailable; evidence=pending; source=pending; reason=none
- `ba98bded-62ff-4f81-8471-8a7e55fe5b62` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=inherited; source=parent_instance; reason=inherited-concrete-model-hidden
- `a7e2b933-183b-49e9-9d29-cf91c9f11393` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=inherited; source=parent_instance; reason=inherited-concrete-model-hidden
- `5e4eec59-2f92-44e2-bc77-7c62dfbb6fc4` invocation-terminal: requested=unavailable; resolved=unavailable; evidence=inherited; source=parent_instance; reason=inherited-concrete-model-hidden

## Artifact Provenance

- none

## Residual Risks

- same-writer-rewrite-undetectable

## Next Reads

- [Final round](round-2.md)
- [Retrospective](retrospective.md)
- [Terminal decision evidence](evidence/events/00000018-41fafab0-bb96-422a-93aa-3a06a5e54d5d.json)
