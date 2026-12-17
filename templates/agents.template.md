<!-- Owns focused build/test/lint commands, contribution mechanics and conventions.
     Keep under 60 lines. Omit sections and links that do not apply. -->

# AGENTS.md

Start with the [quick start](README.md#quick-start) and
[full verification command](README.md#verification).

## Setup

```bash
<developer tooling and any prerequisites beyond the quick start>
```

## Focused builds

```bash
<exact build command and any workspace selector for one package or service>
```

## Testing

```bash
<exact commands for focused suites, including tests of affected consumers>
```

<link to CI and identify which checks require extra services or credentials>

## Conventions

- <code ownership, naming and test discovery paths>
- <configuration validation, logging, redaction and error handling>
- <commit / PR rules>

## Project Structure

See the directory tree in [README.md](README.md#project-structure). Module responsibilities + dependencies: [docs/architecture.md](docs/architecture.md).

## Known Gotchas

- <ordering requirements, env quirks, sharp edges>

## Where to look next

- **What & why** → [PRODUCT.md](PRODUCT.md)
- **System design & stack rationale** → [docs/architecture.md](docs/architecture.md)
- **How data flows** → [docs/dataflow.md](docs/dataflow.md)
- **UI / design system** → [DESIGN.md](DESIGN.md)
- **Deploy & CI/CD** → [deployment.md](deployment.md)
