# Learning where to add command arguments

30 December 2026. The [VM exercise](ocelot-insertion-context.md)
asked an instructor for small teaching programs. Can Ocelot learn a
repeated change from two **actual edits** in OzmaOS and transfer it
to ten other files without positions?

## Selection and initial result

At `d1dfd4d0` the graph never received the examples. The practice
reader rejected the source path. Keep the existing graph runtime.
Try the ordinary syntax reader with the
[Bash grammar](https://pypi.org/project/tree-sitter-bash/0.25.1/)
and check what the unmodified graph can learn before changing any rules.
Keep historical corpus selection and automatic writes unchanged.

Use OzmaOS `fdcdb357` against its parent `3884c1a1`. From
`git diff --numstat` take every `scripts/*.sh` with one line removed
and one added. This selects 12 of the 16 shell scripts. The first
two paths in lexical order supply the demonstrations. The instructor
has seen parts of this change, including examples from the other
scripts. The learner gets the other ten original files and no grading
patches. Report every failure, including a failure to parse a file.

[Systematic editing](https://people.cs.vt.edu/nm8247/publications/Meng2011.pdf)
uses examples to infer a transformation.
[GENPAT](https://2019.aseconf.org/details/ase-2019-papers/89/Inferring-Program-Transformations-From-Singular-Examples-via-Big-Code)
uses code context and evidence across files to decide what to keep
fixed. Here the working hypothesis is that the two demonstrations
expose which adjacent words vary. A short repeated flag can occur
on unrelated commands too. Include those cases when testing what the
lesson retains.

## Order of work

1. Expose Bash structure to practice requests. Test unmodified line
   and command lessons, including `command/*` with `--within`.
2. Separate missing structure, unsafe matches and the need for
   approval. Reuse the existing graph terms for any generalisation.
   Check it on unrelated commands and a different grammar.
3. Save the lesson. Measure the original ten files with no explicit
   locations. Report automatic changes separately from questions
   and approvals. Try controls with quoted examples, comments, a
   here-document, a second use, a missing neighbour and an existing
   option. Reapplying the lesson must not duplicate an addition.
4. Compare the proposed bytes with the historical files and run
   syntax checks in isolation. Never run a workload. Do not modify
   the sibling repository.

A score here measures reuse of a demonstrated edit with the target
files named. It cannot establish that a launch succeeds or that
the agent can implement the entire commit.
