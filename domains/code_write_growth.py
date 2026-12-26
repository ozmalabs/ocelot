"""code_write_growth — CODE-4: THE AGENT GROWS ITS OWN WRITE-CODEBOOK.

CODE-1 made code a READ register with a mintable codebook. CODE-2 made
understanding = prediction. CODE-3 made writing reading-reversed, from a
SMALL, hand-authored `code_write_constructions.json` starter vocabulary --
"a request outside the small starter vocabulary ... abstains honestly ...
growing the vocabulary is CODE-4's, not silently approximated here."

CODE-4 hands that growth to the agent itself. An out-of-vocabulary write
request no longer just abstains -- `world_adapter._write_function_reply`
records a mechanical outcome datum, `seeds/code_write_gap.json`'s
`note_code_write_gap` rule DECIDES that's a capability gap and files a
`SelfConcern{kind:'code_write'}` (the gap_awareness precedent, zero new
plumbing for surfacing/promotion). THIS module supplies the two sanctioned
ways the gap closes -- both by WIDENING `seeds/code_write_constructions.json`
via `teach()` (the cue-adoption precedent: adoption = teach(), revert =
remove the node), never by a Python if/elif over request text:

  1. TEACH BY EXAMPLE (`teach_write_shape_from_example`) -- the DEEPEST
     close: a human pastes a real, runnable example function in chat. The
     agent READS it (`code_reading.read_function`, the SAME faculty CODE-1/2
     already use on its own repo) -- the read Term + args + desc BECOME the
     new write construction, with trigger tokens taken from the ORIGINAL
     unresolved request's own content words (so the taught shape answers the
     SAME request that filed the gap). Reading closes the write gap: this is
     "writing is reading reversed" one level up -- now the WRITE CODEBOOK
     ITSELF is grown by a read.

  2. COMPOSE FROM PREDICATION (`compose_write_shape_from_predication`) -- a
     narrower, example-free close for a SMALL closed family: a request whose
     predicate is a held morphological multiplier/offset word
     (`seeds/write_shape_predication.json` -- "doubles" stems to "double",
     which resolves to Concept{multiplier_factor:2}) composes an arithmetic
     Term (`Times(Var(arg), Lit(factor))` / `Plus(Var(arg), Lit(delta))`)
     from vocabulary CODE-1/2 already hold. Outside that small family this
     HONESTLY EXHAUSTS ({ok: False, reason: "composition exhausted: ..."}) --
     the documented CODE-4 boundary: general English-predicate-to-Term
     synthesis is NOT attempted here; the teach-by-example path is the
     general close.

Both paths VALIDATE before adoption (`validate_written_function_by_running`,
item 5 of the CODE-4 spec): the candidate Term is rendered as a real function
and EXEC'd on sample inputs, checked against the SAME Term's own native
evaluation (`native.evaluate`) -- the agent validates its new ability by
prediction, agreeing with itself, before teaching it.

`ground_identifier_words` closes the CODE-4 identifier-grounding item: a
read/written function's identifier words (case-split via
`code_reading._split_identifier`, unchanged) are run through the EXISTING
teacher chain (`WorldAdapter.ground_unknowns`) -- previously a dead end (no
caller ever did this), now wired so an unknown identifier word is queued for
grounding/inquiry exactly like any other unknown word in a message.

ARCHITECTURE (CLAUDE.md): the only DECISIONS here are (a) whether a
predicate resolves in the held vocabulary (a graph lookup, not a branch over
meaning) and (b) whether the two Terms/execs AGREE (a boolean comparison of
two already-computed values) -- everything else is text prep, calls into the
existing read/write/render faculties, and `teach()`.
"""
from __future__ import annotations

import ast
from copy import deepcopy
import json
import re
from typing import Any, Optional

from domains import code_reading as cdr
from domains import code_writing as cw
from domains import independent_adequacy as ia
from domains.teach import teach


# --------------------------------------------------------------------------- #
#  THIN I/O-BOUNDARY CLASSIFIER — "is this chat message a Python function
#  example?" Mechanical (ast.parse + a FunctionDef walk); never decides WHAT
#  the function means (code_reading's job, downstream). Same legal status as
#  code_writing.looks_like_write_request (CLAUDE.md's own carve-out).
# --------------------------------------------------------------------------- #
def looks_like_code_example(text: str) -> bool:
    if not text or "def " not in text:
        return False
    stripped = text.strip()
    tree = _try_parse(stripped)
    if tree is None:
        idx = stripped.find("def ")
        tree = _try_parse(stripped[idx:]) if idx >= 0 else None
    if tree is None:
        return False
    return any(isinstance(n, ast.FunctionDef) for n in ast.walk(tree))


