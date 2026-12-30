# Approve one use of an instruction

31 December 2026. Begin at `06794468`. In
[the second library exercise](ocelot-separate-library-check.md#named-changes)
the instructor supplied the enclosing name and both spellings.
Ocelot asked for clarification on 44 of 77 functions. In two cases
I inspected, a call was used as a statement. Both examples returned
a value. The graph identified the exact site and the missing
`return_statement` role. Naming the site did not resolve this.

The role can matter. A call used for its side effects may need to
stay unchanged. Giving a blanket answer has already caused
[unwanted edits in other files](ocelot-directory-history.md#an-answer-that-makes-a-lesson-worse).
Allow an instructor to see a single change in its context and approve
it once. Preserve both original examples. Ask again on the next
document.

## Plan

```mermaid
flowchart TD
 A[Record the unresolved question] --> B[Match the declaration and two field words]
 B --> C[Keep the missing context visible]
 C --> D[Check bindings, full document and competing sites]
 D --> E[Show one change and require a reply]
 E --> F[Save and restart]
 F --> G[Reproduce the question and check the reply]
 G --> H[Preview only the displayed occurrence]
 H --> I[Ask again in a new file]
 G --> J[Reject changed input, stale lessons and duplicate answers]
 I --> K[Measure the cost and effect of one reply]
 J --> K
```

Use the graph's [existing site review](ocelot-agree-on-scope.md)
and `--answer-edit`. A changed declaration, word, lesson, source,
binding or scope must invalidate the answer. Keep the default
preview conservative. The proposal is for one named grammar field,
with distinct input and output roles and a uniquely identified
location. Do not give the instructor a way to override syntax,
binding conflicts, ambiguity or existing results with this choice.

## Evaluation

Use the original teachers and teacher order on all named
[function and method requests](ocelot-historical-scope.md),
including the newer libraries. Retain every failure. Count a
question only when Ocelot offers a single reviewable change for
a missing context. Supply `use` mechanically to **every** such
question, including any wrong one. Give no positions or alternative
teachers. Do not consult the answer key to decide whether to reply.
Load the saved question again to answer it. Record the first patch
separately and check whether a new request on the unchanged source
returns to the original question. Repeat on the finished files.

Compare the unassisted response with the original graph, the
effect of the additional approval, the number of different edits,
the whole files, the completed-file controls and any failures.
Distinguish matching bytes from behavioral evidence. This is a
study of instructor control on familiar material. It cannot
estimate how often a human would accept the right change or how
much time the review takes.

## Try a review

Use the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises)
from Ocelot's root.

```bash
bash evaluation/repository_coding/context_demo.sh
```

The [script](../evaluation/repository_coding/context_demo.sh)
teaches two examples in a temporary Git history. In the first one
the class is also a field value. This demonstration uses
[the later name rule](ocelot-reading-examples-together.md)
at `90cf5949`. Both changes happen inside return statements.
Now read `in Card.render change fetch into load`. The call
discards its result. The graph explains that `return_statement`
is missing. Check the change and the caller. The script answers
`use` on this prepared example. It applies the patch in a disposable
directory and checks that the other class is unchanged.

When working interactively, keep the session outside the repository.
Look at the one proposed change before answering. A question exits
with status 2. Substitute the number in the explanation for `$id`.

```bash
python -m scripts.ocelot_code --root "$repo" --file card.py --explain \
  --load-session "$lessons" --ask-edit 'in Card.render change fetch into load' \
  --save-session "$pending"
python -m scripts.ocelot_code --root "$repo" --file card.py --explain \
  --load-session "$pending" --answer-edit "$id" use
```

Decline by leaving the question unanswered. No source is changed
by those two commands. For a single review the graph requires a
named file declaration or a direct member, the original and new
simple spellings, one changed field and one available site. It
rechecks the location, pattern, reservations and competing results.
The adapter parses the proposed file before display and on reply.
An [answer on this same session](../tests/test_practice_context_review_migrated.py)
is consumed once. Loading another copy of the old session can
present the same choice again. A new file needs a new decision.

## Results at `9773b5e5`

The [comparison](../evaluation/repository_coding/transfer/context_review.py) preserved
the previous first responses on **all 580 requests**, including
requests without lessons. It accepted every eligible review. The
outcomes were saved at `5f78321b` before grading.

| Requests | First exact | Replies | Exact with reply | Whole files before → after | Different |
| --- | ---: | ---: | ---: | ---: | ---: |
| [98 functions](../evaluation/reports/ocelot_native_20261229/context-review/functions-grade.json) | 8 | 0 | 8 | 0 → 0 | 0 |
| [210 methods](../evaluation/reports/ocelot_native_20261229/context-review/methods-grade.json) | 56 | 1 | 57 | 8 → 8 | 0 |
| [77 other functions](../evaluation/reports/ocelot_native_20261229/context-review/other-functions-grade.json) | 18 | 11 | 29 | 3 → 5 | 0 |
| [195 other methods](../evaluation/reports/ocelot_native_20261229/context-review/other-methods-grade.json) | 79 | 22 | 101 | 7 → 8 | 0 |

No completed file prompted a review or a change. After each reply,
repeating the request on the original bytes returned to the same
question. As a separate control I showed a function with a familiar
returned call and an unfamiliar statement using the same name.
Initially Ocelot changed the returned call. The graph now asks
about the location. A repeated file declaration can block the edit
even if its body has no matching calls.

These results depend on the instructor providing **both spellings**
and the enclosing name for one isolated historical field. A person
still needs to check that the proposed edit does what they wanted.
No program was run by the comparison.

### Reproduce a row

Use the corresponding local folder with the original `selection.json`
and private `words.json`, the same histories and the first responses
on that selection. For example, for the last row use the
[separate method selection](ocelot-historical-scope.md#a-separate-method-sample).
The saved submissions contain only differences from those responses
and a digest covering every case. The grader reconstructs the
submission and checks both digests.

```bash
study=evaluation.repository_coding.transfer.context_review
base=evaluation/reports/ocelot_native_20261229/historical-scope/separate-named.json
out=$(mktemp -d)
python -m "$study" "$libraries" "$folder" "$base" "$out/replies.json"
python -m "$study" "$libraries" "$folder" "$base" "$out/replies.json" --grade "$out/grade.json"
```

For the other three rows use
[functions](../evaluation/reports/ocelot_native_20261229/historical-scope/functions.json),
[methods](../evaluation/reports/ocelot_native_20261229/historical-scope/methods.json)
and [other functions](../evaluation/reports/ocelot_native_20261229/separate-libraries/roles-named.json).
