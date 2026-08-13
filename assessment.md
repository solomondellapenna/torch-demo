# Software Engineer \- Data Pipelines & Event Processing

## Programming Exercise Objectives

The objective of this exercise is to evaluate your ability to design and implement backend systems that acquire, process, and enrich multi-source data in a controlled, secure, and production-oriented environment.

At <http://Torch.AI> , engineers build systems that:

- ingest data from diverse internal and external sources
- normalize and enrich multi-source data into structured outputs
- support human-in-the-loop validation workflows
- operate continuously in dynamic, real-world environments
- enforce controlled access patterns and reduce attribution risk

This exercise allows you to demonstrate your ability to:

- build extensible data ingestion pipelines
- design connector/adaptor patterns for new data sources
- normalize and enrich multi-source data
- implement workflow stages including validation and promotion
- reason about operational security, access control, and attribution risk
- design systems that are reliable, scalable, and compliant

We are primarily evaluating your **system design, pipeline architecture, and security-aware engineering judgment**, not the completeness of the implementation.

---

## Expected Completion Time

Most candidates complete this exercise within **1–3 hours**.

We do not expect a production-ready system. If parts are incomplete, please explain:

- what you would build next
- assumptions you made
- tradeoffs you considered

---

## Use of External Tools

Candidates may use external tools, including AI-assisted development tools.

If you do, be prepared to explain:

- how your pipeline is structured
- how you handle unreliable or evolving data sources
- how your system enforces controlled access and validation
- how you designed for resilience and operational security

---

## Problem Scenario

You are building a **data acquisition and processing platform** that supports mission workflows.

The system must:

- ingest data from multiple internal and external sources
- normalize and enrich incoming data
- support configurable workflows for processing and validation
- allow human review before data is promoted for downstream use
- enforce controlled access patterns for external data collection
- operate reliably despite incomplete or inconsistent data

The system should assume:

- data sources may change frequently
- external sources may impose rate limits or monitoring
- some data may require validation before use
- attribution risk must be minimized when interacting with external sources
- failures must not expose sensitive system behavior

---

## Provided Dataset

### Source A (Internal JSON)

```
[
  {"id":"1","entity":"alpha","event":"movement","location":"A","timestamp":"2026-01-01T10:00:00Z"},
  {"id":"2","entity":"bravo","event":"signal","location":"B","timestamp":"2026-01-01T10:05:00Z"},
  {"id":"3","entity":"delta","event":"movement","location":"D","timestamp":"2026-01-01T10:30:00Z"},
  {"id":"X1","event":"alert","location":"A","timestamp":"2026-01-01T10:08:00Z"},
  {"id":"X2","entity":"alpha","event":"movement","location":"A","timestamp":"not-a-real-time"}
]
```

### Source B (Internal CSV)

```
event_id,entity_name,type,region,time
3,alpha,alert,A,2026-01-01T10:10:00Z
4,charlie,movement,C,2026-01-01T10:12:00Z
5,alpha,movement,A,2026-01-01 05:00:00 EST
6,,signal,B,2026-01-01T10:18:00Z
7,echo,alert,E,2026-01-01T10:25:00Z
```

### Source C (External / Simulated OSINT API)

Treat the JSON below as the response body of a hypothetical GET /external/events. Your connector should be HTTP-shaped, meaning it should be capable of calling a real endpoint, but you may inline or stub the response in your implementation.

```
[
  {"identifier":"5","text":"possible coordination between alpha and bravo","time":"2026-01-01T10:15:00Z"},
  {"identifier":"6","text":"movement of bravo detected near region C","time":"2026-01-01T10:20:00Z"},
  {"identifier":"7","text":"alert observed for entity foxtrot in region F","time":"2026-01-01T10:35:00Z","confidence":0.42},
  {"identifier":"8","text":"movement of charlie observed near region C","time":"2026-01-01T10:12:00Z"}
]
```