def standalone_function(text: str) -> bool:
    """Mechanical input fact for the turn-bound code example rule."""
    tree = _try_parse(text.strip())
    return bool(tree is not None and len(tree.body) == 1
                and isinstance(tree.body[0], ast.FunctionDef)
                and not tree.body[0].decorator_list)


def _try_parse(src: str):
    try:
        return ast.parse(src)
    except (SyntaxError, ValueError, RecursionError):
        return None


# --------------------------------------------------------------------------- #
#  IDENTIFIER GROUNDING — wires code_reading._split_identifier's word-split
#  into the EXISTING teacher chain (WorldAdapter.ground_unknowns), previously
#  a dead end: no caller ever passed identifier words through it.
# --------------------------------------------------------------------------- #
def ground_identifier_words(agent, names: list) -> list:
    """Case-split every name in `names` (`code_reading._split_identifier`,
    unchanged) and run the joined words through `agent.ground_unknowns` — the
    SAME per-word teacher I/O loop any other unknown word in a message goes
    through. Returns the words newly grounded (mirrors `ground_unknowns`'s
    own return). No-ops (returns []) when the agent carries no `_self_teacher`
    and no explicit teacher is supplied — `ground_unknowns`'s own contract."""
    ground = getattr(agent, "ground_unknowns", None)
    if ground is None or not names:
        return []
    words: list = []
    for nm in names:
        for w in cdr._split_identifier(nm):
            if w not in words:
                words.append(w)
    if not words:
        return []
    return ground(" ".join(words))


# --------------------------------------------------------------------------- #
#  VALIDATE BY RUNNING (item 5) — exec the candidate function in ISOLATION,
#  compare against the agent's OWN model prediction (native evaluation of the
#  held Term). Agreement gates adoption/reply; never fabricated.
# --------------------------------------------------------------------------- #
def validate_written_function_by_running(source: str, name: str, args: list,
                                         sample_env: dict, expected: Any) -> dict:
    ns: dict = {}
    try:
        exec(source, ns)  # noqa: S102 -- isolated namespace, agent's own written source
    except Exception as e:  # noqa: BLE001
        return {"ran": False, "agree": False,
               "reason": "%s: %s" % (type(e).__name__, e)}
    fn = ns.get(name)
    if fn is None:
        return {"ran": False, "agree": False,
               "reason": "no %r in the exec'd namespace" % name}
    try:
        got = fn(*[sample_env[a] for a in args])
    except Exception as e:  # noqa: BLE001
        return {"ran": False, "agree": False,
               "reason": "%s: %s" % (type(e).__name__, e)}
    return {"ran": True, "agree": got == expected, "observed": got, "expected": expected}


def validate_request_contract(source: str, name: str, args: list,
                              request_text: str, *, agent=None) -> dict | None:
    """Check a small, explicit set of natural-language code contracts.

    These checks are independent of the ShapeDecode term, avoiding the
    previous self-consistency trap where generated code was compared only to
    the same possibly misselected construction. Unrecognized contracts return
    None and remain subject to the normal codebook/replay path.
    """
    # For a single held predicate, use the concept's own independent
    # examples. Neither the candidate term nor a teacher supplies the labels.
    tokens = cw._content_tokens(request_text, agent) if agent is not None else []
    concept = (_predication_concept(cdr._resolve(agent)[0], tokens[0])
               if len(tokens) == 1 else None)
    cases = (concept or {}).get("probe_cases")
    if cases:
        if len(args) != 1:
            return {"supported": True, "passed": False, "contract": concept["name"],
                    "reason": "expected one input"}
        return _check_examples(source, name, args, concept["name"], cases)

    text = " ".join(str(request_text or "").lower().split())
    is_identity = (
        len(args) == 1
        and ("identity" in str(name).lower()
             or "same value" in text or "unchanged" in text
             or "return itself" in text)
    )
    is_sort = (
        len(args) == 1 and "sort" in text
        and any(word in text for word in ("list", "items", "numbers"))
    )
    is_double = (
        len(args) == 1
        and any(re.search(pattern, text) for pattern in (
            r"\b(?:twice|two times)\s+" + re.escape(args[0]) + r"\b",
            r"\b2\s*\*\s*" + re.escape(args[0]) + r"\b",
            r"\b" + re.escape(args[0]) + r"\s*\*\s*2\b",
        ))
    )
    if not (is_identity or is_sort or is_double):
        return None
    contract = ("identity" if is_identity else
                "ascending_sort" if is_sort else "scalar_double")
    samples = ([0, -7, 3.5, "ocelot", None, [], [1, 2]] if is_identity
               else ([[3, -1, 3, 0], [], [2], [5, 1, 4]] if is_sort
                     else [0, 1, -3, 2.5]))
    cases = [(sample, sample if is_identity else sorted(sample) if is_sort else sample * 2)
             for sample in samples]
    return _check_examples(source, name, args, contract, cases)


