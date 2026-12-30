# Learning which fields exist

30 December 2026. Start with `11f7f510`. The [two Ozagia
helpers](ocelot-record-expressions.md#two-expressions-restored)
were taught with three fields. In the project, `decompose_roadmap`
returns five, including a sequence of dependencies. The earlier
exercise supplied the names and types of the three candidate
fields. Can the same agent learn directly from full records with
no field declarations?

[Reducing Ambiguity in JSON Schema Discovery](https://odin.cse.buffalo.edu/papers/2021/submitted/SIGMOD-Jxplain.pdf)
explains why a sample alone cannot determine the intended schema
unambiguously. In particular, absent keys may reflect optional
properties or a different record type. Use a narrow contract for
this experiment. Every row must agree on its keys and types. Treat
a missing key or a changed type as a reason to stop and ask for
consistent inputs. Only claim what was observed.

## Plan

```mermaid
flowchart LR
 A[Read examples] --> B[Observe types on each row]
 B --> C{One consistent shape}
 C -->|No| D[Report why the evidence is insufficient]
 C -->|Yes| E[Save the fields with the lesson]
 E --> F[Use the existing search and questions]
 F --> G[Read the proposed code back]
 G --> H[Challenge with fresh full records]
 H --> I[Repeat the Ozagia comparison]
```

1. Keep the variable name and optional tuple setting as instructions.
   When the fields are omitted, translate the observed key and type
   pairs on each row. Use a graph rule to check agreement despite
   reordering. Do not use labels or hypothetical probes to supply a
   missing field. Once learnt, check answers, probes and new evidence
   against the same schema. Keep explicit declarations available.
2. Extend the record contract to five fields including arrays of short
   strings in JSON. Preserve the complete record in a dictionary
   comprehension. Check filters, repeated IDs, question generation,
   reloading, changing a type and changing a key.
3. Unpack Ozagia `1b954697` in a disposable directory. Obtain examples
   from its own roadmap code using a separate process. Teach the two
   expressions without supplying fields. Check that full records with
   different dependency chains work on further examples. Compare the
   patches and the unchanged project checks to the three-field result.
   Keep the existing score for independent issue resolution separate.
