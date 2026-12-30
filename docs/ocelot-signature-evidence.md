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

## Result on the exposed function

The [compiler mapping](https://docs.python.org/3.14/reference/datamodel.html#codeobject.co_lines)
associated the observed line with only `first_true` at 439. On
that parent, two unrelated examples changed a named parameter's
default from `False` to `None`. Ocelot inferred `absent default`
among five available operations and previewed the change at line
439 after six runs of the three public checks. This was one of the
known historical changes used to choose the teaching.

The [rule](../scripts/practice_reached.py) checks the parameter
list's owner when locating the word and again against the measured
patch. Matching a line in an unrelated function, even with the same
name, cannot justify it. A one-line definition may share its only
line with the surrounding code. Decorators can also shift an entry
line. The graph can miss valid changes in those cases. The line
table describes code compiled by the observing Python interpreter.
Use checks on that same source and interpreter.

The [CLI exercise](../tests/test_practice_reached_migrated.py)
reloads a lesson and uses two classes with the same method name.
Only `Parser.read` needs to change. When the test passes `False`
explicitly with the same coverage, the edit cannot solve it. No
patch is returned. Requiring a traceback also withholds the
preview when the exception occurs only in the test.

```bash
python -m pytest -q tests/test_practice_reached_migrated.py \
    -k 'signature or parameter or shared_or_nested or compiler_line_map'
```