def _check_examples(source, name, args, contract, cases):
    for sample, expected in cases:
        # Keep the reference independent even if a candidate mutates its input.
        check = validate_written_function_by_running(
            source, name, args, {args[0]: deepcopy(sample)}, expected)
        if not check["ran"]:
            return {"supported": True, "passed": False,
                    "contract": contract, "reason": check["reason"][:160]}
        actual = check["observed"]
        numeric = (contract != "identity" and type(actual) in (float, int)
                   and type(expected) in (float, int))
        if not check["agree"] or (type(actual) is not type(expected) and not numeric):
            return {"supported": True, "passed": False,
                    "contract": contract,
                    "reason": f"input {sample!r}: expected {expected!r}, got {actual!r}"}
    return {"supported": True, "passed": True,
            "contract": contract}


# --------------------------------------------------------------------------- #
#  TRIGGER TOKENS — the taught/composed shape's signature. From the ORIGINAL
#  unresolved request's own content words when we have one (so the new shape
#  answers the SAME request that filed the gap); else from the function's own
#  name, case-split (the read-side identifier tokenisation, reused).
# --------------------------------------------------------------------------- #
def _trigger_tokens(request_text: Optional[str], func_name: str, agent=None) -> list:
    if request_text:
        toks = cw._content_tokens(request_text, agent)
        if toks:
            return toks
    return [w.upper() for w in cdr._split_identifier(func_name)]


def _teach_shape(agent, *, shape_name: str, tokens: list, desc: str,
                 term: dict, args: list, taught_from: str,
                 taught_for: Optional[str] = None,
                 lesson_source: Optional[str] = None,
                 seeds_dir=None) -> dict:
    ground_template = {"desc": desc, "term": term, "args": list(args), "mode": "code_write"}
    attrs = {
        "name": shape_name,
        "kind": "code_write_construction",
        # CODE-CURRICULUM finding: every PRE-EXISTING code_write_construction
        # (seeds/code_write_constructions.json) stores its signature as ONE
        # TOKEN PER PART (e.g. [["LARGER"]]) -- the SAME convention
        # compose_function_from_request's own skeleton build uses for a
        # REQUEST's tokens (`[[t] for t in tokens]`). `json.dumps([tokens])`
        # instead packed EVERY trigger token into a SINGLE part -- invisible
        # while every taught/gate example reduced to exactly one content
        # word ('doubles', 'triples', ...), but a taught shape whose content
        # genuinely spans 2+ tokens (e.g. 'is_divisible' -> IS, DIVISIBLE)
        # could never be matched by ANY later request through the SAME
        # decode path. Fixed to the established one-token-per-part shape.
        "signature": json.dumps([[t] for t in tokens]),
        "ground_template": json.dumps(ground_template),
        "taught_from": taught_from,
    }
    if taught_for:
        # PROVENANCE the resolve_code_write_gap rule reads: this shape was
        # taught FOR that exact request text, so the rule (not Python) can
        # decide the matching code_write SelfConcern is now closed.
        attrs["taught_for"] = taught_for
    if lesson_source:
        # CODE-CURRICULUM (part C): PROVENANCE for a shape learned by
        # reading a PUBLISHED lesson document rather than a hand-pasted
        # chat example -- a mechanical datum copied onto the taught node
        # (never a decision), read back by domains.code_curriculum's
        # capability report / self-account so the agent can name WHERE a
        # shape came from.
        attrs["lesson_source"] = lesson_source
    kwargs = {"category": "code_write_constructions"}
    if seeds_dir is not None:
        kwargs["seeds_dir"] = seeds_dir
    # CURRICULUM WAVE 1, REOPEN SIGNAL: check LIVE-GRAPH novelty BEFORE
    # calling teach() -- teach()'s own `saved` return means "written to the
    # seed FILE", which is unconditionally False whenever
    # OZMA_SEED_PERSIST_DISABLED is set (the convention every measurement /
    # test / curriculum run in this repo already uses), so it is the WRONG
    # signal for "did the agent's live capability set grow". A ShapeSignature
    # already present in the live graph under this exact `name` means this is
    # a re-teach (not new); its absence beforehand, followed by teach()'s
    # unconditional live `agent.s.add_node` (step 1, always runs regardless
    # of persistence), means genuine growth.
    _sub2, _native2, ag2 = cdr._resolve(agent)
    already_held = any(
        _sub2.node(n)["attrs"].get("name") == shape_name
        for n in _sub2.nodes("ShapeSignature"))
    result = teach(agent, "ShapeSignature", attrs, **kwargs)
    if not already_held:
        # A dedicated `write_codebook_epoch` counter on the Agent node -- the
        # SAME mechanical "Python builder bumps an epoch" idiom
        # `grow_part_library` uses for `agent.codebook_epoch`
        # (seeds/shape_decode_loop.json's sd_redecode), kept as its OWN
        # counter (not the shared dynamic-quantization one) so this bump
        # never perturbs the unrelated shape-decode re-arm loop. A seed rule
        # (seeds/curriculum_study.json) reads this counter to re-arm a
        # blocked StudyLesson for re-attempt -- no Python decision, just the
        # fact that growth happened.
        cur_epoch = _sub2.node(ag2)["attrs"].get("write_codebook_epoch", 0) or 0
        _sub2.set_attr(ag2, "write_codebook_epoch", cur_epoch + 1)
    return result


