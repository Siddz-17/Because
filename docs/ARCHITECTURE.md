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
    A["Active decision"] --> U{"Every anchor stays inside<br/>the repository?"}
    U -- no --> ORPH["ORPHANED"]
    U -- yes --> B{"Every anchored path exists,<br/>and every anchored symbol is found?"}
    B -- no --> ORPH
    B -- yes --> C{"Every check passes?"}
    C -- no --> VIOL["VIOLATED"]
    C -- yes --> P{"Every anchored file parses?"}
    P -- no --> DRIFT
    P -- yes --> D{"Fingerprints match<br/>the ones recorded or confirmed?"}
    D -- no --> DRIFT["DRIFTED: a person should re-read it"]
    D -- yes --> E{"Anything it DEPENDS_ON, at any depth,<br/>VIOLATED or ORPHANED?"}
    E -- yes --> RISK["AT_RISK"]
    E -- no --> VALID["VALID"]
```

## How fingerprints work

A fingerprint is a 16-hex-digit SHA-256 prefix of a normalised form of the anchored code:

- **Python**: the `ast` module's tree, with docstrings removed and serialised field by field,
  leaving out empty fields so the result is the same on Python 3.10 to 3.13. Comments and
  formatting are not in the tree, so they never count as drift.
- **JavaScript, TypeScript, TSX, Go, Rust, Java**: the tree-sitter syntax tree with comment
  nodes dropped: each node's type, and the text of each leaf.
- **Everything else** (YAML, Terraform, SQL, Dockerfiles...): the text with full-line comments
  and blank lines removed and whitespace collapsed.
- **Files over 2 MB**: their bytes.

A symbol anchor hashes only that definition; if several definitions share the name (overloads,
conditional definitions), their hashes are combined so a change to any of them is drift.
Fingerprints are cached per (file, size, modification time, symbol).

When a version of because. changes the scheme, every older scheme's hash is still accepted, so
nothing turns DRIFTED on upgrade; `because upgrade --apply` then re-records hashes for anchors
whose code did not change.

## Graph integrity

`because doctor` reads every note directly (not only through the engine) and the graph:

| Finding | Meaning |
|---|---|
| `note-unparseable`, `note-yaml`, `note-fields` | a note is malformed or missing required fields |
| `merge-conflict` | git conflict markers left in a note |
| `unsafe-path`, `vault-unreadable` | a note points outside the repo, or is a symlink |
| `broken-link`, `duplicate-id` | a relationship points at a missing note; two notes share an id |
| `dependency-cycle` | decisions depend on each other in a loop (every strongly connected component) |
| `superseded-twice` | two decisions replaced the same one, usually on two branches |
| `depends-on-inactive`, `active-conflict` | a dependency on a replaced decision; two conflicting decisions both active |
| `contradicting-checks` | two rules cannot both hold (pattern required and banned, call required and forbidden, a constant pinned to two values) |
| `suspicious-text` | text that reads like instructions to an agent |
| `possible-duplicate`, `unverifiable`, `hard-without-checks` | quality warnings |

Branches merge as plain files: two branches that each record decisions merge cleanly, because
each decision is its own note with a random id. What can conflict (two supersessions of one
decision, edits to the same note) is reported by doctor rather than silently resolved.

## Decision lifecycle

```mermaid
stateDiagram-v2
    [*] --> proposed: record by an agent (MCP, draft, Agent trailer)
    proposed --> active: because approve (a person)
    proposed --> retired: rejected
    [*] --> active: record by a person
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
