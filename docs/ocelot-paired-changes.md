# Can one example show how two changes depend on one another?

In [the directory comparison](ocelot-directory-history.md), two
Ozagia examples from `48c74712` each introduce a name near the top of
a file and use that name to replace an expression much further down.
At `315e12d4` the existing reader selected a module. Its examples
disagreed about how many fields belonged between the changes. The
graph returned `inconsistent_layout`. The same limitation showed up
on small examples of adding a declaration and changing a call.

## Plan

1. Preserve the result at `315e12d4`. Use older examples, synthetic
   controls and records from outside programming for development.
   Keep the newer directory results closed until the next comparison.
2. In the graph, align the first complete added child with the
   preserved child that follows it. Check whether the remaining
   difference uses one new field introduced by that addition.
3. Use two demonstrations with different material between the changes.
   Require identical changes in both and full reproduction of the
   observed text and groups. Preserve the varying content in a new
   example. Require unique sites and the demonstrated context at both.
4. Check the reader’s independent parse of the result. Test repetition,
   missing sites, conflicting lessons, ambiguity, unrelated text,
   collisions with an existing name, withdrawal and restart.
5. Measure effects with the same two files, request budget, older
   directories and unchanged files. Each matching file counts once.
   Record any change to an unrelated file and any failure to reproduce
   the whole file. Freeze the graph before opening the newer results.

The two examples provide significant information. In this test the
teacher supplies both ends of the change. Nothing establishes that the
new name is available from a package or that the revised call is correct.