# --------------------------------------------------------------------------- #
#  PATH 1 — TEACH BY EXAMPLE. Reading closes the write gap.
# --------------------------------------------------------------------------- #
def teach_write_shape_from_example(agent, example_source: str, *,
                                   request_text: Optional[str] = None,
                                   func_name: Optional[str] = None,
                                   seeds_dir=None,
                                   lesson_source: Optional[str] = None,
                                   contract_examples: Optional[list] = None,
                                   prepare_only: bool = False,
                                   adequacy_receipt: Optional[dict] = None,
                                   require_adequacy_receipt: bool = False,
                                   provider_evidence: Optional[dict] = None) -> dict:
    """READ a human-supplied example function (code_reading.read_function --
    the SAME faculty CODE-1/2 read the agent's own repo with), VALIDATE its
    Term by running (item 5), then TEACH it as a new code_write_construction
    ShapeSignature (adoption = teach(), the cue-adoption precedent). Returns
    {ok, shape, tokens, reading, validate, teach} or an honest {ok: False,
    reason} at whichever step didn't clear (never a fabricated shape).

    `lesson_source` (CODE-CURRICULUM, part C, additive): when the example
    came from a PUBLISHED document region rather than a chat-pasted example,
    the caller passes a provenance string (e.g. the lesson's file/URL) that
    is carried onto the taught ShapeSignature verbatim -- the SAME teach()
    path, just with one more mechanical fact attached.

    `contract_examples` (additive, opt-in): a list of independent
    `{inputs: {arg: value}, expected: value}` observations for `request_text`.
    When supplied, every row must match both native Term evaluation and the
    emitted Python function before any ShapeSignature is taught. These
    observations are caller-provided evidence; this method does not infer
    their correctness from the request text. Omission preserves the legacy
    teach-by-example behavior.

    `adequacy_receipt` (opt-in): when supplied, adoption also requires an
    integrity-checked accepted receipt bound to this exact source, Term,
    request, and lesson provenance. The receipt API checks consistency, not
    the identity or honesty of the external label provider. Set
    `require_adequacy_receipt=True` to refuse adoption when no receipt is
    supplied; leaving it false preserves the legacy caller contract.

    `provider_evidence` (strict-adapter path): when the agent was constructed
    with `require_authenticated_code_examples=True`, this must contain the
    request, audit rows, and receipt. The adapter-owned trusted key registry
    authenticates the signed rows, and the request must bind the exact local
    candidate and Term before this function reaches `_teach_shape`. This
    guard also covers callers such as `code_curriculum` that invoke this
    shared adoption function directly. If the adapter also enables
    `require_discriminating_code_example_probe`, the evidence must include a
    recomputable challenger-selection context; zero-entropy selections are
    refused."""
    if not isinstance(require_adequacy_receipt, bool):
        return {"ok": False, "reason": "require_adequacy_receipt must be boolean"}
    if not isinstance(prepare_only, bool):
        return {"ok": False, "reason": "prepare_only must be boolean"}
    strict_provider_auth = bool(getattr(agent, "require_authenticated_code_examples", False))
    if strict_provider_auth and (not isinstance(provider_evidence, dict) or
            not {"request", "audit_rows", "receipt"}.issubset(provider_evidence)):
        return {"ok": False,
                "reason": "provider-authenticated adequacy evidence required"}
    reading = cdr.read_function(agent, example_source, func_name)
    if reading.get("term") is None:
        return {"ok": False, "reason": reading.get("emit_error") or reading.get("note")
                                        or "read gave no emittable Term",
               "reading": reading}
    term = reading["term"]
    args = list(reading["args"])
    desc = reading.get("what_does") or ("computed by %s" % reading["name"])

    _sub, native, _ag = cdr._resolve(agent)
    # Task-specific independent cases often carry the real input shape (for
    # example, a list of (name, score) pairs). Use the first such input for
    # the initial Term/render agreement check instead of an unrelated generic
    # sample that may not satisfy the function's domain.
    if contract_examples is not None:
        if (not isinstance(contract_examples, list) or not contract_examples
                or not isinstance(contract_examples[0], dict)
                or set(contract_examples[0]) != {"inputs", "expected"}
                or not isinstance(contract_examples[0]["inputs"], dict)
                or set(contract_examples[0]["inputs"]) != set(args)):
            return {"ok": False,
                    "reason": "contract_examples must begin with a valid task input",
                    "reading": reading}
        sample_env = dict(contract_examples[0]["inputs"])
    else:
        sample_env = cw._sample_env(args)
    try:
        model_result = native.evaluate(term, sample_env)
    except Exception as e:  # noqa: BLE001
        return {"ok": False,
               "reason": "held Term does not evaluate: %s: %s" % (type(e).__name__, e),
               "reading": reading}

    written_source = cw.write_function(agent, reading["name"], args, term)
    check = validate_written_function_by_running(
        written_source, reading["name"], args, sample_env, model_result)
    if not check["agree"]:
        return {"ok": False,
               "reason": "validate-by-running disagreement: %r" % (check,),
               "reading": reading, "written_source": written_source, "validate": check}

    if request_text:
        contract = validate_request_contract(
            written_source, reading["name"], args, request_text, agent=agent)
        if contract is not None and not contract["passed"]:
            return {"ok": False, "reason": "request examples failed: " + contract["reason"],
                    "reading": reading, "validate": check, "request_contract": contract}

    contract_check = None
    if contract_examples is not None:
        try:
            checked = []
            for index, row in enumerate(contract_examples):
                if not isinstance(row, dict) or set(row) != {"inputs", "expected"}:
                    raise ValueError("case %d must contain exactly inputs and expected" % index)
                env = row["inputs"]
                if not isinstance(env, dict) or set(env) != set(args):
                    raise ValueError("case %d inputs must exactly match function arguments" % index)
                expected = row["expected"]
                native_value = native.evaluate(term, env)
                run = validate_written_function_by_running(
                    written_source, reading["name"], args, deepcopy(env), expected)
                if not run["ran"]:
                    raise ValueError(run["reason"])
                python_value = run["observed"]
                native_match = type(native_value) is type(expected) and native_value == expected
                python_match = type(python_value) is type(expected) and python_value == expected
                checked.append({"index": index, "inputs": dict(env),
                                "expected": expected, "native_output": native_value,
                                "python_output": python_value,
                                "native_match": native_match, "python_match": python_match})
                if not native_match or not python_match:
                    return {"ok": False, "reason": "contract example %d did not match expected output" % index,
                            "reading": reading, "validate": check,
                            "contract_validation": {"ok": False, "checked": checked,
                                                    "failed_index": index,
                                                    "native_output": native_value,
                                                    "python_output": python_value,
                                                    "expected": expected}}
            contract_check = {"ok": True, "checked": checked}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "reason": "invalid contract examples: %s: %s" % (type(e).__name__, e),
                    "reading": reading, "validate": check,
                    "contract_validation": {"ok": False}}

    candidate_id = ia.candidate_id_for_write_shape(
        example_source, reading["name"], args, term, request_text, lesson_source)
    provider_verification = None
    if strict_provider_auth:
        request = provider_evidence["request"]
        if (not isinstance(request, dict)
                or request.get("candidate_id") != candidate_id
                or request.get("term_sha256") != ia._digest(term)):
            return {"ok": False,
                    "reason": "provider evidence is bound to another candidate or Term",
                    "reading": reading, "candidate_id": candidate_id}
        from domains.adequacy_provider_auth import verify_signed_audit_evidence
        provider_verification = verify_signed_audit_evidence(
            request, provider_evidence["audit_rows"], provider_evidence["receipt"],
            getattr(agent, "_trusted_adequacy_provider_keys", {}))
        if not provider_verification["ok"]:
            return {"ok": False,
                    "reason": "provider-authenticated adequacy evidence required",
                    "reading": reading, "candidate_id": candidate_id,
                    "provider_auth": provider_verification}
        if bool(getattr(agent, "require_discriminating_code_example_probe", False)):
            context = provider_evidence.get("probe_selection_context")
            required = {"challenger_terms", "acquisition_rows", "admissible_inputs",
                        "acquisition_source_ids", "seed", "selection"}
            if not isinstance(context, dict) or not required.issubset(context):
                return {"ok": False,
                        "reason": "discriminating probe selection evidence required",
                        "reading": reading, "candidate_id": candidate_id,
                        "provider_auth": provider_verification}
            try:
                from domains.adequacy_probe_selection import select_disagreement_probe
                selected = select_disagreement_probe(
                    candidate_id, term, context["challenger_terms"],
                    context["acquisition_rows"], context["admissible_inputs"],
                    lambda challenger, env: native.evaluate(challenger, env),
                    seed=context["seed"])
                selection_matches = selected == context["selection"]
                probes = request.get("probes")
                probe_bound = (isinstance(probes, list) and len(probes) == 1
                    and isinstance(probes[0], dict)
                    and probes[0].get("inputs") == selected["input"]
                    and probes[0].get("input_sha256") == selected["selected_input_sha256"])
                source_ids = context["acquisition_source_ids"]
                if not isinstance(source_ids, list) or not source_ids:
                    raise ValueError("selection acquisition source IDs must be a non-empty list")
                acquisition_hash = ia._digest({
                    "rows": context["acquisition_rows"],
                    "source_ids": sorted(set(source_ids))})
                request_bound = (request.get("seed") == selected["selection_id"]
                    and request.get("acquisition_sha256") == acquisition_hash
                    and request.get("domain_sha256") == ia._digest([selected["input"]]))
            except Exception as exc:  # noqa: BLE001 -- malformed selection fails closed
                return {"ok": False,
                        "reason": "invalid discriminating probe selection evidence",
                        "reading": reading, "candidate_id": candidate_id,
                        "provider_auth": provider_verification,
                        "probe_selection_error": type(exc).__name__}
            if (not selection_matches or not probe_bound or not request_bound
                    or selected["prediction_entropy_bits"] <= 0):
                return {"ok": False,
                        "reason": "no valid discriminating adequacy probe",
                        "reading": reading, "candidate_id": candidate_id,
                        "provider_auth": provider_verification,
                        "probe_selection": selected}
        adequacy_receipt = provider_evidence["receipt"]
        require_adequacy_receipt = True
    if (require_adequacy_receipt or adequacy_receipt is not None) and not ia.verify_accepted_receipt(
            adequacy_receipt, candidate_id, term):
        return {"ok": False, "reason": "independent adequacy receipt missing, invalid, or bound to another candidate",
                "reading": reading, "validate": check,
                "contract_validation": contract_check, "candidate_id": candidate_id}

    tokens = _trigger_tokens(request_text, reading["name"], agent)
    shape_name = "taught_%s" % reading["name"]
    if prepare_only:
        # Independent replay can inspect the exact term, rendered function,
        # and task contracts without widening the live write codebook. The
        # graph's later adoption decision calls this routine again with the
        # default prepare_only=False.
        return {"ok": True, "shape": shape_name, "tokens": tokens,
                "reading": reading, "term": term, "args": args,
                "desc": desc, "written_source": written_source,
                "validate": check, "contract_validation": contract_check,
                "candidate_id": candidate_id}

    # IDENTIFIER GROUNDING (item 4): the example's own arg names + function
    # name are unknown identifier words worth grounding through the teacher
    # chain, exactly like any other unknown word.
    ground_identifier_words(agent, [reading["name"]] + args)

    result = _teach_shape(agent, shape_name=shape_name, tokens=tokens, desc=desc,
                          term=term, args=args, taught_from="example",
                          taught_for=request_text, lesson_source=lesson_source,
                          seeds_dir=seeds_dir)
    return {"ok": True, "shape": shape_name, "tokens": tokens, "reading": reading,
           "written_source": written_source, "validate": check,
           "contract_validation": contract_check, "candidate_id": candidate_id,
           "adequacy_receipt": adequacy_receipt, "provider_auth": provider_verification,
           "teach": result}