Adversarial Cases In This Dataset

The dataset above contains the following planted issues. Your pipeline's behavior on each is part of how we will grade your submission:

- Source A id "X1" is missing the required `entity` field → must be quarantined, not promoted.
- Source A id "X2" has an unparseable timestamp → must be quarantined, not promoted.
- Source B event\_id 5 uses a non-UTC timestamp ("2026-01-01 05:00:00 EST") → must be normalized to UTC (10:00:00Z).
- Source B event\_id 5, after normalization, is the same logical event as Source A id "1" (entity=alpha, type=movement, region=A, time=10:00:00Z) → must be deduplicated into a single promoted record that lists both sources.
- Source B event\_id 6 is missing `entity_name` → must be quarantined.
- Source C identifier "8" describes the same logical event as Source B event\_id 4 (charlie, movement, region C, 10:12:00Z) → must be deduplicated, and the free-text description from Source C should enrich the merged record.
- Source C identifier "7" introduces a new field (`confidence`) not present on other records → schema drift must not break ingestion.
- Source C identifier "7" references entity "foxtrot," which appears in no other source → must still be promoted with entity extracted from text.
- Source C identifier "5" mentions multiple entities ("alpha" and "bravo") in free text → entity extraction should capture both.

You are not required to handle every case to pass, but unhandled cases will count against the Reliability, Data Handling, and Policy Enforcement scores.

---

## Requirements

### 1. Extensible Data Acquisition Layer

Design and implement a system that:

- ingests data from multiple sources
- uses a connector/adaptor pattern so new sources can be added easily
- separates ingestion logic from processing logic

Explain how your design supports future extensibility.

---

### 2. Data Normalization & Enrichment

Normalize all records into a consistent schema. Required fields:

- id (stable, deterministic identifier you generate)
- entity (canonical entity name)
- event\_type
- location
- timestamp (ISO 8601, UTC)
- description (free text; may be empty for structured sources)
- sources (list of {source\_name, source\_record\_id})

Add enrichment such as:

- entity extraction from free text (Source C)
- linking related records across sources (same entity, near-time)
- tagging or classification

Records that cannot meet the required-field contract MUST NOT be promoted.


---

### 3. Workflow Design (Human-in-the-Loop)

Implement or describe a workflow that includes:

- ingestion stage
- processing/enrichment stage
- validation/review stage
- promotion stage (data becomes available to downstream systems)

Explain:

- how users interact with the workflow
- how data moves between stages
- how invalid or incomplete data is handled

---

### 4. Backend API

Expose processed data and workflow state via API:

GET /events  
 GET /events/{id}  
 GET /entities/{entity}  
 POST /events (optional ingestion endpoint, useful for testing your pipeline)

Optional:

GET /workflow/status  
 GET /events/pending-review

---

### 5. Reliability & Resilience

Demonstrate (in code where reasonable, in your design memo otherwise) how your  
system handles:

- failed ingestion or external API calls (timeouts, 429s, 5xx)
- retry and backoff strategy for transient failures
- malformed or incomplete data
- duplicate records across sources
- schema drift on a source
- partial pipeline failures
- re-runs: running the pipeline twice on the same input must produce the  
same promoted set (idempotent)

The dataset above exercises malformed, duplicate, and schema-drift cases directly. Transient-failure handling should be described in your design memo and will be discussed in the interview.

---

### 6. Policy Enforcement & Fail-Closed Validation

Describe or implement how your system ensures:

- invalid data does not propagate downstream
- workflows fail safely when validation conditions are not met
- required fields or conditions are enforced before promotion

---

### 7. External Data Access (OSINT Considerations)

Your system must demonstrate awareness of controlled, polite, and TOS-aware external interaction. "Controlled access" here means: respecting source-side limits, not revealing internal collection priorities through traffic patterns, and keeping a clean audit trail — not evading legitimate site policies.

Describe how you would:

- rate-limit and shape external requests to respect source-side limits
- apply backoff and jitter so traffic patterns aren't bursty or fingerprintable
- log and audit every external interaction with enough detail for compliance review
- keep collection infrastructure separated from internal services so an external compromise doesn't cascade

---

## Optional Extra Credit

Candidates may optionally include:

### Security & Access Control

- role-based or scoped access to data or workflows
- API authentication or token-based access
- access segmentation between ingestion and review stages

### Attribution Risk Reduction

- request throttling or traffic shaping strategies
- randomized or distributed request patterns
- separation of acquisition infrastructure from core systems
- design considerations to reduce traceability

### Operational Security

- audit logging for ingestion and processing
- detection of abnormal access patterns
- safeguards against data leakage

### System Enhancements

- workflow orchestration (Airflow, NiFi, etc.)
- streaming ingestion (Kafka or equivalent)
- containerization (Docker)
- observability (metrics, logging)

---

## Deliverables

Your submission must include:

- Source code
- A `README` covering:
    1. how to run it (including any setup)
    2. how to execute the pipeline end-to-end against the dataset above
    3. how to query the API for promoted events
- A short design memo (1–2 pages) covering:
    - your connector/adaptor pattern, and how you would add a hypothetical Source D (a new external feed) without modifying core pipeline logic
    - how you handled the adversarial cases above (or which you skipped and why)
    - your approach to retries, transient failures, and operational discretion
    - what you would build next with more time
- Example output: the promoted dataset produced from the inline data
- At least one automated test (unit or integration) that exercises a  
non-trivial path in your pipeline

You may submit a GitHub repository or a compressed project folder.

---

## Evaluation Criteria

| Category | What We Evaluate |
| --- | --- |
| Data Pipeline Design | extensibility and structure of ingestion system |
| Workflow Design | clarity of staged processing and validation |
| Data Handling | ability to normalize and enrich multi-source data |
| Reliability | handling of failures and inconsistent inputs |
| Security Awareness | understanding of controlled access and validation |
| Attribution Awareness | ability to reason about external interaction risk |
| System Design | scalability and maintainability |
| Communication | clarity of explanation and tradeoffs |

Dataset-Based Grading

In addition to reviewing your code and design memo, we will inspect the promoted output your pipeline produces from the dataset above. We will check:

- Malformed and incomplete records were quarantined, not promoted.
- The non-UTC timestamp in Source B was normalized to UTC.
- Cross-source duplicates (Source A id 1 ↔ Source B event 5; Source B event 4 ↔ Source C identifier 8) were collapsed into single promoted records with both sources listed.
- Schema drift in Source C (the confidence field) did not break ingestion.
- The entity "foxtrot," which only appears in Source C free text, was extracted and promoted.
- Re-running the pipeline against the same input produces the same promoted set (idempotent).

Records that should have been quarantined but were promoted, surviving duplicates, dropped entities, or non-idempotent re-runs will count against Reliability, Data Handling, and Policy Enforcement scores.

---

## Group Interview Discussion

During the next interview stage, you will walk through your solution.

Be prepared to discuss:

- how your connector/adaptor pattern works
- how workflows enforce validation and promotion
- how your system handles unreliable external data
- how you approached access control and attribution risk
- how the system would scale and operate in production

---

## Follow-Up Discussion Topics

We may ask:

1.  How would you add a new external data source without modifying core logic? 
2.  How would you enforce stricter validation policies across workflows? 
3.  How would you detect and respond to risky external access patterns? 
4.  How would you integrate AI/ML enrichment into this pipeline? 
5.  How would you ensure auditability for compliance reviews? 
6.  How would you design this system for classified or regulated environments? 

---

## Disclaimer

<http://Torch.AI>  will not use any materials submitted as part of programming exercises in support of existing products or client solutions. Submissions are intended solely to evaluate a candidate’s abilities based on similar work they may be expected to perform as a full-time employee.
