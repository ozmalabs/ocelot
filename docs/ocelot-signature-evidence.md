# Can a failing test reach a declaration indirectly?

31 December 2026. Work on the exposed examples only. The
[new library comparison](ocelot-native-library-transfer.md)
is still sealed. On the earlier change `4202178`, one failing test
reached line 456 of a Python function. Its parameters were on line
439. Ocelot learned a default argument change but found no covered
occurrence. All observed instructions for line 456 belonged to
the code object starting on line 439.

## Plan

1. Supply the Python compiler's line table alongside the parsed
   parameter list. Retain all owners on shared lines. Do not
   execute the module or inspect argument values to produce this
   observation.
2. In the graph require the source path, declaration line and
   function name to agree. Each failure must have visited a line
   with that single owner. Apply this only to a lesson on the
   parameter list. Do not give a different statement an extra
   way to qualify. A requested traceback remains a restriction.
3. Check an unrelated method with the same name, nested code,
   shared lines, passing callers, conflicting failures and
   edits with unrelated passing alternatives. Verify after restart
   on real tests. Test the earlier historical module with three
   public checks and keep the other methods for grading.
4. Keep the uncertainty visible. Even when a function ran, the
   caller might have supplied the argument. A proposed default
   still needs evidence from testing the edited version twice.