# --------------------------------------------------------------------------- #
#  PATH 2 — COMPOSE FROM PREDICATION. A small closed morphological family;
#  outside it, an HONEST exhausted trail (never a fabricated Term).
# --------------------------------------------------------------------------- #
def _stem(word: str) -> list:
    """Mechanical morphological candidates for a content word: the word
    itself, and (if it ends in 's') the word with the trailing 's' stripped
    ('doubles' -> 'double') -- a fixed text-prep step, the same status
    ast_to_term's fixed maps have, never a decision about MEANING."""
    w = word.lower()
    cands = [w]
    if w.endswith("s") and len(w) > 1:
        cands.append(w[:-1])
    return cands


def _predication_concept(sub, word: str) -> Optional[dict]:
    native = getattr(sub, "_inner", None)
    for cand in _stem(word):
        concepts = (native.nodes_where("Concept", "name", cand)
                    if native is not None and native.has_attr_index("Concept", "name")
                    else sub.nodes("Concept"))
        for n in concepts:
            at = sub.node(n)["attrs"]
            if at.get("name") == cand and (
                    "multiplier_factor" in at or "offset_delta" in at):
                return dict(at)
    return None


def compose_write_shape_from_predication(agent, request_text: str, *,
                                         arg_name: str = "a",
                                         seeds_dir=None) -> dict:
    """Resolve `request_text`'s content-word predicate against the held
    morphological multiplier/offset vocabulary (`seeds/
    write_shape_predication.json`) and compose an arithmetic Term from
    ALREADY-HELD DSL vocabulary. Validates by running, then teaches (same
    contract as `teach_write_shape_from_example`). Outside the held small
    family: {ok: False, reason: "composition exhausted: ..."} — the honest
    boundary this path documents (general predicate-to-Term synthesis is the
    teach-by-example path's job, not this one's)."""
    sub, native, _ag = cdr._resolve(agent)
    tokens = cw._content_tokens(request_text, agent)
    if not tokens:
        return {"ok": False, "reason": "no content words in the request"}
    concept = None
    matched_token = None
    for t in tokens:
        concept = _predication_concept(sub, t)
        if concept is not None:
            matched_token = t
            break
    if concept is None:
        return {"ok": False,
               "reason": "composition exhausted: no held numeric/morphological "
                        "mapping for any of %r" % (tokens,),
               "tokens": tokens}

    args = [arg_name]
    if "multiplier_factor" in concept:
        factor = float(concept["multiplier_factor"])
        term = {"type": "Times", "items": [
            {"type": "Var", "name": arg_name}, {"type": "Lit", "value": factor}]}
        desc = "computes %s of a number" % concept.get("description", concept["name"])
    else:
        delta = float(concept["offset_delta"])
        term = {"type": "Plus", "items": [
            {"type": "Var", "name": arg_name}, {"type": "Lit", "value": delta}]}
        desc = "computes %s of a number" % concept.get("description", concept["name"])

    sample_env = cw._sample_env(args)
    try:
        model_result = native.evaluate(term, sample_env)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": "composed Term does not evaluate: %s: %s"
                                       % (type(e).__name__, e)}
    written_source = cw.write_function(agent, "composed_function", args, term)
    check = validate_written_function_by_running(
        written_source, "composed_function", args, sample_env, model_result)
    if not check["agree"]:
        return {"ok": False, "reason": "validate-by-running disagreement: %r" % (check,),
               "written_source": written_source, "validate": check}

    shape_name = "composed_%s" % concept["name"]
    result = _teach_shape(agent, shape_name=shape_name, tokens=tokens, desc=desc,
                          term=term, args=args, taught_from="predication",
                          taught_for=request_text, seeds_dir=seeds_dir)
    return {"ok": True, "shape": shape_name, "tokens": tokens, "matched": matched_token,
           "term": term, "args": args, "validate": check, "teach": result}


