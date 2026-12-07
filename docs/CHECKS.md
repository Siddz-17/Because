# Rules and anchors, with examples for every supported language

A decision is verified two ways. **Anchors** say which code it governs; if that code changes,
the decision is `DRIFTED` (a person should re-read it). **Rules** say what must stay true; if
one fails, the decision is `VIOLATED`. Prefer code rules: they read the syntax tree, so a
comment or a string that mentions `fetch(` never trips them, and they can check values, not
just words.

## Anchors

| Form | Governs |
|---|---|
| `src/payments` | everything under that folder |
| `src/payments/retry.py` | the whole file |
| `src/payments/retry.py#charge_with_retry` | one function |
| `src/payments/retry.py#Gateway.charge` | a method; nested classes chain: `Outer.Inner.method` |
| `src/payments/retry.py#retry.charge_with_retry` | module-qualified (the module prefix is optional) |
| `src/Gateway.java#Gateway.charge` | every overload of `charge` |
| `src/Gateway.java#Gateway.charge(String)` | one overload, by parameter types |
| `src/pay.go#Gateway.Charge` | a Go method, tied to its type through the receiver |
| `src/lib.rs#Gateway.charge` | a Rust method inside `impl Gateway` |

Paths are relative to the repository root. Absolute paths, `..`, drive letters and symlinks that
lead outside the repository are refused when recording, flagged by `because doctor`, and never read.

If a name is defined more than once (overloads, `if`/`else` definitions, redefinitions), all of
them are watched: changing any one is drift. If a file stops parsing, its decisions are reported
as unverifiable until it parses again, not as deleted.

## Code rules

| Rule | Passes when |
|---|---|
| `never-calls: <name> in <glob>` | no call to `<name>` (or `x.<name>`) exists in matching files |
| `calls: <name> in <glob>` | at least one call exists |
| `arg: <callee>(<kw> <op> <literal>) in <glob>` | every call to `<callee>` passes keyword `<kw>` satisfying the comparison (Python). `arg: f(kw)` just requires `kw` to be passed |
| `value: <NAME> <op> <literal> in <glob>` | the constant's value (arithmetic is evaluated, nothing is executed) satisfies the comparison |

Operators: `==` `!=` `<` `<=` `>` `>=` `contains`. Literals: numbers, `24 * 3600`, `"text"`,
`[main]`, `true`, `None`/`null`.

### Python
```
never-calls: print in src/**/*.py
calls: random.uniform in src/payments/retry.py
arg: client.charge(idempotency_key != None) in src/**/*.py
value: KEY_TTL_SECONDS == 86400 in src/payments/idempotency.py
value: Gateway.TIMEOUT <= 10 in src/payments/gateway.py
```

### JavaScript and TypeScript (including TSX)
```
never-calls: fetch in src/components/**/*.tsx
never-calls: localStorage.setItem in src/components/**/*
value: TIMEOUT_MS == 8000 in src/lib/api.ts
calls: AbortController in src/lib/api.ts
```

### Go
```
never-calls: fmt.Println in internal/**/*.go
value: MaxRetries == 4 in internal/pay/retry.go
```

### Rust
```
never-calls: unwrap in src/**/*.rs
never-calls: println in src/**/*.rs        # macros count as calls
```

### Java
```
never-calls: System.out.println in src/main/**/*.java
calls: Objects.requireNonNull in src/main/java/pay/Gateway.java
value: TIMEOUT_MS == 10000 in src/main/java/pay/Gateway.java
```

## Config rules (YAML, JSON, TOML)

`config: <dotted.key> <op> <literal> in <glob>`, or `config: <key> exists|absent in <glob>`.
`*` fans out over every list item or map value; all of them must satisfy the rule.

```
config: on.push.branches == [main] in .github/workflows/deploy.yml
config: permissions.id-token == write in .github/workflows/*.yml
config: spec.template.spec.containers.*.resources.limits exists in k8s/*.yaml
config: spec.replicas <= 10 in k8s/deployment.yaml
config: compilerOptions.strict == true in tsconfig.json
config: tool.ruff.line-length <= 140 in pyproject.toml
```

## Text rules (any file)

```
absent: <regex> in <glob>         present: <regex> in <glob>
exists: <path>                    missing: <path>
```

Regexes are Python syntax, applied per line, with a time limit per file so a pathological
pattern cannot hang a check. Files above `BECAUSE_MAX_FILE_BYTES` (2 MB by default) are skipped
by rules, with a note, and fingerprinted by their bytes.

### Terraform, Dockerfiles, SQL and others
```
absent: ^FROM\s+\S+:latest in **/Dockerfile*
present: block_public_acls\s*=\s*true in infra/*.tf
present: JSONB in src/db/schema.sql
missing: .env
```

## In the browser

The website runs the same rules. Code rules there blank out comments and strings and then
read calls and constants from the remaining code; the CLI reads real syntax trees. Both agree on
ordinary code, and CI runs the CLI.
