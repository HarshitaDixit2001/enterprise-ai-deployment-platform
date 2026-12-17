# Enterprise AI Reliability & Deployment Platform

An enterprise-focused AI evaluation and release-governance platform built with Python and FastAPI, with a React and TypeScript dashboard. It helps teams evaluate AI application candidates, compare model outputs, measure performance, identify risks, and make auditable release decisions before deployment.

The platform demonstrates a core Applied AI Engineering workflow: **evaluate → analyze → gate → approve → audit**.

## Key Features

- Persistent application and use-case registries
- Integration contracts and adapter registry for connecting independent AI applications
- Application health checks and execution APIs
- Persistent application execution history with status filtering and pagination
- Execution observability with success rates, latency, token usage, and cost metrics
- Dataset-based evaluation of AI application candidates
- Task success, category accuracy, and priority accuracy metrics
- Per-category accuracy and failed-case analysis
- Baseline and candidate comparison using a shared evaluation dataset
- Persistent evaluation experiments with candidate, provider, model, prompt, and dataset metadata
- Experiment comparison with metric deltas
- Configurable release gates for quality, latency, cost, and safety evidence
- Optional OpenAI-compatible model-provider integration
- Real request-latency measurement and token-based cost estimation for provider calls
- Fail-closed handling of missing safety evidence
- Release decisions and human-approval policy checks
- Persistent deployment decision history
- JSONL audit logging of release decisions
- Health, readiness, evaluation-monitoring, and request-metrics endpoints
- Automated tests and GitHub Actions continuous integration
- Request IDs and structured logging
- React and TypeScript frontend dashboard
- Configurable provider HTTP timeouts with input validation
- Persistent experiment execution progress tracking, including total and completed cases
- Experiment-based release governance using completed evaluation experiments
- Deployment decisions linked to experiment and candidate provenance
- Release history and policy checks through the frontend dashboard

## AI Evaluation and Release Governance

The platform provides a centralized workflow for evaluating AI applications and assessing candidate readiness for release. It connects application registration, model evaluation, candidate comparison, policy enforcement, and auditable release decisions.

### 1. Application Registration and Integration

- Define standardized application and use-case contracts for onboarding independent AI applications.
- Provide a reusable adapter registry and extension points for application-specific integrations.
- Maintain application and use-case metadata to support centralized evaluation and operational monitoring.

### 2. Model and Prompt Evaluation

- Evaluate baseline and candidate configurations against representative evaluation datasets.
- Track experiment provenance, including use case, candidate, provider, model, prompt, and dataset configuration.
- Measure task success, classification accuracy, latency, token usage, and estimated inference cost.
- Persist experiment results and execution progress for subsequent analysis.

### 3. Candidate Comparison and Failure Analysis

- Compare baseline and candidate results using a shared evaluation dataset.
- Analyze metric differences to identify quality regressions and performance trade-offs.
- Inspect failed case IDs and per-category results to identify recurring weaknesses.

### 4. Configurable Release Governance

- Apply use-case-specific quality, latency, cost, and safety-evidence requirements.
- Validate experiment provenance, completion status, and candidate consistency before accepting a release decision.
- Enforce configured human-approval requirements through an explicit approval input to the deployment policy check.
- Fail closed when required evaluation evidence is unavailable.

### 5. Auditability and Observability

- Maintain persistent experiment and deployment decision history.
- Record release-decision audit events in local JSONL storage.
- Expose health, readiness, evaluation-monitoring, and request-metrics endpoints.
- Use request IDs and structured logs to support request-level troubleshooting.
- Provide a React and TypeScript dashboard for inspecting applications, experiments, comparisons, and release decisions.

### End-to-End Release Workflow

`Register Application → Evaluate Candidate → Compare Results → Apply Release Gates → Check Human Approval → Record Release Decision`

**Deployment scope:** The platform implements evaluation and release-governance workflows. It assesses deployment readiness but does not automatically deploy models or applications to production.

## Architecture

```mermaid
flowchart TD
    A[Client or Dashboard] --> B[FastAPI Application]
    B --> C[Use Case Registry]
    B --> D[Evaluation API]
    D --> E[Evaluation Dataset]
    D --> F[Baseline Predictor]
    D --> G[Optional Model Provider]
    F --> H[Evaluation Runner]
    G --> H
    H --> I[Evaluation Metrics]
    I --> J[Release Gate]
    J --> K[Release Audit Log]
    K --> L[Deployment Policy]
    B --> M[Request Middleware]
    M --> N[Request IDs, Logs and Metrics]
    B --> O[Health and Readiness]
```

The diagram represents the main logical components. It is not an exact execution trace for every API request.

## Evaluation Workflow

The evaluation pipeline runs candidate predictions against a supplied synthetic customer-feedback dataset and calculates:

- Task success rate
- Category and priority accuracy
- Per-category accuracy and failed case IDs
- Average request latency
- Estimated cost per task
- Average safety score when evidence is available