# --------------------------------------------------------------------------- #
#  NL-PROMOTE — "Work on the doubles gap." The gap selection is a mechanical
#  content-word overlap read (the promote_self_concern content_words
#  precedent — daemon plumbing, not agent reasoning); WHETHER the gap closes
#  is the composer's own verdict (held-vocabulary resolution + validation);
#  THAT it closed is the resolve_code_write_gap rule's decision, reading the
#  taught shape's own taught_for provenance in the next run_rules pass.
# --------------------------------------------------------------------------- #
def work_on_code_write_gap(agent, nl_text: str, *, seeds_dir=None) -> dict:
    """The NL surface of the composition path: select the pending code_write
    SelfConcern whose content shares a content word with `nl_text` (word
    overlap, mechanical; latest wins on a tie — the recency precedent), then
    run `compose_write_shape_from_predication` on THE GAP'S OWN request
    content. On success the taught shape carries `taught_for=<the request>`,
    and the seeded `resolve_code_write_gap` rule marks the concern resolved
    in the agent's own next rule pass — never a Python status write here.
    On exhaustion: the honest exhausted trail, naming teach-by-example as
    the remaining sanctioned close."""
    gaps = pending_code_write_gaps(agent)
    if not gaps:
        return {"ok": False, "reason": "no pending code_write gaps"}
    words = {w.strip(".,?!;:()[]\"'").lower() for w in nl_text.split()} - {""}
    picked = None
    for g in gaps:  # latest matching wins (iteration is oldest->newest)
        gap_words = {w.strip(".,?!;:()[]\"'").lower()
                     for w in str(g.get("content", "")).split()}
        if words & gap_words:
            picked = g
    if picked is None:
        picked = gaps[-1]
    request_text = str(picked.get("content", ""))
    result = compose_write_shape_from_predication(agent, request_text,
                                                  seeds_dir=seeds_dir)
    result["gap_content"] = request_text
    if not result.get("ok"):
        result["reason"] = ("%s -- the remaining sanctioned close is "
                           "teach-by-example: paste a real example function "
                           "in chat and I will read it."
                           % result.get("reason", "composition failed"))
    return result


