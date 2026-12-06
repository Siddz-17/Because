# Architecture

## Components

```mermaid
flowchart LR
    subgraph Repo["Your repository"]
        Code["Source code"]
        Vault[".because/ Markdown notes<br/>(one note per node, links = edges)"]
        Git["git history<br/>(commit trailers, renames)"]
    end

    subgraph Because["because (Python, in-process)"]
        CLI["CLI"]
        MCP["MCP server"]
        Hook["Claude Code hooks<br/>pre-edit gate, post-edit check"]
        Model["model: record, supersede,<br/>validity (live, never stored)"]
        Anchors["anchors: AST and tree-sitter<br/>fingerprints"]
        Checks["checks: absent / present /<br/>exists / missing"]
        Context["context: scoped retrieval,<br/>intent check, safety screen"]
        Integrity["doctor, impact,<br/>history, migrate"]
    end

    subgraph Relate["Relate (embedded)"]
        Store["Directory store<br/>Markdown codec"]
        Mem[":memory: store<br/>vector index"]
    end

    Agent["Coding agent"] -->|tools| MCP
    Agent -->|edits| Hook
    Dev["Developer / CI"] --> CLI
    CLI & MCP & Hook --> Model & Context & Integrity
    Model --> Anchors --> Code
    Model --> Checks --> Code
    Model <-->|Cypher, transactions| Store
    Store <-->|reads / writes notes| Vault
    Context --> Mem
    Integrity --> Git
```

## How a status is computed

Validity is recomputed on every read; nothing in the vault says "valid".

```mermaid
flowchart TD
    A["Active decision"] --> B{"Every anchored path exists,<br/>and every anchored symbol is found?"}
    B -- no --> ORPH["ORPHANED"]
    B -- yes --> C{"Every check passes?"}
    C -- no --> VIOL["VIOLATED"]
    C -- yes --> D{"Fingerprints match<br/>the ones recorded or confirmed?"}
    D -- no --> DRIFT["DRIFTED: a person should re-read it"]
    D -- yes --> E{"Anything it DEPENDS_ON (up to 6 hops)<br/>VIOLATED or ORPHANED?"}
    E -- yes --> RISK["AT_RISK"]
    E -- no --> VALID["VALID"]
```

Fingerprints ignore comments, whitespace and docstrings: Python through its `ast` module; JavaScript, TypeScript, TSX, Go, Rust and Java through tree-sitter syntax trees; config and other files through comment-stripped normalised text.

## Decision lifecycle

```mermaid
stateDiagram-v2
    [*] --> active: record (CLI, MCP, commit trailer)
    active --> active: confirm (re-read after drift)
    active --> superseded: supersede (new decision + reason)
    active --> retired: retire (no longer applies)
    superseded --> [*]
    retired --> [*]
    note right of active
        status (VALID / DRIFTED / VIOLATED /
        ORPHANED / AT_RISK) is computed
        live from the code
    end note
```

## What an agent sees when it edits a governed file

```mermaid
sequenceDiagram
    participant A as Agent
    participant H as Hook
    participant B as because
    participant R as Relate
    A->>H: Edit src/payments/retry.py
    H->>B: decisions for this path (first edit this session?)
    B->>R: MATCH decisions anchored to the path or a parent folder
    R-->>B: decisions, rejected alternatives, dependencies
    B->>B: compute status, screen text for injected instructions
    B-->>H: compact context within a token budget
    H-->>A: paused once: here is what governs this file
    A->>H: Edit again (now informed)
    H-->>A: allowed
    H->>B: post-edit: did this edit break anything?
    B-->>A: VIOLATED D-96d3e "jitter removed", 4 decisions AT_RISK
```