Candidate comparison and error analysis help identify metric differences, regressions, and recurring classification errors.

### Experiment execution progress

Evaluation experiments persist execution progress in the database.

Each experiment records:
- Total evaluation cases loaded for execution
- Number of successfully completed prediction cases

Progress is updated after each completed prediction, allowing the
stored experiment record to reflect execution progress.

**Current limitation:** Experiment execution is synchronous within
the API request. Background job processing, frontend progress polling,
and automatic recovery of interrupted experiments are not yet implemented.

### Generate reports

Run these commands from the repository root with the virtual environment activated:

```powershell
python -c "from app.evaluation.report_generator import generate_report; print(generate_report())"
python -c "from app.evaluation.candidate_comparison import generate_baseline_comparison; print(generate_baseline_comparison())"
python -m app.evaluation.error_analysis
```

Expected report paths:

- `reports/baseline_evaluation.json`
- `reports/candidate_comparison.json`
- `reports/error_analysis.json`

These reports describe the configured dataset and baseline. They do not establish performance on real customer workloads.

### Model-provider evaluation

The platform includes an optional OpenAI-compatible chat-completions adapter. The existing deterministic baseline remains available without a paid model API.

The provider endpoint evaluates the registered dataset for a use case, calculates metrics, applies the existing release gates, and records the resulting decision in the audit log.

**Endpoint**

```http
POST /evaluations/{use_case_id}/provider-release-decision?candidate_id={candidate_id}
```

**Required environment variables**

Configure these variables in your local environment before calling the endpoint:

| Variable | Purpose |
|---|---|
| `AI_PROVIDER_BASE_URL` | Provider API base URL, including any required version path |
| `AI_PROVIDER_API_KEY` | Provider authentication key |
| `AI_PROVIDER_MODEL` | Model identifier |
| `AI_PROVIDER_INPUT_USD_PER_MILLION` | Configured input-token price per million tokens |
| `AI_PROVIDER_OUTPUT_USD_PER_MILLION` | Configured output-token price per million tokens |
| `AI_PROVIDER_TIMEOUT_SECONDS` | Provider HTTP request timeout in seconds (default: `180`) |

The provider HTTP timeout is configurable through
`AI_PROVIDER_TIMEOUT_SECONDS`. The default is 180 seconds, which
supports slower local model inference. Non-positive, non-numeric,
and non-finite timeout values are rejected.

The adapter measures elapsed request latency and estimates cost using the token counts returned by the provider and the configured token prices. The estimate depends on correct pricing configuration and provider-reported usage.

Provider calls may incur charges. Do not commit API keys to Git or place them in the README.

**Safety limitation:** The provider adapter does not yet include a validated safety evaluator. It returns no safety score. Missing safety evidence must not be interpreted as a pass; the release gate must continue to enforce its configured fail-closed policy.

### Interpreting evaluation results

- **Task success and accuracy:** Measure candidate performance on the supplied dataset.
- **Failed case IDs:** Identify examples requiring investigation.
- **Candidate comparison:** Examine metric changes and trade-offs across candidates evaluated on the same dataset.
- **Latency and cost:** Assess performance and estimated operating cost against configured thresholds.
- **Release decision:** A candidate can proceed through the release decision workflow only when all required evaluation and policy checks pass. If human approval is required, that approval must also be supplied before the decision is accepted.
- **Human approval:** If deployment policy requires human approval, evaluation approval alone is insufficient.

Evaluation results provide evidence for release decisions, not guarantees of production performance.

## Release Governance

The release gate checks candidate metrics against configured thresholds for:

- Task success
- Latency
- Cost per task
- Safety evidence

The deployment policy separately checks release approval and any required human approval. Passing evaluation does not automatically authorize deployment.

Release decisions are recorded in a local JSONL audit file for subsequent inspection. The current implementation is intended for local demonstration; it does not provide managed audit storage or authenticated reviewer identity.

### Experiment-based release decisions

The release governance workflow uses completed evaluation experiments
as evidence for release decisions.

The workflow associates release decisions with the relevant use case,
candidate, and evaluation experiment. Policy checks validate experiment
provenance and candidate compatibility before a release decision is
accepted.

The frontend provides:
- Experiment selection for release decisions
- Completed-experiment filtering
- Release approval and deployment policy checks
- Human-approval requirements
- Deployment decision history

This separates evaluation evidence from deployment authorization:
a completed experiment does not automatically authorize deployment.

## Observability and API

The application exposes operational endpoints for health, readiness, request metrics, and evaluation monitoring.

### Start the backend

From the repository root:

```powershell
python -m uvicorn app.main:app --reload
```

Explore the interactive API documentation:

- API documentation: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/health`
- Readiness: `http://127.0.0.1:8000/ready`
- Request metrics: `http://127.0.0.1:8000/metrics`

Evaluation summary and evaluation health endpoints are also available. Consult the API documentation for their exact paths and response schemas.