# --------------------------------------------------------------------------- #
#  GROWTH-RULE INSTALL (mechanical adapter I/O — mirrors code_writing.
#  ensure_write_codebook; for minimal boots that skipped load_all_seeds'
#  glob. A full boot already has seeds/code_write_gap.json installed.)
# --------------------------------------------------------------------------- #
def ensure_growth_rules(agent) -> None:
    sub, native, ag_node = cdr._resolve(agent)
    import os
    from substrate.seed_loader import engine_rules_only
    installed = {sub.node(n)["attrs"].get("id") for n in sub.nodes("Seed")}
    for name in ("write_shape_predication", "code_write_gap"):
        if name in installed:
            continue
        path = os.path.join(cdr._ROOT, "seeds", name + ".json")
        with open(path) as f:
            manifest = json.load(f)
        native.load_seed_manifest(engine_rules_only(manifest), ag_node)
        sub.add_node("Seed", {"id": name, "version": manifest["version"]})


# --------------------------------------------------------------------------- #
#  READ-CODEBOOK GROWTH RESIDUAL (item 2) — mechanical reader over the
#  low-priority naming gaps `note_code_read_naming_gap` files (never a
#  decision here; the rule already decided).
# --------------------------------------------------------------------------- #
def pending_naming_gaps(agent) -> list:
    sub = getattr(agent, "s", agent)
    inner = getattr(agent, "inner", None) or getattr(sub, "_inner", sub)
    ag_node = None
    for n in sub.nodes("Agent"):
        if not sub.node(n)["attrs"].get("is_class"):
            ag_node = n
            break
    if ag_node is None:
        return []
    out = []
    for sc in inner.neighbours(ag_node, "has_self_concern"):
        if not inner.has_node(sc):
            continue
        at = sub.node(sc)["attrs"]
        if at.get("kind") == "code_read_naming" and at.get("status") != "retired":
            out.append(at)
    return out


def pending_code_write_gaps(agent) -> list:
    """Mechanical reader: every held, un-retired code_write SelfConcern."""
    sub = getattr(agent, "s", agent)
    inner = getattr(agent, "inner", None) or getattr(sub, "_inner", sub)
    ag_node = None
    for n in sub.nodes("Agent"):
        if not sub.node(n)["attrs"].get("is_class"):
            ag_node = n
            break
    if ag_node is None:
        return []
    out = []
    for sc in inner.neighbours(ag_node, "has_self_concern"):
        if not inner.has_node(sc):
            continue
        at = sub.node(sc)["attrs"]
        if at.get("kind") == "code_write" and at.get("status") != "retired":
            out.append(at)
    return out


__all__ = [
    "looks_like_code_example", "ground_identifier_words",
    "validate_written_function_by_running", "teach_write_shape_from_example",
    "compose_write_shape_from_predication", "work_on_code_write_gap",
    "ensure_growth_rules", "pending_naming_gaps", "pending_code_write_gaps",
]
