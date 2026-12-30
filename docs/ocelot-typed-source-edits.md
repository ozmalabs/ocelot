# Applying a lesson to TypeScript and TSX

31 December 2026. At `2878bb5d` the project already requests
the TypeScript tree-sitter package. Neither parser is wired to
the [practice reader](../domains/code_practice.py). The questions
here concern transfer and the cost of instruction.

## Plan

```mermaid
flowchart TD
 A[Read two more grammars] --> B[Reuse the existing graph unchanged]
 B --> C[Teach two short examples and restart]
 C --> D[Try the complete SDK file with no location]
 D --> E[Compare bytes, compile and run the upstream tests]
 A --> F[Try teaching an exported declaration from history]
 F --> G[Check a changed wrapper, duplicate and nested definitions]
 G --> H[Move the target and try the lesson in JSX markup]
 E --> I[Check changed answers and previously unsupported cases]
 H --> I
```

Use Ozma SDK `e7dc8c0c` as an inspected development example.
Its parent `2b97c357` with just the new test module compiled,
then passed 87 of 88 TypeScript tests. Only the successful JSON
media type case failed. The test file and desired implementation
are known to the instructor. Supply the algorithm in examples
which normalize a field from a different object. Vary the field
and separator. Keep the SDK source out of the lesson. Never pass
the answer to recall. Try automatic selection, then record any
extra grammar or location information required. Check unrelated
inputs, a repeated request and the effect of the changed logic.

Keep historical inventories, index contents and editor suffixes
unchanged. Use the actual TypeScript grammar for type syntax and
the TSX grammar for markup. A syntax reading alone makes no claim
about TypeScript types or bindings.