Request IDs support log correlation, and structured logs provide request-level visibility. Current metrics are intended for local demonstration rather than distributed production monitoring.

## Frontend Dashboard

The project includes a React and TypeScript dashboard built with Vite.

It provides a visual interface for:
- Exploring registered applications and use cases
- Reviewing evaluation results and experiment comparisons
- Selecting completed experiments for release decisions
- Reviewing release-gate outcomes and deployment policy checks
- Inspecting deployment decision history
- Monitoring application execution and observability metrics

The dashboard connects to the FastAPI backend and uses the platform's
persisted experiment and deployment records.

### Dashboard Screenshots

#### Overview Dashboard
Platform health, readiness checks, registered use cases, and evaluation performance.

![Overview Dashboard](docs/screenshots/Overview_Dashboard.png)

#### Evaluation Dashboard
Evaluation reports, dataset coverage, and error-analysis results.

![Evaluation Dashboard](docs/screenshots/Evaluation_Dashboard.png)

#### Release Governance
Quality thresholds, latency and cost limits, safety requirements, and human-approval policy.

![Release Governance](docs/screenshots/Release_Governance.png)

### Start the frontend

Prerequisites: Node.js and npm.

Keep the FastAPI backend running in the first terminal. Open a second PowerShell terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite, typically `http://localhost:5173`.

The Vite development server proxies API requests to the FastAPI backend at `http://127.0.0.1:8000`.

### Validate the frontend

Run these commands from the `frontend` directory:

```powershell
npm run lint
npm run build
```

The build runs TypeScript checks and generates production frontend assets in `frontend/dist/`.

## Getting Started

### Prerequisites

- Python compatible with the pinned dependencies
- Git
- Node.js and npm for the frontend
- A terminal or IDE such as Visual Studio Code

The GitHub Actions workflow is configured for Python 3.12. Local development has also been tested with Python 3.14.7.

### Install the backend

Clone the repository and navigate to its root directory. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```
### Run tests

From the repository root:

```powershell
python -m pytest -q
```

The latest verified backend test suite completed with 273 passed tests
and 8 non-blocking framework deprecation warnings.

Frontend ESLint, TypeScript compilation, and the Vite production
build also completed successfully.

These results reflect the latest local verification and may change
as the project evolves. The provider API tests use mocked predictions, so they do not require paid model calls.

## Technology Stack

- **Language:** Python
- **API:** FastAPI
- **Validation and configuration:** Pydantic and Pydantic Settings
- **Database and ORM:** SQLite, PostgreSQL support, SQLAlchemy
- **Database migrations:** Alembic
- **Evaluation:** Python evaluation pipeline and JSON datasets
- **Integration:** Application contracts and adapter registry
- **Optional model integration:** OpenAI-compatible chat-completions API
- **HTTP client:** HTTPX
- **ASGI server:** Uvicorn
- **Frontend:** React, TypeScript, Vite
- **Testing:** Pytest
- **Audit storage:** JSONL
- **CI:** GitHub Actions

## Current Limitations

This project is an evolving portfolio prototype, not a production deployment platform.

- The evaluation dataset is small and synthetic.
- The deterministic baseline is keyword-based.
- The optional provider adapter requires compatible provider configuration and may incur API charges.
- The provider adapter does not yet implement a validated safety evaluator.
- Cost estimates depend on configured prices and provider-reported token usage.
- Application and use-case registrations, evaluation experiments, execution history, and deployment decision history use database persistence.
- Release-gate audit history is stored locally in a JSONL file rather than a managed audit database.
- Request metrics are currently intended for local demonstration rather than distributed monitoring.
- Human approval is not tied to authenticated reviewer identities.
- Safety evidence and scores are not guarantees of safety.
- Deployment policy checks permission; it does not deploy an application or model.
- Production authentication, authorization, secrets management, data-retention controls, distributed tracing, and external monitoring integrations are not fully implemented.

Do not expose this prototype to untrusted users or treat it as production-ready without additional security and operational work.

## Recommended Next Steps

1. Evaluate against representative, approved real-world datasets.
2. Move release-gate audit history from local JSONL storage to managed persistent storage.
3. Add a validated safety-evaluation pipeline.
4. Implement background experiment execution, progress polling,
   and safe recovery of interrupted experiments.
5. Implement authentication, authorization, secret management,
   and data-retention controls.
6. Validate reliability and security in a controlled deployment environment.
7. Add containerized deployment and a cloud deployment demonstration.

## Project Goal

Demonstrate practical Applied AI Architecture patterns for designing reliable, evaluable, and governable AI systems. The platform brings together evaluation pipelines, candidate comparisons, operational metrics, configurable release gates, human-approval workflows, and auditable decisions to support evidence-based deployment readiness. Its modular API and dashboard provide a foundation for integrating AI applications, evaluating changes before release, and making reliability, cost, safety-evidence, and governance requirements explicit. A local evaluation baseline runs without a paid model API key or Docker.

