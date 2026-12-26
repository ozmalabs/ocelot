#!/usr/bin/env python3
"""Build seeds/situation_conversation.json deterministically.

The emitted seed contains only graph data: held cue vocabulary (Concept nodes)
and executable Rust-engine rules.  Run this script after editing the rule
builder; the generated JSON is the file the runtime loads.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds" / "situation_conversation.json"
CUES_OUT = ROOT / "seeds" / "situation_conversation_cues.json"


def L(v):
    return {"type": "Lit", "value": v}


def V(n):
    return {"type": "Var", "name": n}


def Let(name, value, body):
    return {"type": "Let", "name": name, "value": value, "body": body}


def A(n, k):
    return {"type": "Attr", "node": (V(n) if isinstance(n, str) else n), "key": k}


def _term(value):
    return value if isinstance(value, dict) and ("type" in value or "__term__" in value) else L(value)


def Eq(a, b):
    return {"type": "Eq", "a": _term(a), "b": _term(b)}


def Not(a):
    return {"type": "Not", "arg": _term(a)}


def And(*items):
    flat = []
    for item in items:
        if isinstance(item, dict) and item.get("type") == "And":
            flat.extend(item["items"])
        elif isinstance(item, list):
            flat.extend(item)
        else:
            flat.append(item)
    return {"type": "And", "items": flat}


def Or(*items):
    flat = []
    for item in items:
        if isinstance(item, dict) and item.get("type") == "Or":
            flat.extend(item["items"])
        elif isinstance(item, list):
            flat.extend(item)
        else:
            flat.append(item)
    return {"type": "Or", "items": flat}


def Gte(a, b):
    return {"type": "Gte", "a": _term(a), "b": _term(b)}


def Lt(a, b):
    return {"type": "Lt", "a": _term(a), "b": _term(b)}


def Gt(a, b):
    return {"type": "Gt", "a": _term(a), "b": _term(b)}


def Minus(a, b):
    return {"type": "Minus", "a": _term(a), "b": _term(b)}


def Plus(*items):
    return {"type": "Plus", "items": [_term(item) for item in items]}


def Times(*items):
    return {"type": "Times", "items": [_term(item) for item in items]}


def Count(source):
    return {"type": "Count", "source": source}


def NodesOfType(t):
    return {"type": "NodesOfType", "node_type": t}


def Neighbours(node, edge):
    return {"type": "Neighbours", "node": node if not isinstance(node, str) else V(node),
            "edge_type": edge}


def Filter(source, var, predicate):
    return {"type": "Filter", "source": source, "var_name": var, "predicate": predicate}


def FilterList(source, var, predicate):
    return {"type": "FilterList", "source": source, "var_name": var, "predicate": predicate}


def Exists(source, var, predicate):
    return {"type": "Exists", "source": source, "var_name": var, "predicate": predicate}


def MapList(source, var, value):
    return {"type": "MapList", "source": source, "var_name": var, "value": value}


def Join(sep, items):
    return {"type": "Join", "separator": L(sep), "items": items}


def SortBy(source, var, key):
    return {"type": "SortBy", "source": source, "var_name": var, "key": key}


def Argmin(source, var, value):
    return {"type": "Argmin", "source": source, "var_name": var, "value": value}


def Pick(source):
    return {"type": "Pick", "source": source}


def IfThenElse(cond, then, other):
    return {"type": "IfThenElse", "cond": cond, "then": then, "other": other}


def StringConcat(*parts):
    return {"type": "StringConcat", "parts": [_term(part) for part in parts]}


def StringIndexOf(hay, needle):
    return {"type": "StringIndexOf", "haystack": _term(hay), "needle": _term(needle)}


def T(term):
    return {"__term__": term}


def nonempty(key, var="q"):
    return And(Not(Eq(A(var, key), None)), Not(Eq(A(var, key), "")))


def null_or_empty(key, var="q"):
    return Or(Eq(A(var, key), None), Eq(A(var, key), ""))


def _optional_suffix(var, key):
    return IfThenElse(
        nonempty(key, var),
        StringConcat(L(" "), A(var, key)),
        L(""),
    )


def speaker_lead(var, lead):
    # Preserve the original subject (including names) in the evidence.
    return StringConcat(lead,IfThenElse(Eq(StringIndexOf(A(var,'subject_display'),'The '),0),L(': '),L(' ')))

def claim_text(var, history=False, revised=False, rejected=None):
    prefix = IfThenElse(Eq(A(var, "source_kind"), "person"),
        StringConcat(L("Earlier, " if history else ""), A(var, "source_display"),
                     L(" said " if history else " now says " if revised else " says ")),
        IfThenElse(And(Eq(A(var,'source_kind'),'speaker'),
                       Eq(A(var,'epistemic_status'),'speaker_asserted_not_verified'),
                       Eq(A(var,'predicate_display'),StringConcat('will ',A(var,'predicate_key'))),
                       Or(nonempty('time_phrase',var),nonempty('place_phrase',var))),
            speaker_lead(var,'Earlier, you said' if history else 'You now say' if revised else 'You said'),
            StringConcat(L("Earlier, according to " if history else "Now, according to " if revised else "According to "),
                         A(var, "source_display"), L(", "))))
    return StringConcat(
        prefix, A(var, "subject_display"), L(" "),
        A(var, "predicate_display"),
        IfThenElse(nonempty("indirect_prep", var),
            StringConcat(_optional_suffix(var, "object_display"),
                         _optional_suffix(var, "indirect_prep"), _optional_suffix(var, "indirect_display")),
            StringConcat(_optional_suffix(var, "indirect_display"), _optional_suffix(var, "object_display"))),
        IfThenElse(And(sender_verb(var), nonempty("object_to", var)),
                   StringConcat(" to ", A(var, "object_to")), L("")),
        IfThenElse(And(Or(Eq(A(var, "predicate_key"), "borrow"), Eq(A(var, "predicate_key"), "receive")), nonempty("object_from", var)),
                   StringConcat(" from ", A(var, "object_from")), L("")),
        IfThenElse(nonempty("passive_agent", var), StringConcat(" by ", A(var, "passive_agent")), L("")),
        _optional_suffix(var, "time_phrase"),
        _optional_suffix(var, "place_phrase"),
        _optional_suffix(var, "as_phrase"),
        _optional_suffix(var, "reason_phrase"),
        _optional_suffix(var, "condition_phrase"),
        _optional_suffix(var, "purpose_phrase"),
        _optional_suffix(var, "instead_phrase"),
        StringConcat(", not ", rejected) if rejected is not None else L(""),
        L("."),
    )


def corrected_clause(var):
    return StringConcat(
        L("because "), A(var, "subject_display"), L(" "),
        A(var, "predicate_display"),
        _optional_suffix(var, "object_display"),
        _optional_suffix(var, "time_phrase"),
        _optional_suffix(var, "place_phrase"),
    )


def pred_match(c, other):
    return Or(
        Eq(A(c, "predicate_key"), A(other, "predicate_key")),
        Eq(A(c, "predicate_surface"), A(other, "predicate_key")),
        Eq(A(c, "predicate_key"), A(other, "predicate_surface")),
        Eq(A(c, "predicate_surface"), A(other, "predicate_surface")),
    )


def pred_match_cc(a, b):
    return Or(
        Eq(A(a, "predicate_key"), A(b, "predicate_key")),
        Eq(A(a, "predicate_surface"), A(b, "predicate_key")),
        Eq(A(a, "predicate_key"), A(b, "predicate_surface")),
        Eq(A(a, "predicate_surface"), A(b, "predicate_surface")),
    )


def claim_precedes(a, b):
    return Or(Lt(A(a, "turn_sequence"), A(b, "turn_sequence")),
              And(Eq(A(a, "turn_sequence"), A(b, "turn_sequence")),
                  Lt(A(a, "clause_index"), A(b, "clause_index"))))


def report_relation(left, right, *, compatible=False):
    roles = ("place_value", "time_value", "object_display")
    same_roles = And(*[Eq(A(left, k), A(right, k)) for k in
                       (*roles, "place_phrase", "time_phrase", "value_key")])
    one_difference = And(
        Not(Eq(A(left, "value_key"), A(right, "value_key"))),
        Or(*[And(nonempty(role, left), nonempty(role, right),
                 Not(Eq(A(left, role), A(right, role))),
                 *[Eq(A(left, k), A(right, k)) for k in roles if k != role])
             for role in roles]))
    opposite = Not(Eq(A(left, "polarity"), A(right, "polarity")))
    if compatible:
        return And(opposite, one_difference)
    return Or(And(opposite, same_roles),
              And(Eq(A(left, "polarity"), "affirmed"),
                  Eq(A(right, "polarity"), "affirmed"), one_difference))


def inventory_words(c):
    return {'type':'Split','text':A(c,'object_key'),'sep':L(' ')}

def inventory_kind(c):
    return Join(' ',{'type':'ListDrop','list':inventory_words(c),'index':L(0)})

def inventory_predicate(c):
    return Or(Eq(A(c,'predicate_key'),'have'),Eq(A(c,'predicate_key'),'bring'))

def counted_inventory(c):
    return And(inventory_predicate(c),Eq(A(c,'counted_inventory'),1))

def counted_draft(d):
    return And(inventory_predicate(d), Exists(Neighbours(d,'situation_token'),'num',And(
        Eq(A('num','dep'),'nummod'),
        Eq(StringIndexOf(A(d,'object_key'),StringConcat(A('num','lower'),' ')),0))))

def revision_subject_match():
    # Only a bare head can abbreviate a longer name, and only if the
    # speaker has no competing current referent for this predicate.
    return And(
        nonempty("subject_key", "c_new"),
        claim_precedes("c_old", "c_new"),
        Or(Not(counted_inventory('c_new')),
           And(counted_inventory('c_old'),Eq(inventory_kind('c_old'),inventory_kind('c_new')))),
        Eq(A("c_old", "subject_head"), A("c_new", "subject_head")),
        Or(Eq(A("c_new", "subject_key"), A("c_old", "subject_key")),
           Eq(A("c_new", "subject_key"), A("c_new", "subject_head"))),
        Not(Exists(Neighbours("agent", "situation_claim"), "alt",
                   And(Not(Eq(A("alt", "subject_key"), A("c_old", "subject_key"))),
                       Eq(A("alt", "revision_status"), "current"),
                       Eq(A("alt", "session_id"), A("c_new", "session_id")),
                       Eq(A("alt", "source_key"), A("c_new", "source_key")),
                       Eq(A("alt", "subject_head"), A("c_new", "subject_head")),
                       claim_precedes("alt", "c_new"),
                       pred_match_cc(V("alt"), V("c_new")),
                       Eq(A("c_new", "subject_key"), A("c_new", "subject_head"))))))

def topic_match(c, q):
    # Exact role match, a bare-head match, or a suffix modifier match such as
    # question "bread sale" against claim "Saturday bread sale". A qualified
    # noun still cannot match a different modifier ("silver key" vs "brass key").
    qualified_suffix = StringConcat(L(" "), A(q, "topic_key"))
    return And(nonempty("topic_key", q), Or(
        Eq(A(c, "subject_key"), A(q, "topic_key")),
        Eq(A(c, "object_key"), A(q, "topic_key")),
        And(nonempty("subject_key", c),
            Gte(StringIndexOf(A(c, "subject_key"), qualified_suffix), L(0))),
        And(nonempty("object_key", c),
            Gte(StringIndexOf(A(c, "object_key"), qualified_suffix), L(0))),
        And(Eq(A(q, "topic_key"), A(q, "topic_head")),
            Or(Eq(A(c, "subject_head"), A(q, "topic_head")),
               Eq(A(c, "object_head"), A(q, "topic_head"))))))


def requested_role(q):
    return IfThenElse(nonempty("inherited_role", q), A(q, "inherited_role"), A(q, "focus_primary"))


def matches_field(node, field, q='q'):
    return And(nonempty(field+'_value',node),Eq(A(node,field+'_value'),A(q,field+'_value')),
        Eq({'type':'CaseFold','text':A(node,field+'_phrase')},
           {'type':'CaseFold','text':A(q,field+'_phrase')}))

def schedule_constraint(q, role, field):
    return And(Eq(A(q,'predicate_key'),'be'),Eq(requested_role(q),role),nonempty(field+'_value',q))

def compatible_schedule(q,c):
    return And(*[Or(Not(schedule_constraint(q,role,field)),matches_field(c,field,q))
                 for role,field in [('place','time'),('time','place')]])

def role_match(q, c):
    role = requested_role(q)
    return And(compatible_schedule(q,c),Or(Not(Eq(role, "place")), nonempty("place_value", c)),
               Or(Not(Eq(role, "time")), nonempty("time_value", c)))


def property_match(q, c):
    return And(role_match(q, c), IfThenElse(nonempty("requested_predicate", q),
        Eq(A(c, "predicate_key"), A(q, "requested_predicate")),
        Or(null_or_empty("predicate_key", q), Eq(A(q, "predicate_key"), "say"),
           pred_match(c, q))))


def requested_inventory_item(q):
    words = Neighbours(q,'situation_token')
    return Join(' ',MapList(SortBy(Filter(words,'part',And(
        Or(Eq(A('part','pos'),'NOUN'), *[Eq(A('part','dep'),dep) for dep in ('amod','compound','dobj')]),
        Not(Eq(A('part','lower'),'many')), Lt(A('part','global_order'),
            A(Argmin(Filter(words,'aux',Eq(A('aux','dep'),'aux')),'v',A('v','global_order')),'global_order')))),
        'part',A('part','global_order')),'part',A('part','lower')))

def answer_match(q, c):
    source_present = And(
        nonempty("source_key", "q"),
        Eq(A(c, "source_key"), A(q, "source_key")),
        property_match(q, c),
        topic_match(c, q),
    )
    # In "what day is the inspection ...?" the requested slot occupies
    # the topic field; require the actual subject too.
    named_subject = And(
        Exists(Neighbours(q, "situation_token"), "wh", And(
            Eq(A("wh", "dep"), "det"), Eq(A("wh", "lower"), "what"))),
        Exists(Neighbours(q, "situation_token"), "named", And(
            Eq(A("named", "lemma"), A(c, "subject_key")),
            Or(Eq(A("named", "dep"), "attr"), Eq(A("named", "dep"), "nsubj")))))
    source_absent = And(
        null_or_empty("source_key", "q"),
        Or(And(topic_match(c, q), property_match(q, c)),
           And(role_match(q, c), pred_match(c, q), Or(
               null_or_empty("topic_key", q), named_subject,
               Eq(A(q, "focus_primary"), "person"),
               Eq(A(q, "focus_primary"), "thing")))),
    )
    # A shared predicate alone cannot identify an inventory entry. Match
    # the stated owner and the requested noun phrase, excluding the count.
    inventory = And(nonempty('grammatical_subject',q),
        Or(Eq(A(q,'predicate_key'),'have'), Eq(A(q,'predicate_key'),'bring')),
        Eq(A(q,'topic_key'),A(q,'grammatical_subject')))
    words = Neighbours(q,'situation_token')
    counted = Exists(words,'many',Eq(A('many','lower'),'many'))
    requested = requested_inventory_item(q)
    inventory_match = And(Eq(A(c,'subject_key'),A(q,'grammatical_subject')),
        Or(Not(counted),And(Not(Eq(requested,'')),
            Gte(StringIndexOf(StringConcat(' ',A(c,'object_key'),'|'),StringConcat(' ',requested,'|')),L(0)))))
    return IfThenElse(transfer_question(q), transfer_match(q, c),
        And(Or(source_present, source_absent),Or(Not(inventory),inventory_match)))


def giving(c):
    return Or(Eq(A(c, "predicate_key"), "give"), Eq(A(c, "predicate_key"), "receive"))


def transfer_question(q):
    return Or(loan_question(q), And(Eq(A(q, "focus_primary"), "person"), giving(q)))


def loan_question(q):
    return And(Eq(A(q, "focus_primary"), "person"),
        Or(Eq(A(q, "predicate_key"), "lend"), Eq(A(q, "predicate_key"), "borrow"),
           And(Eq(A(q, "predicate_key"), "report"), Eq(A(q, "topic_head"), "loan"))))


def loan_item(c, field):
    return IfThenElse(And(Eq(A(c, "passive"), 1), null_or_empty("object_key", c)),
                      A(c, "subject_" + field), A(c, "object_" + field))

def loan_party(c, role):
    def complement(prep):
        return IfThenElse(nonempty("oblique_" + prep, c), A(c, "oblique_" + prep),
                          A(c, "object_" + prep))
    actor = IfThenElse(Eq(A(c, "passive"), 1), A(c, "passive_agent"), A(c, "subject_display"))
    recipient = IfThenElse(And(Eq(A(c, "passive"), 1), nonempty("object_key", c)),
        A(c, "subject_display"), IfThenElse(nonempty("indirect_display", c),
            A(c, "indirect_display"), complement("to")))
    return IfThenElse(Or(Eq(A(c, "predicate_key"), role),
                         Eq(A(c, "predicate_key"), "give" if role == "lend" else "receive")), actor,
                      complement("from") if role == "lend" else recipient)

def sender_verb(c):
    return Or(Eq(A(c, "predicate_key"), "lend"), Eq(A(c, "predicate_key"), "give"))


def asks_sender(q):
    return Eq(sender_verb(q), null_or_empty("grammatical_subject", q))


def asserted_loan(c):
    return And(Not(giving(c)), asserted_transfer(c))


def asserted_transfer(c):
    return And(Or(giving(c), Eq(A(c, "predicate_key"), "lend"), Eq(A(c, "predicate_key"), "borrow")),
        Or(Eq(A(c, "predicate_display"), A(c, "predicate_surface")),
           And(Eq(A(c, "passive"), 1),
               Or(*[Eq(A(c, "predicate_display"), StringConcat(aux, " ", A(c, "predicate_surface")))
                    for aux in ("was", "were", "is", "are")]))),
        Eq(A(c, "polarity"), "affirmed"), null_or_empty("condition_phrase", c))


def same_transfer_context(a, b, *, match_time=True):
    # Source and session are bound by the surrounding join. Never merge two
    # transfers just because neither report names the sender.
    def sender(c):
        return {"type": "CaseFold", "text": loan_party(c, "lend")}
    return And(asserted_transfer(a), asserted_transfer(b), Eq(giving(a), giving(b)),
               Eq(A(a, "as_key"), A(b, "as_key")),
               Not(Eq(sender(a), "")), Eq(sender(a), sender(b)),
               Not(Eq(loan_item(a, "key"), "")), Eq(loan_item(a, "key"), loan_item(b, "key")),
               Eq(A(a, "time_value"), A(b, "time_value")) if match_time else L(True))


def transfer_constraints(q, c, *, switch_source=False, day=None, ignore_day=False):
    query_subject = IfThenElse(sender_verb(q),
                               loan_party(c, "lend"), loan_party(c, "borrow"))
    def participant_matches(field, role):
        return Or(null_or_empty(field, q),
                  Eq({"type": "CaseFold", "text": A(q, field)},
                     {"type": "CaseFold", "text": loan_party(c, role)}))

    return And(asserted_transfer(c), Eq(giving(q), giving(c)),
        Or(null_or_empty("as_key", q), Eq(A(q, "as_key"), A(c, "as_key"))),
        L(True) if ignore_day else (Or(null_or_empty("time_value", q), Eq(A(q, "time_value"), A(c, "time_value")))
         if day is None else Eq(day,A(c,'time_value'))),
        participant_matches("object_to", "borrow"),
        participant_matches("object_from", "lend"),
        L(True) if switch_source else Or(null_or_empty("source_key", q), Eq(A(q, "source_key"), A(c, "source_key"))),
        participant_matches("indirect_display", "borrow"),
        participant_matches("oblique_to", "borrow"),
        participant_matches("oblique_from", "lend"),
        Or(null_or_empty("grammatical_subject", q),
           Eq(A(q, "grammatical_subject"), {"type": "CaseFold", "text": query_subject})))


def transfer_match(q, c, *, switch_source=False, day=None, ignore_day=False):
    return And(transfer_constraints(q, c, switch_source=switch_source,day=day,ignore_day=ignore_day),
        Or(And(Eq(A(q, "predicate_key"), "report"),
               Or(Eq(A(q, "topic_key"), "loan"),
                  Eq(A(q, "topic_key"), StringConcat(loan_item(c, "key"), " loan"))),
               Eq(A(c, "epistemic_status"), "attributed_not_verified")),
           And(nonempty("grammatical_object", q),
               Eq(A(q, "grammatical_object"), loan_item(c, "key")),
               Not(Eq(IfThenElse(asks_sender(q), loan_party(c, "lend"), loan_party(c, "borrow")), "")))))


def transfer_answer(q, c):
    return IfThenElse(Eq(A(q, "predicate_key"), "report"),
        StringConcat(A(c, "source_display"), " reported the loan of ", loan_item(c, "display"), "."),
        StringConcat("According to ", A(c, "source_display"), ", ",
            IfThenElse(asks_sender(q), StringConcat(loan_party(c, "lend"), IfThenElse(giving(c), L(" gave "), L(" lent "))),
                       StringConcat(loan_party(c, "borrow"), IfThenElse(giving(c), L(" received "), L(" borrowed ")))),
            loan_item(c, "display"), _optional_suffix(c, "as_phrase"), _optional_suffix(c, "time_phrase"), "."))


# Reference candidate predicate over (reference r, entity e), and claim c.
def candidate_entity(r, e):
    predicate_for_claim = Or(
        Eq(A("cc", "predicate_key"), A(r, "context_predicate_key")),
        Eq(A("cc", "predicate_surface"), A(r, "context_predicate_key")),
        Eq(A("cc", "predicate_key"), A(r, "context_predicate_surface")),
        Eq(A("cc", "predicate_surface"), A(r, "context_predicate_surface")),
    )
    def person_content_match(rv, ev):
        verb = A(rv, "context_predicate_key")
        loan = Or(Eq(verb, "lend"), Eq(verb, "borrow"))
        other_transfer = Or(Eq(verb, "give"), Eq(verb, "receive"))
        pred = Or(
            And(nonempty("context_predicate_key", rv),
                Or(Eq(A("cc", "predicate_key"), A(rv, "context_predicate_key")),
                   Eq(A("cc", "predicate_surface"), A(rv, "context_predicate_key")))),
            And(nonempty("context_predicate_surface", rv),
                Or(Eq(A("cc", "predicate_key"), A(rv, "context_predicate_surface")),
                   Eq(A("cc", "predicate_surface"), A(rv, "context_predicate_surface")))),
            And(nonempty("context_subject_head", rv),
                Or(Eq(A("cc", "subject_head"), A(rv, "context_subject_head")),
                   Eq(A("cc", "object_head"), A(rv, "context_subject_head")))),
        )
        return Exists(
            NodesOfType("Proposition"), "cc",
            And(
                Eq(A("cc", "session_id"), A(rv, "session_id")),
                Eq(A("cc", "situation_claim"), 1),
                Eq(A("cc", "source_key"), A(ev, "key")),
                IfThenElse(And(Eq(A(rv, "role"), "report_source"), nonempty("context_object_key", rv),
                               Or(loan, other_transfer)),
                    And(asserted_transfer("cc"), Eq(giving("cc"), other_transfer),
                        Eq(loan_item("cc", "key"), A(rv, "context_object_key")),
                        Lt(A("cc", "turn_sequence"), A(rv, "turn_sequence"))), pred),
            ),
        )

    content_candidate_count = Count(Filter(
        NodesOfType("SituationEntity"), "pc",
        And(
            Eq(A("pc", "session_id"), A(r, "session_id")),
            Lt(A("pc", "first_global_order"), A(r, "global_order")),
            Eq(A("pc", "is_person"), 1),
            Eq(A("pc", "top_level_person"), 1),
            person_content_match(r, "pc"),
        ),
    ))
    recent_window = Gte(A(e, "last_mention_turn_seq"),
                        Minus(A(r, "turn_sequence"), L(2)))
    # A parser-uncertain source can make a known person's report ambiguous,
    # but is not by itself evidence that a document is a person.
    competing_source = And(
        Eq(A(r, "role"), "report_source"), nonempty("context_subject_key", r),
        Gt(content_candidate_count, 0),
        Exists(Neighbours("agent", "situation_claim"), "report", And(
            Eq(A("report", "session_id"), A(r, "session_id")),
            Lt(A("report", "turn_sequence"), A(r, "turn_sequence")),
            Eq(A("report", "source_kind"), "document_or_other"),
            Eq(A("report", "source_key"), A(e, "key")),
            Eq(A("report", "subject_key"), A(r, "context_subject_key")),
            Eq(A("report", "predicate_key"), A(r, "context_predicate_key")))))
    # A named disambiguation is positive focus evidence for this report,
    # unlike the order in which two speakers happened to be mentioned.
    selected_source = Argmin(Filter(Neighbours('agent','situation_turn'),'selection',And(
        Eq(A('selection','session_id'),A(r,'session_id')),
        Lt(A('selection','turn_sequence'),A(r,'turn_sequence')),
        Eq(A('selection','retry_subject'),A(r,'context_subject_key')),
        Eq(A('selection','retry_predicate'),A(r,'context_predicate_key')),
        nonempty('retry_source','selection'))),'selection',Minus(L(0),A('selection','turn_sequence')))
    source_focus = And(Eq(A(r,'role'),'report_source'),nonempty('context_subject_key',r),
        nonempty('retry_source',selected_source),
        Or(null_or_empty('selected_property',selected_source),
           Exists(Neighbours('agent','situation_query'),'next_query',And(
               Eq(A('next_query','session_id'),A(r,'session_id')),
               Eq(A('next_query','message_id'),A(r,'message_id')),
               Or(Eq(A('next_query','focus_primary'),'time'),Eq(A('next_query','focus_primary'),'place')),
               Not(Eq(A('next_query','focus_primary'),A(selected_source,'selected_property')))))),
        Not(Exists(Neighbours('agent','situation_claim'),'later_report',And(
            Eq(A('later_report','session_id'),A(r,'session_id')),
            Eq(A('later_report','subject_key'),A(r,'context_subject_key')),
            Gt(A('later_report','turn_sequence'),A(selected_source,'turn_sequence'))))),
        Not(Exists(Neighbours('agent','situation_query'),'later_query',And(
            Eq(A('later_query','session_id'),A(r,'session_id')),
            Eq(A('later_query','topic_key'),A(r,'context_subject_key')),
            Gt(A('later_query','turn_sequence'),A(selected_source,'turn_sequence')),
            Lt(A('later_query','turn_sequence'),A(r,'turn_sequence')),
            nonempty('source_key','later_query'),
            Not(Eq(A('later_query','source_key'),A(selected_source,'retry_source')))))))
    person_candidate = And(
        Eq(A(r, "pronoun_kind"), "person"),
        Or(Not(source_focus),Eq(A(e,'key'),A(selected_source,'retry_source'))),
        Or(And(Eq(A(e, "is_person"), 1), Eq(A(e, "top_level_person"), 1)),
           competing_source),
        Or(
            person_content_match(r, e),
            And(
                recent_window,
                Or(
                    Eq(A(r, "context_from_statement"), 1),
                    Eq(content_candidate_count, 0),
                ),
            ),
        ),
    )
    def thing_claim_pred(rv):
        return Or(
            And(nonempty("context_predicate_key", rv),
                Or(Eq(A("tc", "predicate_key"), A(rv, "context_predicate_key")),
                   Eq(A("tc", "predicate_surface"), A(rv, "context_predicate_key")))),
            And(nonempty("context_predicate_surface", rv),
                Or(Eq(A("tc", "predicate_key"), A(rv, "context_predicate_surface")),
                   Eq(A("tc", "predicate_surface"), A(rv, "context_predicate_surface")))),
        )


    def thing_base_match(rv, ev):
        verb = A(rv, 'context_predicate_key')
        received = Or(Eq(verb, 'give'), Eq(verb, 'receive'))
        transfer_object = And(Eq(A(rv, 'object_reference'), 1),
            Or(received, Eq(verb, 'lend'), Eq(verb, 'borrow')))
        return Exists(
            NodesOfType("Proposition"), "tc",
            And(
                Eq(A("tc", "session_id"), A(rv, "session_id")),
                Eq(A("tc", "situation_claim"), 1),
                Not(Eq(A("tc", "state_aspect"), "scheduled")),
                IfThenElse(transfer_object, And(
                    Lt(A('tc','turn_sequence'), A(rv,'turn_sequence')),
                    Eq(A('tc','revision_status'),'current'), Eq(loan_item('tc','key'), A(ev,'key')),
                    Exists(Neighbours(rv,'reference_query'), 'owner', transfer_constraints('owner','tc'))), And(
                Or(Eq(A("tc", "subject_key"), A(ev, "key")),
                   Eq(A("tc", "object_key"), A(ev, "key"))),
                Or(thing_claim_pred(rv),
                   And(null_or_empty("context_predicate_key", rv),
                       null_or_empty("context_predicate_surface", rv),
                       Eq(A(rv, "role"), "topic"),
                       Eq(A(ev, "last_mention_turn_seq"), A(rv, "turn_sequence")),
                       Eq(A(ev, "key"), A("tc", "subject_key")))))),
            ),
        )

    latest_thing_mention = {"type": "MaxOver",
                            "source": Filter(NodesOfType("SituationEntity"), "me",
                                             And(
                                                 Eq(A("me", "session_id"), A(r, "session_id")),
                                                 Lt(A("me", "first_global_order"), A(r, "global_order")),
                                                 Eq(A("me", "is_person"), 0),
                                                 thing_base_match(r, "me"),
                                             )),
                            "var_name": "me",
                            "value": A("me", "last_mention_turn_seq"),
                            "default": L(0)}
    thing_candidate = And(
        Eq(A(r, "pronoun_kind"), "thing"),
        Eq(A(e, "is_person"), 0),
        thing_base_match(r, e),
        Eq(A(e, "last_mention_turn_seq"), latest_thing_mention),
    )
    return And(
        Eq(A(e, "session_id"), A(r, "session_id")),
        Lt(A(e, "first_global_order"), A(r, "global_order")),
        Or(person_candidate, thing_candidate),
    )


def candidates(r):
    return Filter(NodesOfType("SituationEntity"), "ce", candidate_entity(r, "ce"))


def candidate_surfaces(r):
    return Join(" or ", offered(r, "surface"))


def offered(r, field):
    return MapList(SortBy(candidates(r), "choice", A("choice", "first_global_order")),
                   "ce", A("ce", field))


def rule(name, match, where, effects, *, match_type=None, comment=""):
    r = {"name": name, "match": match, "where": where, "effects": effects}
    if match_type:
        r["match_type"] = match_type
    if comment:
        r["comment"] = comment
    return r


SEED = {
    "id": "situation_conversation",
    "version": "1.0.0",
    "depends_on": ["situation_conversation_cues"],
    "area": "situation_conversation",
    "description": (
        "Session-scoped graph-native situation model for ordinary conversation: "
        "held cue vocabulary (Concept nodes with cue_class) and Rust-executed rules "
        "that admit reported claims, resolve supported references (clarifying genuine "
        "ambiguity), retain corrected prior versions, distinguish reported belief from "
        "observation, abstain on unknowns, preserve claims across interruption/reload, "
        "and realise replies from bound roles."
    ),
    "nodes": [{
        "local_id": 0,
        "type": "Concept",
        "attrs": {
            "name": "situation_conversation",
            "description": "Session-scoped graph-native situation model for ordinary conversation.",
        },
    }, {
        "local_id": 1, "type": "SituationObservationPolicy", "attrs": {"enabled": 1},
    }],
    "edges": [],
    "productions": [],
    "rules": [],
}
CUES_SEED = {
    "id": "situation_conversation_cues",
    "version": "1.0.0",
    "depends_on": [],
    "area": "situation_conversation",
    "description": "Held lexical cue classes consumed mechanically by the situation conversation adapter.",
    "nodes": [],
    "edges": [],
    "productions": [],
    "rules": [],
}

CUE_FORMS = {
    "correction": ["correction", "actually", "correction:"],
    "prior": ["before", "earlier", "originally", "previously", "prior", "formerly", "initially"],
    "initial": ["originally", "initially"],
    "current": ["now", "currently", "presently", "still", "today"],
    "implicit_revision": ["now", "instead"],
    "report_contrast": ["disagreement", "discrepancy", "difference", "conflict"],
    "price_role": ["price", "cost", "fare"],
    "temporal_role": ["time", "day", "date"],
    "weekday": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
    "clarification_intent": ["mean"],
    "courtesy": ["please"],
    "summary_request": ["explain", "describe", "summarize", "summarise", "happen", "occur"],
    "self_pronoun": ["you", "your", "yourself", "yours"],
    "self_name": ["name", "named", "called"],
}
nid = 1
for cls, forms in CUE_FORMS.items():
    for form in forms:
        CUES_SEED["nodes"].append({
            "local_id": nid,
            "type": "SituationCue",
            "attrs": {
                "form": form,
                "cue_class": cls,
                "description": f"conversation situation cue ({cls}): {form}",
            },
        })
        nid += 1

rules = SEED["rules"]

# --- cue marking over query/draft tokens -----------------------------------
rules.append(rule(
    "sc_query_mark_prior",
    [["agent", "situation_query", "q"], ["q", "situation_token", "tok"]],
    And(Not(Eq(A("q", "has_prior_cue"), 1)),
        Eq(A("tok", "cue_prior"), 1)),
    [["set_attr", "q", "has_prior_cue", 1]],
))
rules.append(rule(
    "sc_query_mark_current",
    [["agent", "situation_query", "q"], ["q", "situation_token", "tok"]],
    And(Not(Eq(A("q", "has_current_cue"), 1)),
        Eq(A("tok", "cue_current"), 1)),
    [["set_attr", "q", "has_current_cue", 1]],
))
rules.append(rule(
    "sc_query_mark_correction_cue",
    [["agent", "situation_query", "q"], ["q", "situation_token", "tok"]],
    And(Not(Eq(A("q", "has_correction_cue"), 1)),
        Eq(A("tok", "cue_correction"), 1)),
    [["set_attr", "q", "has_correction_cue", 1]],
))
rules.append(rule(
    "sc_query_mark_summary",
    [["agent", "situation_query", "q"], ["q", "situation_token", "tok"]],
    And(Not(Eq(A("q", "summary_request"), 1)),
        Or(Eq(A("tok", "cue_summary_request"), 1),
           And(Eq(A("tok", "dep"), "ROOT"), Eq(A("tok", "lower"), "changed"),
               Eq(A("q", "predicate_key"), "change"),
               Exists(Neighbours("q", "situation_token"), "wh", And(
                   Eq(A("wh", "lower"), "what"), Eq(A("wh", "dep"), "nsubj"))),
               Not(Exists(Neighbours("q", "situation_token"), "modifier", Or(
                   And(Eq(A("modifier", "dep"), "prep"), Not(Eq(A("modifier", "lower"), "about"))),
                   *[Eq(A("modifier", "dep"), dep) for dep in ("neg", "advmod", "npadvmod", "dobj", "conj", "advcl")])))))),
    [["set_attr", "q", "summary_request", 1]],
))
rules.append(rule(
    "sc_query_mark_self_reference",
    [["agent", "situation_query", "q"], ["q", "situation_token", "tok"]],
    And(Not(Eq(A("q", "self_reference"), 1)),
        Eq(A("tok", "cue_self_pronoun"), 1)),
    [["set_attr", "q", "self_reference", 1]],
))
rules.append(rule(
    "sc_query_mark_observation",
    [["agent", "situation_query", "q"], ["q", "situation_token", "t1"],
     ["q", "situation_token", "t2"]],
    And(Not(Eq(A("q", "is_observation"), 1)),
        Eq(A("t1", "lexname"), "verb.perception"),
        Eq(A("t2", "person"), "2")),
    [["set_attr", "q", "is_observation", 1]],
))
rules.append(rule(
    "sc_draft_mark_correction",
    [["agent", "situation_draft", "d"], ["d", "situation_token", "tok"]],
    And(Eq(A("tok", "cue_correction"), 1),
        nonempty("contrast_value", "d"),
        Not(Eq(A("d", "is_correction"), 1))),
    [["set_attr", "d", "is_correction", 1]],
))
rules.append(rule(
    "sc_draft_mark_implicit_revision",
    [["agent", "situation_draft", "d"], ["d", "situation_token", "tok"]],
    And(Eq(A("tok", "cue_implicit_revision"), 1),
        Not(Eq(A("d", "is_implicit_revision"), 1))),
    [["set_attr", "d", "is_implicit_revision", 1]],
))

# --- query time mode --------------------------------------------------------
rules.append(rule(
    "sc_temporal_question_role",
    [["agent", "situation_query", "q"], ["q", "situation_token", "det"]],
    And(Eq(A("q", "focus_primary"), "thing"), Eq(A("det", "dep"), "det"),
        Or(Eq(A("det", "lower"), "what"), Eq(A("det", "lower"), "which")),
        Exists(Neighbours("q", "situation_token"), "unit", And(
            Eq(A("unit", "lemma"), A("det", "head_lemma")),
            Eq(A("unit", "cue_temporal_role"), 1)))),
    [["set_attr", "q", "focus_primary", "time"]],
))
rules.append(rule(
    "sc_query_include_current",
    [["agent", "situation_query", "q"]],
    And(Not(Eq(A("q", "include_current"), 1)),
        Or(Not(Eq(A("q", "has_prior_cue"), 1)),
           Eq(A("q", "has_current_cue"), 1))),
    [["set_attr", "q", "include_current", 1]],
))
rules.append(rule(
    "sc_query_include_prior",
    [["agent", "situation_query", "q"]],
    And(Not(Eq(A("q", "include_prior"), 1)),
        Eq(A("q", "has_prior_cue"), 1)),
    [["set_attr", "q", "include_prior", 1]],
))

# --- reference resolution / ambiguity --------------------------------------
def schedule_it(d):
    return And(Eq(A(d,'subject_display'),'it'),null_or_empty('subject_key',d),
        Eq(A(d,'predicate_key'),'be'),Eq(A(d,'epistemic_status'),'attributed_not_verified'),
        Or(nonempty('time_value',d),nonempty('place_value',d)))

# A reply may supply a missing property without repeating either noun.
# Use the report that grounded the gap, not another speaker's known date.
open_report_gap = Argmin(Filter(Neighbours('agent','situation_query'),'gap',And(
    Eq(A('gap','session_id'),A('d','session_id')),Lt(A('gap','turn_sequence'),A('d','turn_sequence')),
    nonempty('missing_report_id','gap'))),'gap',Minus(L(0),A('gap','turn_sequence')))
rules.append(rule('sc_complete_report_references',
    [['agent','situation_draft','d'],['d','situation_owner_reference','r'],
     ['t','situation_turn_draft','d'],['agent','situation_claim','basis']],
    And(Eq(A('t','is_latest'),1),schedule_it('d'),Eq(A('r','role'),'report_source'),
        Exists(Neighbours(open_report_gap,'situation_owner_reference'),'speaker_ref',And(
            Eq(A('speaker_ref','role'),'report_source'),Eq(A('speaker_ref','lower'),A('r','lower')),
            Eq(A('speaker_ref','resolved_key'),A('basis','source_key')))),
        null_or_empty('resolution_status','r'),Eq(A('basis','session_id'),A('d','session_id')),
        Eq(A('basis','evidence_id'),A(open_report_gap,'missing_report_id')),nonempty('evidence_id','basis'),
        Eq(A('basis','revision_status'),'current'),Eq(A('basis','source_kind'),'person'),
        Eq(A('d','polarity'),'affirmed'),null_or_empty('condition_phrase','d'),
        Not(Eq(A('t','is_question'),1)),Not(Eq(A('d','report_negated'),1)),
        Not(Exists(Neighbours('t','situation_token'),'mark',Or(*[Eq(A('mark','lower'),m)
            for m in ('"', "'", '“','”','‘','’')]))),
        Eq(Count(Neighbours('t','situation_turn_draft')),1),
        Or(And(Eq(A(open_report_gap,'focus_primary'),'time'),nonempty('time_value','d')),
           And(Eq(A(open_report_gap,'focus_primary'),'place'),nonempty('place_value','d'))),
        Not(Exists(Neighbours('agent','situation_claim'),'newer',And(
            Eq(A('newer','session_id'),A('d','session_id')),Eq(A('newer','epistemic_status'),'attributed_not_verified'),
            Gt(A('newer','turn_sequence'),A(open_report_gap,'turn_sequence'))))),
        Not(Exists(Neighbours('agent','situation_query'),'later',And(
            Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A(open_report_gap,'turn_sequence')))))),
    [['set_attr','r','resolution_status','resolved'],['set_attr','r','resolved_key',T(A('basis','source_key'))],
     ['set_attr','r','resolved_surface',T(A('basis','source_display'))],['set_attr','r','resolved_kind','person'],
     *[['set_attr','d',k,T(A('basis',k))] for k in ('subject_key','subject_display','subject_head')],
     ['add_edge','d','completes_report','basis']]))
pending_report_topic = And(Eq(A('r','role'),'report_source'),Exists(Neighbours('agent','situation_draft'),'draft',And(schedule_it('draft'),
    Exists(Neighbours('draft','situation_owner_reference'),'ref',Eq(V('ref'),V('r'))))))
# An explicitly selected sibling remains the referent even when only a
# different sibling has the requested property.
def previous_query(query):
    return Argmin(Filter(Neighbours('agent','situation_query'),'earlier',And(
        Eq(A('earlier','session_id'),A(query,'session_id')),
        Lt(A('earlier','turn_sequence'),A(query,'turn_sequence')))),
        'earlier',Minus(L(0),A('earlier','turn_sequence')))

def after_sibling(claim):
    return And(Eq(A(claim,'session_id'),A('q','session_id')),
        Gt(A(claim,'turn_sequence'),A('anchor','turn_sequence')),
        Lt(A(claim,'turn_sequence'),A('q','turn_sequence')))

# Reports can introduce a choice without a prior sibling selection.
# Use the last query as the start of the new reports, or the session
# itself when this is the first question.
event_anchor = previous_query('q')
new_events = Filter(Neighbours('agent','situation_claim'),'event',And(
    Eq(A('event','session_id'),A('q','session_id')),Lt(A('event','turn_sequence'),A('q','turn_sequence')),
    Or(null_or_empty('turn_sequence',event_anchor),Gt(A('event','turn_sequence'),A(event_anchor,'turn_sequence'))),
    pred_match_cc('event','q'),nonempty('subject_key','event'),
    Eq(A('event','revision_status'),'current'),Eq(A('event','polarity'),'affirmed'),
    null_or_empty('condition_phrase','event'),nonempty('subject_head','event')))
ordered_events = SortBy(new_events,'event',A('event','turn_sequence'))
rules.append(rule('sc_offer_intervening_events',
    [['agent','situation_query','q'],['q','situation_owner_reference','r'],
     ['turn','situation_turn_query','q']],
    And(Eq(A('turn','is_latest'),1),Eq(A('r','role'),'topic'),Eq(A('r','lower'),'it'),
        null_or_empty('resolution_status','r'),null_or_empty('source_key','q'),
        Not(Eq(A('q','predicate_key'),'be')),Not(Eq(A('q','include_prior'),1)),
        Not(Exists(new_events,'option',Or(null_or_empty('subject_display','option'),
            Not(Eq(A('option','epistemic_status'),'attributed_not_verified')),
            Not(Exists(Neighbours('agent','situation_entity'),'entity',And(
                Eq(A('entity','session_id'),A('q','session_id')),Eq(A('entity','key'),A('option','subject_key')))))))),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
        Gt(Count(new_events),1),Not(Exists(new_events,'left',Exists(new_events,'right',And(
            Not(Eq(V('left'),V('right'))),Eq(A('left','subject_key'),A('right','subject_key'))))))),
    [['set_attr','r','resolution_status','ambiguous'],['set_attr','q','clarification_pending',1],
     ['add_node','cl','SituationClarification',{
        'schema':'situation_clarification.v1','session_id':T(A('q','session_id')),
        'message_id':T(A('q','message_id')),'turn_sequence':T(A('q','turn_sequence')),
        'status':'pending','event_choice':1,
        'offered_keys':T(MapList(ordered_events,'option',A('option','subject_key'))),
        'offered_reports':T(MapList(ordered_events,'option',A('option','evidence_id'))),
        'candidate_text':T(Join(' or ',MapList(ordered_events,'option',A('option','subject_display'))))}],
     ['add_edge','agent','situation_clarification','cl'],['add_edge','q','situation_query_clarification','cl']]))
rules.append(rule('sc_link_event_choices',
    [['agent','situation_clarification','cl'],['agent','situation_entity','e']],
    And(Eq(A('cl','event_choice'),1),Eq(A('cl','status'),'pending'),Eq(A('cl','session_id'),A('e','session_id')),
        Exists(A('cl','offered_keys'),'key',Eq(V('key'),A('e','key'))),
        Not(Exists(Neighbours('cl','situation_candidate'),'old',Eq(V('old'),V('e'))))),
    [['add_edge','cl','situation_candidate','e']]))
rules.append(rule('sc_refocus_after_sibling',
    [['agent','situation_query','q'],['q','situation_owner_reference','r'],['anchor','selected_sibling','item'],
     ['agent','situation_claim','selected_event']],
    And(Eq(A('r','role'),'topic'),Eq(A('r','lower'),'it'),null_or_empty('resolution_status','r'),
        Eq(V('anchor'),previous_query('q')),null_or_empty('source_key','q'),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
        Eq(Count(new_events),1),Eq(V('selected_event'),Pick(new_events)),
        Not(Eq(A('selected_event','subject_key'),A('item','subject_key'))),
        Not(Exists(Neighbours('agent','situation_claim'),'later',And(
            after_sibling('later'),Gt(A('later','turn_sequence'),A('selected_event','turn_sequence')),
            Eq(A('later','subject_head'),A('item','subject_head')))))),
    [['set_attr','r','resolution_status','resolved'],['set_attr','r','resolved_kind','object'],
     *[['set_attr','r','resolved_'+key,T(A('selected_event','subject_'+field))]
       for key,field in [('key','key'),('surface','display'),('head','head')]],
     ['add_edge','r','resolved_from_event','selected_event']]))
# Repeating the selected subject in a source-specific question does not
# lose that subject just because the named account lacks the property.
rules.append(rule('sc_keep_subject_after_source_miss',
    [['agent','situation_query','q'],['anchor','selected_sibling','item'],['turn','situation_turn_query','q']],
    And(Eq(A('turn','is_latest'),1),Eq(A('q','unknown_fragment_emitted'),1),
        Eq(Count(Neighbours('q','selected_sibling')),0),Eq(V('anchor'),previous_query('q')),
        nonempty('source_key','q'),nonempty('grammatical_subject','q'),
        Eq(A('q','topic_key'),A('item','subject_key')),Eq(A('q','grammatical_subject'),A('item','subject_key')),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place'))),
    [['add_edge','q','selected_sibling','item']]))
rules.append(rule('sc_retain_selected_sibling',
    [['agent','situation_query','q'],['q','situation_owner_reference','r'],['anchor','selected_sibling','item']],
    And(Eq(A('r','role'),'topic'),Eq(A('r','lower'),'it'),null_or_empty('resolution_status','r'),
        Eq(V('anchor'),previous_query('q')),Eq(A('anchor','session_id'),A('q','session_id')),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
        Not(Exists(Neighbours('agent','situation_claim'),'intervening',And(
            after_sibling('intervening'),Not(Eq(A('intervening','subject_key'),A('item','subject_key'))),
            Or(Eq(A('intervening','subject_head'),A('item','subject_head')),
               pred_match_cc('intervening','q'),
               Exists(Neighbours('agent','situation_claim'),'related',And(
                   Eq(A('related','session_id'),A('q','session_id')),
                   Lt(A('related','turn_sequence'),A('q','turn_sequence')),
                   Eq(A('related','revision_status'),'current'),
                   Eq(A('related','subject_key'),A('intervening','subject_key')),
                   pred_match_cc('related','q')))))))),
    [['set_attr','r','resolution_status','resolved'],['set_attr','r','resolved_kind','object'],
     *[['set_attr','r','resolved_'+key,T(A('item','subject_'+field))]
       for key,field in [('key','key'),('surface','display'),('head','head')]],
     ['add_edge','r','resolved_from_query','anchor'],
     # An unknown property is not a change of subject. Keep the original
     # selection as focus without citing it as evidence for this answer.
     ['add_edge','q','selected_sibling','item']]))
cand = candidates(V("r"))
pick_entity = Pick(cand)
# In “when does she say it is?”, the topic constrains the reporter.
# Wait for the topic on this very query before deciding speaker ambiguity.
needs_topic = And(Eq(A('r','role'),'report_source'),null_or_empty('context_subject_key','r'),
    Exists(Neighbours('agent','situation_query'),'owner_query',And(
        Exists(Neighbours('owner_query','situation_owner_reference'),'owned',Eq(V('owned'),V('r'))),
        Or(Eq(A('owner_query','focus_primary'),'time'),Eq(A('owner_query','focus_primary'),'place')),
        Exists(Neighbours('owner_query','situation_owner_reference'),'topic_ref',
            And(Eq(A('topic_ref','role'),'topic'),Eq(A('topic_ref','pronoun_kind'),'thing'))))))
rules.append(rule('sc_ground_reporter_topic',
    [['agent','situation_query','q'],['q','situation_owner_reference','r']],
    And(needs_topic,Eq(A('q','topic_propagated'),1),nonempty('topic_key','q'),
        null_or_empty('resolution_status','r')),
    [['set_attr','r','context_subject_key',T(A('q','topic_key'))],
     ['set_attr','r','context_subject_head',T(A('q','topic_head'))]]))
rules.append(rule(
    'sc_unmatched_transfer_object',
    [['agent','situation_reference','r'], ['r','reference_query','q']],
    And(null_or_empty('resolution_status','r'), Eq(A('r','object_reference'),1),
        Eq(A('r','pronoun_kind'),'thing'), transfer_question('q'),
        Eq(A('q','reference_count'),1), Eq(Count(cand),0)),
    [['set_attr','r','resolution_status','unmatched'], ['set_attr','q','references_settled',1]],
))
rules.append(rule(
    "sc_ref_resolve",
    [["agent", "situation_reference", "r"]],
    And(null_or_empty("resolution_status", "r"),Not(needs_topic),Not(pending_report_topic),
        Eq(Count(cand), 1)),
    [
        ["set_attr", "r", "resolution_status", "resolved"],
        ["set_attr", "r", "resolved_key", T(A(pick_entity, "key"))],
        ["set_attr", "r", "resolved_head", T(A(pick_entity, "head_key"))],
        ["set_attr", "r", "resolved_surface", T(A(pick_entity, "surface"))],
        ["set_attr", "r", "resolved_kind", T(A(pick_entity, "kind"))],
    ],
))
rules.append(rule(
    "sc_ref_link_entity",
    [["agent", "situation_reference", "r"], ["agent", "situation_entity", "e"]],
    And(Eq(A("r", "resolution_status"), "resolved"),
        Not(Eq(A("r", "situation_link_processed"), 1)),
        Eq(A("e", "session_id"), A("r", "session_id")),
        Eq(A("e", "key"), A("r", "resolved_key"))),
    [
        ["add_edge", "r", "situation_refers_to", "e"],
        ["set_attr", "r", "situation_link_processed", 1],
        ["set_attr_if_different", "e", "last_mention_turn_seq", T(A("r", "turn_sequence"))],
    ],
))
rules.append(rule(
    "sc_ref_ambiguous",
    [["agent", "situation_reference", "r"]],
    And(null_or_empty("resolution_status", "r"),Not(needs_topic),Not(pending_report_topic),
        Gt(Count(cand), 1)),
    [
        ["set_attr", "r", "resolution_status", "ambiguous"],
        ["add_node", "cl", "SituationClarification", {
            "schema": "situation_clarification.v1",
            "session_id": T(A("r", "session_id")),
            "message_id": T(A("r", "message_id")),
            "turn_sequence": T(A("r", "turn_sequence")),
            "status": "pending",
            "candidate_text": T(candidate_surfaces(V("r"))),
            "offered_keys": T(offered(V("r"), "key")),
            "context_subject_key": T(A("r", "context_subject_key")),
            "context_subject_head": T(A("r", "context_subject_head")),
            "context_predicate_key": T(A("r", "context_predicate_key")),
            "context_predicate_surface": T(A("r", "context_predicate_surface")),
            "context_topic_key": T(A("r", "context_topic_key")),
            "context_topic_head": T(A("r", "context_topic_head")),
            "source_ref_global_order": T(A("r", "global_order")),
        }],
        ["add_edge", "agent", "situation_clarification", "cl"],
        ["add_edge", "r", "has_situation_clarification", "cl"],
        ["add_edge", "cl", "situation_clarification_ref", "r"],
    ],
))
rules.append(rule(
    "sc_link_clarification_candidate",
    [["agent", "situation_reference", "r"],
     ["r", "has_situation_clarification", "cl"],
     ["agent", "situation_entity", "e"]],
    And(Eq(A("r", "resolution_status"), "ambiguous"),
        candidate_entity(V("r"), V("e")),
        Not(Exists(Neighbours("cl", "situation_candidate"), "old",
                   Eq(V("old"), V("e"))))),
    [["add_edge", "cl", "situation_candidate", "e"]],
))
rules.append(rule(
    "sc_propagate_ref_to_draft",
    [["agent", "situation_reference", "r"],
     ["agent", "situation_draft", "d"],
     ["d", "situation_owner_reference", "r"]],
    And(Eq(A("r", "resolution_status"), "resolved"),
        null_or_empty("source_key", "d"),
        Not(Eq(A("d", "source_propagated"), 1))),
    [
        ["set_attr", "d", "source_key", T(A("r", "resolved_key"))],
        ["set_attr", "d", "source_display", T(A("r", "resolved_surface"))],
        ["set_attr", "d", "source_kind", T(A("r", "resolved_kind"))],
        ["set_attr", "d", "source_propagated", 1],
    ],
))
# In “When did I say ...?”, I is the reporter, not the subject of the
# embedded event. Bind the source before settling references and lookup.
rules.append(rule('sc_bind_speaker_event_query',
    [['agent','situation_query','q'],['t','situation_turn_query','q']],
    And(Eq(A('t','is_latest'),1),null_or_empty('source_key','q'),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
        Exists(Neighbours('q','situation_token'),'reporter',And(
            Eq(A('reporter','lower'),'i'),Eq(A('reporter','dep'),'nsubj'),Eq(A('reporter','head_lemma'),'say'))),
        Exists(Neighbours('q','situation_token'),'event',And(Eq(A('event','dep'),'ccomp'),
            Eq(A('event','head_lemma'),'say'),Eq(A('event','lemma'),A('q','predicate_key'))))),
    [['set_attr','q','source_kind','speaker'],['set_attr','q','source_key','speaker'],
     ['set_attr','q','source_display','you'],['set_attr','q','speaker_event_query',1]]))
rules.append(rule(
    "sc_propagate_ref_to_query_source",
    [["agent", "situation_reference", "r"],
     ["agent", "situation_query", "q"],
     ["q", "situation_owner_reference", "r"]],
    And(Eq(A("r", "resolution_status"), "resolved"),
        Eq(A("r", "role"), "report_source"),
        null_or_empty("source_key", "q"),
        Not(Eq(A("q", "source_propagated"), 1))),
    [
        ["set_attr", "q", "source_key", T(A("r", "resolved_key"))],
        ["set_attr", "q", "source_display", T(A("r", "resolved_surface"))],
        ["set_attr", "q", "source_kind", T(A("r", "resolved_kind"))],
        ["set_attr", "q", "source_propagated", 1],
    ],
))
rules.append(rule(
    "sc_propagate_ref_to_query_topic",
    [["agent", "situation_reference", "r"],
     ["agent", "situation_query", "q"],
     ["q", "situation_owner_reference", "r"]],
    And(Eq(A("r", "resolution_status"), "resolved"),
        Eq(A("r", "role"), "topic"),
        null_or_empty("topic_key", "q"),
        Not(Eq(A("q", "topic_propagated"), 1))),
    [
        ["set_attr", "q", "topic_key", T(A("r", "resolved_key"))],
        ["set_attr", "q", "topic_head", T(A("r", "resolved_head"))],
        ["set_attr", "q", "topic_display", T(A("r", "resolved_surface"))],
        ["set_attr", "q", "grammatical_object", T(IfThenElse(Eq(A('r','object_reference'),1),
            A('r','resolved_key'), A('q','grammatical_object')))],
        ["set_attr", "q", "topic_propagated", 1],
    ],
))
rules.append(rule(
    "sc_query_settle_no_refs",
    [["agent", "situation_query", "q"]],
    And(Eq(A("q", "reference_count"), 0),
        Not(Eq(A("q", "references_settled"), 1))),
    [["set_attr", "q", "references_settled", 1]],
))
rules.append(rule(
    "sc_query_settle_resolved_refs",
    [["agent", "situation_query", "q"]],
    And(Gt(Count(Neighbours("q", "situation_owner_reference")), 0),
        Not(Eq(A("q", "references_settled"), 1)),
        Eq(Count(Filter(Neighbours("q", "situation_owner_reference"), "rr",
                        Eq(A("rr", "resolution_status"), "resolved"))),
           Count(Neighbours("q", "situation_owner_reference")))),
    [["set_attr", "q", "references_settled", 1]],
))
rules.append(rule(
    "sc_query_settle_ambiguous_refs",
    [["agent", "situation_query", "q"],
     ["q", "situation_owner_reference", "r"],
     ["r", "has_situation_clarification", "cl"]],
    And(Eq(A("r", "resolution_status"), "ambiguous"),
        Not(Eq(A("q", "clarification_pending"), 1))),
    [
        ["set_attr", "q", "clarification_pending", 1],
        ["set_attr", "q", "references_settled", 1],
        ["add_edge", "q", "situation_query_clarification", "cl"],
    ],
))

# --- claim materialization / roles / corrections ---------------------------
def schedule_modal(d):
    return Filter(Neighbours(d,'situation_token'),'aux',And(
        Eq(A(d,'predicate_key'),'be'),Eq(A('aux','tag'),'MD'),Eq(A('aux','dep'),'aux'),
        Eq(A('aux','head_lemma'),'be'),Or(*[Eq(A('aux','lower'),w) for w in ('may','might','could')])))

def claim_attrs(d):
    return {
        "schema": "situation_claim.v1",
        "counted_inventory": T(IfThenElse(Or(counted_draft(d),Eq(A(d,'count_fragment'),1)),L(1),L(0))),
        "count_fragment": T(A(d,'count_fragment')),
        "situation_claim": 1,
        "session_id": T(A(d, "session_id")),
        "source_message_id": T(A(d, "message_id")),
        "turn_id": T(A(d, "turn_id")),
        "turn_sequence": T(A(d, "turn_sequence")),
        "clause_index": T(A(d, "clause_index")),
        "clause_id": T(A(d, "clause_id")),
        "source_key": T(A(d, "source_key")),
        "source_display": T(A(d, "source_display")),
        "source_kind": T(A(d, "source_kind")),
        "subject_display": T(A(d, "subject_display")),
        "subject_key": T(A(d, "subject_key")),
        "subject_head": T(A(d, "subject_head")),
        "object_display": T(A(d, "object_display")),
        "indirect_display": T(A(d, "indirect_display")),
        "indirect_prep": T(A(d, "indirect_prep")),
        "passive": T(A(d, "passive")),
        "passive_agent": T(A(d, "passive_agent")),
        "oblique_from": T(A(d, "oblique_from")),
        "object_to": T(A(d, "object_to")),
        "as_key": T(A(d, "as_key")),
        "as_phrase": T(A(d, "as_phrase")),
        "object_from": T(A(d, "object_from")),
        "oblique_to": T(A(d, "oblique_to")),
        "object_key": T(A(d, "object_key")),
        "object_head": T(A(d, "object_head")),
        "report_modal": T(A(Pick(schedule_modal(d)),'lower')),
        "revision_target_id": T(A(d,'revision_target_id')),
        "predicate_display": T(IfThenElse(And(Eq(Count(schedule_modal(d)),1),
            Or(Eq(A(d,'predicate_display'),'be'),Eq(A(d,'predicate_display'),'be not'))),
            StringConcat(A(Pick(schedule_modal(d)),'lower'),IfThenElse(Eq(A(d,'polarity'),'negated'),
                L(' not be'),L(' be'))),A(d, "predicate_display"))),
        "predicate_key": T(A(d, "predicate_key")),
        "predicate_surface": T(A(d, "predicate_surface")),
        "predicate_lemma": T(A(d, "predicate_lemma")),
        "value_key": T(A(d, "value_key")),
        "time_value": T(A(d, "time_value")),
        "time_phrase": T(A(d, "time_phrase")),
        "place_value": T(A(d, "place_value")),
        "place_phrase": T(A(d, "place_phrase")),
        "reason_value": T(A(d, "reason_value")),
        "reason_phrase": T(A(d, "reason_phrase")),
        "condition_value": T(A(d, "condition_value")),
        "condition_phrase": T(A(d, "condition_phrase")),
        "purpose_value": T(A(d, "purpose_value")),
        "purpose_phrase": T(A(d, "purpose_phrase")),
        "instead_value": T(A(d, "instead_value")),
        "instead_phrase": T(A(d, "instead_phrase")),
        "contrast_value": T(A(d, "contrast_value")),
        "polarity": T(A(d, "polarity")),
        "negated": T(A(d, "negated")),
        "state_aspect": T(A(d, "state_aspect")),
        "speaker_observed": T(A(d, "speaker_observed")),
        "epistemic_status": T(A(d, "epistemic_status")),
        "revision_status": "current",
        "is_correction": T(A(d, "is_correction")),
        "is_implicit_revision": T(A(d, "is_implicit_revision")),
        "evidence_id": T(StringConcat(L("situation:"), A(d, "clause_id"))),
    }


# A later attributed statement can supply an omitted participant. Require
# a shared known participant and one compatible item, not question adjacency.
transfer_it = And(asserted_transfer('d'), Eq(A('d','object_display'),'it'),
                  null_or_empty('object_key','d'), Not(Eq(A('d','passive'),1)))
def shared_party(role):
    return And(nonempty('source_key','d'), Not(Eq(loan_party('d',role),'')),
               Eq(loan_party('d',role),loan_party('prior',role)))

compatible_items = Filter(Neighbours('agent','situation_claim'),'prior',And(
    Eq(A('prior','session_id'),A('d','session_id')), Lt(A('prior','turn_sequence'),A('d','turn_sequence')),
    Eq(A('prior','source_key'),A('d','source_key')), Eq(A('prior','revision_status'),'current'),
    asserted_transfer('prior'), Eq(giving('prior'),giving('d')), Not(Eq(loan_item('prior','key'),'')),
    Or(shared_party('lend'),shared_party('borrow')),
    *[Or(Eq(loan_party('prior',role),''), Eq(loan_party('d',role),''), shared_party(role))
      for role in ('lend','borrow')],
    *[Or(null_or_empty(field,'d'),null_or_empty(field,'prior'),Eq(A('d',field),A('prior',field)))
      for field in ('time_value','as_key')]))
unique_statement_item = And(Gt(Count(compatible_items),0), Not(Exists(compatible_items,'other',
    Not(Eq(loan_item('other','key'),loan_item(Pick(compatible_items),'key'))))))
rules.append(rule('sc_bind_transfer_statement_item',
    [['agent','situation_draft','d'], ['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1), transfer_it, Not(Eq(A('d','materialized'),1)),
        Not(Eq(A('d','report_negated'),1)), unique_statement_item),
    [['set_attr','d','object_'+field,T(loan_item(Pick(compatible_items),field))]
     for field in ('display','head','key')]))
rules.append(rule('sc_ask_transfer_statement_item',
    [['agent','situation_draft','d'], ['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1), transfer_it, nonempty('source_key','d'),
        Not(Eq(A('d','report_negated'),1)), Not(unique_statement_item),
        Eq(Count(Neighbours('t','situation_turn_draft')),1),
        Eq(Count(Neighbours('t','situation_turn_query')),0),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['set_attr','d','item_offer','pending'],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('d','session_id')),
        'message_id':T(A('d','message_id')), 'action':'clarify','fragment_order':1,
        'focus_entity_key':'','text':T(StringConcat('Which item does “it” refer to in ',
            A('d','source_display'), "'s account?", IfThenElse(Gt(Count(compatible_items),0),L(''),
                L(' Please repeat the report with the item named.'))))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']]))
# Bind explicit single-property report corrections to the exact old slot.
# A rejected draft must stay rejected even if a later report matches it.
# A noun reading can leave a reported clause without any draft at all.
# Ask for the missing action rather than inferring a verb from a plural.
rules.append(rule('sc_clarify_nominal_report',
    [['agent','situation_turn','t'],['t','situation_token','noun']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),
        Eq(Count(Neighbours('t','situation_turn_draft')),0),Eq(Count(Neighbours('t','situation_fragment')),0),
        Eq(A('noun','dep'),'dobj'),Eq(A('noun','tag'),'NNS'),Eq(A('noun','head_lemma'),'say'),
        Exists(Neighbours('t','situation_token'),'part',And(Eq(A('part','dep'),'compound'),
            Eq(A('part','head_lemma'),A('noun','lemma')))),
        Exists(Neighbours('t','situation_token'),'day',Eq(A('day','lexname'),'noun.time'))),
    [['add_node','frag','SituationResponseDraft',{'schema':'situation_response_draft.v1',
        'action':'clarify','fragment_order':1,'session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'focus_entity_key':'',
        'text':T(StringConcat('I read “',A('noun','surface'),'” as a noun. Could you rephrase what happens and when?'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
# Some finite complements arrive with a determiner and compound attached
# to the verb instead of a subject. Recover only a complete adjacent span;
# never strip a qualifier or borrow the outer reporter's subject.
draft_tokens = Neighbours('d','situation_token')
def complement_tokens(dep):
    return Filter(draft_tokens,'token',And(Eq(A('token','dep'),dep),
        Eq(A('token','head_lemma'),A('d','predicate_lemma'))))

bare_complements = Filter(draft_tokens,'token',And(Eq(A('token','dep'),'ccomp'),
    Eq(A('token','pos'),'VERB'),Eq(A('token','tag'),'VBZ'),Eq(A('token','has_subject'),0),
    Eq(A('token','lemma'),A('d','predicate_lemma'))))
det_token = Pick(complement_tokens('det'))
head_token = Pick(complement_tokens('compound'))
subject_span = SortBy(Filter(draft_tokens,'part',And(
    Gt(A('part','global_order'),A(det_token,'global_order')),
    Lt(A('part','global_order'),A(Pick(bare_complements),'global_order')))),
    'part',A('part','global_order'))
span_key = Join(' ',MapList(subject_span,'part',A('part','lower')))
span_display = StringConcat(A(det_token,'surface'),' ',Join(' ',MapList(subject_span,'part',A('part','surface'))))
rules.append(rule('sc_recover_finite_complement_subject', [['agent','situation_draft','d']],
    And(Not(Eq(A('d','materialized'),1)),null_or_empty('subject_key','d'),
        Eq(A('d','epistemic_status'),'attributed_not_verified'),nonempty('time_phrase','d'),
        Eq(Count(bare_complements),1),Eq(Count(complement_tokens('det')),1),
        Eq(Count(complement_tokens('compound')),1),Eq(A(det_token,'pos'),'DET'),
        Or(Eq(A(head_token,'pos'),'NOUN'),Eq(A(head_token,'pos'),'PROPN')),
        Lt(A(det_token,'global_order'),A(head_token,'global_order')),
        Eq(Plus(A(head_token,'global_order'),L(1)),A(Pick(bare_complements),'global_order')),
        Not(Exists(subject_span,'part',And(Not(Eq(V('part'),head_token)),
            Not(And(Eq(A('part','head_lemma'),A(head_token,'lemma')),
                Or(Eq(A('part','dep'),'compound'),Eq(A('part','dep'),'amod')))))))),
    [['set_attr','d','subject_key',T(span_key)],['set_attr','d','subject_display',T(span_display)],
     ['set_attr','d','subject_head',T(A(head_token,'lemma'))],
     ['add_node','subject','SituationRole',{'schema':'situation_role.v1','role':'subject','prep':'',
        'session_id':T(A('d','session_id')),'message_id':T(A('d','message_id')),
        'value':T(span_key),'display':T(span_display),'head':T(A(head_token,'lemma'))}],
     ['add_edge','d','situation_role','subject']]))

def simple_event(c):
    return And(nonempty('predicate_display',c),
        Not(Or(giving(c),Eq(A(c,'predicate_key'),'lend'),Eq(A(c,'predicate_key'),'borrow'))),
        *[null_or_empty(field,c) for field in ('object_display','indirect_display','passive_agent',
            'object_to','object_from','oblique_to','oblique_from','purpose_phrase','as_phrase','instead_phrase')])

# The user's answer to an unresolved property question supplies a new
# observation. Only the identity comes from the selected subject.
rules.append(rule('sc_ground_selected_event_report',
    [['agent','situation_draft','d'],['d','situation_role','role'],['anchor','selected_sibling','item'],
     ['turn','situation_turn_draft','d']],
    And(Eq(A('turn','is_latest'),1),Not(Eq(A('turn','is_question'),1)),Not(Eq(A('d','materialized'),1)),
        Eq(A('role','role'),'subject'),null_or_empty('subject_key','d'),Eq(A('d','subject_display'),'it'),
        Eq(A('d','epistemic_status'),'attributed_not_verified'),Eq(A('d','polarity'),'affirmed'),
        simple_event('d'),null_or_empty('condition_phrase','d'),
        Eq(V('anchor'),previous_query('d')),Eq(A('anchor','unknown_fragment_emitted'),1),
        Eq(A('anchor','topic_key'),A('item','subject_key')),pred_match_cc('d','anchor'),
        Or(And(Eq(A('anchor','focus_primary'),'time'),nonempty('time_value','d')),
           And(Eq(A('anchor','focus_primary'),'place'),nonempty('place_value','d'))),
        Exists(complement_tokens('nsubj'),'pronoun',Eq(A('pronoun','lower'),'it')),
        Not(Exists(Neighbours('agent','situation_claim'),'later',And(
            Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('anchor','turn_sequence')),
            Lt(A('later','turn_sequence'),A('d','turn_sequence')))))),
    [*[['set_attr','d','subject_'+field,T(A('item','subject_'+field))] for field in ('key','display','head')],
     *[['set_attr','role',attr,T(A('item','subject_'+field))] for attr,field in
       [('value','key'),('display','display'),('head','head')]],
     ['add_edge','role','resolved_from_query','anchor']]))

def report_slot(c):
    return And(Or(Eq(A(c,'predicate_key'),'be'),And(simple_event(c),
        Eq(A(c,'predicate_display'),A(c,'predicate_surface')))),Eq(A(c,'epistemic_status'),'attributed_not_verified'),
        Eq(A(c,'polarity'),'affirmed'),nonempty('subject_key',c),nonempty('source_key',c),
        Or(*[And(nonempty(k,c),null_or_empty(other,c)) for k,other in
             [('time_value','place_value'),('place_value','time_value')]]))

def same_report_slot(old,new):
    return Or(*[And(nonempty(k,new),nonempty(k,old)) for k in ('time_value','place_value')])

def exact_report_slot(old,new):
    return Or(*[And(nonempty(k,new),Eq(A(old,k),A(new,'contrast_value'))) for k in ('time_value','place_value')])

held_reports = Filter(Neighbours('agent','situation_claim'),'held',And(
    Eq(Count(schedule_modal('d')),0),null_or_empty('report_modal','held'),
    *[Eq(A('held',k),A('d',k)) for k in ('session_id','source_key','subject_key','predicate_key')],
    Eq(A('held','revision_status'),'current'),Lt(A('held','turn_sequence'),A('d','turn_sequence')),
    Eq(A('held','polarity'),'affirmed'),same_report_slot('held','d')))
# A repeated assertion supplies another evidence turn for the same fact.
# Never collapse different reporters, qualified reports or revision cues.
repeated_reports = Filter(held_reports,'prior',And(report_slot('prior'),
    *[Eq(A('prior',k),A('d',k)) for k in ('time_phrase','place_phrase','state_aspect','value_key')],
    *[null_or_empty(k,'prior') for k in ('condition_phrase','reason_phrase','purpose_phrase','object_display')]))
repeat_report = And(report_slot('d'),Eq(A('d','source_kind'),'person'),
    *[null_or_empty(k,'d') for k in ('condition_phrase','reason_phrase','purpose_phrase','object_display','contrast_value')],
    Not(Eq(A('d','report_negated'),1)),Not(Exists(Neighbours('d','situation_token'),'cue',Or(
        Eq(A('cue','cue_correction'),1),Eq(A('cue','cue_implicit_revision'),1)))),
    Eq(Count(repeated_reports),1))
rules.append(rule('sc_reinforce_exact_report',
    [['agent','situation_draft','d'],['t','situation_turn_draft','d'],['agent','situation_claim','existing']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),Not(Eq(A('t','interaction_mode'),'non_turn')),
        Not(Eq(A('d','materialized'),1)),repeat_report,Eq(V('existing'),Pick(repeated_reports))),
    [['set_attr','d','materialized',1],['add_edge','d','confirms_schedule','existing'],
     ['add_node','ev','PropositionEvidence',{
        'schema':'neutral_proposition_evidence.v1','kind':'explicit_neutral','provider':'situation_conversation_adapter',
        'evidence_id':T(StringConcat('situation-evidence:',A('d','clause_id')))}],
     ['add_edge','existing','evidenced_by','ev'],['add_edge','ev','evidence_turn','t']]))
rules.append(rule('sc_release_exact_report',
    [['agent','situation_turn','t'],['t','situation_turn_draft','d'],['d','confirms_schedule','c']],
    And(Eq(A('t','is_latest'),1),Eq(Count(Neighbours('t','situation_turn_draft')),1),
        Eq(Count(Neighbours('t','situation_turn_query')),0),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':'answer','fragment_order':1,
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'focus_entity_key':T(A('c','subject_key')),'text':T(claim_text(V('c')))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
report_targets = Filter(held_reports,'old',exact_report_slot('old','d'))
offered_report_ids = MapList(report_targets,'offered',A('offered','evidence_id'))
report_conflict = And(nonempty('contrast_value','d'),report_slot('d'),
    Exists(Neighbours('d','situation_token'),'cue',Eq(A('cue','cue_correction'),1)),
    Gt(Count(held_reports),0),Not(Eq(Count(report_targets),1)),null_or_empty('revision_target_id','d'))
rules.append(rule('sc_dispute_report_correction',
    [['agent','situation_draft','d'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('d','materialized'),1)),Not(Eq(A('d','report_negated'),1)),
        Not(Eq(A('d','report_disputed'),1)),report_conflict),
    [['set_attr','d','report_disputed',1],['set_attr','d','report_review','pending'],
     ['set_attr','d','disputed_value',T(A('d','contrast_value'))],
     ['set_attr','d','offered_reports',T(offered_report_ids)],
     ['set_attr','d','review_evidence',T(IfThenElse(Eq(Count(held_reports),1),A(Pick(held_reports),'evidence_id'),L('')))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':'clarify','fragment_order':1,
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'focus_entity_key':T(A('d','subject_key')),'text':T(IfThenElse(Gt(Count(report_targets),1),
            StringConcat('Which report do you mean? ',Join(' ',MapList(report_targets,'old',claim_text(V('old'))))),StringConcat(
            Join(' ',MapList(held_reports,'old',claim_text(V('old')))),
            ' I can’t match “',A('d','contrast_value'),'” in that account. Please restate the correction with the recorded value.')))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
# A conflicting old count is a proposed edit, not a second current fact.
# Check the cue directly: draft flags can arrive in a later fixpoint pass.
held_inventory = Filter(Neighbours('agent','situation_claim'),'held',And(
    Eq(A('held','session_id'),A('d','session_id')), Eq(A('held','source_key'),A('d','source_key')),
    Lt(A('held','turn_sequence'),A('d','turn_sequence')),Eq(A('held','revision_status'),'current'),
    Eq(A('held','subject_key'),A('d','subject_key')),Eq(A('held','predicate_key'),A('d','predicate_key')),
    counted_inventory('held'),Eq(inventory_kind('held'),inventory_kind('d'))))
count_conflict = And(nonempty('contrast_value','d'), counted_draft('d'),
    Exists(Neighbours('d','situation_token'),'cue',Eq(A('cue','cue_correction'),1)),
    Eq(Count(held_inventory),1),Not(Eq(A(Pick(held_inventory),'object_key'),
        StringConcat(A('d','contrast_value'),' ',inventory_kind('d')))))
rules.append(rule('sc_clarify_inventory_conflict',
    [['agent','situation_draft','d'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('d','materialized'),1)),
        Not(Eq(A('d','report_negated'),1)),Not(Eq(A('d','count_disputed'),1)),count_conflict),
    [['set_attr','d','count_disputed',1],['set_attr','d','count_review','pending'],
     ['set_attr','d','disputed_count',T(A('d','contrast_value'))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'clarify','fragment_order':1,
        'focus_entity_key':T(A('d','subject_key')),
        'text':T(StringConcat('I have ',A(Pick(held_inventory),'object_display'),' recorded for ',
            A('d','subject_display'),', not ',A('d','contrast_value'),'. Which count should I replace?'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
def recipient_key(c):
    return {"type": "CaseFold", "text": loan_party(c, "borrow")}

# Resolve omitted dates before admission; leave the input draft literal.
recipient_edit = And(sender_verb('d'),Eq(A('d','is_correction'),1),nonempty('contrast_value','d'),
    Not(Eq(recipient_key('d'),A('d','contrast_value'))),
    Or(nonempty('indirect_display','d'),nonempty('oblique_to','d'),nonempty('object_to','d')))
undated_edit = And(recipient_edit,null_or_empty('time_value','d'))
transfer_history = Filter(Neighbours('agent','situation_claim'),'old',And(
    Eq(A('old','session_id'),A('d','session_id')),Eq(A('old','source_key'),A('d','source_key')),
    Eq(A('old','revision_status'),'current'),Lt(A('old','turn_sequence'),A('d','turn_sequence')),
    same_transfer_context('old','d',match_time=False)))
edit_contrast = IfThenElse(nonempty('confirmed_recipient','d'),A('d','repair_recipient'),A('d','contrast_value'))
edit_targets = Filter(transfer_history,'old',And(Eq(recipient_key('old'),edit_contrast),
    Or(null_or_empty('time_value','d'),matches_field('old','time','d'))))
unmatched_edit = And(recipient_edit,asserted_transfer('d'),Not(transfer_it),
    Not(Eq(A('d','report_negated'),1)),Eq(Count(edit_targets),0))
missing_transfer_basis = StringConcat('I have no matching ',IfThenElse(giving('d'),L('transfer'),L('loan')),
    ' report',IfThenElse(And(Eq(A('d','source_kind'),'person'),nonempty('source_display','d')),
        StringConcat(' from ',A('d','source_display')),L('')),' for ',loan_item('d','display'),
    '. What was the original account?')
repair_basis = Pick(transfer_history)
repairable_recipient = And(Eq(Count(transfer_history),1),
    Or(null_or_empty('time_value','d'),matches_field(repair_basis,'time','d')),
    Not(Eq(recipient_key(repair_basis),'')),Not(Eq(recipient_key(repair_basis),L(None))),
    Not(Eq(recipient_key(repair_basis),recipient_key('d'))))
recipient_prompt = StringConcat('Do you want to replace ',loan_party(repair_basis,'borrow'),
    ' with ',loan_party('d','borrow'),'?')
rules.append(rule('sc_reject_unmatched_recipient_edit',
    [['agent','situation_draft','d'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('d','materialized'),1)),unmatched_edit,
        Not(Eq(A('d','transfer_disputed'),1))),
    [['set_attr','d','transfer_disputed',1],['set_attr','d','report_review',T(IfThenElse(repairable_recipient,L('pending'),L('unmatched')))],
     ['set_attr','d','review_evidence',T(IfThenElse(repairable_recipient,A(repair_basis,'evidence_id'),L('')))],
     ['set_attr','d','repair_recipient',T(IfThenElse(repairable_recipient,recipient_key(repair_basis),L('')))],
     ['set_attr','d','offered_reports',T(MapList(edit_targets,'offered',A('offered','evidence_id')))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'clarify','fragment_order':1,
        'focus_entity_key':T(loan_item('d','key')),'text':T(IfThenElse(Eq(Count(transfer_history),0),missing_transfer_basis,StringConcat(
            'I can’t match that correction. ',Join(' ',MapList(transfer_history,'entry',claim_text(V('entry')))),
            IfThenElse(repairable_recipient,StringConcat(' ',recipient_prompt),
                L(' Please restate the correction with the recorded details.')))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
ambiguous_edit = And(undated_edit,Gt(Count(edit_targets),1),null_or_empty('revision_target_id','d'))
rules.append(rule('sc_disambiguate_transfer_date',
    [['agent','situation_draft','d'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('d','materialized'),1)),ambiguous_edit,
        Not(Eq(A('d','transfer_disputed'),1))),
    [['set_attr','d','transfer_disputed',1],['set_attr','d','report_review','pending'],
     ['set_attr','d','offered_reports',T(MapList(edit_targets,'offered',A('offered','evidence_id')))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'clarify','fragment_order':1,
        'focus_entity_key':T(loan_item('d','key')),'text':T(StringConcat(
            'Which transfer should I correct? ',Join(' ',MapList(edit_targets,'entry',claim_text(V('entry')))),
            ' Which date did you mean?'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
materialized_attrs = claim_attrs('d')
# Preserve the rejected proposal in the draft. Only a separately confirmed
# replacement contributes the new recipient to the admitted proposition.
for field in ('indirect_display','oblique_to','object_to'):
    materialized_attrs[field] = T(IfThenElse(And(nonempty('confirmed_recipient','d'),nonempty(field,'d')),
        A('d','confirmed_recipient'),A('d',field)))
materialized_attrs['contrast_value'] = T(edit_contrast)
def follows_name_repair(draft,turn):
    return And(Eq(A(draft,'session_id'),A(turn,'session_id')),nonempty('rephrased_name',draft),
        Gt(A(turn,'turn_sequence'),A(draft,'rephrase_sequence')))

def replacement_order(words,old,new):
    return Or(Eq(words,StringConcat('replace ',old,' with ',new)),
              Eq(words,StringConcat(new,' should replace ',old)))

replacement_words = Join(' ',MapList(SortBy(Filter(Neighbours('t','situation_token'),'part',
    And(Not(Eq(A('part','is_punct'),1)),Not(Eq(A('part','cue_courtesy'),1)))),
    'part',A('part','global_order')),'part',A('part','lower')))
matching_repairs = Filter(Neighbours('agent','situation_draft'),'proposal',And(follows_name_repair('proposal','t'),
    Or(replacement_order(replacement_words,A('proposal','repair_recipient'),A('proposal','rephrased_name')),
       replacement_order(replacement_words,A('proposal','rephrased_name'),A('proposal','repair_recipient')))))
replacement_clause = And(Eq(A('d','predicate_key'),'replace'),Gt(Count(matching_repairs),0))
selected_edit = Filter(edit_targets,'target',Or(null_or_empty('revision_target_id','d'),
    Eq(A('target','evidence_id'),A('d','revision_target_id'))))
for field in ('time_phrase','time_value'):
    materialized_attrs[field] = T(IfThenElse(And(undated_edit,Eq(Count(selected_edit),1)),
        A(Pick(selected_edit),field),A('d',field)))
rules.append(rule(
    "sc_materialize_claim",
    [["agent", "situation_draft", "d"],
     ["session", "situation_session_draft", "d"],
     ["t", "situation_turn_draft", "d"],
     ["t", "situation_turn_message", "m"]],
    And(Not(Eq(A("d", "materialized"), 1)),
        Not(replacement_clause),Not(transfer_it),Not(schedule_it('d')),Not(report_conflict),Not(repeat_report),
        Not(ambiguous_edit),Not(unmatched_edit),Or(Not(Eq(A('d','transfer_disputed'),1)),
            And(Eq(A('d','report_review'),'confirmed'),Eq(Count(selected_edit),1))),
        Or(Not(Eq(A('d','report_disputed'),1)),Eq(A('d','report_review'),'confirmed')),
        Or(Not(Eq(A('d','count_disputed'),1)),Eq(A('d','count_review'),'confirmed')), Not(count_conflict),
        Not(Eq(A("d", "report_negated"), 1)),
        Not(Exists(Neighbours("d", "situation_token"), "command", And(
            Eq(A("command", "dep"), "ROOT"), Eq(A("command", "tag"), "VB"),
            Eq(A("command", "has_subject"), 0)))),
        Not(Eq(A("t", "interaction_mode"), "non_turn")),
        nonempty("source_key", "d")),
    [
        ["add_node", "c", "Proposition", materialized_attrs],
        ["add_node", "ev", "PropositionEvidence", {
            "schema": "neutral_proposition_evidence.v1",
            "kind": "explicit_neutral",
            "provider": "situation_conversation_adapter",
            "evidence_id": T(StringConcat(L("situation-evidence:"), A("d", "clause_id"))),
        }],
        ["add_edge", "c", "evidenced_by", "ev"],
        ["add_edge", "agent", "situation_claim", "c"],
        ["add_edge", "session", "situation_session_claim", "c"],
        ["add_edge", "d", "materialized_claim", "c"],
        ["add_edge", "c", "situation_turn", "t"],
        ["add_edge", "c", "situation_message", "m"],
        ["add_edge", "c", "situation_session", "session"],
        ["set_attr", "d", "materialized", 1],
    ],
))
replaced_role = And(nonempty('confirmed_recipient','d'),Eq(A('role','role'),'indirect_object'))
rules.append(rule(
    "sc_link_claim_roles",
    [["agent", "situation_draft", "d"],
     ["d", "situation_role", "role"],
     ["d", "materialized_claim", "c"]],
    And(Not(replaced_role),Not(Eq(A("role", "claim_linked"), 1))),
    [
        ["set_attr", "role", "claim_linked", 1],
        ["add_edge", "c", "expresses_role", "role"],
        ["add_edge", "role", "role_of_claim", "c"],
    ],
))
rules.append(rule(
    'sc_link_confirmed_recipient',
    [['d','materialized_claim','c'],['d','report_confirmed_by','confirmation'],
     ['agent','situation_draft','d']],
    And(nonempty('confirmed_recipient','d'),Eq(Count(Neighbours('c','confirmed_by_turn')),0)),
    [['add_node','recipient','SituationRole',{
        'schema':'situation_role.v1','role':'indirect_object','session_id':T(A('c','session_id')),
        'message_id':T(A('confirmation','message_id')),'display':T(A('d','confirmed_recipient')),
        'value':T(recipient_key('c')),'head':T(recipient_key('c')),'prep':T(A('d','indirect_prep')),
        'claim_linked':1}],
     ['add_edge','c','expresses_role','recipient'],['add_edge','recipient','role_of_claim','c'],
     ['add_edge','c','confirmed_by_turn','confirmation']],
))
# An inherited slot is evidence from the prior version, not a new
# observation. Keep the original role's message and an explicit lineage.
for field in ('time','place'):
    rules.append(rule('sc_link_inherited_'+field,
        [['d','materialized_claim','c'],['c','situation_supersedes','prior'],
         ['prior','expresses_role','basis']],
        And(Eq(A('basis','role'),field),null_or_empty(field+'_value','d'),
            nonempty(field+'_value','c'),matches_field('c',field,'prior'),
            Eq(A('basis','value'),A('c',field+'_value')),
            Not(Exists(Neighbours('c','expresses_role'),'linked',Eq(A('linked','role'),field)))),
        [['add_node','inherited','SituationRole',{
            'schema':'situation_role.v1','role':field,'claim_linked':1,
            **{key:T(A('basis',key)) for key in ('session_id','message_id','display','value','head','prep')}}],
         ['add_edge','c','expresses_role','inherited'],['add_edge','inherited','role_of_claim','c'],
         ['add_edge','inherited','inherited_from_role','basis']]))
rules.append(rule(
    "sc_propagate_correction_flag",
    [["agent", "situation_draft", "d"],
     ["d", "materialized_claim", "c"]],
    And(Eq(A("d", "is_correction"), 1),
        Not(Eq(A("c", "is_correction"), 1))),
    [["set_attr", "c", "is_correction", 1]],
))
rules.append(rule(
    "sc_propagate_implicit_revision_flag",
    [["agent", "situation_draft", "d"],
     ["d", "materialized_claim", "c"]],
    And(Eq(A("d", "is_implicit_revision"), 1),
        Not(Eq(A("c", "is_implicit_revision"), 1))),
    [["set_attr", "c", "is_implicit_revision", 1]],
))


recipient_revision = And(sender_verb("c_new"),
    same_transfer_context("c_old", "c_new"), claim_precedes("c_old", "c_new"),
    Eq(recipient_key("c_old"), A("c_new", "contrast_value")),
    Or(nonempty("indirect_display", "c_new"), nonempty("oblique_to", "c_new"),
       nonempty("object_to", "c_new")),
    Not(Eq(recipient_key("c_new"), recipient_key("c_old"))))
# Carry only the unchanged field of the very report being corrected. The
# supersedes edge preserves the origin; the correcting draft stays literal.
joint_revision = And(report_slot('c_new'),exact_report_slot('c_old','c_new'),
    Or(Eq(A('c_new','predicate_key'),'be'),And(simple_event('c_old'),
        Eq(A('c_old','predicate_key'),A('c_new','predicate_key')),
        Eq(A('c_old','predicate_display'),A('c_old','predicate_surface')))),
    Eq(A('c_old','subject_key'),A('c_new','subject_key')),
    Eq(A('c_old','polarity'),'affirmed'),Eq(A('c_old','epistemic_status'),'attributed_not_verified'),
    nonempty('time_value','c_old'),nonempty('place_value','c_old'),
    *[null_or_empty(k,c) for c in ('c_old','c_new') for k in ('condition_phrase','purpose_phrase','reason_phrase')])
rules.append(rule(
    "sc_apply_situation_correction",
    [["agent", "situation_claim", "c_new"],
     ["agent", "situation_claim", "c_old"]],
    And(Eq(A("c_new", "situation_claim"), 1),
        null_or_empty('report_modal','c_new'),null_or_empty('report_modal','c_old'),
        Or(Eq(A("c_new", "is_correction"), 1),
           And(Eq(A("c_new", "is_implicit_revision"), 1),
               sender_verb("c_new"))),
        Not(Eq(A("c_new", "correction_applied"), 1)),
        nonempty("contrast_value", "c_new"),
        Eq(A("c_new", "revision_status"), "current"),
        Eq(A("c_old", "situation_claim"), 1),
        Eq(A("c_old", "revision_status"), "current"),
        Eq(A("c_old", "session_id"), A("c_new", "session_id")),
        Eq(A("c_old", "source_key"), A("c_new", "source_key")),
        Or(null_or_empty('revision_target_id','c_new'),Eq(A('c_new','revision_target_id'),A('c_old','evidence_id'))),
        Not(Eq(V("c_old"), V("c_new"))),
        IfThenElse(sender_verb("c_new"), recipient_revision,
                   And(revision_subject_match(), pred_match_cc(V("c_old"), V("c_new")),
                       IfThenElse(counted_inventory('c_new'),
                           Eq(A('c_old','object_key'),StringConcat(A('c_new','contrast_value'),' ',inventory_kind('c_new'))),
                           IfThenElse(report_slot('c_new'),exact_report_slot('c_old','c_new'),
                               Gte(StringIndexOf(A("c_old", "value_key"), A("c_new", "contrast_value")), L(0))))))),
    [
        ["set_attr", "c_old", "revision_status", "superseded_but_retained"],
        ["set_attr", "c_new", "correction_applied", 1],
        ["set_attr", "c_new", "revision_status", "current"],
        ["add_edge", "c_old", "situation_superseded_by", "c_new"],
        ["add_edge", "c_new", "situation_supersedes", "c_old"],
        *[['set_attr','c_new',field+'_'+suffix,T(IfThenElse(
            And(joint_revision,null_or_empty(field+'_value','c_new')),A('c_old',field+'_'+suffix),
            A('c_new',field+'_'+suffix)))] for field in ('time','place') for suffix in ('phrase','value')],
        ["add_node", "corr", "PropositionCommitmentCorrection", {
            "schema": "situation_correction.v1",
            "session_id": T(A("c_new", "session_id")),
            "status": "applied",
            "source_message_id": T(A("c_new", "source_message_id")),
            "superseded_proposition": T(A("c_new", "contrast_value")),
            "corrected_proposition": T(IfThenElse(recipient_revision, recipient_key("c_new"),
                                                  A("c_new", "value_key"))),
            "correction_kind": T(IfThenElse(recipient_revision, L("recipient"), L("situation_claim_value"))),
        }],
        ["add_edge", "agent", "situation_correction", "corr"],
        ["add_edge", "corr", "corrects_claim", "c_old"],
        ["add_edge", "corr", "establishes_corrected_claim", "c_new"],
    ],
))
rules.append(rule(
    "sc_apply_implicit_replacement",
    [["agent", "situation_claim", "c_new"],
     ["agent", "situation_claim", "c_old"]],
    And(Eq(A("c_new", "situation_claim"), 1),
        null_or_empty('report_modal','c_new'),null_or_empty('report_modal','c_old'),
        Eq(A("c_new", "is_implicit_revision"), 1),
        Not(Eq(A("c_new", "is_correction"), 1)),
        Not(And(sender_verb("c_new"), nonempty("contrast_value", "c_new"))),
        Not(Eq(A("c_new", "implicit_replacement_applied"), 1)),
        Eq(A("c_new", "revision_status"), "current"),
        Eq(A("c_old", "situation_claim"), 1),
        Eq(A("c_old", "revision_status"), "current"),
        Eq(A("c_old", "session_id"), A("c_new", "session_id")),
        Eq(A("c_old", "source_key"), A("c_new", "source_key")),
        revision_subject_match(),
        Not(Eq(V("c_old"), V("c_new"))),
        nonempty("value_key", "c_old"),
        nonempty("value_key", "c_new"),
        Eq(A("c_old", "condition_phrase"), A("c_new", "condition_phrase")),
        Eq(A("c_old", "purpose_phrase"), A("c_new", "purpose_phrase")),
        report_relation("c_old", "c_new"),
        pred_match_cc(V("c_old"), V("c_new"))),
    [
        ["set_attr", "c_old", "revision_status", "superseded_but_retained"],
        ["set_attr", "c_new", "implicit_replacement_applied", 1],
        ["set_attr", "c_new", "correction_applied", 1],
        ["set_attr", "c_new", "revision_status", "current"],
        ["add_edge", "c_old", "situation_superseded_by", "c_new"],
        ["add_edge", "c_new", "situation_supersedes", "c_old"],
        ["add_node", "corr", "PropositionCommitmentCorrection", {
            "schema": "situation_correction.v1",
            "session_id": T(A("c_new", "session_id")),
            "status": "applied",
            "source_message_id": T(A("c_new", "source_message_id")),
            "superseded_proposition": T(A("c_old", "value_key")),
            "corrected_proposition": T(A("c_new", "value_key")),
            "correction_kind": "situation_implicit_replacement",
        }],
        ["add_edge", "agent", "situation_correction", "corr"],
        ["add_edge", "corr", "corrects_claim", "c_old"],
        ["add_edge", "corr", "establishes_corrected_claim", "c_new"],
    ],
))
rules.append(rule(
    "sc_propagate_correction_to_composite_claim",
    [["agent", "situation_claim", "c_new"],
     ["c_old", "situation_superseded_by", "c_new"],
     ["agent", "situation_claim", "c_other"]],
    And(Eq(A("c_new", "situation_claim"), 1),
        Eq(A("c_new", "correction_applied"), 1),
        Not(sender_verb("c_new")),
        Eq(A("c_old", "situation_claim"), 1),
        Eq(A("c_old", "revision_status"), "superseded_but_retained"),
        Eq(A("c_other", "situation_claim"), 1),
        Eq(A("c_other", "revision_status"), "current"),
        Eq(A("c_other", "session_id"), A("c_new", "session_id")),
        Eq(A("c_other", "source_key"), A("c_new", "source_key")),
        Not(Eq(V("c_other"), V("c_new"))),
        Not(Eq(V("c_other"), V("c_old"))),
        Not(Eq(A("c_other", "situation_correction_value"), A("c_new", "value_key"))),
        nonempty("value_key", "c_old"),
        Gte(StringIndexOf(A("c_other", "reason_value"), A("c_old", "value_key")), L(0))),
    [
        ["set_attr", "c_other", "reason_value",
         T(corrected_clause(V("c_new")))],
        ["set_attr", "c_other", "reason_phrase",
         T(corrected_clause(V("c_new")))],
        ["set_attr", "c_other", "situation_correction_value",
         T(A("c_new", "value_key"))],
    ],
))
rules.append(rule(
    "sc_correction_ack_fragment",
    [["agent", "situation_claim", "c"], ["c", "situation_turn", "t"]],
    And(Eq(A("c", "situation_claim"), 1),
        Eq(A("c", "correction_applied"), 1),
        Not(Eq(A('t','reply_emitted'),1)),
        Eq(A("c", "revision_status"), "current"),
        Not(Eq(A("c", "correction_ack_emitted"), 1))),
    [
        ["add_node", "frag", "SituationResponseDraft", {
            "schema": "situation_response_draft.v1",
            "session_id": T(A("c", "session_id")),
            "message_id": T(A("c", "source_message_id")),
            "text": T(StringConcat(L("Thanks for the correction. "), claim_text(V("c")))),
            "action": "answer",
            "focus_entity_key": T(A("c", "subject_key")),
            "fragment_order": T(Plus(Times(A("t", "turn_sequence"), L(10)), L(1))),
        }],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
        ["set_attr", "c", "correction_ack_emitted", 1],
    ],
))

# Reconstruct past transfers from the same roles used by follow-up questions.
# Prefer the recipient perspective; never invent a missing participant.
sender = loan_party('c', 'lend')
recipient = loan_party('c', 'borrow')
def known_party(party):
    return And(Not(Eq(party, L(None))), Not(Eq(party, '')))

transfer_confirmation = StringConcat('According to ', A('c','source_display'), ', ',
    IfThenElse(known_party(recipient),
        StringConcat(recipient, IfThenElse(giving('c'), L(' received '), L(' borrowed ')),
            loan_item('c','display'), IfThenElse(known_party(sender), StringConcat(' from ', sender), L(''))),
        StringConcat(sender, IfThenElse(giving('c'), L(' gave '), L(' lent ')), loan_item('c','display'))),
    _optional_suffix('c','as_phrase'), _optional_suffix('c','time_phrase'), '.')
rules.append(rule(
    "sc_acknowledge_loan_report",
    [["agent", "situation_claim", "c"], ["c", "situation_turn", "t"]],
    And(Eq(A("t", "is_latest"), 1), Not(Eq(A("t", "is_question"), 1)),
        Not(Eq(A("t", "reply_emitted"), 1)),
        Eq(Count(Neighbours("t", "situation_turn_draft")), 1),
        Eq(Count(Neighbours("t", "situation_turn_query")), 0),
        Eq(Count(Neighbours("t", "situation_fragment")), 0),
        Not(Exists(Neighbours("t", "situation_token"), "cue", Or(
            Eq(A("cue", "cue_correction"), 1), Eq(A("cue", "cue_implicit_revision"), 1)))),
        # 'According to' is valid for either a person or a named document.
        nonempty('source_key','c'), nonempty('source_display','c'),
        Eq(A("c", "revision_status"), "current"), asserted_transfer("c"),
        Eq(A('c','epistemic_status'),'attributed_not_verified'),
        Or(*[Eq(A('c','predicate_display'), form) for form in
             ('gave','received','lent','borrowed','was given','were given','was lent','were lent')]),
        Or(known_party(sender), known_party(recipient)), known_party(loan_item('c','display'))),
    [["add_node", "frag", "SituationResponseDraft", {
        "schema": "situation_response_draft.v1", "session_id": T(A("c", "session_id")),
        "message_id": T(A("c", "source_message_id")), "action": "answer",
        "text": T(transfer_confirmation),
        "focus_entity_key": T(loan_item("c", "key")), "fragment_order": 1,
    }], ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"]],
))

# Reflect the field actually stored, not the inbound string. Keep the
# attribution and avoid claiming independent verification of the event.
event_anchor = Or(nonempty('place_phrase','c'),nonempty('time_phrase','c'))
rules.append(rule(
    'sc_confirm_attributed_schedule_field',
    [['agent','situation_claim','c'], ['c','situation_turn','t']],
    And(Eq(A('t','is_latest'),1), Not(Eq(A('t','is_question'),1)),
        Not(Eq(A('t','reply_emitted'),1)), Eq(Count(Neighbours('t','situation_turn_draft')),1),
        Eq(Count(Neighbours('t','situation_turn_query')),0), Eq(Count(Neighbours('t','situation_fragment')),0),
        Not(Exists(Neighbours('t','situation_token'),'cue',Or(
            Eq(A('cue','cue_correction'),1), Eq(A('cue','cue_implicit_revision'),1)))),
        Eq(A('c','source_kind'),'person'), nonempty('source_display','c'), nonempty('subject_display','c'),
        Or(Eq(A('c','predicate_key'),'be'),simple_event('c')), Eq(A('c','revision_status'),'current'),
        Eq(A('c','epistemic_status'),'attributed_not_verified'), Or(Eq(A('c','polarity'),'affirmed'),
            And(nonempty('report_modal','c'),Eq(A('c','polarity'),'negated'))),
        null_or_empty('condition_phrase','c'), null_or_empty('reason_phrase','c'),
        event_anchor),
    [['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1','session_id':T(A('c','session_id')),
        'message_id':T(A('c','source_message_id')), 'action':'answer', 'fragment_order':1,
        'focus_entity_key':T(A('c','subject_key')),
        'text':T(StringConcat('According to ',A('c','source_display'),', ',A('c','subject_display'),
            ' ',A('c','predicate_display'),_optional_suffix('c','place_phrase'),
            _optional_suffix('c','time_phrase'),'.'))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']]))

# Confirm the supplied time or place without importing a different report.
# A place-only future has no calendar anchor and is not marked scheduled.
future_statement = And(Or(Eq(A('c','state_aspect'),'scheduled'),null_or_empty('time_phrase','c')),simple_event('c'),
    nonempty('subject_key','c'),Exists(Neighbours('t','situation_token'),'aux',And(
        Eq(A('aux','dep'),'aux'),Eq(A('aux','lower'),'will'),
        Eq(A('aux','head_lemma'),A('c','predicate_key')))))
rules.append(rule('sc_confirm_speaker_event_time',
    [['agent','situation_claim','c'], ['c','situation_turn','t']],
    And(Eq(A('t','is_latest'),1), Not(Eq(A('t','is_question'),1)),
        Not(Eq(A('t','reply_emitted'),1)), Eq(Count(Neighbours('t','situation_turn_draft')),1),
        Eq(Count(Neighbours('t','situation_turn_query')),0), Eq(Count(Neighbours('t','situation_fragment')),0),
        Eq(A('c','source_kind'),'speaker'), Eq(A('c','epistemic_status'),'speaker_asserted_not_verified'),
        Eq(A('c','revision_status'),'current'), Eq(A('c','polarity'),'affirmed'),
        event_anchor, nonempty('subject_display','c'), nonempty('predicate_display','c'),
        *[null_or_empty(field,'c') for field in ('object_display','indirect_display',
            'passive_agent','condition_phrase','reason_phrase','purpose_phrase','as_phrase','instead_phrase')],
        Or(future_statement,And(null_or_empty('place_phrase','c'),
            Exists(Neighbours('t','situation_token'),'past',And(Eq(A('past','tag'),'VBD'),
                Or(Eq(A('past','dep'),'ROOT'),Eq(A('past','dep'),'auxpass')))))),
        Not(Exists(Neighbours('t','situation_token'),'cue', Or(Eq(A('cue','cue_correction'),1),
            Eq(A('cue','cue_implicit_revision'),1), Eq(A('cue','dep'),'neg'), Eq(A('cue','dep'),'conj'))))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('c','session_id')),
        'message_id':T(A('c','source_message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('c','subject_key')),
        'text':T(IfThenElse(future_statement,
            StringConcat('You said this will happen ',IfThenElse(nonempty('time_phrase','c'),
                A('c','time_phrase'),A('c','place_phrase')),': ',A('c','subject_display'),' ',
                A('c','predicate_display'),IfThenElse(nonempty('time_phrase','c'),
                    _optional_suffix('c','place_phrase'),L('')),'.'),
            StringConcat('You said this happened ',A('c','time_phrase'),': ',
                A('c','subject_display'),' ',A('c','predicate_display'),'.')))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))

# Confirm only complete, materialized note entries. Read them in clause
# order; the instruction to defer arithmetic is not a request for a total.
note_entries = Filter(Neighbours('agent','situation_claim'),'entry',And(
    Eq(A('entry','session_id'),A('t','session_id')), Eq(A('entry','source_message_id'),A('t','message_id')),
    Eq(A('entry','epistemic_status'),'speaker_asserted_not_verified'),
    Eq(A('entry','polarity'),'affirmed'), null_or_empty('condition_phrase','entry'),
    nonempty('subject_display','entry'),nonempty('object_display','entry'),
    Or(Eq(A('entry','predicate_key'),'have'),Eq(A('entry','predicate_key'),'bring'))))
note_tokens = Neighbours('t','situation_token')
reason_words = Join(' ',MapList(SortBy(Filter(note_tokens,'word',Not(Eq(A('word','is_punct'),1))),
    'word',A('word','global_order')),'word',A('word','lower')))
pair_names = Filter(note_tokens,'name',And(Eq(A('name','pos'),'PROPN'),
    Or(Eq(A('name','dep'),'nsubj'),Eq(A('name','dep'),'conj'))))
pair_topic = Pick(Filter(note_tokens,'obj',And(Eq(A('obj','dep'),'pobj'),Eq(A('obj','head_lemma'),'about'))))
named_agreement = And(Eq(Count(pair_names),2),nonempty('nominal_key',pair_topic),
    Eq(reason_words,StringConcat('do ',Join(' and ',MapList(SortBy(pair_names,'n',A('n','global_order')),'n',A('n','lower'))),
        ' agree about ',{'type':'CaseFold','text':A(pair_topic,'nominal_surface')})))
rules.append(rule('sc_confirm_deferred_note', [['agent','situation_turn','t']],
    And(Eq(A('t','is_latest'),1), Not(Eq(A('t','is_question'),1)),
        Eq(Count(Neighbours('t','situation_fragment')),0),
        Exists(note_tokens,'v',And(Eq(A('v','lemma'),'remember'),Eq(A('v','tag'),'VB'),
            Eq(A('v','has_subject'),0))),
        Not(Exists(note_tokens,'neg',And(Eq(A('neg','dep'),'neg'),Eq(A('neg','head_lemma'),'remember')))),
        Exists(note_tokens,'hold',And(Eq(A('hold','dep'),'neg'),Eq(A('hold','head_lemma'),'calculate'))),
        Eq(Count(Filter(note_tokens,'calc',Eq(A('calc','lemma'),'calculate'))),1),
        Not(Exists(note_tokens,'extra',Or(Eq(A('extra','dep'),'conj'),
            And(Eq(A('extra','dep'),'ROOT'),Not(Or(*[Eq(A('extra','lemma'),lemma)
                for lemma in ('remember','have','bring','calculate')])))))),
        Gt(Count(note_entries),0), Eq(Count(note_entries),Count(Filter(note_tokens,'num',Eq(A('num','dep'),'nummod')))),
        Eq(Count(note_entries),Plus(L(1),Count(Filter(note_tokens,'sep',Eq(A('sep','lower'),';')))))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'deferred_note':1,'focus_entity_key':'','text':T(StringConcat('I recorded ',Join('; ',MapList(
            SortBy(note_entries,'entry',A('entry','clause_index')),'entry',
            StringConcat(A('entry','subject_display'),': ',A('entry','object_display')))),
            ". I'll wait to calculate."))}],
     ['set_attr','t','inventory_note',1],['set_attr','t','note_focus_seq',T(A('t','turn_sequence'))],
     ['set_attr','t','note_predicate',T(A(Pick(note_entries),'predicate_key'))],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))

# --- answer fragments -------------------------------------------------------
def initial_query(q):
    # A pre-correction query requires an actual earlier version, not just
    # the earliest assertion visible in this session.
    return And(Not(Eq(A(q, "has_correction_cue"), 1)),
               Exists(Neighbours(q, "situation_token"), "itok",
                      Eq(A("itok", "cue_initial"), 1)))


def prior_match(q, c):
    words = Neighbours(q, 'situation_token')
    before_last_edit = And(Eq(A(q,'speaker_event_query'),1),
        Exists(words,'edit',And(Eq(A('edit','cue_correction'),1),
            Eq(A('edit','dep'),'pobj'),Eq(A('edit','head_lemma'),'before'),
            Exists(words,'modifier',And(Eq(A('modifier','head_lemma'),A('edit','lemma')),
                Eq(A('modifier','dep'),'amod'),Eq(A('modifier','lower'),'last'))))))
    # An original report need not have been revised. Compare only accounts
    # of this subject by the same source, before this question was asked.
    return IfThenElse(initial_query(q),
        And(Lt(A(c, "turn_sequence"), A(q, "turn_sequence")),
            Not(Exists(NodesOfType("Proposition"), "earliest", And(
                Eq(A("earliest", "situation_claim"), 1),
                Eq(A("earliest", "session_id"), A(c, "session_id")),
                Eq(A("earliest", "source_key"), A(c, "source_key")),
                IfThenElse(transfer_question(q), same_transfer_context("earliest", c),
                    And(Eq(A("earliest", "subject_key"), A(c, "subject_key")),
                        Or(Not(counted_inventory(c)),Eq(inventory_kind('earliest'),inventory_kind(c))),
                        role_match(q, "earliest"), pred_match_cc(V("earliest"), c))),
                claim_precedes("earliest", c))))),
        And(Eq(A(c, "revision_status"), "superseded_but_retained"),
            Or(Not(before_last_edit),Exists(Neighbours(c,'situation_superseded_by'),'revision',And(
                Eq(A('revision','revision_status'),'current'),Lt(A('revision','turn_sequence'),A(q,'turn_sequence')),
                Eq(A('revision','session_id'),A(c,'session_id')),Eq(A('revision','source_key'),A(c,'source_key')),
                Eq(A('revision','subject_key'),A(c,'subject_key')),pred_match_cc('revision',c),
                role_match(q,'revision'))))))


# Reports, corrections and resolved mentions all contribute context. Filter
# by the referent before comparing recency; intervening turns need not match.
follow_words = Filter(Neighbours("q", "situation_token"), "word",
                      Not(Eq(A("word", "is_punct"), 1)))
now_follow = And(Eq(A("q", "predicate_key"), "now"),
    Exists(follow_words, "now", Eq(A("now", "lower"), "now")),
    Not(Exists(follow_words, "extra", Not(Or(Eq(A("extra", "lower"), "now"),
                                            Eq(A("extra", "lower"), "and"))))))
# A change of historical perspective reuses the question's constraints,
# never the old answer. Resolve it before the generic attributed-report path.
initial_follow = And(initial_query('q'),Not(Exists(follow_words,'extra',Not(Or(
    Eq(A('extra','cue_initial'),1),Eq(A('extra','lower'),'and'))))))
speaker_perspective = And(Or(now_follow,initial_follow),null_or_empty('topic_key','q'),
    Eq(A('turn','is_latest'),1),Eq(A('turn','is_question'),1),
    Eq(A('anchor','speaker_event_query'),1),Eq(V('anchor'),previous_query('q')),
    nonempty('topic_key','anchor'),nonempty('predicate_key','anchor'),
    Eq(Plus(Count(Neighbours('anchor','situation_answer_claim')),
            Count(Neighbours('anchor','situation_prior_answer_claim'))),1),
    Not(Exists(Neighbours('agent','situation_claim'),'between',And(after_sibling('between'),
        Or(Eq(A('between','subject_key'),A('anchor','topic_key')),pred_match_cc('between','anchor'))))))
rules.append(rule('sc_switch_speaker_event_perspective',
    [['agent','situation_query','q'],['turn','situation_turn_query','q'],['agent','situation_query','anchor']],
    speaker_perspective,
    [['add_edge','q','perspective_from_query','anchor'],['set_attr','q','is_polar',0],
     *[['set_attr','q',key,T(A('anchor',key))] for key in ('speaker_event_query','source_key','source_kind',
        'source_display','topic_key','topic_display','topic_head','grammatical_subject','predicate_key',
        'predicate_surface','predicate_display','focus_primary','time_value','place_value','time_phrase','place_phrase')]]))
source_follow = And(Eq(A("q", "predicate_key"), "about"),
    Exists(follow_words, "name", Eq(A("name", "dep"), "pobj")),
    Not(Exists(follow_words, "extra", Not(Or(Eq(A("extra", "dep"), "pobj"),
        Eq(A("extra", "lower"), "what"), Eq(A("extra", "lower"), "about"),
        Eq(A("extra", "lower"), "and"))))))

named_report = And(nonempty('source_key'), null_or_empty('topic_key'),
    Eq(A('q','predicate_key'),'say'), Eq(A('q','focus_primary'),'thing'),
    Eq(A('q','reference_count'),0))

def contextual_report(c):
    return And(Eq(A(c, 'epistemic_status'), 'attributed_not_verified'), Eq(A(c, 'revision_status'), 'current'),
        Lt(A(c, 'turn_sequence'), A('q', 'turn_sequence')),
        Or(now_follow, And(named_report, Eq(A('q','source_key'), A(c,'source_key'))),
           Exists(follow_words, 'name', And(Eq(A('name','dep'), 'pobj'),
            Eq(A('name','lower'), A(c,'source_key'))))))

def salience(c):
    return IfThenElse(Gt(A(c,'mention_turn'), A(c,'turn_sequence')),
                      A(c,'mention_turn'), A(c,'turn_sequence'))

# Contrast excludes the focused item, not just the most recent sentence.
# Count distinct entities, not reports: two sources can describe one item.
explicit_contrast = And(transfer_question('q'), Eq(A('q','grammatical_object'),'other one'),
                        Not(Eq(A('q','predicate_key'),'report')))
contrast_items = Filter(Neighbours('session','situation_session_claim'), 'item', And(
    Eq(A('item','revision_status'),'current'), asserted_transfer('item'),
    Lt(A('item','turn_sequence'), A('q','turn_sequence'))))
# The candidate pool includes unasked-about items. Only the focus needs
# an established role when the follow-up leaves that role implicit.
focus_candidates = Filter(contrast_items, 'origin', IfThenElse(explicit_contrast,
    Eq(giving('origin'), giving('q')), nonempty('mentioned_role', 'origin')))
focus_turn = {'type':'MaxOver', 'source':focus_candidates, 'var_name':'item',
              'value':salience('item'), 'default':L(0)}
focused = Filter(focus_candidates, 'item', Eq(salience('item'), focus_turn))
anchor = Pick(focused)
def other_entity(e):
    return And(Eq(A(e,'session_id'),A('q','session_id')),
        Not(Eq(A(e,'key'), loan_item(anchor,'key'))),
        Exists(contrast_items, 'alt', And(Eq(giving('alt'), giving(anchor)),
            Or(Not(explicit_contrast), transfer_constraints('q','alt')),
            Eq(loan_item('alt','key'), A(e,'key')))))

alternatives = Filter(Neighbours('agent','situation_entity'), 'option', other_entity('option'))
def option_list(field):
    return MapList(SortBy(alternatives,'opt',A('opt','first_global_order')), 'opt', A('opt',field))

elliptical_contrast = And(Eq(A('q','predicate_key'),'about'),
    Exists(follow_words,'w',Eq(A('w','lower'),'other')),
    Exists(follow_words,'w',Eq(A('w','lower'),'one')),
    Not(Exists(follow_words,'w',Not(Or(*[Eq(A('w','lower'),word)
        for word in ('and','what','about','the','other','one')])))),
    nonempty('mentioned_role',anchor))
contrast_follow = And(Eq(A('turn','is_latest'),1), Not(Eq(A('q','clarification_pending'),1)),
    Eq(Count(focused),1), Or(elliptical_contrast, explicit_contrast))
contrast_join = [['agent','situation_query','q'],['session','situation_session_query','q'],
                 ['turn','situation_turn_query','q']]
contrast_effects = [['set_attr','q','focus_primary','person'],
                    ['set_attr','q','predicate_key',T(IfThenElse(Eq(A('q','predicate_key'),'about'),
                        A(anchor,'mentioned_role'), A('q','predicate_key')))]]
rules.append(rule('sc_other_item', contrast_join + [['agent','situation_entity','entity']],
    And(contrast_follow, Eq(Count(alternatives),1), Eq(V('entity'),Pick(alternatives))),
    [['set_attr','q','grammatical_object',T(A('entity','key'))],
     ['set_attr','q','topic_key',T(A('entity','key'))],
     ['set_attr','entity','last_mention_turn_seq',T(A('q','turn_sequence'))]] + contrast_effects))
rules.append(rule('sc_offer_other_items', contrast_join,
    And(contrast_follow, Gt(Count(alternatives),1)),
    [['add_node','cl','SituationClarification', {
        'schema':'situation_clarification.v1','session_id':T(A('q','session_id')),
        'message_id':T(A('q','message_id')), 'turn_sequence':T(A('q','turn_sequence')),
        'status':'pending', 'item_choice':1, 'offered_keys':T(option_list('key')),
        'candidate_text':T(Join(' or ',option_list('surface')))}],
     ['add_edge','agent','situation_clarification','cl'],
     ['add_edge','q','situation_query_clarification','cl'],
     ['set_attr','q','clarification_pending',1]] + contrast_effects))
rules.append(rule('sc_link_other_items', contrast_join + [
    ['q','situation_query_clarification','cl'], ['agent','situation_entity','e']],
    And(Eq(A('cl','item_choice'),1), Eq(A('turn','is_latest'),1), other_entity('e'),
        Not(Exists(Neighbours('cl','situation_candidate'),'linked',Eq(V('linked'),V('e'))))),
    [['add_edge','cl','situation_candidate','e']]))
rules.append(rule('sc_focus_selected_item', [
    ['agent','situation_clarification','cl'], ['cl','situation_resolved_candidate','e'],
    ['agent','situation_turn','t']],
    And(Eq(A('cl','item_choice'),1), Eq(A('t','is_latest'),1),
        Eq(A('cl','session_id'),A('t','session_id')),
        Eq(A('cl','resolved_by_message_id'),A('t','message_id')),
        Lt(A('e','last_mention_turn_seq'), A('t','turn_sequence'))),
    [['set_attr','e','last_mention_turn_seq',T(A('t','turn_sequence'))]]))

eligible = Filter(Neighbours('session','situation_session_claim'), 'candidate', contextual_report('candidate'))
latest_context = {'type':'MaxOver', 'source':eligible, 'var_name':'ref',
                  'value':salience('ref'), 'default':L(0)}
recent = Filter(eligible, 'candidate', Eq(salience('candidate'), latest_context))
report = Pick(recent)
role_contexts = Filter(Neighbours('session','situation_session_query'), 'role', And(
    transfer_question('role'), Lt(A('role','turn_sequence'), A('q','turn_sequence')),
    Eq(A('role','grammatical_object'), loan_item('chosen','key')), Eq(giving('role'), giving('chosen')),
    Or(*[Gt(Count(Neighbours('role', edge)),0) for edge in (
        'situation_answer_claim','situation_prior_answer_claim','situation_clarification_answer_claim')])))
role_context = Argmin(role_contexts,'role',Minus(L(0), A('role','turn_sequence')))
def dated_transfer_lookup(node):
    return And(transfer_question(node),nonempty('grammatical_object',node),nonempty('time_value',node),
               Not(Eq(A(node,'predicate_key'),'report')))

location_contexts = Filter(Neighbours('agent','situation_query'),'lookup',And(
    Eq(A('lookup','session_id'),A('q','session_id')),Lt(A('lookup','turn_sequence'),A('q','turn_sequence')),
    Or(schedule_constraint('lookup','place','time'),schedule_constraint('lookup','time','place'),
       dated_transfer_lookup('lookup')),
    Or(nonempty('source_key','lookup'),Eq(A('lookup','shared_schedule'),1)),nonempty('topic_key','lookup'),
    Not(Eq(A('lookup','include_prior'),1)),
    Or(Gt(Count(Neighbours('lookup','situation_answer_claim')),0),Eq(A('lookup','unknown_fragment_emitted'),1))))
location_context = Argmin(location_contexts,'lookup',Minus(L(0),A('lookup','turn_sequence')))
new_schedule = And(
        Eq(A('newer','session_id'),A('q','session_id')),Gt(A('newer','turn_sequence'),A(location_context,'turn_sequence')),
        Lt(A('newer','turn_sequence'),A('q','turn_sequence')),
        Eq(A('newer','epistemic_status'),'attributed_not_verified'),Eq(A('newer','predicate_key'),'be'),
        Or(nonempty('time_value','newer'),nonempty('place_value','newer')))
# An intervening speaker opens the same event to attributed answers from
# multiple accounts. Naming a speaker again closes that scope.
shared_schedule = Or(Eq(A(location_context,'shared_schedule'),1),
    Exists(Neighbours('agent','situation_claim'),'newer',And(new_schedule,
        Not(Eq(A('newer','source_key'),A(location_context,'source_key'))))))
location_active = And(Gt(Count(location_contexts),0),Not(Exists(Neighbours('agent','situation_claim'),'newer',And(
        new_schedule,Not(Eq(A('newer','subject_key'),A(location_context,'topic_key')))))),
    Not(Exists(Neighbours('agent','situation_query'),'other',And(
        Eq(A('other','session_id'),A('q','session_id')),Gt(A('other','turn_sequence'),A(location_context,'turn_sequence')),
        Lt(A('other','turn_sequence'),A('q','turn_sequence')),Or(Eq(A('other','predicate_key'),'be'),transfer_question('other')),
        nonempty('source_key','other'),Not(Eq(A('other','date_follow'),1))))))
follow_name = Pick(Filter(follow_words,'name',Eq(A('name','dep'),'pobj')))
switch_reporter = And(source_follow,location_active,Eq(A(follow_name,'pos'),'PROPN'),
    Not(Eq(A(follow_name,'lexname'),'noun.time')),
    Exists(Neighbours('agent','situation_claim'),'speaker',And(
        Eq(A('speaker','session_id'),A('q','session_id')),Eq(A('speaker','source_kind'),'person'),
        Eq(A('speaker','source_key'),A(follow_name,'lower')))))
event_switch_words = Join(' ',MapList(SortBy(follow_words,'word',A('word','global_order')),'word',A('word','lower')))
# In a first-person event comparison, change the reporter alone. The
# reporter's most recent statement need not concern the event in question.
to_self = Eq(A(follow_name,'lower'),'me')
event_reporter_switch = And(source_follow,null_or_empty('topic_key','q'),
    Eq(A('turn','is_latest'),1),Eq(A('turn','is_question'),1),
    Eq(V('anchor'),previous_query('q')),nonempty('topic_key','anchor'),
    Or(Eq(A('anchor','speaker_event_query'),1),Eq(A('anchor','event_reporter_switch'),1)),
    Not(Eq(A('anchor','include_prior'),1)),Not(Eq(A('anchor','clarification_pending'),1)),
    Or(Eq(Count(Neighbours('anchor','situation_answer_claim')),1),Eq(A('anchor','unknown_fragment_emitted'),1)),
    Eq(Count(Filter(follow_words,'obj',Eq(A('obj','dep'),'pobj'))),1),
    Or(to_self,And(Eq(A(follow_name,'pos'),'PROPN'),Exists(Neighbours('agent','situation_claim'),'account',And(
        Eq(A('account','session_id'),A('q','session_id')),Eq(A('account','source_kind'),'person'),
        Eq(A('account','source_key'),A(follow_name,'lower')),Lt(A('account','turn_sequence'),A('q','turn_sequence')))))),
    Not(Exists(Neighbours('agent','situation_claim'),'between',And(after_sibling('between'),
        Not(Eq(A('between','subject_key'),A('anchor','topic_key'))),pred_match_cc('between','anchor')))))
rules.append(rule('sc_switch_event_reporter',
    [['agent','situation_query','q'],['turn','situation_turn_query','q'],['agent','situation_query','anchor']],
    event_reporter_switch,
    [['add_edge','q','reporter_from_query','anchor'],['set_attr','q','event_reporter_switch',1],
     ['set_attr','q','speaker_event_query',T(IfThenElse(to_self,L(1),L(0)))],
     ['set_attr','q','source_key',T(IfThenElse(to_self,L('speaker'),A(follow_name,'lower')))],
     ['set_attr','q','source_kind',T(IfThenElse(to_self,L('speaker'),L('person')))],
     ['set_attr','q','source_display',T(IfThenElse(to_self,L('you'),A(follow_name,'surface')))],
     *[['set_attr','q',key,T(A('anchor',key))] for key in ('topic_key','topic_display','topic_head',
        'grammatical_subject','predicate_key','predicate_surface','predicate_display','focus_primary',
        'time_value','place_value','time_phrase','place_phrase')]]))
def offered_event_version(node):
    def offered_id(version):
        return Exists(A('cl','offered_reports'),'id',Eq(V('id'),A(version,'evidence_id')))
    return Or(offered_id(node),Exists({'type':'ReachableFrom','node':V(node),
        'edge_type':'situation_supersedes'},'origin',And(offered_id('origin'),
        *[Eq(A(node,key),A('origin',key)) for key in ('session_id','source_key','subject_key','predicate_key')])))

rules.append(rule('sc_return_to_offered_event',
    [['agent','situation_query','q'],['turn','situation_turn_query','q'],
     ['anchor','situation_query_clarification','cl'],['agent','situation_claim','event']],
    And(Eq(A('turn','is_latest'),1),Eq(A('turn','is_question'),1),Eq(A('cl','event_choice'),1),
        Eq(A('cl','status'),'resolved'),Or(Eq(V('anchor'),previous_query('q')),
            Exists(Neighbours(previous_query('q'),'event_follow_of'),'original',Eq(V('original'),V('anchor')))),
        Eq(A('cl','session_id'),A('q','session_id')),Eq(A('event','session_id'),A('q','session_id')),
        Eq(A('event','revision_status'),'current'),Eq(Count(Neighbours('q','event_follow_of')),0),
        Or(*[Eq(event_switch_words,StringConcat(prefix,A('event','subject_key')))
             for prefix in ('and the ','what about the ')]),offered_event_version('event')),
    [['add_edge','q','event_follow_of','anchor'],['add_edge','q','event_follow_version','event'],
     ['add_edge','q','selected_sibling','event'],
     ['set_attr','q','is_polar',0],
     *[['set_attr','q',key,T(A('event',key))] for key in ('predicate_key','predicate_surface','source_key','source_kind','source_display')],
     *[['set_attr','q','topic_'+key,T(A('event','subject_'+key))] for key in ('key','head','display')],
     ['set_attr','q','grammatical_subject',T(A('event','subject_key'))],
     ['set_attr','q','focus_primary',T(A('anchor','focus_primary'))]]))
history_switch_position = len(rules)
follow_context = And(Eq(A('turn','is_latest'),1), Not(Eq(A('turn','reply_emitted'),1)),Not(switch_reporter),
    Not(And(source_follow,Exists(Neighbours('agent','situation_query'),'anchor',event_reporter_switch))),
    Not(And(now_follow,Exists(Neighbours('agent','situation_query'),'anchor',speaker_perspective))),
    Eq(Count(Neighbours('turn','history_question')),0),
    Or(now_follow, source_follow, named_report), Eq(Count(Neighbours('q','situation_query_fragment')),0))
rules.append(rule(
    "sc_contextual_transfer",
    [["agent", "situation_query", "q"], ["turn", "situation_turn_query", "q"],
     ['session','situation_session_query','q'], ['session','situation_session_claim','chosen']],
    And(follow_context, asserted_transfer('chosen'), Eq(Count(recent),1), Eq(V('chosen'),report)),
    [['add_edge','q','context_referent','chosen'],
     ['set_attr','q','topic_key',T(loan_item('chosen','key'))],
     ['set_attr','q','grammatical_object',T(loan_item('chosen','key'))],
     ['set_attr','q','predicate_key',T(IfThenElse(Gt(Count(role_contexts),0),
         A(role_context,'predicate_key'), A('chosen','predicate_key')))],
     ['set_attr','q','focus_primary',T(IfThenElse(Gt(Count(role_contexts),0), L('person'), L('thing')))],
     ['set_attr','q','source_key',T(A('chosen','source_key'))]],
))
rules.append(rule(
    'sc_ambiguous_report_context',
    [['agent','situation_query','q'], ['turn','situation_turn_query','q'],
     ['session','situation_session_query','q']],
    And(follow_context, Gt(Count(recent),1)),
    [['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'clarify', 'fragment_order':1,
        'session_id':T(A('q','session_id')), 'message_id':T(A('q','message_id')),
        'focus_entity_key':'', 'text':'Which report do you mean?'}],
     ['add_edge','turn','situation_fragment','frag'], ['add_edge','q','situation_query_fragment','frag'],
     ['set_attr','q','clarification_pending',1]],
))

rules.append(rule(
    'sc_contextual_report',
    [['agent','situation_query','q'], ['turn','situation_turn_query','q'],
     ['session','situation_session_query','q'], ['session','situation_session_claim','chosen']],
    And(follow_context, Not(asserted_transfer('chosen')), Eq(Count(recent),1), Eq(V('chosen'),report)),
    [['add_edge','q','context_referent','chosen'],
     ['set_attr','q','source_key',T(A('chosen','source_key'))],
     ['set_attr','q','topic_key',T(A('chosen','subject_key'))],
     ['set_attr','q','predicate_key',T(A('chosen','predicate_key'))],
     ['set_attr','q','focus_primary',T(IfThenElse(nonempty('time_value','chosen'), L('time'),
        IfThenElse(nonempty('place_value','chosen'), L('place'), L('thing'))))]],
))

# Substitute only the named constraint, then use the ordinary matcher.
ordered_follow = SortBy(follow_words,'word',A('word','global_order'))
follow_last = Argmin(follow_words,'word',Minus(L(0),A('word','global_order')))
follow_text = Join(' ',MapList(ordered_follow,'word',A('word','lower')))
date_follow = And(Or(Eq(requested_role(location_context),'place'),dated_transfer_lookup(location_context)),
    Eq(A(follow_last,'lexname'),'noun.time'),Eq(A(follow_last,'tag'),'NNP'),
    Or(*[Eq(follow_text,StringConcat(prefix,A(follow_last,'lower'))) for prefix in ('and on ','and ','what about ','what about on ')]))
venue_phrase = StringConcat(A(follow_last,'place_preposition'),' ',A(follow_last,'nominal_surface'))
venue_follow = And(Eq(requested_role(location_context),'time'),nonempty('place_preposition',follow_last),
    nonempty('nominal_key',follow_last),Not(Eq(A(follow_last,'lexname'),'noun.time')),
    Or(*[Eq(follow_text,StringConcat(prefix,{'type':'CaseFold','text':venue_phrase}))
         for prefix in ('and ','what about ')]))
def follow_topic(node,field):
    return IfThenElse(Eq(A(node,'predicate_key'),'be'),A(node,'subject_'+field),loan_item(node,field))

event_candidates = Filter(Neighbours('agent','situation_claim'),'event',And(
    Eq(A('event','session_id'),A('q','session_id')),Lt(A('event','turn_sequence'),A('q','turn_sequence')),
    Eq(A('event','epistemic_status'),'attributed_not_verified'),
    IfThenElse(dated_transfer_lookup(location_context),
        And(asserted_transfer('event'),Eq(giving('event'),giving(location_context)),Eq(A('event','revision_status'),'current')),
        And(Eq(A('event','predicate_key'),'be'),Or(nonempty('time_value','event'),nonempty('place_value','event')))),
    Or(*[Eq(follow_text,StringConcat(prefix,follow_topic('event','key'))) for prefix in ('and the ','what about the ')])))
event_follow = Gt(Count(event_candidates),0)
def selected_topic(field):
    return Pick(MapList(event_candidates,'event',follow_topic('event',field)))
schedule_fragment = And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),null_or_empty('source_key','q'),
    Eq(Count(Neighbours('q','schedule_follow_of')),0),
    location_active,Or(date_follow,venue_follow,event_follow,switch_reporter))
lookup_fields = ('source_key','source_display','source_kind','topic_key','topic_display','topic_head',
                 'time_value','time_phrase','place_value','place_phrase','predicate_key','predicate_surface','focus_primary',
                 'grammatical_subject','grammatical_object','as_key','object_to','object_from',
                 'indirect_display','oblique_to','oblique_from')
modifier = Pick(Filter(follow_words,'mod',And(Eq(A('mod','head_lemma'),'one'),
    Or(Eq(A('mod','dep'),'amod'),Eq(A('mod','dep'),'compound')))))
# A pronoun question can omit the reporter. Carry the attribution of its
# single cited answer, never the most recent reporter in the session.
sibling_basis = Pick(Neighbours('anchor','situation_answer_claim'))
def sibling_source(field):
    return IfThenElse(nonempty('source_key','anchor'),A('anchor',field),A(sibling_basis,field))

rules.append(rule('sc_follow_qualified_sibling',
    [['agent','situation_query','q'],['t','situation_turn_query','q'],['agent','situation_query','anchor'],
     ['agent','situation_claim','item']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),nonempty('lower',modifier),
        Or(*[Eq(follow_text,StringConcat(prefix,A(modifier,'lower'),' one')) for prefix in ('and the ','what about the ')]),
        Eq(Count(Neighbours('q','selected_sibling')),0),Eq(V('anchor'),previous_query('q')),
        Eq(Count(Neighbours('anchor','situation_answer_claim')),1),nonempty('topic_head','anchor'),
        Or(Eq(A('anchor','focus_primary'),'time'),Eq(A('anchor','focus_primary'),'place')),
        Eq(A('anchor','include_current'),1),Not(Eq(A('anchor','include_prior'),1)),
        Eq(A('item','session_id'),A('q','session_id')),Lt(A('item','turn_sequence'),A('q','turn_sequence')),
        Eq(A('item','revision_status'),'current'),Eq(A('item','source_key'),sibling_source('source_key')),
        Eq(A('item','predicate_key'),A('anchor','predicate_key')),simple_event('item'),
        Eq(A('item','subject_key'),StringConcat(A(modifier,'lower'),' ',A('anchor','topic_head'))),
        Not(Exists(Neighbours('agent','situation_claim'),'other',And(
            *[Eq(A('other',key),A('item',key)) for key in ('session_id','source_key','subject_key','predicate_key','revision_status')],
            Not(Eq(V('other'),V('item'))))))),
    [['add_edge','q','selected_sibling','item'],['add_edge','q','schedule_follow_of','anchor'],
     ['set_attr','q','is_polar',0],['set_attr','q','grammatical_subject',T(A('item','subject_key'))],
     *[['set_attr','q','topic_'+key,T(A('item','subject_'+key))] for key in ('key','head','display')],
     *[['set_attr','q',key,T(sibling_source(key) if key.startswith('source_') else A('anchor',key))] for key in lookup_fields
       if key not in ('topic_key','topic_head','topic_display','grammatical_subject')]]))
for dimension,condition,changes in (
    ('reporter',switch_reporter,{'source_key':A(follow_name,'lower'),'source_display':A(follow_name,'surface'),'source_kind':L('person')}),
    ('day',date_follow,{'time_value':A(follow_last,'lower'),'time_phrase':StringConcat('on ',A(follow_last,'surface')),'date_follow':L(1)}),
    ('venue',venue_follow,{'place_value':A(follow_last,'nominal_key'),'place_phrase':venue_phrase}),
    ('event',event_follow,{'grammatical_object':IfThenElse(dated_transfer_lookup(location_context),
        selected_topic('key'),A('anchor','grammatical_object')),
        **{'topic_'+key:selected_topic(key) for key in ('key','display','head')}}),
):
    if dimension != 'reporter':
        changes['shared_schedule'] = IfThenElse(shared_schedule,L(1),L(0))
        for key in ('source_key','source_display','source_kind'):
            changes[key] = IfThenElse(shared_schedule,L(''),A('anchor',key))
    rules.append(rule('sc_follow_schedule_'+dimension,
        [['agent','situation_query','q'],['t','situation_turn_query','q'],['agent','situation_query','anchor']],
        And(schedule_fragment,condition,Eq(V('anchor'),location_context)),
        [['add_edge','q','schedule_follow_of','anchor'],
         *[['set_attr','q',key,T(A('anchor',key))] for key in lookup_fields if key not in changes],
         *[['set_attr','q',key,T(value)] for key,value in changes.items()]]))

# A nominal complement with its own subject can be a misanalysed finite
# verb. Require the same speaker and full subject to attest the base form.
def attested_finite_form(node):
    return And(Eq(A(node,'session_id'),A('q','session_id')),
        Lt(A(node,'turn_sequence'),A('q','turn_sequence')),Eq(A(node,'revision_status'),'current'),
        Eq(A(node,'source_key'),A('q','source_key')),Eq(A(node,'subject_key'),A('q','grammatical_subject')),
        Eq(A(node,'epistemic_status'),'attributed_not_verified'),simple_event(node))

rules.append(rule('sc_ground_finite_report_predicate',
    [['agent','situation_query','q'],['q','situation_token','noun'],['agent','situation_claim','c']],
    And(nonempty('source_key','q'),nonempty('grammatical_subject','q'),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
        Eq(A('noun','dep'),'ccomp'),Eq(A('noun','pos'),'NOUN'),Eq(A('noun','head_lemma'),'say'),
        Eq(A('noun','lemma'),A('q','predicate_key')),Eq(A('noun','lower'),A('q','predicate_surface')),
        Exists(Neighbours('q','situation_token'),'subject',And(Eq(A('subject','dep'),'nsubj'),
            Eq(A('subject','head_lemma'),A('noun','lemma')),Eq(A('subject','lemma'),A('q','topic_head')))),
        attested_finite_form('c'),Eq(A('noun','lower'),StringConcat(A('c','predicate_key'),'s')),
        Not(Eq(A('c','predicate_key'),A('noun','lemma'))),
        Not(Exists(Neighbours('agent','situation_claim'),'literal',And(attested_finite_form('literal'),
            Eq(A('literal','predicate_key'),A('noun','lemma')))))),
    [['set_attr','q','predicate_key',T(A('c','predicate_key'))],['add_edge','q','predicate_attested_by','c']]))

# A second nominal subject under the reporting verb can be a mistagged
# predicate ("the tour costs"). Require an attested subject/predicate pair.
rules.append(rule(
    "sc_ground_nominal_report_predicate",
    [["agent", "situation_query", "q"], ["q", "situation_token", "noun"],
     ["agent", "situation_claim", "c"]],
    And(nonempty("source_key"), null_or_empty("topic_key"),
        Eq(A("q", "predicate_key"), "say"), Eq(A("q", "focus_primary"), "manner"),
        Eq(A("noun", "dep"), "nsubj"), Eq(A("noun", "pos"), "NOUN"),
        Eq(A("noun", "head_lemma"), "say"),
        Eq(A("c", "session_id"), A("q", "session_id")),
        Eq(A("c", "source_key"), A("q", "source_key")),
        Lt(A("c", "turn_sequence"), A("q", "turn_sequence")),
        Eq(A("noun", "lemma"), A("c", "predicate_key")),
        Exists(Neighbours("q", "situation_token"), "subject", And(
            Eq(A("subject", "dep"), "compound"),
            Eq(A("subject", "head_lemma"), A("noun", "lemma")),
            Eq(A("subject", "lower"), A("c", "subject_key"))))),
    [["set_attr", "q", "topic_key", T(A("c", "subject_key"))],
     ["set_attr", "q", "topic_head", T(A("c", "subject_head"))],
     ["set_attr", "q", "requested_predicate", T(A("noun", "lemma"))]],
))

# Bind the reporter and the full prepositional object in a quoted price
# question. Keep the property constraint when looking up the report.
price_objects = Filter(Neighbours("q", "situation_token"), "obj", And(
    Eq(A("obj", "dep"), "pobj"), Eq(A("obj", "head_lemma"), "for"),
    nonempty("nominal_key", "obj")))
rules.append(rule(
    "sc_bind_quoted_price_roles",
    [["agent", "situation_query", "q"]],
    And(null_or_empty("source_key"), Eq(A("q", "predicate_key"), "give"),
        Eq(Count(price_objects), 1),
        Exists(Neighbours("q", "situation_token"), "slot", And(
            Eq(A("slot", "dep"), "dobj"), Eq(A("slot", "cue_price_role"), 1))),
        Exists(Neighbours("q", "situation_token"), "who", And(
            Eq(A("who", "dep"), "nsubj"), Eq(A("who", "pos"), "PROPN"),
            Eq(A("who", "lower"), A("q", "topic_key"))))),
    [["set_attr", "q", "source_key", T(A("q", "topic_key"))],
     ["set_attr", "q", "source_display", T(A("q", "topic_display"))],
     ["set_attr", "q", "topic_key", T(A(Pick(price_objects), "nominal_key"))],
     ["set_attr", "q", "topic_head", T(A(Pick(price_objects), "lemma"))],
     ["set_attr", "q", "requested_predicate", "cost"]],
))

def answer_base(q, c):
    return And(
        Eq(A(q, "session_id"), A(c, "session_id")),
        Eq(A(q, "references_settled"), 1),
        Not(Eq(A(q, "clarification_pending"), 1)),
        Not(Eq(A(q, "is_observation"), 1)),
        Not(Eq(A(q, "summary_request"), 1)),
        Eq(A(c, "situation_claim"), 1),
        Or(Eq(Count(Neighbours(q,'event_follow_version')),0),
           Exists(Neighbours(q,'event_follow_version'),'selected',Eq(V('selected'),V(c)))),
        answer_match(q, c),
    )


def frag_attrs(q, c, text_term, *, action="answer", order_term=None, focus=None):
    return {
        "schema": "situation_response_draft.v1",
        "session_id": T(A(c, "session_id")),
        "message_id": T(A(c, "source_message_id")),
        "text": T(text_term),
        "action": action,
        "focus_entity_key": T(focus if focus is not None else A(c, "subject_key")),
        "source_claim_key": T(A(c, "value_key")),
        "fragment_order": T(order_term if order_term is not None
                            else Plus(Times(A(q, "query_order"), L(100)), L(10))),
    }


# Sum the counts in the matching entries, not all numbers in the transcript.
# Keep the per-entry answers as the visible evidence for the arithmetic.
def entry_count(c):
    return {'type':'ParseInt','text':{'type':'IndexAt','seq':inventory_words(c),'index':L(0)}}

# Follow admitted revisions of the latest note's entries, never raw
# correction text. An unconfirmed proposal has no supersedes edge.
rules.append(rule('sc_index_note_entry', [['agent','situation_claim','c'],['c','situation_turn','note']],
    And(Eq(A('note','inventory_note'),1),counted_inventory('c'),null_or_empty('note_origin','c')),
    [['set_attr','c','note_origin',T(A('note','message_id'))],
     ['set_attr','c','note_order',T(A('c','clause_index'))]]))
rules.append(rule('sc_inherit_note_entry', [['agent','situation_claim','c'],['c','situation_supersedes','prior']],
    And(counted_inventory('c'),nonempty('note_origin','prior'),null_or_empty('note_origin','c'),
        Eq(A('prior','session_id'),A('c','session_id')),Eq(Count(Neighbours('c','situation_supersedes')),1)),
    [['set_attr','c','note_origin',T(A('prior','note_origin'))],
     ['set_attr','c','independent_count',T(A('prior','independent_count'))],
     ['set_attr','c','note_order',T(A('prior','note_order'))]]))
rules.append(rule('sc_update_comparison_member',
    [['agent','situation_turn','scope'],['scope','comparison_member','old'],['old','situation_superseded_by','new']],
    And(Eq(A('scope','session_id'),A('new','session_id')),counted_inventory('new'),
        Eq(inventory_kind('old'),inventory_kind('new')),
        Not(Exists(Neighbours('scope','comparison_member'),'linked',Eq(V('linked'),V('new'))))),
    [['add_edge','scope','comparison_member','new'],
     ['set_attr','scope','note_focus_seq',T(A('new','turn_sequence'))]]))
def note_word(word):
    return Exists(note_tokens,'word',Eq(A('word','lower'),word))

def note_lemma(lemma):
    return Exists(note_tokens,'word',Eq(A('word','lemma'),lemma))

# Refocus the underlying note, not the last question. A grounded lookup,
# admitted revision, or comparison can all renew its conversational focus.
for label, path, origin in (
    ('lookup', [['t','situation_turn_query','lookup'],['lookup','situation_answer_claim','entry']], A('entry','note_origin')),
    ('revision', [['t','situation_turn_draft','draft'],['draft','materialized_claim','entry']], A('entry','note_origin')),
    ('comparison', [], A('t','compared_note')),
):
    rules.append(rule('sc_refocus_note_'+label,
        [['agent','situation_turn','t'],['agent','situation_turn','note']] + path,
        And(Eq(A('t','is_latest'),1),Eq(A('note','inventory_note'),1),
            Eq(A('t','session_id'),A('note','session_id')),Eq(origin,A('note','message_id')),
            Gt(A('t','turn_sequence'),A('note','note_focus_seq'))),
        [['set_attr','note','note_focus_seq',T(A('t','turn_sequence'))]]))
note_vocabulary = ('who','which','person','have','bring','more','most','few','fewer','fewest','how','many','by','and',
    'then','finally','give','list','show','provide','both','as','name','=','count','the',
    'total','what','be','in','item','altogether','please','their','number','of','do','there')
def note_content(token):
    return And(Not(Eq(A(token,'is_punct'),1)),Not(Or(*[Eq(A(token,'lemma'),w) for w in note_vocabulary])))

item_words = Filter(note_tokens,'qual',note_content('qual'))
item_phrase = Join(' ',MapList(SortBy(item_words,'qual',A('qual','global_order')),'qual',A('qual','lower')))
def note_item_matches(entry):
    return Gte(StringIndexOf(StringConcat(' ',A(entry,'object_key'),'|'),StringConcat(' ',item_phrase,'|')),0)

def note_member(entry,note):
    return Or(Eq(A(entry,'note_origin'),A(note,'message_id')),
              Exists(Neighbours(note,'comparison_member'),'member',Eq(V('member'),V(entry))))

session_notes = Filter(Neighbours('agent','situation_turn'),'note',And(
    Eq(A('note','session_id'),A('t','session_id')),Lt(A('note','turn_sequence'),A('t','turn_sequence')),
    Eq(A('note','inventory_note'),1)))
prior_notes = Filter(session_notes,'note',And(
    Or(Eq(Count(item_words),0), Exists(Neighbours('agent','situation_claim'),'candidate',And(
        note_member('candidate','note'),Eq(A('candidate','revision_status'),'current'),
        note_item_matches('candidate')))),
    *[Or(Not(note_lemma(verb)),Eq(A('note','note_predicate'),verb)) for verb in ('have','bring')]))
latest_note_focus = {'type':'MaxOver','source':prior_notes,'var_name':'note',
                     'value':A('note','note_focus_seq'),'default':L(0)}
recent_note = Argmin(Filter(prior_notes,'note',Eq(A('note','note_focus_seq'),latest_note_focus)),
                     'note',Minus(L(0),A('note','turn_sequence')))
active_entries = Filter(Neighbours('agent','situation_claim'),'entry',And(
    Eq(A('entry','session_id'),A('t','session_id')),Eq(A('entry','revision_status'),'current'),
    note_member('entry',recent_note)))

# Select operations independently. An unqualified follow-up is licensed
# only when no other content words narrow or change the question.
lower_count = Or(note_word('fewer'),note_word('fewest'))
compare_people = And(Or(note_word('more'),note_word('most'),lower_count),Or(note_word('who'),note_word('which')),
    Or(note_lemma('have'),note_lemma('bring')))
compare_gap = And(Or(note_word('more'),note_word('fewer')),note_word('how'),note_word('many'))
note_total = Or(note_word('total'),note_word('altogether'))
note_mapping = And(note_word('name'),note_word('='),note_word('count'),
    Or(note_lemma('list'),note_lemma('show'),note_lemma('give'),note_lemma('provide')))
note_request_shape = And(Eq(A('t','is_latest'),1),
    Not(And(lower_count,Or(note_word('more'),note_word('most')))),
    Or(And(Eq(A('t','is_question'),1),Or(compare_people,compare_gap,note_total)),note_mapping),
    Not(Exists(item_words,'outside',Not(Or(Eq(A('outside','pos'),'NOUN'),Eq(A('outside','pos'),'ADJ'))))),
    Not(Exists(note_tokens,'extra',Or(Eq(A('extra','dep'),'neg'),Eq(A('extra','pos'),'PROPN'),
        And(Eq(A('extra','pos'),'VERB'),Not(Or(*[Eq(A('extra','lemma'),verb)
            for verb in ('have','bring','give','list','show','provide')])))))),
    Gt(Count(session_notes),0))
comparison_request = And(note_request_shape,Gt(Count(prior_notes),0),Gte(Count(active_entries),2),
    Or(Eq(Count(active_entries),2),And(Not(note_word('both')),Eq(A(recent_note,'independent_group'),1))),
    Not(Exists(active_entries,'entry',Or(Not(Eq(A('entry','polarity'),'affirmed')),
        Not(Eq(A('entry','predicate_key'),A(Pick(active_entries),'predicate_key'))),
        And(note_lemma('bring'),Not(Eq(A('entry','predicate_key'),'bring'))),
        And(note_lemma('have'),Not(Eq(A('entry','predicate_key'),'have'))),
        Eq(entry_count('entry'),L(None)),Lt(entry_count('entry'),0),
        Gt(entry_count('entry'),{'type':'IDiv','a':L(2**63-1),'b':Count(active_entries)}),
        Exists(active_entries,'peer',And(Not(Eq(V('entry'),V('peer'))),
            Eq(A('entry','subject_key'),A('peer','subject_key'))))))))
smaller = Argmin(active_entries,'entry',entry_count('entry'))
partial_note = And(Gt(Count(item_words),0),Exists(active_entries,'entry',Not(note_item_matches('entry'))))
last_missing = Argmin(Filter(Neighbours('agent','situation_turn'),'miss',And(
    Eq(A('miss','session_id'),A('t','session_id')),Lt(A('miss','turn_sequence'),A('t','turn_sequence')),
    nonempty('missing_comparison_item','miss'))),'miss',Minus(L(0),A('miss','turn_sequence')))
carry_missing = And(Eq(Count(item_words),0),Not(compare_people),
    Gt(A(last_missing,'turn_sequence'),A(recent_note,'note_focus_seq')))
cancelled_comparison = And(carry_missing,Eq(A(last_missing,'count_closed'),1))
missing_comparison = And(note_request_shape,Or(compare_people,compare_gap,note_total,note_mapping),
    Or(And(Gt(Count(item_words),0),Eq(Count(prior_notes),0),Or(compare_people,compare_gap)),
       And(comparison_request,Or(partial_note,carry_missing))))
missing_item = IfThenElse(carry_missing,A(last_missing,'missing_comparison_item'),item_phrase)
missing_origin = IfThenElse(carry_missing,A(last_missing,'missing_note_origin'),
    IfThenElse(partial_note,A(recent_note,'message_id'),L(None)))
def missing_side(matches):
    return Filter(Neighbours('agent','situation_claim'),'side',And(
        Eq(A('side','session_id'),A('t','session_id')), Eq(A('side','revision_status'),'current'),
        Eq(A('side','note_origin'),missing_origin),Eq(Eq(inventory_kind('side'),missing_item),L(matches))))

known_side, absent_side = missing_side(True), missing_side(False)
ask_quantity = And(Not(cancelled_comparison),Not(Eq(missing_origin,L(None))),Eq(Count(known_side),1),Eq(Count(absent_side),1))
rules.append(rule('sc_missing_comparison_item',[['agent','situation_turn','t']],
    And(Or(missing_comparison,Eq(A('t','resumed_item_request'),1)),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':T(IfThenElse(Or(ask_quantity,cancelled_comparison),L('clarify'),L('unknown'))),'fragment_order':1,'note_comparison':1,
        'focus_entity_key':'','text':T(IfThenElse(cancelled_comparison,
            StringConcat('Which items do you mean? We stopped the comparison of ',missing_item,'.'),
            IfThenElse(ask_quantity,
            StringConcat('I have ',A(Pick(known_side),'object_display'),' recorded for ',A(Pick(known_side),'subject_display'),
                '. How many ',missing_item,IfThenElse(Eq(A(Pick(known_side),'predicate_key'),'bring'),L(' did '),L(' does ')),
                A(Pick(absent_side),'subject_display'), ' ',A(Pick(known_side),'predicate_key'),'?'),
            StringConcat("I don't have counts for ",missing_item,IfThenElse(Gt(Count(active_entries),2),
                L(' for everyone.'),L(' for both people.'))))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['set_attr','t','count_closed',T(IfThenElse(cancelled_comparison,L(1),L(0)))],
     ['set_attr','t','item_requested',T(IfThenElse(cancelled_comparison,L(1),L(0)))],
     ['set_attr','t','count_requested',T(IfThenElse(ask_quantity,L(1),L(0)))],
     ['set_attr','t','missing_note_origin',T(missing_origin)],
     ['set_attr','t','missing_comparison_item',T(missing_item)],['set_attr','t','note_comparison_emitted',1]]))
# Complete an explicitly requested subset from new speaker evidence. Link
# the two claims as a new comparison scope; the original note stays intact.
rules.append(rule('sc_supply_missing_comparison_entry',
    [['agent','situation_turn','t'],['t','situation_turn_draft','d'],['d','materialized_claim','fresh'],
     ['agent','situation_claim','known'],['agent','situation_claim','owner']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','inventory_note'),1)),
        Eq(Count(Neighbours('t','situation_turn_draft')),1),Eq(Count(Neighbours('t','situation_fragment')),0),
        counted_inventory('fresh'),Eq(A('fresh','source_kind'),'speaker'),Eq(A('fresh','polarity'),'affirmed'),
        null_or_empty('condition_phrase','fresh'),null_or_empty('time_phrase','fresh'),
        null_or_empty('contrast_value','fresh'),nonempty('missing_note_origin',last_missing),
        Or(Not(Eq(A(last_missing,'count_closed'),1)),Eq(A('fresh','count_fragment'),1)),
        Eq(inventory_kind('fresh'),A(last_missing,'missing_comparison_item')),
        Not(Exists(session_notes,'newer',Gt(A('newer','note_focus_seq'),A(last_missing,'turn_sequence')))),
        *[And(Eq(A(v,'note_origin'),A(last_missing,'missing_note_origin')),
              Eq(A(v,'session_id'),A('t','session_id')),Eq(A(v,'revision_status'),'current'),
              Eq(A(v,'predicate_key'),A('fresh','predicate_key'))) for v in ('known','owner')],
        Eq(A('owner','subject_key'),A('fresh','subject_key')),
        Not(Eq(A('known','subject_key'),A('fresh','subject_key'))),
        Eq(inventory_kind('known'),inventory_kind('fresh')),
        Not(Eq(inventory_kind('owner'),inventory_kind('fresh')))),
    [['add_edge','t','comparison_member','known'],['add_edge','t','comparison_member','fresh'],
     ['set_attr','t','inventory_note',1],['set_attr','t','note_focus_seq',T(A('t','turn_sequence'))],
     ['set_attr','t','note_predicate',T(A('fresh','predicate_key'))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('fresh','subject_key')),'text':T(StringConcat('I now have ',
            A('fresh','object_display'),' for ',A('fresh','subject_display'),' and ',
            A('known','object_display'),' for ',A('known','subject_display'),'.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
larger = Argmin(active_entries,'entry',Minus(L(0),entry_count('entry')))
note_difference = {'type':'Str','value':Minus(entry_count(larger),entry_count(smaller))}
pair_text = IfThenElse(Eq(entry_count(larger),entry_count(smaller)),L('Both have the same count.'),
    StringConcat(IfThenElse(lower_count,A(smaller,'subject_display'),A(larger,'subject_display')),
        IfThenElse(Eq(A(larger,'predicate_key'),'bring'),L(' brought '),L(' has ')),
        IfThenElse(compare_gap,StringConcat(note_difference,' '),L('')),
        IfThenElse(lower_count,L('fewer'),L('more')),
        IfThenElse(compare_gap,StringConcat(' than ',IfThenElse(lower_count,A(larger,'subject_display'),
            A(smaller,'subject_display'))),L('')),'.'))
# Name every tied leader. For an underspecified difference report each
# nonleader's gap rather than arbitrarily choosing a comparison partner.
group_text = {'type':'Let','name':'group','value':active_entries,'body':{
    'type':'Let','name':'extreme','value':entry_count(Argmin(V('group'),'member',
        IfThenElse(lower_count,entry_count('member'),Minus(L(0),entry_count('member'))))),
    'body':StringConcat(IfThenElse(lower_count,L('Lowest count: '),L('Highest count: ')),
        Join(', ',MapList(Filter(V('group'),'member',Eq(entry_count('member'),V('extreme'))),
            'leader',A('leader','subject_display'))),' (',{'type':'Str','value':V('extreme')},').',
        IfThenElse(compare_gap,Join('',MapList(Filter(V('group'),'member',Not(Eq(entry_count('member'),V('extreme')))),
            'other',StringConcat(' ',A('other','subject_display'),IfThenElse(lower_count,L(' is ahead by '),L(' is behind by ')),
                {'type':'Str','value':IfThenElse(lower_count,Minus(entry_count('other'),V('extreme')),
                    Minus(V('extreme'),entry_count('other')))},'.'))),L('')))}}
note_comparison_text = IfThenElse(Gt(Count(active_entries),2),group_text,pair_text)
note_total_text = StringConcat('Total: ',{'type':'Str','value':{'type':'Sum','source':active_entries,
    'var_name':'entry','value':entry_count('entry')}},' items.')
note_mapping_text = Join('\n',MapList(SortBy(active_entries,'entry',A('entry','note_order')),'entry',
    StringConcat(A('entry','subject_display'),'=',{'type':'Str','value':entry_count('entry')})))
# Preserve the actual evidence used for the answer. Re-selecting a note on
# “why?” could explain an earlier conclusion with later, incompatible facts.
comparison_basis = StringConcat('You told me ',Join('; ',MapList(
    SortBy(active_entries,'entry',A('entry','note_order')),'entry',
    StringConcat(A('entry','subject_display'),' ',A('entry','predicate_display'),' ',
        A('entry','object_display')))),'. ',
    IfThenElse(note_total,StringConcat(Join(' + ',MapList(SortBy(active_entries,'entry',A('entry','note_order')),
        'entry',{'type':'Str','value':entry_count('entry')})),' = ',
        {'type':'Str','value':{'type':'Sum','source':active_entries,'var_name':'entry','value':entry_count('entry')}},'.'),
        IfThenElse(Eq(Count(active_entries),2),StringConcat({'type':'Str','value':entry_count(larger)},
            ' − ',{'type':'Str','value':entry_count(smaller)},' = ',note_difference,'.'),group_text)))
rules.append(rule('sc_compare_current_note', [['agent','situation_turn','t']],
    And(comparison_request,Not(missing_comparison),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,'note_comparison':1,
        'focus_entity_key':'','text':T(StringConcat(
            IfThenElse(Or(compare_people,compare_gap),note_comparison_text,L('')),
            IfThenElse(And(Or(compare_people,compare_gap),note_total),L(' '),L('')),
            IfThenElse(note_total,note_total_text,L('')),
            IfThenElse(And(note_mapping,Or(compare_people,compare_gap,note_total)),L('\n'),L('')),
            IfThenElse(note_mapping,note_mapping_text,L(''))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['set_attr','t','compared_note',T(A(recent_note,'message_id'))],
     ['set_attr','t','comparison_basis',T(IfThenElse(Or(compare_people,compare_gap,note_total),comparison_basis,L('')))],
     ['set_attr','t','note_comparison_emitted',1]]))

total_entries = Filter(Neighbours('agent','situation_claim'),'entry',And(
    Eq(A('entry','revision_status'),'current'), Lt(A('entry','turn_sequence'),A('q','turn_sequence')),
    answer_base('q','entry')))
entry_sum = {'type':'Sum','source':total_entries,'var_name':'entry','value':entry_count('entry')}
# A less qualified category may already include its more specific sibling.
# Compare whole word suffixes, including exact duplicates, in either order.
inventory_overlap = Exists(total_entries,'part',Exists(total_entries,'peer',And(
    Not(Eq(V('part'),V('peer'))),
    Gte(StringIndexOf(StringConcat(' ',inventory_kind('part'),'|'),
                      StringConcat(' ',inventory_kind('peer'),'|')),L(0)))))
# The old query already links the exact claims shown to the interlocutor.
# A replaced claim (even with the same count) breaks that identity.
overlap_evidence = Filter(Neighbours('agent','situation_query'),'prior',And(
    Eq(A('prior','session_id'),A('q','session_id')),Lt(A('prior','turn_sequence'),A('q','turn_sequence')),
    Eq(A('prior','overlap_confirmed'),1),
    Eq(Count(Neighbours('prior','situation_answer_claim')),Count(total_entries)),
    Not(Exists(total_entries,'entry',Not(Exists(Neighbours('prior','situation_answer_claim'),'shown',
        Eq(V('shown'),V('entry'))))))))
needs_overlap = And(inventory_overlap,Not(Eq(Count(overlap_evidence),1)))
rules.append(rule('sc_sum_current_inventory',
    [['agent','situation_query','q'],['t','situation_turn_query','q']],
    And(Eq(A('t','is_latest'),1),inventory_predicate('q'),nonempty('grammatical_subject','q'),
        Eq(A('q','include_current'),1),Not(Eq(A('q','include_prior'),1)),
        Not(Eq(A('q','inventory_total_emitted'),1)),
        Exists(Neighbours('q','situation_token'),'word',Eq(A('word','lower'),'total')),
        Exists(Neighbours('q','situation_token'),'word',Eq(A('word','lower'),'many')),
        Gt(Count(total_entries),1),
        Not(Exists(total_entries,'part',Or(Not(counted_inventory('part')),
            Not(Eq(A('part','source_kind'),'speaker')),Not(Eq(A('part','polarity'),'affirmed')),
            nonempty('condition_phrase','part'),nonempty('time_phrase','part'),
            Eq(entry_count('part'),L(None)),Lt(entry_count('part'),0),
            # Native Sum uses wrapping i64 addition; bound each addend.
            Gt(entry_count('part'),{'type':'IDiv','a':L(2**63-1),'b':Count(total_entries)}))))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('q','session_id')),
        'message_id':T(A('q','message_id')),'action':T(IfThenElse(needs_overlap,L('clarify'),L('answer'))),
        'fragment_order':T(Plus(Times(A('q','query_order'),L(100)),L(20))),
        'focus_entity_key':T(A('q','topic_key')),'text':T(IfThenElse(needs_overlap,
            L('Do those counts refer to separate groups, or do they overlap?'),
            IfThenElse(inventory_overlap,StringConcat('Counting shared items only once gives ',
                {'type':'Str','value':Minus(entry_sum,A(Pick(overlap_evidence),'shared_count'))},' distinct items.'),
                StringConcat('Those counts add up to ',{'type':'Str','value':entry_sum},'.'))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','q','situation_query_fragment','frag'],
     ['add_edge','agent','situation_fragment','frag'],['set_attr','q','inventory_total_emitted',1],
     ['set_attr','q','overlap_offered',T(IfThenElse(needs_overlap,L(1),L(0)))],
     ['set_attr','q','overlap_pending',T(IfThenElse(needs_overlap,L(1),L(0)))]]))
# A polar question asks about a particular proposed schedule detail.
# Never assemble a date/place conjunction from separate reports.
joint_schedule = And(nonempty('time_value','q'),nonempty('place_value','q'))
slot_label = IfThenElse(joint_schedule,L('combination'),IfThenElse(nonempty('time_value','q'),L('date'),L('location')))
slot_reports = Filter(Neighbours('agent','situation_claim'),'dated',And(
    Eq(A('dated','session_id'),A('q','session_id')),Eq(A('dated','revision_status'),'current'),
    Eq(A('dated','subject_key'),A('q','topic_key')),Eq(A('dated','predicate_key'),'be'),
    Eq(A('dated','epistemic_status'),'attributed_not_verified'),same_report_slot('dated','q'),
    Or(null_or_empty('source_key','q'),Eq(A('dated','source_key'),A('q','source_key')))))
def matches_requested_slot(node):
    return And(*[Or(null_or_empty(field+'_value','q'),matches_field(node,field)) for field in ('time','place')])

slot_matches = Filter(slot_reports,'match',matches_requested_slot('match'))
partial_slots = Filter(slot_reports,'part',Or(matches_field('part','time'),matches_field('part','place')))
# Only a linked revision establishes that this speaker changed that report.
# A different current value from another speaker is not a correction.
def earlier_slot_reports(current):
    lineage = {'type':'ReachableFrom','node':_term(current) if not isinstance(current,str) else V(current),
               'edge_type':'situation_supersedes'}
    return Filter(lineage,'prior',And(
        Eq(A('prior','revision_status'),'superseded_but_retained'),
        *[Eq(A('prior',key),A(current,key)) for key in ('session_id','source_key','subject_key','predicate_key')],
        matches_requested_slot('prior')))

slot_revisions = Filter(slot_reports,'revised',Gt(Count(earlier_slot_reports('revised')),0))
revised_slot = Pick(slot_revisions)
previous_slot = Argmin(earlier_slot_reports(revised_slot),'old',Minus(L(0),A('old','turn_sequence')))
reporter_lookup = And(Eq(A('q','focus_primary'),'person'),null_or_empty('source_key','q'),
    Exists(Neighbours('q','situation_token'),'wh',And(Eq(A('wh','lower'),'who'),
        Eq(A('wh','dep'),'nsubj'),Eq(A('wh','head_lemma'),'say'))))
polar_schedule = And(Or(Eq(A('q','focus_primary'),'polar'),reporter_lookup),Eq(A('q','predicate_key'),'be'),
    Or(nonempty('time_value','q'),nonempty('place_value','q')),
    nonempty('topic_key','q'),Eq(A('q','references_settled'),1),
    Eq(A('q','include_current'),1),Not(Eq(A('q','include_prior'),1)),
    Not(Eq(A('q','clarification_pending'),1)),Not(Eq(A('q','is_observation'),1)),
    Not(Exists(Neighbours('q','situation_token'),'word',Or(Eq(A('word','dep'),'neg'),
        Eq(A('word','dep'),'conj'),Eq(A('word','lower'),'or')))),
    Gt(Count(slot_reports),0),
    Not(Exists(Neighbours('agent','situation_claim'),'direct',And(
        Eq(A('direct','session_id'),A('q','session_id')),Eq(A('direct','subject_key'),A('q','topic_key')),
        Not(reporter_lookup),null_or_empty('source_key','q'),Eq(A('direct','revision_status'),'current'),same_report_slot('direct','q'),
        Not(Eq(A('direct','epistemic_status'),'attributed_not_verified'))))))
slot_supported = Exists(slot_matches,'definite',And(null_or_empty('report_modal','definite'),
    Eq(A('definite','polarity'),'affirmed'),null_or_empty('condition_phrase','definite')))
slot_reply = IfThenElse(Eq(Count(slot_matches),0),
    IfThenElse(And(Not(reporter_lookup),Eq(Count(slot_revisions),1)),
        StringConcat(claim_text(previous_slot,history=True),' ',claim_text(revised_slot,revised=True)),
        IfThenElse(And(joint_schedule,Gt(Count(partial_slots),0)),
            StringConcat('I have no single report matching both the date and location. ',
                Join(' ',MapList(partial_slots,'part',claim_text(V('part'))))),
            StringConcat('I have no matching report',IfThenElse(nonempty('source_key','q'),
                StringConcat(' from ',A('q','source_display')),L('')),' for ',A('q','topic_display'),
                _optional_suffix('q','place_phrase'),_optional_suffix('q','time_phrase'),' in the current accounts.'))),
    StringConcat(IfThenElse(slot_supported,L(''),StringConcat('That ',slot_label,' isn’t confirmed. ')),
        Join(' ',MapList(slot_matches,'account',claim_text(V('account')))),
        IfThenElse(And(slot_supported,Not(reporter_lookup),null_or_empty('source_key','q')),StringConcat(' I can’t independently verify that ',slot_label,'.'),L(''))))
# Past reporting includes speakers who have since revised that detail,
# even if another speaker still reports it. Do not duplicate reinstatements.
past_reporter = And(reporter_lookup,Exists(Neighbours('q','situation_token'),'verb',And(
    Eq(A('verb','lemma'),'say'),Eq(A('verb','dep'),'ROOT'),Eq(A('verb','tag'),'VBD'))))
changed_accounts = Filter(slot_revisions,'changed',Not(matches_requested_slot('changed')))
earlier_match = Argmin(earlier_slot_reports('changed'),'version',Minus(L(0),A('version','turn_sequence')))
report_history = Join(' ',MapList(changed_accounts,'changed',StringConcat(
    claim_text(earlier_match,history=True),' ',claim_text(V('changed'),revised=True))))
include_changes = And(past_reporter,Gt(Count(changed_accounts),0))
slot_reply = IfThenElse(include_changes,IfThenElse(Eq(Count(slot_matches),0),report_history,
    StringConcat(slot_reply,' ',report_history)),slot_reply)
rules.append(rule('sc_qualify_schedule_detail',
    [['agent','situation_query','q'],['t','situation_turn_query','q']],
    And(Eq(A('t','is_latest'),1),polar_schedule,Not(Eq(A('q','schedule_qualified'),1))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':T(IfThenElse(Or(slot_supported,include_changes),L('answer'),L('unknown'))),'fragment_order':1,
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'focus_entity_key':T(A('q','topic_key')),'text':T(slot_reply)}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','q','situation_query_fragment','frag'],
     ['set_attr','q','schedule_qualified',1]]))
rules.append(rule(
    "sc_answer_current_claim",
    [["agent", "situation_query", "q"],
     ["agent", "situation_claim", "c"],
     ["t", "situation_turn_query", "q"]],
    And(Not(Eq(A('t','reply_emitted'),1)),Not(named_agreement),answer_base("q", "c"),Not(polar_schedule),
        Not(comparison_request),Not(missing_comparison),Not(Eq(A('t','note_comparison_emitted'),1)),
        Eq(A("q", "include_current"), 1),
        Eq(A("c", "revision_status"), "current"),
        Not(Exists(Neighbours("q", "situation_answer_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft",
         frag_attrs("q", "c", IfThenElse(transfer_question("q"), transfer_answer("q", "c"), claim_text(V("c"))),
                    order_term=Plus(Times(A("q", "query_order"), L(100)),
                                    IfThenElse(Eq(A("c", "state_aspect"), "ongoing"),
                                               L(1), L(10))))],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_answer_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))
# A correction orders reports, not real-world transfers. Only a direct
# supersession of the requested participant identifies a predecessor.
before_people = Filter(Neighbours('q','situation_token'),'person',And(
    Eq(A('person','dep'),'pobj'),Eq(A('person','head_lemma'),'before'),
    Eq(A('person','pos'),'PROPN'),Not(Eq(A('person','lexname'),'noun.time'))))
before_person = And(transfer_question('q'),Eq(A('q','include_prior'),1),
    Eq(Count(before_people),1),nonempty('grammatical_object','q'),Not(asks_sender('q')))
def history_versions(*, switch_source=False, day=None, ignore_day=False):
    return Filter(Neighbours('agent','situation_claim'),'version',And(
        Eq(A('version','session_id'),A('q','session_id')),Lt(A('version','turn_sequence'),A('q','turn_sequence')),
        Eq(recipient_key('version'),A(Pick(before_people),'nominal_key')),
        transfer_match('q','version',switch_source=switch_source,day=day,ignore_day=ignore_day)))

named_versions = history_versions()
def predecessors(version):
    return Filter(Neighbours(version,'situation_supersedes'),'previous',And(
        Eq(A('previous','session_id'),A('q','session_id')),Eq(A('previous','source_key'),A(version,'source_key')),
        Eq(A('previous','revision_status'),'superseded_but_retained'),
        transfer_match('q','previous',switch_source=True,day=A(version,'time_value')),
        Not(Eq(recipient_key('previous'),recipient_key(version)))))

def earlier_transfer_text(previous):
    return StringConcat(claim_text(previous,history=True),
        ' That was the earlier report, not evidence of a separate ',IfThenElse(giving('q'),L('gift.'),L('loan.')))

def named_history_result(answer, clarify, unknown):
    # Effects evaluate independently. Keep each search local to its attribute,
    # and only bind a single report after proving uniqueness at that step.
    versions = V('history_versions')
    prior = V('history_predecessors')
    return Let('history_versions', named_versions,
        IfThenElse(Eq(Count(versions), 1),
            Let('history_version', Pick(versions),
                Let('history_predecessors', predecessors('history_version'),
                    IfThenElse(Eq(Count(prior), 1),
                        Let('history_previous', Pick(prior), answer), unknown))),
            IfThenElse(Gt(Count(versions), 1), clarify, unknown)))


rules.append(rule('sc_answer_before_named_recipient',
    [['agent','situation_query','q'],['t','situation_turn_query','q']],
    And(Eq(A('t','is_latest'),1),before_person,Eq(A('q','references_settled'),1),
        Not(Eq(A('q','clarification_pending'),1)),Eq(Count(Neighbours('q','situation_query_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'fragment_order':1,'focus_entity_key':T(A('q','topic_key')),
        'action':T(named_history_result(L('answer'),L('clarify'),L('unknown'))),
        'text':T(named_history_result(earlier_transfer_text(V('history_previous')),
            L('Which report do you mean? Please specify the speaker or date.'),
            StringConcat('I have no earlier matching report for ',A('q','topic_display'),' before ',A(Pick(before_people),'surface'),'.')))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','q','situation_query_fragment','frag'],
     ['set_attr','q','history_offer',T(IfThenElse(Gt(Count(named_versions),1),L('pending'),L('closed')))],
     ['set_attr','q','history_ids',T(MapList(named_versions,'offered',A('offered','evidence_id')))],
     ['add_edge','agent','situation_fragment','frag']]))
rules.append(rule('sc_anchor_direct_history',
    [['agent','situation_query','q'],['t','situation_turn_query','q'],['agent','situation_claim','chosen']],
    And(Eq(A('t','is_latest'),1),Eq(A('q','history_offer'),'closed'),nonempty('source_key','q'),
        Eq(Count(named_versions),1),Eq(V('chosen'),Pick(named_versions)),
        Eq(Count(Neighbours('t','history_question')),0)),
    [['add_edge','t','selected_history_version','chosen'],['add_edge','t','history_question','q']]))
rules.append(rule(
    "sc_answer_prior_claim",
    [["agent", "situation_query", "q"],
     ["agent", "situation_claim", "c"],
     ["t", "situation_turn_query", "q"]],
    And(Not(Eq(A('t','reply_emitted'),1)),Not(before_person),answer_base("q", "c"),
        Eq(A("q", "include_prior"), 1),
        prior_match(V("q"), V("c")),
        Not(Exists(Neighbours("q", "situation_prior_answer_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft",
         frag_attrs("q", "c", IfThenElse(transfer_question("q"),
                    StringConcat("Earlier: ", transfer_answer("q", "c")), claim_text(V("c"), history=True)),
                    order_term=Plus(Times(A("q", "query_order"), L(100)), L(5)))],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_prior_answer_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))
rules.append(rule(
    "sc_answer_correction_history",
    [["agent", "situation_query", "q"],
     ["agent", "situation_claim", "c"],
     ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "session_id"), A("c", "session_id")),
        Eq(A("q", "references_settled"), 1),
        Not(Eq(A("q", "clarification_pending"), 1)),
        Not(Eq(A("q", "is_observation"), 1)),
        Not(Eq(A("q", "summary_request"), 1)),
        Eq(A("q", "include_prior"), 1),
        Not(initial_query(V("q"))),
        Eq(A("q", "predicate_key"), "say"),
        nonempty("source_key", "q"),
        Eq(A("c", "source_key"), A("q", "source_key")),
        Eq(A("c", "situation_claim"), 1),
        Eq(A("c", "revision_status"), "superseded_but_retained"),
        Not(Exists(Neighbours("q", "situation_prior_answer_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft",
         frag_attrs("q", "c", claim_text(V("c"), history=True),
                    order_term=Plus(Times(A("q", "query_order"), L(100)), L(5)))],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_prior_answer_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))
def about_topic(token):
    return And(Eq(A(token, "dep"), "pobj"), Eq(A(token, "head_lemma"), "about"),
               nonempty("nominal_key", token))


def contrast_request(owner):
    return Exists(Neighbours(owner, "situation_token"), "obj", And(
        Eq(A("obj", "dep"), "dobj"), Eq(A("obj", "cue_report_contrast"), 1)))


summary_topics = Filter(Neighbours("q", "situation_token"), "topic", about_topic("topic"))
summary_sources = Filter(Neighbours("q", "situation_token"), "who", And(
    Eq(A("who", "dep"), "nsubj"), Eq(A("who", "head_lemma"), "say")))
change_summary = And(Eq(A("q", "predicate_key"), "change"),
    Exists(Neighbours("q", "situation_token"), "wh", And(
        Eq(A("wh", "lower"), "what"), Eq(A("wh", "dep"), "nsubj"),
        Eq(A("wh", "head_lemma"), "change"))))
prior_reports = Filter(Neighbours("c", "situation_supersedes"), "previous", And(
    Eq(A("previous", "session_id"), A("q", "session_id")),
    Eq(A("previous", "source_key"), A("c", "source_key")),
    Eq(A("previous", "revision_status"), "superseded_but_retained")))
def summary_topic_matches(c):
    topic = A(Pick(summary_topics), "nominal_key")
    return Or(Eq(topic, A(c, "subject_key")),
              And(asserted_transfer(c), Eq(topic, loan_item(c, "key"))))


def revised_statement(c, previous):
    # Make the rejected participant explicit: two undated loans alone do
    # not establish that the latter account replaces the former.
    return IfThenElse(And(sender_verb(c), nonempty("contrast_value", c),
                          Eq(recipient_key(previous), A(c, "contrast_value"))),
                      claim_text(c, revised=True, rejected=loan_party(previous, "borrow")),
                      claim_text(c, revised=True))

# After two comparisons of the same group, a bare change question asks
# about the difference between those observations, not every past edit.
def previous_turn_matching(condition):
    return Argmin(Filter(Neighbours('agent','situation_turn'),'past',And(
        Eq(A('past','session_id'),A('t','session_id')),Lt(A('past','turn_sequence'),A('t','turn_sequence')),
        condition)),'past',Minus(L(0),A('past','turn_sequence')))

last_turn = previous_turn_matching(Eq(A('past','reply_emitted'),1))
last_lookup = Pick(Neighbours(last_turn,'compares_schedule_lookup'))
prior_comparison = previous_turn_matching(And(Lt(A('past','turn_sequence'),A(last_turn,'turn_sequence')),
    Exists(Neighbours('past','compares_schedule_lookup'),'basis',Eq(V('basis'),last_lookup))))
def compared_version(turn,node):
    return Exists(A(turn,'compared_evidence'),'identifier',Eq(V('identifier'),A(node,'evidence_id')))

comparison_delta = And(Eq(reason_words,'what changed'),Gt(Count(A(prior_comparison,'compared_evidence')),0),
    Gt(Count(A(last_turn,'compared_evidence')),0))
delta_prior = Filter({'type':'ReachableFrom','node':V('c'),'edge_type':'situation_supersedes'},'ancestor',
    compared_version(prior_comparison,'ancestor'))
summary_prior = IfThenElse(comparison_delta,Pick(delta_prior),Pick(prior_reports))
rules.append(rule('sc_unchanged_comparison', [['agent','situation_turn','t']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),comparison_delta,
        Eq(Count(Neighbours('t','situation_fragment')),0),
        Eq(A(last_turn,'compared_evidence'),A(prior_comparison,'compared_evidence'))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A(last_lookup,'topic_key')),
        'text':'The reports are unchanged since the previous comparison.'}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rules.append(rule(
    "sc_answer_summary",
    [["agent", "situation_query", "q"],
     ["agent", "situation_claim", "c"],
     ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "references_settled"), 1),
        Not(Eq(A("q", "clarification_pending"), 1)),
        Eq(A("q", "summary_request"), 1),
        Not(contrast_request("q")),
        Not(Eq(A('t','reply_emitted'),1)),
        Or(Not(change_summary),IfThenElse(comparison_delta,And(compared_version(last_turn,'c'),
            Not(compared_version(prior_comparison,'c')),Eq(Count(delta_prior),1)),Eq(Count(prior_reports), 1))),
        # A complete causal clause already states the nested event. Omit
        # only a verbatim repeat by the same source in an unscoped summary.
        Not(And(Eq(Count(summary_topics), 0), null_or_empty("condition_phrase", "c"),
            null_or_empty("purpose_phrase", "c"), null_or_empty("reason_phrase", "c"),
            null_or_empty("instead_phrase", "c"),
            Exists(Neighbours("agent", "situation_claim"), "parent", And(
                Eq(A("parent", "session_id"), A("q", "session_id")),
                Eq(A("parent", "source_key"), A("c", "source_key")),
                Eq(A("parent", "revision_status"), "current"),
                Eq(A("parent", "reason_phrase"), corrected_clause(V("c"))))))),
        Or(Eq(Count(summary_topics), 0), And(Eq(Count(summary_topics), 1), summary_topic_matches("c"))),
        Or(Eq(Count(summary_sources), 0), And(Eq(Count(summary_sources), 1),
            Eq(A(Pick(summary_sources), "lower"), A("c", "source_key")))),
        Or(null_or_empty("source_key"), Eq(A("q", "source_key"), A("c", "source_key"))),
        Eq(A("c", "session_id"), A("q", "session_id")),
        Eq(A("c", "situation_claim"), 1),
        Eq(A("c", "revision_status"), "current"),
        Not(Exists(Neighbours("q", "situation_summary_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft",
         frag_attrs("q", "c", IfThenElse(change_summary,
                    StringConcat(claim_text(summary_prior, history=True), " ", revised_statement(V("c"), summary_prior)),
                    claim_text(V("c"))),
                    order_term=Plus(Times(A("q", "query_order"), L(1000)),
                                    A("c", "turn_sequence")))],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_summary_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))
topic_accounts = Filter(Neighbours("agent", "situation_claim"), "account", And(
    Eq(A("account", "session_id"), A("q", "session_id")),
    Eq(A("account", "revision_status"), "current"), summary_topic_matches("account")))
rules.append(rule(
    "sc_no_recorded_topic_revision",
    [["agent", "situation_query", "q"], ["t", "situation_turn_query", "q"]],
    And(Eq(A("t", "is_latest"), 1), Eq(A("q", "references_settled"), 1),
        Not(Eq(A("q", "clarification_pending"), 1)), Eq(A("q", "summary_request"), 1),
        change_summary, Eq(Count(summary_topics), 1), Eq(Count(summary_sources), 0),
        null_or_empty("source_key"),
        Not(Exists(topic_accounts, "record", Gt(Count(Neighbours("record", "situation_supersedes")), 0))),
        Eq(Count(Neighbours("q", "situation_query_fragment")), 0)),
    [["add_node", "frag", "SituationResponseDraft",
      {"schema": "situation_response_draft.v1", "session_id": T(A("q", "session_id")),
       "message_id": T(A("q", "message_id")), "action": "unknown",
       "text": "I don't have a recorded correction for that topic.",
       "focus_entity_key": T(A(Pick(summary_topics), "nominal_key")),
       "fragment_order": T(Plus(Times(A("q", "query_order"), L(100)), L(50)))}],
     ["add_edge", "t", "situation_fragment", "frag"],
     ["add_edge", "q", "situation_query_fragment", "frag"],
     ["add_edge", "agent", "situation_fragment", "frag"]],
))
rules.append(rule(
    "sc_answer_observation",
    [["agent", "situation_query", "q"],
     ["agent", "situation_claim", "c"],
     ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "references_settled"), 1),
        Not(Eq(A("q", "clarification_pending"), 1)),
        Eq(A("q", "is_observation"), 1),
        Eq(A("c", "session_id"), A("q", "session_id")),
        Eq(A("c", "situation_claim"), 1),
        Eq(A("c", "revision_status"), "current"),
        Eq(A("c", "speaker_observed"), 0),
        Or(topic_match(V("c"), V("q")),
           And(nonempty("topic_head"), Eq(A("c", "subject_head"), A("q", "topic_head")),
               Not(Exists(Neighbours("agent", "situation_claim"), "other", And(
                   Eq(A("other", "session_id"), A("q", "session_id")),
                   Eq(A("other", "revision_status"), "current"),
                   Eq(A("other", "subject_head"), A("q", "topic_head")),
                   Not(Eq(A("other", "subject_key"), A("c", "subject_key")))))))),
        Not(Exists(Neighbours("q", "situation_observation_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft",
         frag_attrs("q", "c",
                    StringConcat(L("No — I did not observe that myself. "),
                                 claim_text(V("c"))),
                    order_term=Plus(Times(A("q", "query_order"), L(100)), L(2)))],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_observation_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))

# self-identity answer for an interruption ("what is your name?")
rules.append(rule(
    "sc_answer_self_name",
    [["agent", "situation_query", "q"],
     ["q", "situation_token", "tok"],
     ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "references_settled"), 1),
        Eq(A("q", "self_reference"), 1),
        Eq(A("tok", "cue_self_name"), 1),
        Not(Eq(A("q", "self_name_answered"), 1))),
    [
        ["add_node", "frag", "SituationResponseDraft", {
            "schema": "situation_response_draft.v1",
            "session_id": T(A("q", "session_id")),
            "message_id": T(A("q", "message_id")),
            "text": "My name is Jabberwock.",
            "action": "answer",
            "focus_entity_key": "",
            "fragment_order": T(Plus(Times(A("q", "query_order"), L(100)), L(1))),
        }],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
        ["set_attr", "q", "self_name_answered", 1],
    ],
))

# unknown abstention
known_claim_for_q = Filter(
    NodesOfType("Proposition"), "kc",
    And(Eq(A("kc", "session_id"), A("q", "session_id")),
        Eq(A("kc", "situation_claim"), 1),
        answer_match(V("q"), V("kc")),
        Or(And(Not(Eq(A("q", "has_prior_cue"), 1)),
                Eq(A("kc", "revision_status"), "current")),
           And(Eq(A("q", "has_prior_cue"), 1),
               Eq(A("q", "has_current_cue"), 1)),
           And(Eq(A("q", "has_prior_cue"), 1),
               Not(Eq(A("q", "has_current_cue"), 1)),
               prior_match(V("q"), V("kc"))))),
)
session_claim_for_q = Filter(
    NodesOfType("Proposition"), "sc",
    And(Eq(A("sc", "session_id"), A("q", "session_id")),
        Eq(A("sc", "situation_claim"), 1)),
)
# An omitted party is different from an event we have no matching evidence
# for. Only a unique, otherwise matching account licenses an attribution.
partial_transfers = Filter(session_claim_for_q, 'event', And(
    transfer_question('q'), Not(Eq(A('q','predicate_key'),'report')),
    Not(Eq(A('q','include_prior'),1)), Not(Eq(A('q','has_prior_cue'),1)),
    nonempty('grammatical_object','q'), Eq(A('q','grammatical_object'),loan_item('event','key')),
    Lt(A('event','turn_sequence'),A('q','turn_sequence')),
    Eq(A('event','revision_status'),'current'), nonempty('source_display','event'),
    Eq(A('event','epistemic_status'),'attributed_not_verified'), transfer_constraints('q','event'),
    Not(known_party(IfThenElse(asks_sender('q'),loan_party('event','lend'),loan_party('event','borrow'))))))
missing_party_text = StringConcat("I don't know who ",
    IfThenElse(asks_sender('q'), IfThenElse(giving('q'), L('gave '), L('lent ')),
               IfThenElse(giving('q'), L('received '), L('borrowed '))),
    loan_item(Pick(partial_transfers),'display'), '. ', A(Pick(partial_transfers),'source_display'),
    "'s account doesn't name the ",
    IfThenElse(asks_sender('q'), IfThenElse(giving('q'), L('giver.'), L('lender.')),
               IfThenElse(giving('q'), L('recipient.'), L('borrower.'))))
# Do not imply a matching event exists merely because this session has
# some claims. A requested date is a constraint, not a reported fact.
unmatched_transfer = And(transfer_question('q'), nonempty('grammatical_object','q'),
    nonempty('topic_display','q'), Eq(A('q','grammatical_object'),A('q','topic_key')),
    Not(Eq(A('q','include_prior'),1)), Not(Eq(A('q','has_prior_cue'),1)),
    Not(Eq(A('q','predicate_key'),'report')))
unmatched_transfer_text = StringConcat("I don't know. I can't match ", A('q','topic_display'),
    IfThenElse(giving('q'), IfThenElse(Eq(A('q','as_key'),'gift'),
        L(' to a reported gift'), L(' to a reported transfer')), L(' to a reported loan')),
    IfThenElse(nonempty('time_value','q'), L(' on that date'), L('')),
    IfThenElse(nonempty('source_key','q'), L(' from that source'), L('')), '.')
denied_report = Exists(Neighbours("agent", "situation_draft"), "denial", And(
    Eq(A("denial", "report_negated"), 1),
    Eq(A("denial", "session_id"), A("q", "session_id")),
    Lt(A("denial", "turn_sequence"), A("q", "turn_sequence")),
    Or(null_or_empty("source_key"), Eq(A("denial", "source_key"), A("q", "source_key"))),
    topic_match(V("denial"), V("q"))))
reason_context = Argmin(Filter(Neighbours('agent','situation_turn'),'earlier',And(
    Eq(A('earlier','session_id'),A('t','session_id')),Lt(A('earlier','turn_sequence'),A('t','turn_sequence')),
    Not(Eq(A('earlier','explained_comparison'),1)))), 'earlier',Minus(L(0),A('earlier','turn_sequence')))
history_reason = And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),
    Or(*[Eq(reason_words,text) for text in ('why','how do you know','why do you say that')]),
    Eq(A(reason_context,'reply_emitted'),1),Or(Eq(Count(Neighbours(reason_context,'selected_history_version')),1),
        nonempty('history_reporter',reason_context)))
# A failed lookup has no selected version. Cite a different day only if
# exactly one report met every other constraint at the original question.
other_day = Pick(Neighbours('result','history_other_day'))
rules.append(rule('sc_explain_history_lookup_miss',
    [['agent','situation_turn','t'],['agent','situation_turn','result'],['result','history_question','q']],
    And(history_reason,Eq(V('result'),reason_context),nonempty('history_reporter','result'),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('q','topic_key')),'text':T(StringConcat(
            IfThenElse(nonempty('time_value',other_day),StringConcat(claim_text(other_day,history=True),
                ' That report isn’t about what happened',A('result','history_requested_phrase'),'. '),
                StringConcat('I couldn’t match ',A('result','history_reporter_display'),"'s account to ",
                    A(Pick(before_people),'surface'),' and ',A('q','topic_display'),
                    A('result','history_requested_phrase'),'. ')),
            'I can only speak for the reports I have.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['add_edge','t','explains_history','result']]))
rules.append(rule('sc_explain_missing_transfer_history',
    [['agent','situation_turn','t'],['agent','situation_turn','result'],
     ['result','selected_history_version','version']],
    And(history_reason,Eq(V('result'),reason_context),Eq(Count(Neighbours('result','history_predecessor')),0),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(loan_item('version','key')),'text':T(StringConcat(
            claim_text(V('version'),history=True),' I can’t identify an earlier recipient in ',
            A('version','source_display'),"'s account. That doesn’t rule out an earlier ",
            IfThenElse(giving('version'),L('gift.'),L('loan.'))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['add_edge','t','explains_history','result']]))
rules.append(rule('sc_explain_transfer_history',
    [['agent','situation_turn','t'],['agent','situation_turn','result'],
     ['result','history_predecessor','previous'],['result','selected_history_version','version']],
    And(history_reason,Eq(V('result'),reason_context),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(loan_item('version','key')),'text':T(StringConcat(
            claim_text(V('previous'),history=True),' The correction replaced ',loan_party('previous','borrow'),
            ' with ',loan_party('version','borrow'),'. That tells me the order of the reports, not what actually happened.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['add_edge','t','explains_history','result']]))
reason_request = And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),
    Or(*[Eq(reason_words,text) for text in ('why','how do you know','how did you work that out','how did you calculate that')]),
    Eq(A(reason_context,'reply_emitted'),1),nonempty('comparison_basis',reason_context))
rules.append(rule('sc_explain_comparison', [['agent','situation_turn','t'],['agent','situation_turn','result']],
    And(reason_request,Eq(V('result'),reason_context),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':'','text':T(A('result','comparison_basis'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['add_edge','t','explains_comparison','result'],['set_attr','t','explained_comparison',1]]))
def named_member(node):
    return Exists(pair_names,'person',Eq(A('person','lower'),A(node,'source_key')))

# Explicit names and subject supply their own scope, even before any lookup.
def transfer_account(node):
    return Or(giving(node),Eq(A(node,'predicate_key'),'lend'),Eq(A(node,'predicate_key'),'borrow'))

pair_reports = Filter(Neighbours('agent','situation_claim'),'account',And(
    Eq(A('account','session_id'),A('t','session_id')),Lt(A('account','turn_sequence'),A('t','turn_sequence')),
    Eq(A('account','revision_status'),'current'),Eq(A('account','epistemic_status'),'attributed_not_verified'),
    named_member('account'),Or(
        And(Eq(A('account','subject_key'),A(pair_topic,'nominal_key')),Eq(A('account','predicate_key'),'be'),
            Or(nonempty('time_value','account'),nonempty('place_value','account'))),
        And(transfer_account('account'),Eq(loan_item('account','key'),A(pair_topic,'nominal_key'))))))
transfer_pair = Exists(pair_reports,'member',transfer_account('member'))
missing_names = Filter(pair_names,'person',Not(Exists(pair_reports,'held',Eq(A('held','source_key'),A('person','lower')))))
pair_clear = And(Eq(Count(pair_reports),2),Eq(Count(missing_names),0),
    Or(Not(transfer_pair),Not(Exists(pair_reports,'side',Not(asserted_transfer('side'))))),
    Not(Exists(pair_reports,'side',Or(nonempty('condition_phrase','side'),nonempty('report_modal','side'),
        Not(Eq(A('side','polarity'),'affirmed')),Eq(A('side','report_negated'),1)))),
    Exists(pair_reports,'side',Not(Eq(A('side','source_key'),A(Pick(pair_reports),'source_key')))))
def pair_field(field,label,reports):
    return IfThenElse(Exists(reports,'side',null_or_empty(field+'_value','side')),L(''),
        IfThenElse(Exists(reports,'side',Not(matches_field('side',field,Pick(reports)))),
            L('They report different '+label+'s. '),L('They report the same '+label+'. ')))
def pair_verdict(reports):
    return StringConcat(pair_field('time','time',reports),pair_field('place','location',reports))
def transfer_role_verdict(reports,role,loan_label,gift_label):
    party = loan_party('side',role)
    label = IfThenElse(giving(Pick(reports)),L(gift_label),L(loan_label))
    return IfThenElse(Exists(reports,'side',Or(Eq(party,L(None)),Eq(party,''))),
        StringConcat('I can’t compare the ',label,' because a name is missing. '),
        IfThenElse(Exists(reports,'side',Not(Eq({'type':'CaseFold','text':party},
            {'type':'CaseFold','text':loan_party(Pick(reports),role)}))),
            StringConcat('They name different ',label,'s. '),StringConcat('They name the same ',label,'. ')))
def named_verdict(reports):
    return IfThenElse(transfer_account(Pick(reports)),
        IfThenElse(Exists(reports,'side',Not(Eq(giving('side'),giving(Pick(reports))))),
            L('One describes a loan and the other a gift. '),StringConcat(
                transfer_role_verdict(reports,'lend','lender','giver'),
                transfer_role_verdict(reports,'borrow','borrower','recipient'),
                # Transfer place phrases can encode a participant (from
                # Julia), whereas time is independent of active/passive voice.
                pair_field('time','time',reports))),
        IfThenElse(Eq(pair_verdict(reports),''),
            L('They report different details, so I can’t compare them directly. '),pair_verdict(reports)))
pair_summary = IfThenElse(Gt(Count(missing_names),0),StringConcat(IfThenElse(Eq(Count(pair_reports),0),
    L('I have no matching report from '),IfThenElse(transfer_pair,L('I have no transfer report from '),L('I have no schedule report from '))),
    Join(' or ',MapList(missing_names,'missing',A('missing','surface'))),' for ',A(pair_topic,'nominal_surface'),'.'),
    IfThenElse(Not(pair_clear),L('Which reports should I compare?'),StringConcat(
        named_verdict(pair_reports),
        Join(' ',MapList(pair_reports,'item',claim_text(V('item')))))))
rules.append(rule('sc_compare_named_reports',[['agent','situation_turn','t']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),named_agreement,
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':T(IfThenElse(pair_clear,L('answer'),
            IfThenElse(Gt(Count(missing_names),0),L('unknown'),L('clarify')))),'fragment_order':1,
        'focus_entity_key':T(A(pair_topic,'nominal_key')),'text':T(pair_summary)}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))

rules.append(rule('sc_cite_named_reports',
    [['agent','situation_turn','t'],['t','situation_turn_query','q'],['agent','situation_claim','member']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),named_agreement,pair_clear,
        Exists(pair_reports,'side',Eq(V('side'),V('member'))),
        Not(Exists(Neighbours('q','named_report_citation'),'old',Eq(V('old'),V('member'))))),
    [['add_edge','q','named_report_citation','member'],['set_attr','q','topic_key',T(A(pair_topic,'nominal_key'))]]))

comparison_context = Argmin(Filter(Neighbours('agent','situation_turn'),'prior',And(
    Eq(A('prior','session_id'),A('t','session_id')),Lt(A('prior','turn_sequence'),A('t','turn_sequence')),
    Eq(Count(Neighbours('prior','compares_schedule_lookup')),0),
    Exists(Neighbours('prior','situation_turn_query'),'asked',Or(
        nonempty('source_key','asked'),Eq(A('asked','predicate_key'),'be'),
        Gt(Count(Neighbours('asked','situation_answer_claim')),0))))),
    'prior',Minus(L(0),A('prior','turn_sequence')))
comparison_lookup = Pick(Neighbours(comparison_context,'situation_turn_query'))
named_citations = Neighbours(comparison_lookup,'named_report_citation')
named_basis = Eq(Count(named_citations),2)
original_reports = IfThenElse(named_basis,named_citations,Neighbours(comparison_lookup,'situation_answer_claim'))
# An edit may replace one of the cited reports. An independent new
# account cannot enter the comparison without a fresh lookup.
def revises_citation(node):
    lineage = {'type':'ReachableFrom','node':V(node),'edge_type':'situation_supersedes'}
    return Exists(original_reports,'origin',And(
        *[Eq(A(node,k),A('origin',k)) for k in ('session_id','source_key','subject_key','predicate_key')],
        Exists(lineage,'ancestor',Eq(V('ancestor'),V('origin')))))

cited_reports = Filter(Neighbours('agent','situation_claim'),'version',And(
    Eq(A('version','session_id'),A('t','session_id')),Eq(A('version','revision_status'),'current'),
    Eq(IfThenElse(transfer_account('version'),loan_item('version','key'),A('version','subject_key')),
        A(comparison_lookup,'topic_key')),
    Or(Exists(original_reports,'original',Eq(V('version'),V('original'))),revises_citation('version'))))
first_report = Pick(cited_reports)
agreement_request = And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),
    Or(*[Eq(reason_words,text) for text in ('do they agree','what do they disagree about','do they disagree',
                                           'do they agree now','do they still agree','do they still disagree')]),
    Eq(A(comparison_context,'reply_emitted'),1),Eq(Count(Neighbours(comparison_context,'situation_turn_query')),1),
    Or(named_basis,schedule_constraint(comparison_lookup,'place','time'),schedule_constraint(comparison_lookup,'time','place')),
    Gt(Count(original_reports),1),Eq(Count(cited_reports),Count(original_reports)),
    Not(Exists(Neighbours('agent','situation_turn'),'since',And(
        Eq(A('since','session_id'),A('t','session_id')),Gt(A('since','turn_sequence'),A(comparison_context,'turn_sequence')),
        Lt(A('since','turn_sequence'),A('t','turn_sequence')),
        Exists(Neighbours('since','situation_turn_draft'),'stated',And(Eq(A('stated','source_kind'),'person'),
            Not(Exists(Neighbours('stated','materialized_claim'),'edit',revises_citation('edit')))))))),
    # Multiple dates from a single person may describe separate occasions.
    Not(Exists(cited_reports,'member',Exists(cited_reports,'other',And(
        Not(Eq(V('member'),V('other'))),Eq(A('member','source_key'),A('other','source_key')))))),
    Not(Exists(cited_reports,'cited',Or(Not(Eq(A('cited','revision_status'),'current')),
        Not(Eq(A('cited','epistemic_status'),'attributed_not_verified')),Not(Eq(A('cited','polarity'),'affirmed')),
        null_or_empty('source_key','cited'),nonempty('report_modal','cited'),nonempty('condition_phrase','cited'),
        And(transfer_account('cited'),Not(asserted_transfer('cited'))),
        Not(role_match(comparison_lookup,'cited'))))))
# A grounded plural comparison refers to the group, not a choice of one member.
group_reference = And(Or(Eq(A('r','context_predicate_key'),'agree'),Eq(A('r','context_predicate_key'),'disagree')),
    Exists(Neighbours('agent','situation_turn'),'t',And(
        Eq(A('t','message_id'),A('r','message_id')),Eq(A('t','session_id'),A('r','session_id')),agreement_request)))
for ref_rule in rules:
    if ref_rule['name'] in ('sc_ref_resolve','sc_ref_ambiguous'):
        ref_rule['where'] = And(ref_rule['where'],Not(group_reference))
rules.append(rule('sc_bind_comparison_group',
    [['agent','situation_turn','t'],['t','situation_turn_query','current_query'],
     ['current_query','situation_owner_reference','r'],['agent','situation_query','lookup']],
    And(null_or_empty('resolution_status','r'),Eq(A('t','message_id'),A('r','message_id')),
        Eq(A('t','session_id'),A('r','session_id')),agreement_request,Eq(V('lookup'),comparison_lookup)),
    [['set_attr','r','resolution_status','group'],['add_edge','r','comparison_group_lookup','lookup']]))
same_detail = Not(Exists(cited_reports,'other',Not(IfThenElse(Eq(requested_role(comparison_lookup),'place'),
    matches_field('other','place',first_report),matches_field('other','time',first_report)))))
rules.append(rule('sc_compare_cited_schedule_reports',
    [['agent','situation_turn','t'],['agent','situation_query','lookup']],
    And(agreement_request,Eq(V('lookup'),comparison_lookup),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('lookup','topic_key')),
        'text':T(StringConcat(IfThenElse(named_basis,named_verdict(cited_reports),StringConcat(IfThenElse(same_detail,L('They report the same '),
            IfThenElse(Gt(Count(cited_reports),2),L('They do not all report the same '),L('They report different '))),
            IfThenElse(Eq(requested_role('lookup'),'place'),IfThenElse(Or(same_detail,Gt(Count(cited_reports),2)),L('location'),L('locations')),
                IfThenElse(Or(same_detail,Gt(Count(cited_reports),2)),L('time'),L('times'))),'. ')),
            Join(' ',MapList(cited_reports,'cited',claim_text(V('cited'))))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     ['set_attr','t','compared_evidence',T(MapList(cited_reports,'cited',A('cited','evidence_id')))],
     ['add_edge','t','compares_schedule_lookup','lookup']]))
# Explain a missing slot from the selected reporter's own account only.
partial_reports = Filter(Neighbours('agent','situation_claim'),'report',And(
    compatible_schedule('q','report'),
    Eq(A('report','session_id'),A('q','session_id')),Eq(A('report','revision_status'),'current'),
    Eq(A('report','source_key'),A('q','source_key')),Eq(A('report','subject_key'),A('q','topic_key')),
    Eq(A('report','predicate_key'),A('q','predicate_key')),Eq(A('report','polarity'),'affirmed'),
    Lt(A('report','turn_sequence'),A('q','turn_sequence')),null_or_empty('condition_phrase','report'),
    Or(Eq(A('report','epistemic_status'),'attributed_not_verified'),
       And(Eq(A('q','speaker_event_query'),1),Eq(A('report','source_kind'),'speaker'),
           Eq(A('report','epistemic_status'),'speaker_asserted_not_verified'),simple_event('report'))),
    Or(And(Eq(A('q','focus_primary'),'time'),nonempty('place_value','report'),null_or_empty('time_value','report')),
       And(Eq(A('q','focus_primary'),'place'),nonempty('time_value','report'),null_or_empty('place_value','report')))))
named_schedule_query = And(nonempty('source_key','q'),nonempty('source_display','q'),
    nonempty('topic_display','q'),Or(Eq(A('q','predicate_key'),'be'),
        And(Not(Eq(A('q','include_prior'),1)),Exists(Neighbours('agent','situation_claim'),'event',And(
            Eq(A('event','session_id'),A('q','session_id')),Lt(A('event','turn_sequence'),A('q','turn_sequence')),
            Eq(A('event','subject_key'),A('q','topic_key')),pred_match_cc('event','q'),simple_event('event'),
            Eq(A('event','revision_status'),'current'),
            Or(nonempty('time_value','event'),nonempty('place_value','event')))))),
    Or(Eq(A('q','focus_primary'),'place'),Eq(A('q','focus_primary'),'time')))
selected_event_gap = And(Eq(Count(Neighbours('q','selected_sibling')),1),
    nonempty('topic_display','q'),null_or_empty('source_key','q'),Not(Eq(A('q','include_prior'),1)),
    Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place')),
    Exists(Neighbours('q','situation_token'),'verb',And(Eq(A('verb','pos'),'VERB'),
        Eq(A('verb','dep'),'ROOT'),Eq(A('verb','tag'),'VB'),Eq(A('verb','lemma'),A('q','predicate_key')))),
    Exists(Neighbours('q','situation_token'),'aux',And(Eq(A('aux','dep'),'aux'),
        Eq(A('aux','lower'),'does'),Eq(A('aux','head_lemma'),A('q','predicate_key')))))
missing_field = IfThenElse(Eq(A('q','focus_primary'),'time'),L('time'),L('location'))
unknown_detail = IfThenElse(And(Not(Eq(A('q','include_prior'),1)),Eq(Count(partial_reports),1)),
    IfThenElse(Eq(A('q','speaker_event_query'),1),
        StringConcat('You gave me the ',IfThenElse(Eq(A('q','focus_primary'),'time'),L('location'),L('time')),
            ' for ',A('q','topic_display'),' (',IfThenElse(Eq(A('q','focus_primary'),'time'),
                A(Pick(partial_reports),'place_phrase'),A(Pick(partial_reports),'time_phrase')),
            '), but not the ',missing_field,'.'),
        StringConcat("I don't know the ",missing_field,
            ' from ',A(Pick(partial_reports),'source_display'),"'s account. ",claim_text(Pick(partial_reports)))),
    IfThenElse(Eq(A('q','speaker_event_query'),1),
    StringConcat('I have no matching ',IfThenElse(Eq(A('q','include_prior'),1),L('earlier '),L('')),
        'report from you about ',A('q','topic_display'),'.'),
    IfThenElse(And(named_schedule_query,Not(Eq(A('q','predicate_key'),'be'))),
        StringConcat('I have no report from ',A('q','source_display'),' about ',
            IfThenElse(Eq(A('q','focus_primary'),'time'),L('when '),L('where ')),
            A('q','topic_display'),' ',IfThenElse(Eq(A('q','event_reporter_switch'),1),
                A('q','predicate_display'),A('q','predicate_surface')),'.'),
    IfThenElse(And(nonempty('topic_display','q'),Not(Eq(A('q','include_prior'),1)),
        Or(named_schedule_query,schedule_constraint('q','place','time'),schedule_constraint('q','time','place'))),
        StringConcat('I have no matching report',IfThenElse(nonempty('source_display','q'),
            StringConcat(' from ',A('q','source_display')),L('')),' for ',A('q','topic_display'),
            _optional_suffix('q','place_phrase'),_optional_suffix('q','time_phrase'),'.'),
        IfThenElse(selected_event_gap,StringConcat("I don't know ",
            IfThenElse(Eq(A('q','focus_primary'),'time'),L('when '),L('where ')),
            A('q','topic_display'),' will ',A('q','predicate_key'),'.'),
            L("I don't know that detail; it was not stated in the account."))))))
rules.append(rule(
    "sc_answer_unknown",
    [["agent", "situation_query", "q"], ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "references_settled"), 1),
        Eq(Count(Neighbours('t','history_question')),0),
        Eq(Count(Neighbours('t','explains_history')),0),
        Not(before_person),Not(reason_request),Not(history_reason),Not(named_agreement),Not(agreement_request),Not(polar_schedule),Not(schedule_fragment),Not(Eq(A('t','explained_comparison'),1)),
        Not(comparison_request),Not(missing_comparison), Not(Eq(A('t','note_comparison_emitted'),1)),
        Not(Eq(A("q", "clarification_pending"), 1)),
        Not(Eq(A("q", "is_observation"), 1)),
        Not(Eq(A("q", "summary_request"), 1)),
        Not(Eq(A("q", "self_reference"), 1)),
        Not(Eq(A("q", "unknown_fragment_emitted"), 1)),
        Not(And(Eq(A("q", "has_prior_cue"), 1),
                Eq(A("q", "has_correction_cue"), 1),
                Eq(A("q", "predicate_key"), "say"),
                Exists(NodesOfType("Proposition"), "sup",
                       And(Eq(A("sup", "session_id"), A("q", "session_id")),
                           Eq(A("sup", "situation_claim"), 1),
                           Eq(A("sup", "revision_status"), "superseded_but_retained"),
                           nonempty("source_key", "q"),
                           Eq(A("sup", "source_key"), A("q", "source_key")))))),
        Eq(Count(known_claim_for_q), 0),
        Or(Gt(Count(session_claim_for_q), 0), denied_report,
           And(transfer_question("q"), nonempty("source_key"), Eq(A("q", "include_prior"), 1)))),
    [
        ["add_node", "frag", "SituationResponseDraft", {
            "schema": "situation_response_draft.v1",
            "session_id": T(A("q", "session_id")),
            "message_id": T(A("q", "message_id")),
            "text": T(IfThenElse(denied_report,
                L("I don't know. The account says that statement wasn't made."),
                IfThenElse(Eq(Count(session_claim_for_q), 0),
                    L("I don't have an earlier account matching that question."),
                    IfThenElse(Eq(Count(partial_transfers),1), missing_party_text,
                               IfThenElse(unmatched_transfer, unmatched_transfer_text,
                                   IfThenElse(And(inventory_predicate('q'),nonempty('topic_display','q'),
                                       Eq(A('q','topic_key'),A('q','grammatical_subject')),
                                       Exists(Neighbours('q','situation_token'),'word',Eq(A('word','lower'),'many')),
                                       Not(Eq(requested_inventory_item('q'),''))),
                                       StringConcat("I don't know how many ",requested_inventory_item('q'),' ',
                                           A('q','topic_display'),IfThenElse(Eq(A('q','predicate_key'),'bring'),L(' brought.'),L(' has.'))),
                                       unknown_detail)))))),
            "action": "unknown",
            "focus_entity_key": "",
            "fragment_order": T(Plus(Times(A("q", "query_order"), L(100)), L(50))),
        }],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
        ["set_attr", "q", "unknown_fragment_emitted", 1],
        ['set_attr','q','missing_report_id',T(IfThenElse(And(Not(Eq(A('q','include_prior'),1)),
            Eq(Count(partial_reports),1)),A(Pick(partial_reports),'evidence_id'),L('')))],
    ],
))

# clarification emission / resolution
rules.append(rule(
    "sc_clarify_fragment",
    [["agent", "situation_query", "q"],
     ["q", "situation_query_clarification", "cl"],
     ["t", "situation_turn_query", "q"]],
    And(Eq(A("q", "clarification_pending"), 1),
        Eq(A("cl", "status"), "pending"),
        Not(Eq(A("q", "clarification_fragment_emitted"), 1))),
    [
        ["add_node", "frag", "SituationResponseDraft", {
            "schema": "situation_response_draft.v1",
            "session_id": T(A("q", "session_id")),
            "message_id": T(A("q", "message_id")),
            "text": T(StringConcat(
                L("Do you mean "),
                A("cl", "candidate_text"), L("?"))),
            "action": "clarify",
            "focus_entity_key": "",
            "fragment_order": T(Plus(Times(A("q", "query_order"), L(100)), L(50))),
        }],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
        ["set_attr", "q", "clarification_fragment_emitted", 1],
        ["set_attr", "cl", "clarify_fragment_emitted", 1],
    ],
))
# Bind a bare selection or a first-person clarification clause. Account for
# all non-punctuation tokens, so negation and additional choices stay open.
selection_words = Filter(Neighbours("t", "situation_token"), "word", And(
    Not(Eq(A("word", "is_punct"), 1)),
    Not(Eq(A("word", "cue_courtesy"), 1))))
quote_marks = Filter(Neighbours('t','situation_token'), 'mark',
    Or(*[Eq(A('mark','lower'),m) for m in ('"', "'", '“','”','‘','’')]))
opening_order = A(Argmin(quote_marks, 'mark', A('mark','global_order')), 'global_order')
closing_order = {'type':'MaxOver', 'source':quote_marks, 'var_name':'mark',
                 'value':A('mark','global_order'), 'default':L(0)}

def clarification_object(token):
    # The parser sometimes labels the quoted complement as an adverbial.
    # Require the speaker and clarification verb outside the quoted span.
    quoted_complement = And(Eq(Count(quote_marks), 2),
        Lt(A('verb','global_order'), opening_order),
        Lt(opening_order, A(token,'global_order')), Lt(A(token,'global_order'), closing_order))
    return Exists(selection_words, "verb", And(Eq(A("verb", "dep"), "ROOT"),
            Eq(A("verb", "cue_clarification_intent"), 1),
            Or(Eq(A(token, 'dep'), 'dobj'), quoted_complement),
            Eq(A(token, "head_lemma"), A("verb", "lemma")),
            Exists(selection_words, "who", And(Eq(A("who", "dep"), "nsubj"),
                Eq(A("who", "lower"), "i"),
                Lt(A('who','global_order'), A('verb','global_order')),
                Eq(A("who", "head_lemma"), A("verb", "lemma"))))))


# A standalone quotation mentions a possible answer. An unquoted first-
# person clause can still select a quoted name (I meant “Emma”).
def quoted_turn(turn):
    tokens = Neighbours(turn, 'situation_token')
    first = Argmin(tokens, 'part', A('part', 'global_order'))
    return Or(*[Eq(A(first, 'lower'), mark) for mark in ('"', "'", '“', '‘')])

# Ordinary assertions can establish the same comparison context as a note.
# Admit only independent, unqualified speaker claims, not corrections or
# answers to an existing request. Later members extend the same scope.
plain_count = And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),Not(quoted_turn('t')),
    Eq(Count(Neighbours('t','situation_turn_draft')),1),Eq(Count(Neighbours('t','situation_fragment')),0),
    counted_inventory('fresh'),Eq(A('fresh','epistemic_status'),'speaker_asserted_not_verified'),
    Eq(A('fresh','polarity'),'affirmed'),Eq(A('fresh','revision_status'),'current'),
    nonempty('subject_key','fresh'),nonempty('object_head','fresh'),Not(Eq(A('fresh','count_fragment'),1)),
    *[null_or_empty(k,'fresh') for k in ('condition_phrase','time_phrase','contrast_value','place_value')],
    Not(Exists(note_tokens,'cue',Or(Eq(A('cue','cue_correction'),1),Eq(A('cue','cue_implicit_revision'),1),
        Eq(A('cue','tag'),'MD'),Eq(A('cue','dep'),'conj')))),
    Not(And(Eq(A(last_missing,'count_requested'),1),Not(Eq(A(last_missing,'count_closed'),1)),
        Eq(inventory_kind('fresh'),A(last_missing,'missing_comparison_item')))))
rules.append(rule('sc_record_single_inventory', [['agent','situation_claim','fresh'],['fresh','situation_turn','t']],
    plain_count,
    [['set_attr','fresh','independent_count',1],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('fresh','subject_key')),'text':T(StringConcat('I recorded that ',
            A('fresh','subject_display'),' ',A('fresh','predicate_display'),' ',A('fresh','object_display'),'.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
def same_inventory_group(peer):
    return And(Eq(A(peer,'independent_count'),1),Eq(A(peer,'revision_status'),'current'),
        *[Eq(A(peer,k),A('fresh',k)) for k in ('session_id','source_key','predicate_key','object_head')])

rules.append(rule('sc_group_independent_counts',
    [['agent','situation_claim','fresh'],['fresh','situation_turn','t'],['agent','situation_claim','prior']],
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','inventory_note'),1)),Eq(A('fresh','independent_count'),1),
        same_inventory_group('prior'),Lt(A('prior','turn_sequence'),A('fresh','turn_sequence')),
        Not(Eq(A('prior','subject_key'),A('fresh','subject_key'))),
        Eq(Count(Filter(Neighbours('agent','situation_claim'),'peer',same_inventory_group('peer'))),2)),
    [['add_edge','t','comparison_member','prior'],['add_edge','t','comparison_member','fresh'],
     ['set_attr','prior','note_origin',T(A('t','message_id'))],['set_attr','prior','note_order',0],
     ['set_attr','t','inventory_note',1],['set_attr','t','independent_group',1],
     ['set_attr','t','note_focus_seq',T(A('t','turn_sequence'))],['set_attr','t','note_predicate',T(A('fresh','predicate_key'))]]))
rules.append(rule('sc_expand_independent_group',
    [['agent','situation_turn','scope'],['scope','comparison_member','prior'],['agent','situation_claim','fresh']],
    And(Eq(A('scope','independent_group'),1),Eq(A('prior','revision_status'),'current'),
        Eq(A('fresh','independent_count'),1),Gt(A('fresh','turn_sequence'),A('scope','turn_sequence')),
        null_or_empty('note_origin','fresh'),Eq(A('fresh','revision_status'),'current'),
        Eq(Count(Neighbours('fresh','situation_supersedes')),0),same_inventory_group('prior'),
        Eq(V('prior'),Pick(Filter(Neighbours('scope','comparison_member'),'current',
            Eq(A('current','revision_status'),'current'))))),
    [['add_edge','scope','comparison_member','fresh'],['set_attr','fresh','note_origin',T(A('scope','message_id'))],
     ['set_attr','fresh','note_order',T(A('fresh','turn_sequence'))],
     ['set_attr','scope','note_focus_seq',T(A('fresh','turn_sequence'))]]))

rules.append(rule('sc_ask_unbound_schedule_topic',
    [['agent','situation_turn','t'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),schedule_it('d'),Not(quoted_turn('t')),Not(Eq(A('t','is_question'),1)),
        Eq(A('d','polarity'),'affirmed'),Not(Eq(A('d','report_negated'),1)),null_or_empty('condition_phrase','d'),
        Eq(Count(Neighbours('t','situation_turn_draft')),1),Eq(Count(Neighbours('t','situation_fragment')),0),
        Not(Exists(Neighbours('d','situation_owner_reference'),'ref',And(
            Eq(A('ref','role'),'report_source'),null_or_empty('resolution_status','ref'),
            Not(Eq(A('t','checked_schedule_topic'),1)))))),
    [['add_node','frag','SituationResponseDraft',{
        'action':'clarify','fragment_order':1,'focus_entity_key':'',
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'text':T(IfThenElse(nonempty('source_key','d'),L('Which event do you mean?'),
            L('Which speaker and event do you mean?')))}],['add_edge','t','situation_fragment','frag'],
     ['set_attr','d','schedule_offer','pending']]))
rules.append(rule('sc_check_schedule_topic', [['agent','situation_turn','t'],['t','situation_turn_draft','d']],
    And(Eq(A('t','is_latest'),1),schedule_it('d'),Not(Eq(A('t','checked_schedule_topic'),1))),
    [['set_attr','t','checked_schedule_topic',1]]))
selection_shape = And(Not(quoted_turn('t')), Or(Eq(Count(selection_words), 1),
                     And(Eq(Count(selection_words), 3), clarification_object("tok"))))
# A later offer displaces the earlier one even after it is resolved. Otherwise
# the next fixpoint pass reuses the same reply for the older pending question.
def no_newer_overlap(owner):
    # The offer, not its mutable pending flag, displaces the previous
    # clarification. A routine total with no question is just an aside.
    return And(Not(Exists(Neighbours('agent','situation_draft'),'review',And(
        Eq(A('review','session_id'),A(owner,'session_id')),Gt(A('review','turn_sequence'),A(owner,'turn_sequence')),
        nonempty('report_review','review')))),Not(Exists(Neighbours('agent','situation_turn'),'request',And(
        Eq(A('request','session_id'),A(owner,'session_id')),
        Gt(A('request','turn_sequence'),A(owner,'turn_sequence')),Eq(A('request','count_requested'),1)))),
        Not(Exists(Neighbours('agent','situation_query'),'overlap',And(
        Eq(A('overlap','session_id'),A(owner,'session_id')),
        Gt(A('overlap','turn_sequence'),A(owner,'turn_sequence')),
        Eq(A('overlap','overlap_offered'),1)))))

def latest_offer():
    return And(Eq(A("cl", "clarify_fragment_emitted"), 1),
        no_newer_overlap('cl'),
        Not(Exists(Neighbours('agent','situation_draft'),'offer',And(
            Or(nonempty('item_offer','offer'),nonempty('count_review','offer'),nonempty('schedule_offer','offer')),Eq(A('offer','session_id'),A('cl','session_id')),
            Gt(A('offer','turn_sequence'),A('cl','turn_sequence'))))),
        Not(Exists(Neighbours("agent", "situation_clarification"), "later", And(
            Eq(A("later", "session_id"), A("cl", "session_id")),
            Eq(A("later", "clarify_fragment_emitted"), 1),
            Gt(A("later", "turn_sequence"), A("cl", "turn_sequence"))))))


# Only a standalone dismissal closes the offer. A quoted dismissal or an
# intervening report does not cancel the interlocutor's question.
selection_text = Join(' ', MapList(SortBy(selection_words, 'w', A('w', 'global_order')),
                                'w', A('w', 'lower')))
dismiss_offer = Or(*[Eq(selection_text, phrase) for phrase in
                     ('never mind', 'nevermind', 'skip that question', 'cancel that question')])
# Complete the original report only after the user names its missing roles.
# The answer turn is additional evidence, not a second reported event.
schedule_join = [['agent','situation_turn','t'],['agent','situation_draft','d']]
schedule_open = And(Eq(A('t','is_latest'),1),Eq(A('d','schedule_offer'),'pending'),
    Eq(A('d','session_id'),A('t','session_id')),Lt(A('d','turn_sequence'),A('t','turn_sequence')),
    Not(Eq(A('t','is_question'),1)),Not(quoted_turn('t')),no_newer_overlap('d'),
    Eq(Count(Neighbours('t','situation_fragment')),0),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence')),
        Or(nonempty('schedule_offer','later'),nonempty('item_offer','later'),nonempty('count_review','later'))))),
    Not(Exists(Neighbours('agent','situation_clarification'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence'))))))
available_accounts = Filter(Neighbours('agent','situation_claim'),'account',And(
    Eq(A('account','session_id'),A('d','session_id')),Eq(A('account','source_kind'),'person'),
    Eq(A('account','revision_status'),'current'),Eq(A('account','predicate_key'),'be'),
    Eq(A('account','polarity'),'affirmed'),Lt(A('account','turn_sequence'),A('d','turn_sequence')),
    nonempty('subject_key','account'),Or(nonempty('time_value','account'),nonempty('place_value','account')),
    Or(null_or_empty('source_key','d'),Eq(A('d','source_key'),A('account','source_key')))))
schedule_accounts = Filter(available_accounts,'account',And(
    Or(null_or_empty('selected_source','d'),Eq(A('d','selected_source'),A('account','source_key'))),
    Or(null_or_empty('selected_event','d'),Eq(A('d','selected_event'),A('account','subject_key')))))
# Narrow by either role in either order. Several claims about the same
# speaker/event count as one interpretation, not competing alternatives.
schedule_choices = Filter(schedule_accounts,'account',Or(
    Eq(selection_text,A('account','source_key')),
    *[Eq(selection_text,StringConcat(prefix,article,A('account','subject_key')))
      for prefix in (L(''),StringConcat(A('account','source_key'),' ')) for article in ('','the ')]))
def schedule_varies(field):
    return Exists(schedule_choices,'different',Not(Eq(A('different',field),A('basis',field))))
schedule_held = Filter(Neighbours('agent','situation_claim'),'held',And(
    Eq(A('held','session_id'),A('d','session_id')),Eq(A('held','revision_status'),'current'),
    Eq(A('held','source_key'),A('basis','source_key')),Eq(A('held','subject_key'),A('basis','subject_key')),
    Eq(A('held','predicate_key'),'be'),null_or_empty('report_modal','held'),Eq(Count(schedule_modal('d')),0),
    Or(*[And(nonempty(k,'held'),nonempty(k,'d'))
        for k in ('time_value','place_value')])))
schedule_occupied = Gt(Count(schedule_held),0)
schedule_repeat = And(schedule_occupied,Not(Exists(schedule_held,'record',Or(
    Not(Eq(A('record','polarity'),'affirmed')),nonempty('condition_phrase','record'),
    *[And(nonempty(k,'d'),Not(Eq(A('record',k),A('d',k)))) for k in ('time_value','place_value')]))))
def schedule_reply(text, action='answer'):
    return [['add_node','frag','SituationResponseDraft',{
        'action':action,'fragment_order':1,'focus_entity_key':'',
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),'text':T(text)}],
        ['add_edge','t','situation_fragment','frag']]

history_join = [['agent','situation_turn','t'],['agent','situation_query','q']]
# A resolved aside about another topic does not answer the outstanding
# question. A newer choice, even a since-resolved one, takes precedence.
history_displaced = Or(Eq(A('newer','topic_key'),A('q','topic_key')),
    nonempty('history_offer','newer'),Eq(A('newer','clarification_pending'),1),
    Exists(Neighbours('newer','situation_query_fragment'),'prompt',Eq(A('prompt','action'),'clarify')))
history_prompt_turn = IfThenElse(nonempty('history_switch_sequence','q'),
    A('q','history_switch_sequence'),A('q','turn_sequence'))
history_open = And(Eq(A('q','history_offer'),'pending'),Eq(A('t','is_latest'),1),
    Eq(A('q','session_id'),A('t','session_id')),Lt(A('q','turn_sequence'),A('t','turn_sequence')),
    Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),Eq(Count(Neighbours('t','situation_fragment')),0),
    Not(Exists(Neighbours('agent','situation_query'),'newer',And(
        Eq(A('newer','session_id'),A('t','session_id')),Gt(A('newer','turn_sequence'),history_prompt_turn),
        history_displaced))),
    Not(Exists(Neighbours('agent','situation_clarification'),'offer',And(
        Eq(A('offer','session_id'),A('t','session_id')),Gt(A('offer','turn_sequence'),history_prompt_turn)))),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('t','session_id')),Gt(A('later','turn_sequence'),history_prompt_turn),
        Or(nonempty('report_review','later'),nonempty('item_offer','later'),nonempty('schedule_offer','later'),
           nonempty('count_review','later'),asserted_transfer('later'))))))
def offered_history_versions():
    return IfThenElse(nonempty('history_offer_day','q'),
        history_versions(switch_source=True,day=A('q','history_offer_day')),history_versions(switch_source=True))

history_options = Filter(offered_history_versions(),'option',
    Exists(A('q','history_ids'),'id',Eq(V('id'),A('option','evidence_id'))))
history_speaker = Pick(Filter(selection_words,'word',And(Eq(A('word','pos'),'PROPN'),
    Not(Eq(A('word','lexname'),'noun.time')))))
history_day = Pick(Filter(selection_words,'word',Eq(A('word','lexname'),'noun.time')))
history_pair = And(nonempty('lower',history_speaker),nonempty('lower',history_day),
    Or(Eq(selection_text,StringConcat(A(history_speaker,'lower'),' on ',A(history_day,'lower'))),
       Eq(selection_text,StringConcat('on ',A(history_day,'lower'),' ',A(history_speaker,'lower')))))
history_choice = Filter(history_options,'option',IfThenElse(history_pair,
    And(Eq(A(history_speaker,'lower'),A('option','source_key')),Eq(A(history_day,'lower'),A('option','time_value'))),
    Or(Eq(selection_text,A('option','source_key')),And(nonempty('time_value','option'),
        Or(Eq(selection_text,A('option','time_value')),Eq(selection_text,{'type':'CaseFold','text':A('option','time_phrase')}))))))
history_label = Pick(Filter(selection_words,'word',Eq(A('word','pos'),'PROPN')))
history_attempt = Or(history_pair,Eq(selection_text,A(history_label,'lower')),
    And(Eq(A(history_label,'lexname'),'noun.time'),Eq(selection_text,StringConcat('on ',A(history_label,'lower')))))
def history_prompt(options):
    return IfThenElse(Exists(options,'other',Not(Eq(A('other','source_key'),A(Pick(options),'source_key')))),
        L('Which speaker do you mean?'),IfThenElse(Exists(options,'other',
            Not(Eq(A('other','time_value'),A(Pick(options),'time_value')))),
            L('Which date do you mean?'),L('Please restate the question with more detail.')))

rules.append(rule('sc_retry_transfer_history',history_join,
    And(history_open,history_attempt,Not(dismiss_offer),Eq(Count(history_choice),0)),
    schedule_reply(StringConcat('That doesn’t match the reports under discussion. ',history_prompt(history_options)),'clarify')))
rules.append(rule('sc_narrow_transfer_history',history_join,
    And(history_open,Gt(Count(history_choice),1)),
    [['set_attr','q','history_ids',T(MapList(history_choice,'matched',A('matched','evidence_id')))]]+
    schedule_reply(StringConcat('More than one report matches. ',history_prompt(history_choice)),'clarify')))
selected_prior = predecessors('chosen')
rules.append(rule('sc_cite_history_predecessor',
    [['agent','situation_turn','t'],['t','history_question','q'],
     ['t','selected_history_version','chosen'],['chosen','situation_supersedes','prior']],
    And(Eq(A('t','is_latest'),1),Eq(Count(selected_prior),1),Eq(V('prior'),Pick(selected_prior)),
        Eq(Count(Neighbours('t','history_predecessor')),0)),
    [['add_edge','t','history_predecessor','prior']]))
history_answer = [['add_edge','t','selected_history_version','chosen'],
     ['add_edge','t','history_question','q']]+schedule_reply(IfThenElse(Eq(Count(selected_prior),1),
        earlier_transfer_text(Pick(selected_prior)),StringConcat('I have no earlier matching report for ',
        A('q','topic_display'),' before ',A(Pick(before_people),'surface'),' in ',A('chosen','source_display'),"'s account.")))
rules.append(rule('sc_select_transfer_history',history_join+[['agent','situation_claim','chosen']],
    And(history_open,Eq(Count(history_choice),1),Eq(V('chosen'),Pick(history_choice))),
    [['set_attr','q','history_offer','resolved']]+history_answer))
# Switch reporter within the selected historical question, retaining any
# narrowing that preceded the selection. Never infer a second transfer.
history_switch_pool = IfThenElse(nonempty('history_switch_sequence','q'),
    Filter(offered_history_versions(),'version',Exists(A('q','history_switch_ids'),'id',
        Eq(V('id'),A('version','evidence_id')))),
    IfThenElse(Eq(A('q','history_offer'),'closed'),history_versions(switch_source=True),history_options))
def requested_reporter(node):
    return Or(*[Eq(selection_text,StringConcat(prefix,A(node,'source_key'))) for prefix in ('and ','what about ')])

# Keep a substituted day on the follow-up turn, never rewrite the original
# question. A miss still establishes the reporter for the next date.
switch_day = And(Eq(A(history_day,'tag'),'NNP'),Or(*[
    Eq(selection_text,StringConcat(prefix,A(history_day,'lower')))
    for prefix in ('and on ','what about on ','and ','what about ')]))
last_version = Pick(Neighbours('last','selected_history_version'))
last_reporter = IfThenElse(nonempty('history_reporter','last'),A('last','history_reporter'),A(last_version,'source_key'))
active_day = IfThenElse(switch_day,A(history_day,'lower'),A('last','history_day'))
active_pool = IfThenElse(Or(switch_day,nonempty('history_day','last')),
    history_versions(switch_source=True,day=active_day),history_switch_pool)
history_switch = Filter(active_pool,'option',IfThenElse(switch_day,
    Eq(A('option','source_key'),last_reporter),requested_reporter('option')))
remember_day = [['set_attr','t','history_day',T(active_day)],
    ['set_attr','t','history_day_display',T(IfThenElse(switch_day,A(history_day,'surface'),A('last','history_day_display')))]]
history_switch_join = history_join+[['last','history_question','q'],['t','situation_turn_query','follow']]
switch_open = And(Eq(A('t','is_latest'),1),Eq(A('t','is_question'),1),Eq(Count(quote_marks),0),
        Or(Eq(A('q','history_offer'),'resolved'),Eq(A('q','history_offer'),'closed')),
        Eq(A('t','session_id'),A('q','session_id')),
        Lt(A('last','turn_sequence'),A('t','turn_sequence')),
        # A clarification and its later selection both link the history
        # question. Only the latest linked turn supplies the active scope.
        Not(Exists(Neighbours('agent','situation_turn'),'linked',And(
            Eq(A('linked','session_id'),A('q','session_id')),
            Gt(A('linked','turn_sequence'),A('last','turn_sequence')),
            Lt(A('linked','turn_sequence'),A('t','turn_sequence')),
            Exists(Neighbours('linked','history_question'),'origin',Eq(V('origin'),V('q')))))),
        Not(Exists(Neighbours('agent','situation_query'),'other',And(
            Eq(A('other','session_id'),A('t','session_id')),Gt(A('other','turn_sequence'),A('last','turn_sequence')),
            Lt(A('other','turn_sequence'),A('t','turn_sequence')),
            Not(Exists(Neighbours('agent','situation_turn'),'explanation',And(
                Eq(A('explanation','message_id'),A('other','message_id')),
                Exists(Neighbours('explanation','explains_history'),'basis',Eq(V('basis'),V('last'))))))))),
        Eq(Count(Neighbours('t','situation_fragment')),0))
rules.insert(history_switch_position,rule('sc_switch_history_reporter',
    history_switch_join+[['agent','situation_claim','chosen']],
    And(switch_open,Eq(Count(history_switch),1),Eq(V('chosen'),Pick(history_switch))),remember_day+history_answer))
# Preserve the original switching scope separately from the narrower set
# offered for this speaker. A date reply must select only from that set.
rules.insert(history_switch_position+1,rule('sc_clarify_history_reporter',history_switch_join,
    And(switch_open,Gt(Count(history_switch),1)),
    [['set_attr','q','history_switch_ids',T(MapList(active_pool,'entry',A('entry','evidence_id')))],
     ['set_attr','q','history_ids',T(MapList(history_switch,'entry',A('entry','evidence_id')))],
     ['set_attr','q','history_offer_day',T(active_day)],
     ['set_attr','q','history_switch_sequence',T(A('t','turn_sequence'))],
     ['set_attr','q','history_offer','pending'],['add_edge','t','history_question','q']]+
    schedule_reply(StringConcat('More than one report matches. ',history_prompt(history_switch)),'clarify')))
# A known reporter can have a report outside the requested date. Do not
# let current-account lookup silently drop the historical constraints.
known_reporter = Pick(Filter(Neighbours('agent','situation_claim'),'speaker',And(
    Eq(A('speaker','session_id'),A('q','session_id')),Eq(A('speaker','source_kind'),'person'),
    Lt(A('speaker','turn_sequence'),A('q','turn_sequence')),IfThenElse(switch_day,
        Eq(A('speaker','source_key'),last_reporter),requested_reporter('speaker')))))
requested_phrase = IfThenElse(switch_day,StringConcat(' on ',A(history_day,'surface')),
    IfThenElse(nonempty('history_day','last'),StringConcat(' on ',A('last','history_day_display')),
        _optional_suffix('q','time_phrase')))
rules.insert(history_switch_position+1,rule('sc_missing_history_reporter',history_switch_join,
    And(switch_open,Eq(Count(history_switch),0),nonempty('source_display',known_reporter)),
    remember_day+[['add_edge','t','history_question','q'],['set_attr','t','history_reporter',T(A(known_reporter,'source_key'))],
        ['set_attr','t','history_reporter_display',T(A(known_reporter,'source_display'))],
        ['set_attr','t','history_requested_day',T(IfThenElse(Or(switch_day,nonempty('history_day','last')),active_day,A('q','time_value')))],
        ['set_attr','t','history_requested_phrase',T(requested_phrase)]]+schedule_reply(StringConcat(
        'I have no matching report from ',A(known_reporter,'source_display'),' for ',A('q','topic_display'),
        requested_phrase,' before ',A(Pick(before_people),'surface'),'.'),'unknown')))
other_dates = Filter(history_versions(switch_source=True,ignore_day=True),'candidate',And(
    Eq(A('candidate','source_key'),A('t','history_reporter')),nonempty('time_value','candidate'),
    Not(Eq(A('candidate','time_value'),A('t','history_requested_day')))))
rules.append(rule('sc_retain_history_dates',history_join+[['t','history_question','q']],
    And(Eq(A('t','is_latest'),1),nonempty('history_requested_day','t'),nonempty('history_reporter','t'),
        Not(Eq(A('t','history_dates_checked'),1))),
    [['set_attr','t','history_date_ids',T(MapList(other_dates,'alternative',A('alternative','evidence_id')))],
     ['set_attr','t','history_dates_checked',1]]))
# Enumerate alternatives from the original lookup, not all dates ever
# mentioned by that speaker. One label per day, in first-report order.
listed_options = Filter(Neighbours('agent','situation_claim'),'report',And(
    Eq(A('report','session_id'),A('last','session_id')),
    Exists(A('last','history_date_ids'),'id',Eq(V('id'),A('report','evidence_id')))))
listed_days = SortBy(Filter(listed_options,'day',Not(Exists(listed_options,'earlier',And(
    Eq(A('earlier','time_value'),A('day','time_value')),claim_precedes('earlier','day'))))),
    'day',A('day','turn_sequence'))
rules.insert(history_switch_position,rule('sc_list_history_dates',history_switch_join,
    And(switch_open,Eq(A('last','history_dates_checked'),1),
        Or(*[Eq(selection_text,StringConcat(prefix,A('last','history_reporter'),' mention'))
             for prefix in ('which days did ','what days did ','which dates did ','what dates did ')])),
    [['add_edge','t','explains_history','last'],
     ['set_attr','t','listed_history_ids',T(MapList(listed_days,'shown',A('shown','evidence_id')))]]+
    schedule_reply(IfThenElse(Gt(Count(listed_days),0),StringConcat(
        A('last','history_reporter_display'),' mentioned ',A(Pick(before_people),'surface'),' and ',
        A('q','topic_display'),' ',Join(' and ',MapList(listed_days,'item',A('item','time_phrase'))),'.'),
        StringConcat('I have no matching dates from ',A('last','history_reporter_display'),' for ',A('q','topic_display'),'.')))))
rules.append(rule('sc_cite_history_other_day',history_join+[['t','history_question','q'],['agent','situation_claim','basis']],
    And(Eq(A('t','is_latest'),1),nonempty('history_requested_day','t'),nonempty('history_reporter','t'),
        Eq(Count(Neighbours('t','history_other_day')),0),Eq(Count(other_dates),1),Eq(V('basis'),Pick(other_dates))),
    [['add_edge','t','history_other_day','basis']]))
rules.append(rule('sc_cancel_transfer_history',history_join,And(history_open,dismiss_offer),
    [['set_attr','q','history_offer','dismissed']]+schedule_reply(L('I’ll leave the earlier report unspecified.'))))

for field,other,slot,question in (
    ('source_key','subject_key','selected_source',StringConcat('Which event did ',A('basis','source_display'),' mean?')),
    ('subject_key','source_key','selected_event',StringConcat('Who was talking about ',A('basis','subject_display'),'?')),
):
    rules.append(rule('sc_narrow_schedule_'+slot,schedule_join+[['agent','situation_claim','basis']],
        And(schedule_open,Eq(V('basis'),Pick(schedule_choices)),Not(schedule_varies(field)),schedule_varies(other)),
        [['set_attr','d',slot,T(A('basis',field))],['add_edge','d','schedule_narrowed_by','t'],
         ['add_node','frag','SituationResponseDraft',{
            'action':'clarify','fragment_order':1,'focus_entity_key':T(A('basis',field)),
            'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),'text':T(question)}],
         ['add_edge','t','situation_fragment','frag']]))
rules.append(rule('sc_cancel_schedule_offer',schedule_join,And(schedule_open,dismiss_offer),
    [['set_attr','d','schedule_offer','cancelled']]+schedule_reply(L("I'll leave that report unassigned."))))
# A repair of a partial selection changes that role only. Keep waiting for
# the other role, even if the replacement has just one recorded account.
for field,slot,display,prompt in (
    ('source_key','selected_source','source_display','Which event did you mean?'),
    ('subject_key','selected_event','subject_display','Which speaker did you mean?'),
):
    prefixes = ('actually ','i meant ','no ') + (('actually the ','i meant the ','no the ') if field=='subject_key' else ())
    replacements = Filter(available_accounts,'account',Or(*[
        Eq(selection_text,StringConcat(prefix,A('account',field)))
        for prefix in prefixes]))
    repair_fragment = And(nonempty(slot,'d'),Eq(Count(quote_marks),0),
        Or(*[Eq(StringIndexOf(selection_text,L(prefix)),0) for prefix in prefixes]),
        Not(Exists(selection_words,'verb',And(Or(Eq(A('verb','pos'),'VERB'),Eq(A('verb','pos'),'AUX')),
            Not(Eq(A('verb','lower'),'meant'))))))
    rules.append(rule('sc_repair_schedule_'+slot,schedule_join+[['agent','situation_claim','replacement']],
        And(schedule_open,repair_fragment,Eq(V('replacement'),Pick(replacements)),
            Not(Exists(replacements,'other',Not(Eq(A('other',field),A('replacement',field)))))),
        [['set_attr','d',slot,T(A('replacement',field))],['add_edge','d','schedule_repaired_by','t'],
         ['add_node','frag','SituationResponseDraft',{
            'action':'clarify','fragment_order':1,'focus_entity_key':T(A('replacement',field)),
            'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
            'text':T(StringConcat('I’ll use ',A('replacement',display),'. ',prompt))}],
         ['add_edge','t','situation_fragment','frag']]))
    rules.append(rule('sc_unmatched_schedule_repair_'+slot,schedule_join,
        And(schedule_open,repair_fragment,Eq(Count(replacements),0)),
        [['set_attr','d','schedule_offer','withdrawn'],['add_edge','d','schedule_withdrawn_by','t'],
         ['add_node','frag','SituationResponseDraft',{
            'action':'clarify','fragment_order':1,'focus_entity_key':'',
            'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
            'text':'I can’t match that change to an existing report. Please repeat the report with the speaker and event named.'}],
         ['add_edge','t','situation_fragment','frag']]))
schedule_named = And(schedule_open,Eq(V('basis'),Pick(schedule_choices)),
    Not(schedule_varies('source_key')),Not(schedule_varies('subject_key')),
    Eq(A('d','polarity'),'affirmed'),Not(Eq(A('d','report_negated'),1)),null_or_empty('condition_phrase','d'))
rules.append(rule('sc_bind_schedule_offer',schedule_join+[['agent','situation_claim','basis']],
    And(schedule_named,Not(schedule_occupied)),
    [['set_attr','d','schedule_offer','resolved'],['add_edge','d','schedule_selected_by','t'],
     *[['set_attr','d',k,T(A('basis',k))] for k in ('subject_key','subject_head','subject_display',
        'source_key','source_display','source_kind')]]))
rules.append(rule('sc_confirm_schedule_selection',schedule_join+[['d','schedule_selected_by','t'],['d','materialized_claim','c']],
    And(Eq(A('t','is_latest'),1),Eq(Count(Neighbours('t','situation_fragment')),0)),schedule_reply(claim_text(V('c')))))
rules.append(rule('sc_confirm_repeated_schedule',schedule_join+[['agent','situation_claim','basis']],
    And(schedule_named,schedule_repeat),
    [['set_attr','d','schedule_offer','confirmed'],['add_edge','d','schedule_selected_by','t'],
     ['set_attr','d','confirmed_evidence_id',T(A(Pick(schedule_held),'evidence_id'))]]+
    schedule_reply(claim_text(Pick(schedule_held)))))
rules.append(rule('sc_conflicting_schedule_selection',schedule_join+[['agent','situation_claim','basis']],
    And(schedule_named,schedule_occupied,Not(schedule_repeat)),[['set_attr','d','schedule_offer','conflict']]+schedule_reply(
        StringConcat('I already have that detail for ',A('basis','subject_display'),' from ',A('basis','source_display'),
            '. Please state the correction explicitly.'))))
# Explicit replacement must identify the recorded value, not the proposed
# one. A later edit cannot re-arm a stale draft even if its text matches.
reviewed_report = Pick(held_reports)
recorded_value = IfThenElse(nonempty('time_value','d'),A(reviewed_report,'time_value'),A(reviewed_report,'place_value'))
report_context = And(Eq(A('t','is_latest'),1),
    Eq(A('d','session_id'),A('t','session_id')),Lt(A('d','turn_sequence'),A('t','turn_sequence')),
    Not(Eq(A('t','is_question'),1)),no_newer_overlap('d'),
    Eq(Count(Neighbours('t','situation_fragment')),0),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence')),
        Or(nonempty('item_offer','later'),nonempty('schedule_offer','later'),nonempty('count_review','later'),
           And(Eq(A('later','source_key'),A('d','source_key')),Eq(A('later','subject_key'),A('d','subject_key')),
               same_report_slot('later','d')))))),
    Not(Exists(Neighbours('agent','situation_clarification'),'offer',And(
        Eq(A('offer','session_id'),A('d','session_id')),Gt(A('offer','turn_sequence'),A('d','turn_sequence'))))))
# Reuse date and learned-position selection for transfer reports. Only
# the exact offered evidence may be selected, including after restart.
report_targets = IfThenElse(Eq(A('d','transfer_disputed'),1),edit_targets,report_targets)
offered_report_ids = MapList(report_targets,'offered',A('offered','evidence_id'))
report_context = And(report_context,Or(Not(Eq(A('d','transfer_disputed'),1)),And(
    Eq(offered_report_ids,A('d','offered_reports')),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence')),
        Or(nonempty('report_review','later'),And(Eq(A('later','source_key'),A('d','source_key')),
            Eq(loan_item('later','key'),loan_item('d','key'))))))))))
rephrase_context = report_context
quoted_report_context = And(report_context,Eq(A('d','report_review'),'pending'))
report_context = And(quoted_report_context,Eq(Count(quote_marks),0))
recipient_basis_current = And(Eq(A('d','transfer_disputed'),1),repairable_recipient,
    nonempty('review_evidence','d'),Eq(A('d','review_evidence'),A(repair_basis,'evidence_id')))
recipient_open = And(report_context,recipient_basis_current)
# A displaced name is still intelligible, but no longer authorizes an edit.
# Select only the latest matching offer; a newer proposal for the same
# borrower must not also trigger the older offer's closed response.
def names_recipient_offer(draft):
    return And(Eq(A(draft,'session_id'),A('t','session_id')),
        Lt(A(draft,'turn_sequence'),A('t','turn_sequence')),nonempty('repair_recipient',draft),
        Eq(selection_text,StringConcat('replace ',A(draft,'repair_recipient'))))

rules.append(rule('sc_displaced_recipient_repair',schedule_join,
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),
        Eq(Count(Neighbours('t','situation_fragment')),0),names_recipient_offer('d'),Not(recipient_open),
        Not(Exists(Neighbours('d','report_confirmed_by'),'confirmation',Eq(V('confirmation'),V('t')))),
        Not(Exists(Neighbours('agent','situation_draft'),'later',And(names_recipient_offer('later'),
            Gt(A('later','turn_sequence'),A('d','turn_sequence')))))),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':'clarify','fragment_order':1,
        'focus_entity_key':T(loan_item('d','key')),'message_id':T(A('t','message_id')),
        'session_id':T(A('t','session_id')),'text':T(StringConcat('That correction for ',
            loan_item('d','display'),' is no longer open. Please restate the full correction.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
direct_recipient_reply = Or(Eq(A('t','turn_sequence'),Plus(A('d','turn_sequence'),L(1))),
    Exists(Neighbours('d','recipient_reasked_on'),'retry',And(Eq(A('retry','reply_emitted'),1),
        Eq(A('t','turn_sequence'),Plus(A('retry','turn_sequence'),L(1))))))
quoted_recipient_reply = And(quoted_report_context,recipient_basis_current,Eq(Count(quote_marks),2),
    Eq(Count(Neighbours('t','situation_turn_draft')),0),
    Or(quoted_turn('t'),Exists(selection_words,'verb',And(Eq(A('verb','lemma'),'say'),
        Eq(A('verb','dep'),'ROOT'),Lt(A('verb','global_order'),opening_order)))),
    Not(Exists(selection_words,'tail',Gt(A('tail','global_order'),closing_order))),
    Exists(selection_words,'reply',And(Gt(A('reply','global_order'),opening_order),
        Lt(A('reply','global_order'),closing_order),
        Or(*[Eq(A('reply','lower'),word) for word in ('yes','no','replace','nevermind','cancel')]))))
rules.append(rule('sc_reask_delayed_recipient_reply',schedule_join,
    Or(quoted_recipient_reply,And(recipient_open,Not(direct_recipient_reply),Or(Eq(selection_text,'yes'),Eq(selection_text,'no')))),
    [['add_edge','d','recipient_reasked_on','t'],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':'clarify','fragment_order':1,
        'focus_entity_key':T(loan_item('d','key')),'message_id':T(A('t','message_id')),
        'session_id':T(A('t','session_id')),'text':T(StringConcat(claim_text(repair_basis),' ',recipient_prompt))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
# A third name rejects the pending pair but does not identify which role
# was mistaken. Do not leave the rejected replacement available to “yes”.
repair_name = Pick(Filter(selection_words,'word',And(Eq(A('word','pos'),'PROPN'),
    Eq(A('word','dep'),'dobj'),Eq(A('word','head_lemma'),'mean'))))
rules.append(rule('sc_retract_rephrased_recipient_offer',schedule_join,
    And(recipient_open,nonempty('surface',repair_name),
        Eq(selection_text,StringConcat('no i meant ',A(repair_name,'lower')))),
    [['set_attr','d','report_review','dismissed'],['add_edge','d','dismissed_by_turn','t'],
     ['set_attr','d','rephrased_name',T(A(repair_name,'lower'))],
     ['set_attr','d','rephrase_sequence',T(A('t','turn_sequence'))],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','action':'clarify','fragment_order':1,
        'focus_entity_key':T(loan_item('d','key')),'message_id':T(A('t','message_id')),
        'session_id':T(A('t','session_id')),'text':T(StringConcat('I’ll keep the original report. Is ',
            A(repair_name,'surface'),' the old name or the new one? Please restate the correction with both names.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rephrase_reply = And(rephrase_context,follows_name_repair('d','t'),
    null_or_empty('rephrase_closed_on','d'),Eq(A('d','report_review'),'dismissed'),
    recipient_basis_current,Eq(Count(quote_marks),0))
rules.append(rule('sc_cancel_name_restatement',schedule_join,And(rephrase_reply,dismiss_offer),
    [['set_attr','d','rephrase_closed_on',T(A('t','turn_sequence'))]]+
    schedule_reply(StringConcat('I’ll keep the original report. ',claim_text(repair_basis)))))
new_person = Pick(Filter(selection_words,'name',Eq(A('name','lower'),A('d','rephrased_name'))))
rules.append(rule('sc_closed_name_restatement',schedule_join,
    And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),
        Eq(Count(Neighbours('t','situation_fragment')),0),Not(rephrase_reply),
        Not(Exists(Neighbours('d','report_confirmed_by'),'confirmation',Eq(V('confirmation'),V('t')))),
        Eq(V('d'),Argmin(matching_repairs,'candidate',Minus(L(0),A('candidate','rephrase_sequence'))))),
    schedule_reply(StringConcat('That correction for ',loan_item('d','display'),
        ' is no longer open. Please restate the full correction.'))))
rules.append(rule('sc_bind_rephrased_recipient',schedule_join,
    And(rephrase_reply,nonempty('surface',new_person),Not(Eq(A('d','repair_recipient'),A('d','rephrased_name'))),
        replacement_order(selection_text,A('d','repair_recipient'),A('d','rephrased_name'))),
    [['set_attr','d','confirmed_recipient',T(A(new_person,'surface'))],
     ['set_attr','d','rephrase_closed_on',T(A('t','turn_sequence'))],
     ['set_attr','d','revision_target_id',T(A('d','review_evidence'))],
     ['set_attr','d','report_review','confirmed'],['add_edge','d','report_confirmed_by','t']]))
rules.append(rule('sc_refuse_reversed_recipient',schedule_join,
    And(rephrase_reply,replacement_order(selection_text,A('d','rephrased_name'),A('d','repair_recipient'))),
    schedule_reply(StringConcat('I can’t match that replacement. ',claim_text(repair_basis)))))
rules.append(rule('sc_confirm_recipient_repair',schedule_join,
    And(recipient_open,Or(Eq(selection_text,StringConcat('replace ',recipient_key(repair_basis))),
        And(direct_recipient_reply,Eq(selection_text,'yes')))),
    [['set_attr','d','contrast_value',T(recipient_key(repair_basis))],
     ['set_attr','d','revision_target_id',T(A('d','review_evidence'))],
     ['set_attr','d','report_review','confirmed'],['add_edge','d','report_confirmed_by','t']]))
rules.append(rule('sc_cancel_recipient_repair',schedule_join,
    And(recipient_open,Or(dismiss_offer,And(direct_recipient_reply,Eq(selection_text,'no')))),
    [['set_attr','d','report_review','dismissed'],['add_edge','d','dismissed_by_turn','t']]+
    schedule_reply(StringConcat('I’ll keep the original report. ',claim_text(repair_basis)))))
report_open = And(report_context,Not(Eq(A('d','transfer_disputed'),1)),Eq(Count(held_reports),1),nonempty('review_evidence','d'),
    Eq(A(reviewed_report,'evidence_id'),A('d','review_evidence')))
discriminator = IfThenElse(nonempty('time_value','d'),A('target','place_value'),A('target','time_value'))
discriminator_phrase = IfThenElse(nonempty('time_value','d'),A('target','place_phrase'),A('target','time_phrase'))
selected_reports = Filter(report_targets,'target',And(Not(Eq(discriminator,L(''))),
    Or(Eq(selection_text,discriminator),Eq(selection_text,StringConcat('the ',discriminator)),
       Eq(selection_text,{'type':'CaseFold','text':discriminator_phrase}))))
rules.append(rule('sc_select_report_replacement',schedule_join,
    And(report_context,Gt(Count(report_targets),1),Eq(Count(selected_reports),1)),
    [['set_attr','d','revision_target_id',T(A(Pick(selected_reports),'evidence_id'))],
     ['set_attr','d','report_review','confirmed'],['add_edge','d','report_confirmed_by','t']]))
report_retry = [['add_node','frag','SituationResponseDraft',{
    'action':'clarify','fragment_order':1,'focus_entity_key':T(A('d','subject_key')),
    'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
    'text':T(StringConcat('Which report do you mean? ',Join(' ',MapList(report_targets,'old',claim_text(V('old'))))))}],
    ['add_edge','t','situation_fragment','frag']]
report_pp = And(Or(*[Eq(StringIndexOf(selection_text,L(prefix)),0) for prefix in ('on ','in ','at ','inside ','outside ')]),
    Not(Exists(selection_words,'word',Or(Eq(A('word','pos'),'VERB'),Eq(A('word','pos'),'AUX')))))
rules.append(rule('sc_retry_unmatched_report_detail',schedule_join,
    And(report_context,Gt(Count(report_targets),1),report_pp,Eq(Count(selected_reports),0)),report_retry))
rules.append(rule('sc_cancel_ambiguous_report',schedule_join,
    And(report_context,Gt(Count(report_targets),1),dismiss_offer),
    [['set_attr','d','report_review','dismissed'],['add_edge','d','dismissed_by_turn','t']]+
    schedule_reply(L('I’ll leave those reports unchanged.'))))
rules.append(rule('sc_accept_report_replacement',schedule_join,
    And(report_open,Or(Eq(selection_text,StringConcat('replace ',recorded_value)),
        Eq(selection_text,StringConcat('replace the ',recorded_value)))),
    [['set_attr','d','report_review','confirmed'],['set_attr','d','contrast_value',T(recorded_value)],
     ['add_edge','d','report_confirmed_by','t']]))
rules.append(rule('sc_release_report_replacement',schedule_join+[['d','report_confirmed_by','t'],['d','materialized_claim','c']],
    And(Eq(A('t','is_latest'),1),Eq(A('c','correction_applied'),1),Eq(Count(Neighbours('t','situation_fragment')),0)),
    schedule_reply(claim_text(V('c')))))
rules.append(rule('sc_cancel_report_replacement',schedule_join,And(report_open,dismiss_offer),
    [['set_attr','d','report_review','dismissed'],['add_edge','d','dismissed_by_turn','t']]+
    schedule_reply(StringConcat('I’ll keep the original report. ',claim_text(reviewed_report)))))
# A short answer to a missing event property is evidence from the current
# speaker. The selected report supplies identity, never attribution.
# Preserve literal evidence on the turn. Render single-word answers with
# a preposition only after matching the requested property below.
bare_day = And(Eq(Count(selection_words),1),Eq(A(Pick(selection_words),'cue_weekday'),1))
bare_place = And(Eq(Count(selection_words),1),Eq(A(Pick(selection_words),'pos'),'PROPN'),
    Eq(A(Pick(selection_words),'lexname'),'noun.location'))
bare_detail = Or(bare_day,bare_place)
detail_token = IfThenElse(bare_detail,Pick(selection_words),
    Argmin(Filter(selection_words,'part',Eq(A('part','dep'),'pobj')),'part',A('part','global_order')))
detail_prep = IfThenElse(bare_detail,IfThenElse(bare_day,L('on'),L('in')),A(detail_token,'place_preposition'))
detail_key = IfThenElse(bare_detail,A(detail_token,'lower'),A(detail_token,'nominal_key'))
detail_phrase = StringConcat(detail_prep,' ',IfThenElse(bare_detail,A(detail_token,'surface'),A(detail_token,'nominal_surface')))
detail_input = IfThenElse(bare_detail,detail_key,{'type':'CaseFold','text':detail_phrase})
# A completed aside may intervene, but it must not itself offer another
# interpretation of the fragment or supply the requested property.
def event_gap_aside(turn):
    drafts = Neighbours(turn,'situation_turn_draft')
    return And(Eq(A(turn,'is_question'),0),Eq(A(turn,'reply_emitted'),1),
        Eq(Count(drafts),1),Exists(drafts,'aside',And(
            nonempty('subject_key','aside'),Not(Eq(A('aside','subject_head'),A('item','subject_head'))),
            Not(pred_match_cc('aside','q')),Eq(Count(Neighbours('aside','materialized_claim')),1),
            Not(Eq(A('aside','is_correction'),1)))),
        Not(Exists(Neighbours(turn,'situation_fragment'),'prompt',Eq(A('prompt','action'),'clarify'))))

event_gap_open = And(Eq(A('q','session_id'),A('t','session_id')),Lt(A('q','turn_sequence'),A('t','turn_sequence')),
    Eq(A('q','unknown_fragment_emitted'),1),
    Not(Exists(Neighbours('agent','situation_turn'),'between',And(
        Eq(A('between','session_id'),A('q','session_id')),Gt(A('between','turn_sequence'),A('q','turn_sequence')),
        Lt(A('between','turn_sequence'),A('t','turn_sequence')),Not(event_gap_aside('between'))))))
for field,focus,match in (
    ('time','time',And(Eq(detail_prep,'on'),Eq(A(detail_token,'lexname'),'noun.time'))),
    ('place','place',And(Or(Eq(detail_prep,'in'),Eq(detail_prep,'at')),Eq(A(detail_token,'lexname'),'noun.location'))),
):
    # A new report of the same action can make a short reply ambiguous.
    # Ask for a full statement instead of silently assigning it to either.
    rules.append(rule('sc_clarify_displaced_event_'+field,
        [['agent','situation_turn','t'],['agent','situation_query','q'],['q','selected_sibling','item']],
        And(Eq(A('t','is_latest'),1),Eq(A('t','interaction_mode'),'turn_compatible'),
            Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),
            Eq(Count(Neighbours('t','situation_turn_draft')),0),Eq(Count(Neighbours('t','situation_fragment')),0),
            Eq(V('q'),previous_query('t')),Eq(A('q','unknown_fragment_emitted'),1),selected_event_gap,
            Eq(A('q','focus_primary'),focus),match,Or(bare_detail,nonempty('nominal_key',detail_token)),
            Eq(selection_text,detail_input),
            Exists(Neighbours('agent','situation_claim'),'later',And(
                Eq(A('later','session_id'),A('q','session_id')),Gt(A('later','turn_sequence'),A('q','turn_sequence')),
                Eq(Plus(A('later','turn_sequence'),L(1)),A('t','turn_sequence')),pred_match_cc('later','q')))),
        schedule_reply(StringConcat('What will ',A('q','predicate_key'),' ',detail_phrase,
            '? Please give the full statement so I can match it to the right report.'),'clarify')))
    detail_join = [['agent','situation_turn','t'],['session','situation_session_turn','t'],
                   ['agent','situation_query','q']]
    detail_context = And(Eq(A('t','is_latest'),1),Eq(A('t','interaction_mode'),'turn_compatible'),
        Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),
        Eq(Count(Neighbours('t','situation_turn_draft')),0),Eq(Count(Neighbours('t','situation_fragment')),0),
        Eq(A('q','focus_primary'),focus),match,Or(bare_detail,nonempty('nominal_key',detail_token)))
    detail_effects = [['add_node','d','SituationClaimDraft',{
            'schema':'situation_claim_draft.v1','clause_index':1,
            'clause_id':T(StringConcat('detail:',{'type':'Str','value':A('t','message_id')})),
            **{key:T(A('t',key)) for key in ('message_id','turn_id','session_id','turn_sequence')},
            **{key:T(A('item',key)) for key in ('subject_key','subject_display','subject_head')},
            'predicate_key':T(A('q','predicate_key')),'predicate_lemma':T(A('q','predicate_key')),
            'predicate_surface':T(A('q','predicate_surface')),'predicate_display':T(StringConcat('will ',A('q','predicate_key'))),
            'source_kind':'speaker','source_key':'speaker','source_display':'the speaker',
            'epistemic_status':'speaker_asserted_not_verified','polarity':'affirmed','state_aspect':'scheduled',
            'value_key':T(detail_key),field+'_phrase':T(detail_phrase),field+'_value':T(detail_key)}],
         ['add_edge','agent','situation_draft','d'],['add_edge','session','situation_session_draft','d'],
         ['add_edge','t','situation_turn_draft','d'],
         ['add_node','subject','SituationRole',{'schema':'situation_role.v1','role':'subject','prep':'',
            'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
            'value':T(A('item','subject_key')),'display':T(A('item','subject_display')),'head':T(A('item','subject_head'))}],
         ['add_edge','d','situation_role','subject'],['add_edge','subject','resolved_from_query','q'],
         ['add_node','detail','SituationRole',{'schema':'situation_role.v1','role':field,'prep':T(detail_prep),
            'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
            'value':T(detail_key),'display':T(detail_phrase),'head':T(A(detail_token,'lemma'))}],
         ['add_edge','d','situation_role','detail']]
    supply_context = And(detail_context,event_gap_open,Eq(selection_text,detail_input))
    supply_effects = detail_effects+[['add_edge','d','answers_event_gap','q']]
    rules.append(rule('sc_supply_missing_event_'+field,detail_join+[['q','selected_sibling','item']],
        And(supply_context,selected_event_gap),supply_effects))
    # The partial account supplies the subject only. Keep its evidence
    # separate and require the future tense used by the fragment renderer.
    rules.append(rule('sc_supply_partial_speaker_'+field,
        detail_join+[['agent','situation_claim','item']],
        And(supply_context,Eq(A('q','speaker_event_query'),1),Not(Eq(A('q','include_prior'),1)),
            Eq(A('item','source_kind'),'speaker'),Eq(Count(partial_reports),1),Eq(V('item'),Pick(partial_reports)),
            Eq(A('item','predicate_display'),StringConcat('will ',A('q','predicate_key')))),
        supply_effects+[['add_edge','d','partial_event_subject_from','item']]))
    # Use either the last lookup's citation or the actual answer supplied
    # since that lookup. Never fabricate a citation on an unanswered query.
    rejected = Argmin(selection_words,'word',Minus(L(0),A('word','global_order')))
    edit_context = And(detail_context,Eq(V('q'),previous_query('t')),
        Eq(A('item','session_id'),A('q','session_id')),pred_match_cc('item','q'),
        Eq(A('item','revision_status'),'current'),nonempty(field+'_value','item'),
        Not(Eq(A('q','include_prior'),1)),
        Or(And(Eq(A('q','speaker_event_query'),1),Eq(A('q','topic_key'),A('item','subject_key'))),
           Exists(Neighbours('q','selected_sibling'),'selected',
               Eq(A('selected','subject_key'),A('item','subject_key')))),
        Eq(selection_text,StringConcat('actually ',{'type':'CaseFold','text':detail_phrase},' not ',A(rejected,'lower'))))
    editable = And(Eq(A('item','source_kind'),'speaker'),
        Exists(Neighbours('agent','situation_draft'),'origin',And(
            Exists(Neighbours('origin','materialized_claim'),'held',Eq(V('held'),V('item'))),
            Or(Gt(Count(Neighbours('origin','answers_event_gap')),0),Gt(Count(Neighbours('origin','corrects_event_answer')),0)))),
        Eq(A('item',field+'_value'),A(rejected,'lower')),
        Not(Eq(A(rejected,'lower'),A(detail_token,'nominal_key'))),
        Eq(Count(Neighbours('item','situation_superseded_by')),0),
        null_or_empty('place_value' if field=='time' else 'time_value','item'))
    for suffix,links,basis in (
        ('',[['q','situation_answer_claim','item']],Eq(Count(Neighbours('q','situation_answer_claim')),1)),
        ('_direct',[['supplied','materialized_claim','item']],And(
            Gt(A('item','turn_sequence'),A('q','turn_sequence')),Lt(A('item','turn_sequence'),A('t','turn_sequence')),
            Or(*[Exists(Neighbours('supplied',edge),'origin_query',Eq(V('origin_query'),V('q')))
                 for edge in ('answers_event_gap','corrects_event_answer')]))),
    ):
        edit_join = detail_join+links
        active_edit = And(edit_context,basis,Not(Exists(Neighbours('agent','situation_claim'),'later',And(
            Eq(A('later','session_id'),A('q','session_id')),
            Gt(A('later','turn_sequence'),A('item' if suffix else 'q','turn_sequence')),
            Lt(A('later','turn_sequence'),A('t','turn_sequence')),pred_match_cc('later','q')))))
        rules.append(rule('sc_correct_supplied_event_'+field+suffix,edit_join,And(active_edit,editable),
            detail_effects+[['set_attr','d','is_correction',1],['set_attr','d','contrast_value',T(A(rejected,'lower'))],
                ['set_attr','d','revision_target_id',T(A('item','evidence_id'))],['add_edge','d','corrects_event_answer','q']]))
        rules.append(rule('sc_dispute_supplied_event_'+field+suffix,edit_join,And(active_edit,Not(editable)),
            schedule_reply(StringConcat('I can’t match that correction. ',claim_text(V('item')),
                ' Please restate the full correction.'),'clarify')))
rules.append(rule('sc_confirm_supplied_event_detail',
    [['t','situation_turn_draft','d'],['d','answers_event_gap','q'],['d','materialized_claim','c']],
    And(Eq(A('t','is_latest'),1),Eq(Count(Neighbours('t','situation_fragment')),0)),
    schedule_reply(StringConcat(IfThenElse(nonempty('time_phrase','c'),L('That gives me the time: '),
        L('That gives me the location: ')),A('c','subject_display'),' ',A('c','predicate_display'),
        _optional_suffix('c','time_phrase'),_optional_suffix('c','place_phrase'),'.'))))

# Bind a bare numeric answer only to a question that actually requested it.
# The original note supplies the subject and relation; the fragment supplies
# the count and is the evidence turn for the newly materialized claim.
gap_join = [['agent','situation_turn','t'],['session','situation_session_turn','t'],
            ['agent','situation_turn','gap']]
gap_context = And(Eq(A('t','is_latest'),1),Eq(V('gap'),last_missing),
    Not(Eq(A('t','is_question'),1)),Not(quoted_turn('t')),
    no_newer_overlap('gap'),
    Not(Exists(session_notes,'newer',Gt(A('newer','note_focus_seq'),A('gap','turn_sequence')))),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('t','session_id')),Gt(A('later','turn_sequence'),A('gap','turn_sequence')),
        Or(nonempty('item_offer','later'),nonempty('count_review','later'),nonempty('schedule_offer','later'))))),
    Not(Exists(Neighbours('agent','situation_clarification'),'cl',And(
        Eq(A('cl','session_id'),A('t','session_id')),Gt(A('cl','turn_sequence'),A('gap','turn_sequence'))))))
gap_open = And(gap_context,Eq(A('gap','count_requested'),1),Not(Eq(A('gap','count_closed'),1)))
rules.append(rule('sc_resume_named_comparison',gap_join,
    And(gap_context,Eq(A('gap','item_requested'),1),Not(Eq(A('t','resumed_item_request'),1)),
        Eq(Count(Neighbours('t','situation_fragment')),0),
        Or(Eq(selection_text,A('gap','missing_comparison_item')),
           Eq(selection_text,StringConcat('the ',A('gap','missing_comparison_item')))),
        Eq(A(recent_note,'message_id'),A('gap','missing_note_origin')),ask_quantity),
    [['set_attr','t','resumed_item_request',1],['add_edge','t','resumes_item_request','gap']]))
gap_object = StringConcat(selection_text,' ',A('gap','missing_comparison_item'))
rules.append(rule('sc_bind_count_fragment',gap_join + [['agent','situation_claim','owner'],['agent','situation_claim','known']],
    And(gap_open,Eq(Count(selection_words),1),Eq(A(Pick(selection_words),'is_digit'),1),
        Not(Eq(A('t','interaction_mode'),'non_turn')),
        Not(Eq({'type':'ParseInt','text':selection_text},L(None))),
        Not(Exists(note_tokens,'sign',Or(Eq(A('sign','lower'),'-'),Eq(A('sign','lower'),'−')))),
        Eq(Count(Neighbours('t','situation_turn_draft')),0),
        *[And(Eq(A(v,'session_id'),A('t','session_id')),Eq(A(v,'note_origin'),A('gap','missing_note_origin')),
              Eq(A(v,'revision_status'),'current')) for v in ('owner','known')],
        Eq(inventory_kind('known'),A('gap','missing_comparison_item')), Not(Eq(V('owner'),V('known')))),
    [['add_node','d','SituationClaimDraft',{
        'schema':'situation_claim_draft.v1','count_fragment':1,'clause_index':1,
        'clause_id':T(StringConcat('count:',{'type':'Str','value':A('t','message_id')})),
        'message_id':T(A('t','message_id')),'turn_id':T(A('t','turn_id')),
        **{key:T(A('t',key)) for key in ('session_id','turn_sequence')},
        **{key:T(A('owner',key)) for key in ('subject_key','subject_display','subject_head','predicate_key',
            'predicate_surface','predicate_display','predicate_lemma','source_key','source_kind','source_display',
            'epistemic_status','polarity','state_aspect')},
        'object_head':T(A('known','object_head')),'object_key':T(gap_object),'object_display':T(gap_object),'value_key':T(gap_object)}],
     ['add_edge','agent','situation_draft','d'],['add_edge','session','situation_session_draft','d'],
     ['add_edge','t','situation_turn_draft','d'],['add_edge','d','answers_count_request','gap'],
     ['set_attr','gap','count_closed',1]]))
rules.append(rule('sc_cancel_count_fragment',gap_join,And(gap_open,dismiss_offer),
    [['set_attr','gap','count_closed',1],['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,'focus_entity_key':'',
        'text':T(StringConcat("I'll stop the comparison of ",A('gap','missing_comparison_item'),'.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
# A generic overlap does not specify its size. For two groups each shared
# item contributes exactly one extra count; larger families need more data.
separate_groups = Or(*[Eq(selection_text,s) for s in ('separate','separate groups','they are separate')])
overlapping_groups = Or(*[Eq(selection_text,s) for s in ('overlap','they overlap')])
overlap_number = A(Argmin(selection_words,'word',A('word','global_order')),'lower')
overlap_size = {'type':'ParseInt','text':overlap_number}
numeric_overlap = And(Eq(Count(total_entries),2),Not(Eq(overlap_size,L(None))),
    Not(Exists(Neighbours('t','situation_token'),'sign',Or(Eq(A('sign','lower'),'-'),Eq(A('sign','lower'),'−')))),
    Or(And(Eq(A('q','overlap_size_requested'),1),Eq(selection_text,overlap_number)),
       *[Eq(selection_text,StringConcat(overlap_number,ending)) for ending in
         (' are counted twice',' were counted twice',' is counted twice',' was counted twice',' overlap')]))
invalid_overlap = And(numeric_overlap,Or(Lt(overlap_size,0),
    Exists(total_entries,'part',Gt(overlap_size,entry_count('part')))))
ask_size = Or(overlapping_groups,invalid_overlap)
rules.append(rule('sc_resolve_inventory_overlap',
    [['agent','situation_query','q'],['agent','situation_turn','t']],
    And(Eq(A('q','overlap_pending'),1),Eq(A('t','is_latest'),1),
        Eq(A('t','session_id'),A('q','session_id')),Gt(A('t','turn_sequence'),A('q','turn_sequence')),
        Not(quoted_turn('t')),Not(Eq(A('t','is_question'),1)),
        Or(separate_groups,overlapping_groups,dismiss_offer,numeric_overlap),inventory_overlap,
        Eq(Count(Neighbours('t','situation_fragment')),0),
        no_newer_overlap('q'),
        Not(Exists(Neighbours('agent','situation_draft'),'edit',And(
            Eq(A('edit','session_id'),A('q','session_id')),Gt(A('edit','turn_sequence'),A('q','turn_sequence')),
            Or(nonempty('item_offer','edit'),nonempty('count_review','edit'),
               And(inventory_predicate('edit'),Eq(A('edit','subject_key'),A('q','grammatical_subject'))))))),
        Not(Exists(Neighbours('agent','situation_clarification'),'offer',And(
            Eq(A('offer','session_id'),A('q','session_id')),Gt(A('offer','turn_sequence'),A('q','turn_sequence')))))),
    [['add_edge','q','overlap_answered_by','t'],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':T(IfThenElse(ask_size,L('clarify'),L('answer'))),'fragment_order':1,
        'focus_entity_key':T(A('q','topic_key')),'text':T(IfThenElse(separate_groups,
            StringConcat('Counting the groups separately gives ',{'type':'Str','value':entry_sum},' in total.'),
            IfThenElse(dismiss_offer,L("I'll leave the total open."),
                IfThenElse(invalid_overlap,L('The overlap must be between zero and the smaller count. How many were counted twice?'),
                    IfThenElse(numeric_overlap,StringConcat('Subtracting ',overlap_number,' from ',
                        {'type':'Str','value':entry_sum},' gives ',{'type':'Str','value':Minus(entry_sum,overlap_size)},' distinct items.'),
                        IfThenElse(Eq(Count(total_entries),2),L('How many items were counted twice?'),
                            L('Which groups overlap, and by how much?')))))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag'],
     # A bare number depends on the prior request until rendering finishes.
     ['set_attr','q','overlap_confirmed',T(IfThenElse(Or(ask_size,dismiss_offer),L(0),L(1)))],
     ['set_attr','q','shared_count',T(IfThenElse(Or(ask_size,dismiss_offer),L(None),
         IfThenElse(separate_groups,L(0),overlap_size)))],
     ['set_attr','q','overlap_pending',T(IfThenElse(ask_size,L(1),L(0)))],
     ['set_attr','q','overlap_size_requested',T(IfThenElse(ask_size,L(1),L(0)))]]))
# A confirmation names the prior count, not the proposed new one. Keep
# the original contrast and the confirming turn as separate evidence.
review_count = {'type':'IndexAt','seq':inventory_words(Pick(held_inventory)),'index':L(0)}
review_open = And(Eq(A('d','count_review'),'pending'),Eq(A('t','is_latest'),1),
    no_newer_overlap('d'),
    Eq(A('t','session_id'),A('d','session_id')),Gt(A('t','turn_sequence'),A('d','turn_sequence')),
    Not(quoted_turn('t')),Not(Eq(A('t','is_question'),1)),Eq(Count(held_inventory),1),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence')),
        Or(nonempty('count_review','later'),nonempty('item_offer','later'),
           And(Eq(A('later','source_key'),A('d','source_key')),Eq(A('later','subject_key'),A('d','subject_key')),
               Eq(A('later','predicate_key'),A('d','predicate_key')),Eq(inventory_kind('later'),inventory_kind('d'))))))),
    Not(Exists(Neighbours('agent','situation_clarification'),'offer',And(
        Eq(A('offer','session_id'),A('d','session_id')),Gt(A('offer','turn_sequence'),A('d','turn_sequence'))))))
review_join = [['agent','situation_draft','d'],['agent','situation_turn','t']]
def count_selection(number):
    return Or(Eq(selection_text,number), Eq(selection_text,StringConcat('replace ',number)))

rules.append(rule('sc_retry_disputed_count',review_join,
    And(review_open,Not(count_selection(review_count)),
        Exists(selection_words,'number',And(Or(Eq(A('number','tag'),'CD'),Eq(A('number','is_digit'),1)),
            count_selection(A('number','lower')))),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'clarify','fragment_order':1,
        'focus_entity_key':T(A('d','subject_key')),
        'text':T(StringConcat('That doesn’t match the ',A(Pick(held_inventory),'object_display'),
            ' recorded for ',A('d','subject_display'),'. To change that count to ',
            {'type':'IndexAt','seq':inventory_words('d'),'index':L(0)},', say “Replace ',review_count,'.”'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rules.append(rule('sc_confirm_disputed_count',review_join,
    And(review_open,count_selection(review_count)),
    [['set_attr','d','count_review','confirmed'],['set_attr','d','contrast_value',T(review_count)],
     ['add_edge','d','count_confirmed_by','t']]))
rules.append(rule('sc_release_confirmed_count',
    [['agent','situation_draft','d'],['d','count_confirmed_by','t'],['d','materialized_claim','c']],
    And(Eq(A('t','is_latest'),1),Eq(A('c','correction_applied'),1),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('c','subject_key')),'text':T(StringConcat('I replaced ',A('c','contrast_value'),
            ' with ',A('c','object_display'),' for ',A('c','subject_display'),'.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rules.append(rule('sc_cancel_disputed_count',review_join,And(review_open,dismiss_offer),
    [['set_attr','d','count_review','dismissed'],['add_edge','d','dismissed_by_turn','t'],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('d','subject_key')),'text':T(StringConcat('I kept ',
            A(Pick(held_inventory),'object_display'),' for ',A('d','subject_display'),'.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
# Keep evidence on the original draft. Only the confirmation belongs to
# the selecting turn; never copy the statement onto the user's fragment.
statement_join = [['agent','situation_draft','d'], ['agent','situation_turn','t']]
pending_statement = And(Eq(A('d','item_offer'),'pending'), transfer_it,
    no_newer_overlap('d'),
    Eq(A('t','is_latest'),1), Eq(A('t','session_id'),A('d','session_id')),
    Gt(A('t','turn_sequence'),A('d','turn_sequence')), Not(quoted_turn('t')),
    Not(Eq(A('t','is_question'),1)),
    Not(Exists(Neighbours('agent','situation_clarification'),'newer',And(
        Eq(A('newer','session_id'),A('d','session_id')),Eq(A('newer','clarify_fragment_emitted'),1),
        Gt(A('newer','turn_sequence'),A('d','turn_sequence'))))),
    Not(Exists(Neighbours('agent','situation_draft'),'later',And(
        Eq(A('later','session_id'),A('d','session_id')),Gt(A('later','turn_sequence'),A('d','turn_sequence')),
        Or(nonempty('item_offer','later'),nonempty('count_review','later'), And(asserted_transfer('later'),
            Not(Eq(A('later','report_negated'),1)),
            Eq(A('later','source_key'),A('d','source_key')),Eq(giving('later'),giving('d')),
            Exists(compatible_items,'candidate',
                Eq(loan_item('candidate','key'),loan_item('later','key')))))))))
selected_items = Filter(compatible_items,'item',Or(Eq(selection_text,loan_item('item','key')),
    Eq(selection_text,{'type':'CaseFold','text':loan_item('item','display')})))
rules.append(rule('sc_select_statement_item',statement_join,
    And(pending_statement,Gt(Count(selected_items),0),Not(Exists(selected_items,'alt',
        Not(Eq(loan_item('alt','key'),loan_item(Pick(selected_items),'key')))))),
    [['set_attr','d','object_'+field,T(loan_item(Pick(selected_items),field))]
     for field in ('display','head','key')] + [['set_attr','d','item_offer','resolved'],
        ['add_edge','d','item_selected_by','t']]))
rules.append(rule('sc_confirm_statement_item',
    [['agent','situation_draft','d'],['d','item_selected_by','t'],['d','materialized_claim','c']],
    And(Eq(A('t','is_latest'),1),Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':T(A('c','object_key')),'text':T(transfer_confirmation)}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rules.append(rule('sc_cancel_statement_item',statement_join,And(pending_statement,dismiss_offer),
    [['set_attr','d','item_offer','dismissed'],['add_edge','d','dismissed_by_turn','t'],
     ['add_node','frag','SituationResponseDraft',{
        'schema':'situation_response_draft.v1','session_id':T(A('t','session_id')),
        'message_id':T(A('t','message_id')),'action':'answer','fragment_order':1,
        'focus_entity_key':'','text':"I'll leave the item unspecified."}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','agent','situation_fragment','frag']]))
rules.append(rule(
    'sc_keep_offer_after_quotation',
    [['agent','situation_clarification','cl'], ['agent','situation_turn','t']],
    And(Eq(A('cl','status'),'pending'), latest_offer(), Eq(A('t','is_latest'),1),
        Eq(A('t','session_id'), A('cl','session_id')),
        Gt(A('t','turn_sequence'), A('cl','turn_sequence')), quoted_turn('t'),
        Not(Eq(A('t','is_question'),1)), Eq(Count(Neighbours('t','situation_fragment')),0),
        Eq(Count(quote_marks),2),
        Not(Exists(selection_words,'tail', Gt(A('tail','global_order'), closing_order)))),
    [['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'clarify', 'fragment_order':1,
        'session_id':T(A('t','session_id')), 'message_id':T(A('t','message_id')),
        'focus_entity_key':'', 'text':T(StringConcat('Did you mean ', A('cl','candidate_text'), '?'))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']],
))
rules.append(rule(
    'sc_dismiss_clarification',
    [['agent', 'situation_clarification', 'cl'], ['agent', 'situation_turn', 't']],
    And(Eq(A('cl','status'), 'pending'), latest_offer(), Eq(A('t','is_latest'), 1),
        Eq(A('t','session_id'), A('cl','session_id')),
        Gt(A('t','turn_sequence'), A('cl','turn_sequence')),
        Not(Eq(A('t','is_question'), 1)),
        Not(quoted_turn('t')),
        dismiss_offer),
    [['set_attr','cl','status','dismissed'],
     ['add_edge','cl','dismissed_by_turn','t'],
     ['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'answer', 'fragment_order':1,
        'session_id':T(A('t','session_id')), 'message_id':T(A('t','message_id')),
        'focus_entity_key':'', 'text':"Okay, I'll leave that question there."}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']],
))
rules.append(rule(
    "sc_resolve_clarification",
    [["agent", "situation_clarification", "cl"],
     ["cl", "situation_candidate", "e"],
     ["agent", "situation_turn", "t"],
     ["t", "situation_token", "tok"]],
    And(Eq(A("cl", "status"), "pending"), latest_offer(),
        Eq(A("t", "is_latest"), 1),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Gt(A("t", "turn_sequence"), A("cl", "turn_sequence")),
        Not(Eq(A("t", "is_question"), 1)), IfThenElse(Eq(A('cl','event_choice'),1),
            And(Not(quoted_turn('t')),Or(Eq(selection_text,A('e','key')),Eq(selection_text,StringConcat('the ',A('e','key'))))),
            selection_shape),
        Not(Eq(A("t", "message_id"), A("cl", "message_id"))),
        IfThenElse(Eq(A('cl','event_choice'),1),Eq(V('tok'),Pick(selection_words)),Eq(A("tok", "lower"), A("e", "key")))),
    [
        ["set_attr", "cl", "status", "resolved"],
        ["set_attr", "cl", "resolved_entity_key", T(A("e", "key"))],
        ["set_attr", "cl", "resolved_by_message_id", T(A("t", "message_id"))],
        ["add_edge", "cl", "situation_resolved_candidate", "e"],
    ],
))
# A description can distinguish an offered reporter by a different property
# of the same topic. Count reporters, not the number of supporting claims.
description_base = [['agent','situation_clarification','cl'], ['q','situation_query_clarification','cl'],
                    ['agent','situation_turn','t']]
description_join = description_base + [['t','situation_token','detail']]
def description_modifier(token, cue):
    return And(Eq(A(token,'dep'),'advmod'), Eq(A(token,cue),1),
               Eq(A(token,'head_lemma'), A('detail','head_lemma')))

# The time of the identifying description is independent of the time of
# the pending question. Follow the revision lineage of the described fact.
original_label = 'original report'
current_label = 'current report'
def time_label(label):
    return Or(Eq(selection_text,label), Eq(selection_text,'the ' + label))

def offered_time_label(label):
    return And(Eq(A('cl','time_labels_offered'),1), time_label(label))

short_original = Or(offered_time_label(original_label),
    And(Eq(Count(selection_words),1), Eq(A(Pick(selection_words),'cue_initial'),1)))
short_current = Or(offered_time_label(current_label),
    Or(*[Eq(selection_text,word) for word in ('now','currently','presently')]))
original_description = Or(short_original, Exists(selection_words,'modifier',description_modifier('modifier','cue_initial')))
current_description = Or(short_current, Exists(selection_words,'modifier',description_modifier('modifier','cue_current')))
open_description = And(Eq(A('cl','status'),'pending'), latest_offer(), Not(Eq(A('cl','item_choice'),1)),
    Eq(A('t','is_latest'),1), Eq(A('t','session_id'),A('cl','session_id')),
    Gt(A('t','turn_sequence'),A('cl','turn_sequence')), Not(Eq(A('t','is_question'),1)),
    Not(quoted_turn('t')), nonempty('topic_key','q'),
    Not(And(original_description, current_description)))
description_frame = And(open_description,
    Or(Eq(A('detail','dep'),'dobj'), Eq(A('detail','dep'),'npadvmod')),
    Exists(selection_words,'verb',And(Eq(A('verb','dep'),'relcl'), Eq(A('verb','head_lemma'),'one'),
        Or(Eq(A('verb','lemma'),'mention'), Eq(A('verb','lemma'),'say')),
        Eq(A('detail','head_lemma'), A('verb','lemma')),
        Exists(selection_words,'who',And(Eq(A('who','lower'),'who'), Eq(A('who','dep'),'nsubj'),
            Eq(A('who','head_lemma'),A('verb','lemma')))))))
negative_description = Exists(selection_words,'neg',Or(Eq(A('neg','dep'),'neg'),
    Eq(A('neg','lower'),'never'), Eq(A('neg','lower'),'no')))
description = And(description_frame, Not(negative_description),
    Exists(selection_words,'verb',And(Eq(A('verb','dep'),'relcl'),
        Eq(A('detail','head_lemma'),A('verb','lemma')),
        Not(Exists(selection_words,'extra',Not(Or(Eq(V('extra'),V('detail')), Eq(V('extra'),V('verb')),
            description_modifier('extra','cue_initial'), description_modifier('extra','cue_current'),
            # A negative determiner changes the evidence required. Absence
            # of a matching report is not support for a negative claim.
            And(Eq(A('extra','dep'),'det'),
                Or(*[Eq(A('extra','lower'),article) for article in ('the','a','an')])),
            Eq(A('extra','lower'),'one'), Eq(A('extra','lower'),'who'))))))))
rules.append(rule('sc_retry_negative_description', description_join,
    And(description_frame, negative_description, Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['set_attr','cl','detail_ambiguous',0], ['set_attr','cl','time_labels_offered',0],
     ['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'clarify', 'fragment_order':1,
        'session_id':T(A('t','session_id')), 'message_id':T(A('t','message_id')),
        'focus_entity_key':'', 'text':T(StringConcat(
            "I can't tell who left that out. Did you mean ", A('cl','candidate_text'), '?'))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']]))

def matching_reporters(original, current):
    return Filter(Neighbours('cl','situation_candidate'),'person',
      Exists(Neighbours('agent','situation_claim'),'fact',And(
        Eq(A('fact','session_id'),A('cl','session_id')), Lt(A('fact','turn_sequence'),A('t','turn_sequence')),
        Eq(A('fact','source_key'),A('person','key')),
        # An unqualified mention is evidence even when the reported value
        # has since changed. Only explicit time cues narrow the history.
        IfThenElse(original, Eq(Count(Neighbours('fact','situation_supersedes')),0),
                   Or(Not(current), Eq(A('fact','revision_status'),'current'))),
        Eq(A('fact','polarity'),'affirmed'), null_or_empty('condition_phrase','fact'),
        Eq(A('fact','subject_key'),A('q','topic_key')),
        Or(*[Eq(A('fact',field), A('detail','lower')) for field in ('place_value','time_value')]))))

described = matching_reporters(original_description, current_description)
original_matches = matching_reporters(L(True), L(False))
current_matches = matching_reporters(L(False), L(True))
time_distinguishes = And(Not(original_description), Not(current_description),
    Eq(Count(A('cl','offered_keys')),2), Eq(Count(described),2),
    Eq(Count(original_matches),1), Eq(Count(current_matches),1),
    Not(Eq(Pick(original_matches), Pick(current_matches))))
# Preserve the actual offer order for learned positional replies.
timed_options = Join(' or ', MapList(SortBy(described,'speaker',A('speaker','first_global_order')),
    'speaker', StringConcat(A('speaker','surface'), IfThenElse(Eq(V('speaker'),Pick(original_matches)),
        L(f' ({original_label})'), L(f' ({current_label})')))))
resolve_description = [['set_attr','cl','status','resolved'], ['set_attr','cl','resolved_entity_key',T(A('e','key'))],
     ['set_attr','cl','resolved_by_message_id',T(A('t','message_id'))],
     ['add_edge','cl','situation_resolved_candidate','e'], ['add_edge','cl','selection_detail','detail']]
retry_description = [['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'clarify', 'fragment_order':1,
        'session_id':T(A('t','session_id')), 'message_id':T(A('t','message_id')),
        'focus_entity_key':'', 'text':T(StringConcat(
            IfThenElse(Eq(Count(described),0), L("I can't match that detail to any of those reports. "),
                IfThenElse(Eq(Count(A('cl','offered_keys')),2), L('Both speakers mentioned that detail. '),
                           L('More than one report matches that detail. '))),
            'Did you mean ', IfThenElse(time_distinguishes, timed_options, A('cl','candidate_text')), '?'))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']]
# Keep the detail on its offer, not on the last dialogue turn. A new
# description supersedes the prior cue even if it has no matching speaker.
refinement = And(open_description, Or(short_original,short_current),
    Eq(A('cl','active_detail_order'), A('detail','global_order')),
    Eq(A('cl','detail_ambiguous'),1))
rules.append(rule('sc_retry_unoffered_label', description_base,
    And(open_description, Eq(A('cl','detail_ambiguous'),1), Eq(A('cl','time_labels_offered'),0),
        Or(time_label(original_label),time_label(current_label)),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft', {
        'schema':'situation_response_draft.v1', 'action':'clarify', 'fragment_order':1,
        'session_id':T(A('t','session_id')), 'message_id':T(A('t','message_id')),
        'focus_entity_key':'', 'text':T(StringConcat(
            "I'm not sure which speaker you mean. Did you mean ", A('cl','candidate_text'), '?'))}],
     ['add_edge','t','situation_fragment','frag'], ['add_edge','agent','situation_fragment','frag']]))
for label, join, guard, remember in (
    ('described_source', description_join, description, [
        ['add_edge','cl','offered_detail','detail'],
        ['set_attr','cl','active_detail_order',T(A('detail','global_order'))],
        ['set_attr','cl','time_labels_offered',T(IfThenElse(time_distinguishes,L(1),L(0)))],
        ['set_attr','cl','detail_ambiguous',T(IfThenElse(Gt(Count(described),1),L(1),L(0)))]]),
    ('refined_source', description_base + [['cl','offered_detail','detail']], refinement, []),
):
    rules.append(rule('sc_resolve_' + label, join + [['cl','situation_candidate','e']],
        And(guard, Eq(Count(described),1), Eq(V('e'),Pick(described))), resolve_description))
    rules.append(rule('sc_retry_' + label, join,
        And(guard, Not(Eq(Count(described),1)), Eq(Count(Neighbours('t','situation_fragment')),0)),
        retry_description + remember))
rules.append(rule(
    "sc_answer_resolved_clarification",
    [["agent", "situation_query", "q"],
     ["q", "situation_query_clarification", "cl"],
     ["cl", "situation_resolved_candidate", "e"],
     ["agent", "situation_claim", "c"],
     ["agent", "situation_turn", "t"]],
    And(Eq(A("cl", "status"), "resolved"),
        Eq(A("t", "is_latest"), 1),
        Eq(A("t", "message_id"), A("cl", "resolved_by_message_id")),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Eq(A("q", "clarification_pending"), 1),
        Eq(A("c", "session_id"), A("q", "session_id")),
        Eq(A("c", "situation_claim"), 1),
        IfThenElse(Eq(A("q", "include_prior"), 1), prior_match("q", "c"),
                   Eq(A("c", "revision_status"), "current")),
        IfThenElse(Eq(A('cl','event_choice'),1),
            And(Eq(A('c','subject_key'),A('e','key')),offered_event_version('c')),
        IfThenElse(Eq(A('cl','item_choice'),1),
            And(transfer_constraints('q','c'), Eq(loan_item('c','key'),A('e','key'))),
            And(Eq(A("c", "source_key"), A("e", "key")),
        IfThenElse(transfer_question("q"), transfer_match("q", "c"), And(
        role_match("q", "c"),
        Or(null_or_empty("topic_key", "q"), topic_match(V("c"), V("q"))),
        Or(
            And(nonempty("context_subject_head", "q"),
                Eq(A("c", "subject_head"), A("q", "context_subject_head"))),
            Eq(A("c", "predicate_key"), A("q", "context_predicate_key")),
            Eq(A("c", "predicate_surface"), A("q", "context_predicate_key")),
            Eq(A("c", "predicate_key"), A("q", "context_predicate_surface")),
            Eq(A("c", "predicate_surface"), A("q", "context_predicate_surface")),
        )))))),
        Not(Exists(Neighbours("q", "situation_clarification_answer_claim"), "old",
                   Eq(V("old"), V("c"))))),
    [
        ["add_node", "frag", "SituationResponseDraft", {
            "schema": "situation_response_draft.v1",
            "session_id": T(A("c", "session_id")),
            "message_id": T(A("c", "source_message_id")),
            "text": T(IfThenElse(Eq(A("q", "include_prior"), 1),
                IfThenElse(transfer_question("q"), StringConcat("Earlier: ", transfer_answer("q", "c")),
                           claim_text(V("c"), history=True)),
                IfThenElse(transfer_question("q"), transfer_answer("q", "c"), claim_text(V("c"))))),
            "action": "answer",
            "focus_entity_key": T(A("c", "subject_key")),
            "source_claim_key": T(A("c", "value_key")),
            "fragment_order": T(Plus(Times(A("t", "turn_sequence"), L(10)), L(2))),
        }],
        ["add_edge", "t", "situation_fragment", "frag"],
        ["add_edge", "q", "situation_clarification_answer_claim", "c"],
        ["add_edge", "q", "situation_query_fragment", "frag"],
        ["add_edge", "agent", "situation_fragment", "frag"],
    ],
))

# The selected subject, unlike the requested property, persists across
# follow-ups. Reuse the qualified-sibling focus for an answered event choice.
rules.append(rule('sc_focus_selected_event',
    [['q','situation_query_clarification','cl'],['q','situation_clarification_answer_claim','fact'],
     ['agent','situation_turn','t']],
    And(Eq(A('cl','event_choice'),1),Eq(A('cl','status'),'resolved'),Eq(A('t','is_latest'),1),
        Eq(A('cl','resolved_by_message_id'),A('t','message_id')),Eq(A('cl','session_id'),A('t','session_id')),
        Eq(Count(Neighbours('q','situation_clarification_answer_claim')),1),
        Eq(Count(Neighbours('q','selected_sibling')),0)),
    [['add_edge','q','selected_sibling','fact']]))

# A successfully answered named selection supplies the reporter for a
# different property of that event. Repeating the original question still
# permits a fresh choice; a missing historical answer establishes no focus.
rules.append(rule('sc_focus_named_reporter',
    [['agent','situation_turn','t'],['agent','situation_query','q'],
     ['q','situation_query_clarification','cl'],['cl','situation_resolved_candidate','e'],
     ['q','situation_clarification_answer_claim','fact']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','session_id'),A('cl','session_id')),
        Eq(A('cl','resolved_by_message_id'),A('t','message_id')),Eq(selection_text,A('e','key')),
        Eq(A('fact','source_key'),A('e','key')),Eq(A('fact','subject_key'),A('q','topic_key')),
        Eq(A('fact','revision_status'),'current'),null_or_empty('retry_source','t'),
        Or(Eq(A('q','focus_primary'),'time'),Eq(A('q','focus_primary'),'place'))),
    [['set_attr','t','retry_subject',T(A('fact','subject_key'))],
     ['set_attr','t','retry_predicate',T(A('fact','predicate_key'))],
     ['set_attr','t','retry_source',T(A('fact','source_key'))],
     ['set_attr','t','selected_property',T(A('q','focus_primary'))]]))

for answer_edge in ('situation_answer_claim', 'situation_prior_answer_claim',
                    'situation_clarification_answer_claim'):
    clarified = answer_edge == 'situation_clarification_answer_claim'
    rules.append(rule(
        'sc_remember_' + answer_edge,
        [['agent', 'situation_query', 'q'], ['q', answer_edge, 'c']] + (
            [['q', 'situation_query_clarification', 'cl'], ['agent', 'situation_turn', 't']]
            if clarified else [['t', 'situation_turn_query', 'q']]),
        And(Eq(A('t', 'is_latest'), 1),
            Eq(A('t', 'session_id'), A('q', 'session_id')),
            Eq(A('t', 'message_id'), A('cl', 'resolved_by_message_id') if clarified else A('q', 'message_id')),
            Not(Eq(A('c','mention_turn'), A('t','turn_sequence')))),
        [['set_attr','c','mention_turn',T(A('t','turn_sequence'))],
         ['set_attr','c','mentioned_role',T(IfThenElse(transfer_question('q'),
            IfThenElse(asks_sender('q'), IfThenElse(giving('c'),L('give'),L('lend')),
                       IfThenElse(giving('c'),L('receive'),L('borrow'))), L('')))]],
    ))

rules.append(rule('sc_shared_property_context',
    [['session','situation_session_claim','mentioned'], ['session','situation_session_claim','peer']],
    And(nonempty('mention_turn','mentioned'), Not(asserted_transfer('mentioned')),
        Not(Eq(V('peer'),V('mentioned'))), Eq(A('peer','revision_status'),'current'),
        Lt(A('peer','turn_sequence'), A('mentioned','mention_turn')),
        Eq(A('peer','subject_key'), A('mentioned','subject_key')),
        Eq(A('peer','predicate_key'), A('mentioned','predicate_key')),
        *[Eq(nonempty(k,'peer'),nonempty(k,'mentioned')) for k in ('time_value','place_value','object_display')],
        Or(Eq(A('peer','mention_turn'),None), Gt(A('mentioned','mention_turn'), A('peer','mention_turn')))),
    [['set_attr','peer','mention_turn',T(A('mentioned','mention_turn'))]]))

rules.append(rule('sc_revision_context',
    [['agent','situation_claim','old'], ['old','situation_superseded_by','new']],
    And(nonempty('mention_turn','old'), Eq(A('old','session_id'), A('new','session_id')),
        Or(Eq(A('new','mention_turn'),None), Gt(A('old','mention_turn'), A('new','mention_turn')))),
    [['set_attr','new','mention_turn',T(A('old','mention_turn'))]]))

# A resolved source is not evidence of a revision. Keep missing history
# distinct from an original account that may never have been corrected.
rules.append(rule(
    "sc_missing_clarified_transfer_history",
    [["agent", "situation_query", "q"], ["q", "situation_query_clarification", "cl"],
     ["cl", "situation_resolved_candidate", "e"], ["agent", "situation_turn", "t"]],
    And(Eq(A("cl", "status"), "resolved"), Eq(A("t", "is_latest"), 1),
        Eq(A("t", "message_id"), A("cl", "resolved_by_message_id")),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Eq(A("q", "session_id"), A("t", "session_id")),
        Eq(A("q", "clarification_pending"), 1), transfer_question("q"),
        Eq(A("q", "include_prior"), 1), Not(Eq(A("t", "reply_emitted"), 1)),
        Eq(Count(Neighbours("t", "situation_fragment")), 0),
        Not(Exists(Neighbours("agent", "situation_claim"), "past", And(
            Eq(A("past", "session_id"), A("q", "session_id")),
            Eq(A("past", "source_key"), A("e", "key")),
            transfer_match("q", "past"), prior_match("q", "past"))))),
    [["add_node", "frag", "SituationResponseDraft", {
        "schema": "situation_response_draft.v1", "action": "unknown",
        "session_id": T(A("t", "session_id")), "message_id": T(A("t", "message_id")),
        "text": "I don't have an earlier account matching that question.",
        "focus_entity_key": T(A("e", "key")), "fragment_order": 1,
    }], ["add_edge", "t", "situation_fragment", "frag"],
     ["add_edge", "agent", "situation_fragment", "frag"]],
))

# A request to explain a contrast can be imperative rather than a question.
# Compare reports only when a single role varies and scope is unchanged.
def comparable_report(c):
    return And(Eq(A(c, "revision_status"), "current"),
               Eq(A(c, "epistemic_status"), "attributed_not_verified"),
               Or(Eq(A(c, "polarity"), "affirmed"), Eq(A(c, "polarity"), "negated")),
               nonempty("source_key", c), nonempty("subject_key", c),
               nonempty("predicate_key", c), nonempty("value_key", c),
               null_or_empty("condition_phrase", c), null_or_empty("reason_phrase", c))

def paired_reports(turn, *, compatible=False):
    claims = Neighbours("agent", "situation_claim")
    relation = report_relation("left", "right", compatible=compatible)
    topics = Filter(Neighbours(turn, "situation_token"), "topic", about_topic("topic"))
    queries = Neighbours(turn, "situation_turn_query")
    return Filter(claims, "left", And(comparable_report("left"),
        Eq(A("left", "session_id"), A(turn, "session_id")),
        Lt(A("left", "turn_sequence"), A(turn, "turn_sequence")),
        Or(Eq(Count(topics), 0), And(Eq(Count(topics), 1),
            Eq(A(Pick(topics), "nominal_key"), A("left", "subject_key")))),
        Or(Eq(Count(queries), 0), contrast_request(turn), Exists(queries, "asked", And(
            property_match("asked", "left"),
            Or(Eq(A("asked", "topic_key"), A("left", "subject_key")),
               Exists(Neighbours("asked", "situation_token"), "noun",
                      Eq(A("noun", "lemma"), A("left", "subject_key"))))))),
        Exists(claims, "right", And(comparable_report("right"),
            Lt(A("right", "turn_sequence"), A(turn, "turn_sequence")),
            *[Eq(A("left", k), A("right", k)) for k in
              ("session_id", "subject_key", "predicate_key", "state_aspect", "purpose_phrase")],
            Not(Eq(A("left", "source_key"), A("right", "source_key"))),
            relation))))

def report_clause(c, past=False):
    predicate = A(c, "predicate_display")
    if past:
        predicate = IfThenElse(Eq(predicate, "is"), L("was"), predicate)
    return StringConcat(A(c, "subject_display"), " ", predicate,
                        _optional_suffix(c, "object_display"),
                        _optional_suffix(c, "time_phrase"),
                        _optional_suffix(c, "place_phrase"))


def report_account(c):
    earlier = Neighbours(c, "situation_supersedes")
    return StringConcat(A(c, "source_display"),
        IfThenElse(Eq(Count(earlier), 1),
                   StringConcat(IfThenElse(Eq(Count(Neighbours(Pick(earlier), "situation_supersedes")), 0),
                                           L(" first said "), L(" previously said ")),
                                report_clause(Pick(earlier), past=True), ", but now says "), L(" says ")),
        report_clause(c), ".")

# A factual question cannot be settled by listing two incompatible reports.
# Keep both attributions and mark the limit of the evidence exactly once.
conflicts = paired_reports("t")
compatible_pair = paired_reports("t", compatible=True)
has_conflict = Eq(Count(conflicts), 2)
reports = IfThenElse(has_conflict, conflicts, compatible_pair)
unique_pair = Or(And(has_conflict, Eq(Count(compatible_pair), 0)),
                 And(Eq(Count(conflicts), 0), Eq(Count(compatible_pair), 2)))
disputed_answers = Filter(reports, "answer",
                           And(answer_base("q", "answer"),
                               Eq(A("answer", "epistemic_status"), "attributed_not_verified"),
                               Exists(Neighbours("t", "situation_token"), "mention",
                                      Eq(A("mention", "lemma"), A("answer", "subject_head")))))
rules.append(rule(
    "sc_qualify_disputed_fact",
    [["agent", "situation_query", "q"], ["t", "situation_turn_query", "q"]],
    And(null_or_empty("source_key"), Eq(A("q", "include_current"), 1),Not(polar_schedule),
        Not(Eq(A("t", "reply_emitted"), 1)),
        Not(Eq(A("q", "dispute_qualified"), 1)), unique_pair, Eq(Count(disputed_answers), 2)),
    [["add_node", "frag", "SituationResponseDraft", {
        "action": "unknown", "session_id": T(A("q", "session_id")),
        "message_id": T(A("q", "message_id")), "focus_entity_key": T(A("q", "topic_key")),
        "fragment_order": T(Plus(Times(A("q", "query_order"), L(100)), L(40))),
        "text": T(IfThenElse(has_conflict,
            L("The reports differ, and I can't verify which is correct."),
            L("Both reports could be true, but I can't verify them."))),
    }], ["add_edge", "t", "situation_fragment", "frag"],
     ["add_edge", "q", "situation_query_fragment", "frag"],
     ["set_attr", "q", "dispute_qualified", 1]],
))


explain_request = And(Eq(A("t", "is_latest"), 1), Not(Eq(A("t", "reply_emitted"), 1)),
        Exists(Neighbours("t", "situation_token"), "root", And(
            Eq(A("root", "dep"), "ROOT"), Eq(A("root", "cue_summary_request"), 1))),
        contrast_request("t"),
        Not(Exists(Neighbours("t", "situation_token"), "neg", Eq(A("neg", "dep"), "neg"))),
        Not(Exists(Neighbours("t", "situation_token"), "other", Or(
            And(Eq(A("other", "dep"), "nsubj"), Not(Eq(A("other", "person"), "2"))),
            Eq(A("other", "dep"), "conj"),
            Eq(A("other", "pos"), "PROPN"),
            And(Eq(A("other", "pos"), "NOUN"),
                Not(about_topic("other")),
                Not(Eq(A("other", "dep"), "compound")),
                Not(Eq(A("other", "cue_report_contrast"), 1)),
                Not(Eq(A("other", "lexname"), "noun.communication")))))))
# A named subject can have multiple disputes. Only combine complete pairs
# for distinct predicate/role combinations of that subject.
multiple_disputes = And(Gt(Count(conflicts), 2), Eq(Count(compatible_pair), 0),
    Exists(Neighbours("t", "situation_token"), "topic", about_topic("topic")),
    Not(Exists(conflicts, "member", Not(Eq(Count(Filter(conflicts, "peer",
        And(Eq(A("peer", "predicate_key"), A("member", "predicate_key")),
            *[Eq(nonempty(k, "peer"), nonempty(k, "member"))
              for k in ("time_value", "place_value", "object_display")]))), 2)))))
explanation_reports = IfThenElse(multiple_disputes, conflicts, reports)
# Two reports about one item need not describe the same loan. Compare the
# attributed clauses, without turning a difference into a contradiction.
loan_topics = Filter(Neighbours("t", "situation_token"), "topic", about_topic("topic"))
loan_accounts = Filter(Neighbours("agent", "situation_claim"), "loan", And(
    Eq(A("loan", "session_id"), A("t", "session_id")),
    Lt(A("loan", "turn_sequence"), A("t", "turn_sequence")),
    Eq(A("loan", "revision_status"), "current"),
    Eq(A("loan", "epistemic_status"), "attributed_not_verified"),
    Or(giving("loan"), Eq(A("loan", "predicate_key"), "lend"), Eq(A("loan", "predicate_key"), "borrow")),
    Eq(loan_item("loan", "key"), A(Pick(loan_topics), "nominal_key"))))
loan_pair = And(Eq(Count(loan_topics), 1), Eq(Count(loan_accounts), 2),
    Not(unique_pair), Not(multiple_disputes),
    Not(Exists(loan_accounts, "member", Or(Not(asserted_transfer("member")),
        Not(Eq(giving("member"), giving(Pick(loan_accounts)))),
        null_or_empty("source_key", "member"),
        Eq(loan_party("member", "lend"), ""), Eq(loan_party("member", "borrow"), "")))),
    Exists(loan_accounts, "other", Not(Eq(A("other", "source_key"), A(Pick(loan_accounts), "source_key")))))
rules.append(rule(
    "sc_compare_loan_accounts",
    [["agent", "situation_turn", "t"]],
    And(explain_request, loan_pair),
    [["add_node", "frag", "SituationResponseDraft", {
        "action": "answer", "fragment_order": 1,
        "session_id": T(A("t", "session_id")), "message_id": T(A("t", "message_id")),
        "focus_entity_key": T(A(Pick(loan_topics), "nominal_key")),
        "text": T(StringConcat(Join(" ", MapList(
            SortBy(loan_accounts, "item", A("item", "turn_sequence")), "entry", claim_text(V("entry")))),
            IfThenElse(giving(Pick(loan_accounts)), L(" I can't tell whether these reports describe the same transfer."),
                       L(" I can't tell whether these reports describe the same loan.")))),
    }], ["add_edge", "t", "situation_fragment", "frag"],
     ["add_edge", "agent", "situation_fragment", "frag"]],
))
rules.append(rule(
    "sc_explain_attributed_contrast",
    [["agent", "situation_turn", "t"]],
    And(explain_request, Or(unique_pair, multiple_disputes)),
    [["add_node", "frag", "SituationResponseDraft", {
        "action": "answer", "fragment_order": 1,
        "session_id": T(A("t", "session_id")), "message_id": T(A("t", "message_id")),
        "focus_entity_key": T(A(Pick(explanation_reports), "subject_key")),
        "text": T(StringConcat(Join(" ", MapList(
            SortBy(explanation_reports, "item", A("item", "predicate_key")),
            "account", report_account("account"))),
            IfThenElse(multiple_disputes, L(" I can't verify which reports are correct."), IfThenElse(has_conflict,
                L(" I can't tell which account is correct from those reports alone."),
                L(" Those statements don't necessarily disagree. Both could be true."))))),
    }], ["add_edge", "t", "situation_fragment", "frag"],
     ["add_edge", "agent", "situation_fragment", "frag"]],
))

rules.append(rule(
    "sc_no_matching_contrast",
    [["agent", "situation_turn", "t"]],
    And(explain_request, Not(unique_pair), Not(multiple_disputes), Not(loan_pair), Eq(A("t", "is_question"), 1),
        Exists(Neighbours("t", "situation_token"), "topic", about_topic("topic")),
        Not(Eq(A("t", "contrast_unavailable"), 1))),
    [["add_node", "frag", "SituationResponseDraft", {
        "action": "unknown", "fragment_order": 1, "focus_entity_key": "",
        "session_id": T(A("t", "session_id")), "message_id": T(A("t", "message_id")),
        "text": "I can't identify a single pair of reports to compare about that."}],
     ["add_edge", "t", "situation_fragment", "frag"],
     ["set_attr", "t", "contrast_unavailable", 1]],
))

# --- final one-message emission --------------------------------------------
# A correction receipt or fact lookup is not a complete reply when another
# clause requests an operation. Keep the evidence, but leave release to the
# task composer. Subject-bearing questions and reported commands are not
# independent imperatives.
turn_roots = Filter(Neighbours("t", "situation_token"), "root",
                    Eq(A("root", "dep"), "ROOT"))
unhandled_instruction = And(Gt(Count(turn_roots), 1),
    Not(Exists(Neighbours('t','situation_fragment'),'comparison',Eq(A('comparison','note_comparison'),1))),
    Not(Exists(Neighbours('t','situation_fragment'),'note',Eq(A('note','deferred_note'),1))),
    Exists(turn_roots, "verb", And(Eq(A("verb", "tag"), "VB"),
        Eq(A("verb", "has_subject"), 0),
        Not(Eq(A("verb", "cue_summary_request"), 1)))))

sealed_fragments = lambda turn_var: Join(
    " ",
    MapList(
        SortBy(
            Neighbours(V(turn_var), "situation_fragment"), "f0",
            A("f0", "fragment_order"),
        ),
        "f", A("f", "text"),
    ),
)
rules.append(rule(
    "sc_emit_reply_message",
    [["agent", "situation_turn", "t"],
     ["t", "situation_turn_message", "m"],
     ["session", "situation_session_turn", "t"]],
    And(Not(Eq(A("t", "reply_emitted"), 1)),
        Not(Eq(A("t", "interaction_mode"), "non_turn")),
        Not(unhandled_instruction),
        Gt(Count(Neighbours("t", "situation_fragment")), 0)),
    [
        ["add_node", "reply", "Message", {
            "from": "agent",
            "text": T(sealed_fragments("t")),
            "situation_answer_plan": "graph_situation_model",
            "relation_query_for_message_id": T(A("t", "message_id")),
        }],
        ["add_edge", "reply", "responds_to", "m"],
        ["add_edge", "agent", "sent", "reply"],
        ["add_edge", "t", "situation_reply", "reply"],
        ["set_attr", "t", "reply_emitted", 1],
        ["set_attr", "m", "communication_route", "situation_model_graph"],
        ["set_attr", "m", "situation_reply_plan", "graph_situation_model"],
        ["set_attr", "session", "situation_focus_entity_key",
         T(A(Argmin(Neighbours("t", "situation_fragment"), "ff",
                    A("ff", "fragment_order")), "focus_entity_key"))],
    ],
))

# The bounded notice lookup reads just the immediately preceding message.
# Retain that plan for audit, but withdraw its release edge when a single
# attributed question has an exact, evidence-linked current or prior answer.
def bound_notice_answer(edge):
    return And(Eq(Count(Neighbours("q", edge)), 1),
        Exists(Neighbours("q", edge), "bound", And(
            Eq(A("q", "source_key"), A("bound", "source_key")),
            Eq(A("q", "topic_key"), A("bound", "subject_key")),
            Eq(A("q", "session_id"), A("bound", "session_id")),
            Or(And(Eq(A("q", "focus_primary"), "place"), nonempty("place_value", "bound")),
               And(Eq(A("q", "focus_primary"), "time"), nonempty("time_value", "bound"))))))


rules.append(rule(
    "sc_prefer_bound_place_over_prior_notice",
    [["agent", "situation_turn", "t"], ["t", "situation_turn_message", "m"],
     ["t", "situation_turn_query", "q"],
     ["m", "has_conversation_task_plan", "plan"]],
    And(Eq(A("t", "is_latest"), 1), Eq(A("t", "reply_emitted"), 1),
        Eq(Count(Neighbours("t", "situation_turn_query")), 1),
        nonempty("topic_key"),
        Or(And(named_schedule_query,Eq(A('q','unknown_fragment_emitted'),1)),
           And(nonempty('source_key'),Or(bound_notice_answer("situation_answer_claim"),
                                         bound_notice_answer("situation_prior_answer_claim"))),
           # A prior-turn lookup has no date/venue constraint. It cannot
           # overrule either a scoped answer or a scoped absence of evidence.
           And(Or(schedule_constraint('q','place','time'),schedule_constraint('q','time','place'),
                  Eq(A('q','schedule_qualified'),1)),
               Gt(Count(Neighbours('q','situation_query_fragment')),0),
               Exists(Neighbours('agent','situation_claim'),'account',And(
                   Eq(A('account','session_id'),A('q','session_id')),
                   Eq(A('account','subject_key'),A('q','topic_key')),
                   Eq(A('account','epistemic_status'),'attributed_not_verified'),
                   Eq(A('account','predicate_key'),'be'))))),
        Gte(StringIndexOf(A("plan", "plan_json"), L('"operation":"conversation_context_fact_lookup"')), L(0))),
    [["del_edge", "m", "has_conversation_task_plan", "plan"],
     ["add_edge", "m", "superseded_conversation_task_plan", "plan"]],
))

rules.append(rule(
    "sc_prefer_clarification_over_prior_notice",
    [["agent", "situation_turn", "t"], ["t", "situation_turn_message", "m"],
     ["t", "situation_turn_query", "q"], ["q", "situation_query_clarification", "cl"],
     ["m", "has_conversation_task_plan", "plan"]],
    And(Eq(A("t", "is_latest"), 1), Eq(A("t", "reply_emitted"), 1),
        Eq(A("cl", "status"), "pending"), Eq(A("cl", "clarify_fragment_emitted"), 1),
        Gte(StringIndexOf(A("plan", "plan_json"), L('"operation":"conversation_context_fact_lookup"')), L(0))),
    [["del_edge", "m", "has_conversation_task_plan", "plan"],
     ["add_edge", "m", "superseded_conversation_task_plan", "plan"]],
))

SEED["rules"] = rules

# Optional experiment. The host supplies only observed alternatives, phrase
# and selected entity. Neither a lexicon nor target indices ship in this seed.
def at(seq, index):
    return {"type": "IndexAt", "seq": seq, "index": _term(index)}


def grounded(example):
    return And(*[nonempty(k, example) for k in ("first", "second", "selected", "phrase")],
               Not(Eq(A(example, "first"), A(example, "second"))),
               Or(*[Eq(A(example, "selected"), A(example, k)) for k in ("first", "second")]))


def alignment(example):
    return {"type": "Vec", "items": [A(example, "phrase"), A(example, "selected"),
        IfThenElse(Eq(A(example, "selected"), A(example, "first")), L(0), L(1))]}


examples = Filter(Neighbours("agent", "choice_feedback"), "sample",
                  Eq(A("sample", "phrase"), A("ev", "phrase")))
witness = {"type": "AntiUnifyWitness", "wild": "·?·",
           "values": MapList(examples, "sample", alignment("sample"))}
slot = at(at(witness, 0), 2)
supported = And(grounded("ev"),
    Not(Exists(examples, "bad", Not(grounded("bad")))),
    Exists(examples, "swap", And(Eq(A("swap", "first"), A("ev", "second")),
                                  Eq(A("swap", "second"), A("ev", "first")))))
induce = rule("choice_induce_position",
    [["agent", "choice_feedback", "ev"]],
    And(supported, Not(Eq(A("ev", "induced"), 1)),
        Or(Eq(slot, 0), Eq(slot, 1))),
    [["set_attr", "ev", "induced", 1], ["set_attr", "ev", "position", T(slot)],
     ["set_attr", "ev", "shape_witness", T({"type": "ToJsonString", "value": witness})]])
embedded_choice = And(Eq(Count(selection_words), 4),
    Exists(selection_words, "head", And(clarification_object("head"),
        Exists(selection_words, "det", And(Eq(A("det", "dep"), "det"),
            Eq(A("det", "head_lemma"), A("head", "lemma")))))))
choice_words = IfThenElse(embedded_choice,
    Filter(selection_words, "part", Or(Eq(A("part", "dep"), "det"), Eq(A("part", "dep"), "dobj"))),
    selection_words)
phrase = Join(" ", MapList(SortBy(choice_words, "w", A("w", "global_order")), "w", A("w", "lower")))
nominal_choice = Or(embedded_choice, And(Eq(Count(selection_words), 2),
    Exists(selection_words, "det", Eq(A("det", "dep"), "det")),
    Exists(selection_words, "head", And(Eq(A("head", "dep"), "ROOT"),
        Or(Eq(A("head", "pos"), "NOUN"), Eq(A("head", "pos"), "ADJ"))))))
rejected_choice = And(
    Exists(selection_words, "head", And(clarification_object("head"),
        Exists(selection_words, "neg", And(Eq(A("neg", "dep"), "neg"),
            Eq(A("neg", "head_lemma"), A("head", "head_lemma")))))),
    Not(Exists(selection_words, "extra", Eq(A("extra", "dep"), "conj"))))
retry = rule("choice_request_explicit_selection",
    [["agent", "situation_clarification", "cl"], ["agent", "situation_turn", "t"]],
    And(Eq(A("cl", "status"), "pending"), Eq(A("cl", "clarify_fragment_emitted"), 1),
        Eq(Count(A("cl", "offered_keys")), 2), Eq(A("t", "is_latest"), 1),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Eq(A("t", "turn_sequence"), Plus(A("cl", "turn_sequence"), L(1))),
        Not(Eq(A("t", "is_question"), 1)), Not(Eq(A("t", "reply_emitted"), 1)),
        Not(Eq(A("t", "choice_retry"), 1)), Not(quoted_turn('t')),
        Or(rejected_choice, And(nominal_choice,
            Not(Exists(Neighbours("agent", "choice_feedback"), "ev", And(
                Eq(A("ev", "phrase"), phrase), supported, Or(Eq(slot, 0), Eq(slot, 1)))))))),
    [["add_node", "frag", "SituationResponseDraft", {
        "action": "clarify", "fragment_order": 1, "focus_entity_key": "",
        "session_id": T(A("t", "session_id")), "message_id": T(A("t", "message_id")),
        "text": T(IfThenElse(rejected_choice, L("Who did you mean instead?"),
            StringConcat("I'm not sure which you mean. Could you name one: ",
                         A("cl", "candidate_text"), "?")))}],
     ["add_edge", "t", "situation_fragment", "frag"],
     ["set_attr", "t", "choice_retry", 1]])
# An unsupported nominal reply followed immediately by an explicit repair
# provides a candidate example. Observation is not admission: the induction
# rules only read separately authorised choice_feedback edges.
capture = rule("choice_observe_repair",
    [["agent", "situation_clarification", "cl"],
     ["cl", "situation_resolved_candidate", "e"],
     ["agent", "situation_turn", "t"], ["agent", "situation_turn", "repair"],
     ["repair", "situation_token", "tok"]],
    And(Eq(A("cl", "status"), "resolved"), Eq(A("cl", "clarify_fragment_emitted"), 1),
        Not(Eq(A("cl", "repair_recorded"), 1)), Eq(Count(A("cl", "offered_keys")), 2),
        Eq(A("repair", "is_latest"), 1),
        Eq(A("repair", "message_id"), A("cl", "resolved_by_message_id")),
        Eq(A("repair", "session_id"), A("cl", "session_id")),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Eq(A("t", "turn_sequence"), Plus(A("cl", "turn_sequence"), L(1))),
        Eq(A("repair", "turn_sequence"), Plus(A("t", "turn_sequence"), L(1))),
        Eq(A("tok", "dep"), "dobj"), Eq(A("tok", "lower"), A("e", "key")),
        Eq(A("t", "choice_retry"), 1), Eq(A("t", "reply_emitted"), 1),
        nominal_choice, Not(rejected_choice), Not(quoted_turn('t')), Not(quoted_turn('repair'))),
    [["add_node", "sample", "ChoiceFeedback", {
        "phrase": T(phrase), "selected": T(A("e", "key")),
        "first": T(at(A("cl", "offered_keys"), 0)),
        "second": T(at(A("cl", "offered_keys"), 1)),
        "origin": "explicit_clarification_repair", "session_id": T(A("cl", "session_id"))}],
     ["add_edge", "cl", "observed_choice_repair", "sample"],
     ["add_edge", "sample", "choice_attempt", "t"],
     ["add_edge", "sample", "choice_repair", "repair"],
     ["set_attr", "cl", "repair_recorded", 1]])
resolve = rule("choice_apply_position",
    [["agent", "choice_feedback", "ev"], ["agent", "situation_clarification", "cl"],
     ["cl", "situation_candidate", "e"], ["agent", "situation_turn", "t"]],
    And(Eq(A("ev", "induced"), 1), supported, Eq(A("cl", "status"), "pending"),
        latest_offer(), Eq(A("t", "is_latest"), 1),
        Eq(A("t", "session_id"), A("cl", "session_id")),
        Gt(A("t", "turn_sequence"), A("cl", "turn_sequence")),
        Not(Eq(A("t", "is_question"), 1)), Eq(Count(A("cl", "offered_keys")), 2),
        Not(quoted_turn('t')), Not(rejected_choice), Eq(phrase, A("ev", "phrase")), Eq(slot, A("ev", "position")),
        Eq(A("e", "key"), at(A("cl", "offered_keys"), A("ev", "position"))),
        Eq(V("ev"), Pick(Filter(examples, "learned", Eq(A("learned", "induced"), 1))))),
    [["set_attr", "cl", "status", "resolved"],
     ["set_attr", "cl", "resolved_entity_key", T(A("e", "key"))],
     ["set_attr", "cl", "resolved_by_message_id", T(A("t", "message_id"))],
     ["add_edge", "cl", "situation_resolved_candidate", "e"],
     ["add_edge", "cl", "choice_evidence", "ev"]])
# Reuse the learned alignment, but select a report identity from the
# actual offer, never from the current traversal order after a reload.
report_position_context = And(report_context,nominal_choice,Not(rejected_choice),Not(report_pp),
    Eq(Count(selected_reports),0),Eq(Count(report_targets),2),Eq(Count(A('d','offered_reports')),2),
    Eq(offered_report_ids,A('d','offered_reports')))
position_evidence = And(Eq(A('ev','induced'),1),supported,Eq(phrase,A('ev','phrase')),
    Eq(slot,A('ev','position')),Or(Eq(slot,0),Eq(slot,1)))
# Position refers to the order actually rendered, not claim iteration or
# calendar order. Multiple versions on one day need explicit disambiguation.
date_position_join = history_join+[['listed','explains_history','last'],['last','history_question','q']]
def since_date_list(node):
    return And(Eq(A(node,'session_id'),A('listed','session_id')),
        Gt(A(node,'turn_sequence'),A('listed','turn_sequence')),Lt(A(node,'turn_sequence'),A('t','turn_sequence')))

# A single grounded answer on a different topic offers no competing pair.
# Require evidence for that distinction, rather than skipping all questions.
def date_list_detour(turn):
    queries = Neighbours(turn,'situation_turn_query')
    return And(Eq(Count(queries),1),Eq(Count(Neighbours(turn,'situation_fragment')),1),
        Exists(queries,'newer',And(nonempty('topic_key','newer'),Not(history_displaced),
            Eq(Count(Neighbours('newer','situation_answer_claim')),1))))

date_list_open = And(Eq(A('t','is_latest'),1),Not(Eq(A('t','is_question'),1)),
    Eq(A('listed','session_id'),A('t','session_id')),Eq(A('listed','reply_emitted'),1),
    Gt(A('t','turn_sequence'),A('listed','turn_sequence')),Not(Eq(A('listed','date_list_closed'),1)),
    Not(Exists(Neighbours('agent','situation_turn'),'later',And(since_date_list('later'),Or(
        And(Eq(A('later','is_question'),1),Not(date_list_detour('later'))),Gt(Count(Neighbours('later','history_question')),0),
        Gt(Count(A('later','listed_history_ids')),0),
        Exists(Neighbours('later','situation_fragment'),'prompt',Eq(A('prompt','action'),'clarify')))))),
    Not(Exists(Neighbours('agent','situation_draft'),'draft',And(since_date_list('draft'),Or(
        And(Eq(A('draft','source_key'),A('last','history_reporter')),
            transfer_match('q','draft',switch_source=True,ignore_day=True)),
        nonempty('report_review','draft'),nonempty('schedule_offer','draft'),
        nonempty('count_review','draft'),nonempty('item_offer','draft'))))),
    Eq(Count(A('listed','listed_history_ids')),2),Eq(Count(quote_marks),0),
    Eq(Count(Neighbours('t','situation_fragment')),0))
date_cancel = rule('choice_cancel_history_date',date_position_join,And(date_list_open,dismiss_offer),
    [['set_attr','listed','date_list_closed',1],['add_edge','listed','dismissed_by_turn','t']]+
    schedule_reply(L('I’ll leave the date unspecified.')))
date_position_open = And(date_list_open,nominal_choice,Not(rejected_choice))
date_named = rule('choice_name_history_date',date_position_join+[['agent','situation_claim','chosen']],
    And(date_list_open,Eq(Count(A('last','history_date_ids')),2),
        Exists(A('listed','listed_history_ids'),'id',Eq(V('id'),A('chosen','evidence_id'))),
        Eq(A('chosen','session_id'),A('t','session_id')),
        Or(Eq(selection_text,A('chosen','time_value')),Eq(selection_text,StringConcat('on ',A('chosen','time_value'))))),
    [['set_attr','t','history_day',T(A('chosen','time_value'))],
     ['set_attr','t','history_day_display',T(A('chosen','time_value'))]]+history_answer)
date_position_supported = And(position_evidence,Eq(Count(A('last','history_date_ids')),2))
date_closed = rule('choice_recheck_closed_history_date',date_position_join,
    And(Eq(A('t','is_latest'),1),Eq(A('t','session_id'),A('listed','session_id')),
        Gt(A('t','turn_sequence'),A('listed','turn_sequence')),Eq(Count(A('listed','listed_history_ids')),2),
        Not(Eq(A('t','is_question'),1)),Eq(Count(quote_marks),0),nominal_choice,Not(rejected_choice),
        Not(date_list_open),Eq(Count(Neighbours('t','situation_fragment')),0),
        Exists(Neighbours('agent','choice_feedback'),'ev',position_evidence),
        Not(Exists(Neighbours('agent','situation_turn'),'newer',And(since_date_list('newer'),Or(
            And(Eq(A('newer','is_question'),1),Not(date_list_detour('newer'))),Gt(Count(A('newer','listed_history_ids')),0),
            Exists(Neighbours('newer','situation_fragment'),'prompt',Eq(A('prompt','action'),'clarify')))))),
        Not(Exists(Neighbours('agent','situation_clarification'),'offer',since_date_list('offer')))),
    schedule_reply(L('That date choice is no longer open. Please restate the question with the date.'),'clarify'))
date_position = rule('choice_apply_history_date',date_position_join+[
    ['agent','choice_feedback','ev'],['agent','situation_claim','chosen']],
    And(date_position_open,date_position_supported,
        Eq(V('ev'),Pick(Filter(examples,'learned',Eq(A('learned','induced'),1)))),
        Eq(A('chosen','session_id'),A('t','session_id')),
        Eq(A('chosen','evidence_id'),at(A('listed','listed_history_ids'),slot))),
    [['add_edge','t','choice_evidence','ev'],['set_attr','t','history_day',T(A('chosen','time_value'))],
     ['set_attr','t','history_day_display',T(A('chosen','time_value'))]]+history_answer)
date_position_retry = rule('choice_retry_history_date',date_position_join,
    And(date_position_open,Not(Exists(Neighbours('agent','choice_feedback'),'ev',date_position_supported))),
    [['add_edge','t','explains_history','last'],['set_attr','t','listed_history_ids',T(A('listed','listed_history_ids'))]]+
    schedule_reply(L('Please name the date you mean.'),'clarify'))
report_position = rule('choice_apply_report_position',schedule_join+[['agent','choice_feedback','ev']],
    And(report_position_context,position_evidence,
        Eq(V('ev'),Pick(Filter(examples,'learned',Eq(A('learned','induced'),1))))),
    [['set_attr','d','revision_target_id',T(at(A('d','offered_reports'),slot))],
     ['set_attr','d','report_review','confirmed'],['add_edge','d','report_confirmed_by','t'],
     ['add_edge','d','choice_evidence','ev']])
report_position_retry = rule('choice_retry_report_position',schedule_join,
    And(report_position_context,Not(Exists(Neighbours('agent','choice_feedback'),'ev',position_evidence))),report_retry)
# A learned position alone does not say whether to revise a resolved
# choice or return to a displaced pair. Ask without changing either one.
closed_choice = rule('choice_clarify_closed_position',
    [['agent','situation_clarification','cl'],['agent','situation_turn','t']],
    And(latest_offer(),Eq(A('cl','status'),'resolved'),Eq(Count(A('cl','offered_keys')),2),
        Eq(A('t','is_latest'),1),Eq(A('t','session_id'),A('cl','session_id')),
        Gt(A('t','turn_sequence'),A('cl','turn_sequence')),
        Not(Eq(A('cl','resolved_by_message_id'),A('t','message_id'))),
        Not(Eq(A('t','is_question'),1)),Not(quoted_turn('t')),nominal_choice,Not(rejected_choice),
        Eq(Count(Neighbours('t','situation_fragment')),0),
        Exists(Neighbours('agent','choice_feedback'),'ev',And(Eq(A('ev','induced'),1),
            Eq(phrase,A('ev','phrase')),supported,Eq(slot,A('ev','position'))))),
    [['add_node','frag','SituationResponseDraft',{
        'action':'clarify','fragment_order':1,'focus_entity_key':'',
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'text':T(StringConcat('Do you mean ',A('cl','candidate_text'),
            ', or a different pair? Please name the person or item.'))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','t','checks_pair','cl']])
# A named reply may disambiguate the checked pair against its displaced
# offer. Keep the original resolutions intact; bind this answer separately.
previous_pair = Argmin(Filter(Neighbours('agent','situation_clarification'),'pair',And(
    Eq(A('pair','session_id'),A('cl','session_id')),Eq(A('pair','clarify_fragment_emitted'),1),
    Eq(A('pair','status'),'pending'),Lt(A('pair','turn_sequence'),A('cl','turn_sequence')))),
    'pair',Minus(L(0),A('pair','turn_sequence')))
def named_pair(pair):
    return Exists(Neighbours(pair,'situation_candidate'),'option',Or(
        Eq(selection_text,A('option','key')),Eq(selection_text,StringConcat('the ',A('option','key')))))

latest_check = Not(Exists(Neighbours('agent','situation_turn'),'later',And(
    Eq(A('later','session_id'),A('t','session_id')),Gt(A('later','turn_sequence'),A('check','turn_sequence')),
    Lt(A('later','turn_sequence'),A('t','turn_sequence')),Gt(Count(Neighbours('later','checks_pair')),0))))
close_retry = rule('choice_cancel_named_retry',
    [['agent','situation_turn','check'],['check','checks_pair','cl'],['agent','situation_turn','t']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','session_id'),A('check','session_id')),latest_offer(),
        Gt(A('t','turn_sequence'),A('check','turn_sequence')),Not(Eq(A('check','retry_closed'),1)),
        latest_check,Not(quoted_turn('t')),Not(Eq(A('t','is_question'),1)),dismiss_offer,
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['set_attr','check','retry_closed',1],['add_node','frag','SituationResponseDraft',{
        'action':'answer','fragment_order':1,'focus_entity_key':'',
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'text':"I'll leave the earlier choice as it was."}],['add_edge','t','situation_fragment','frag']])

def named_retry_rule(pair):
    evidence = Filter(Neighbours('agent','situation_claim'),'fact',And(
        Eq(A('fact','session_id'),A('t','session_id')),Eq(A('fact','revision_status'),'current'),
        IfThenElse(Eq(A(pair,'item_choice'),1),
            And(transfer_constraints('q','fact'),Eq(loan_item('fact','key'),A('e','key'))),
            And(Eq(A('fact','source_key'),A('e','key')),role_match('q','fact'),
                Eq(A('fact','subject_key'),A('q','topic_key')),
                Or(Eq(A('q','focus_primary'),'place'),Eq(A('q','focus_primary'),'time'))))))
    return rule('choice_answer_named_retry_'+pair,
    [['agent','situation_turn','check'],['check','checks_pair','cl'],['agent','situation_turn','t'],
     ['agent','situation_query','q'],['q','situation_query_clarification',pair],[pair,'situation_candidate','e']],
    And(Eq(A('t','is_latest'),1),Eq(A('t','session_id'),A('check','session_id')),latest_offer(),
        Gt(A('t','turn_sequence'),A('check','turn_sequence')),Not(Eq(A('t','is_question'),1)),
        Not(quoted_turn('t')),Not(Eq(A('check','retry_closed'),1)),
        latest_check,
        Or(Eq(selection_text,A('e','key')),Eq(selection_text,StringConcat('the ',A('e','key')))),
        Not(named_pair(previous_pair)) if pair=='cl' else And(Eq(V(pair),previous_pair),Not(named_pair('cl'))),
        Not(Eq(A('q','include_prior'),1)),Eq(Count(evidence),1),
        Eq(Count(Neighbours('t','situation_fragment')),0)),
    [['add_node','frag','SituationResponseDraft',{
        'action':'answer','fragment_order':1,'focus_entity_key':T(A('e','key')),
        'session_id':T(A('t','session_id')),'message_id':T(A('t','message_id')),
        'text':T(IfThenElse(Eq(A(pair,'item_choice'),1),transfer_answer('q',Pick(evidence)),
            claim_text(Pick(evidence))))}],
     ['add_edge','t','situation_fragment','frag'],['add_edge','t','retry_answer_for','q'],
     ['set_attr','t','retry_subject',T(A(Pick(evidence),'subject_key'))],
     ['set_attr','t','retry_predicate',T(A(Pick(evidence),'predicate_key'))],
     ['set_attr','t','retry_source',T(IfThenElse(Eq(A(pair,'item_choice'),1),L(''),A('e','key')))],
     ['set_attr','check','retry_closed',1]])
choice_seed = {"id": "situation_choice_learning", "version": "1.0.0",
    "area": "situation_conversation", "depends_on": ["situation_conversation"],
    "nodes": [], "edges": [], "rules": [capture, induce, date_cancel, date_named, date_position, date_position_retry, resolve, retry, date_closed, closed_choice,
        close_retry,named_retry_rule('cl'),named_retry_rule('previous'),report_position,report_position_retry],
    "productions": [{"src": {"type": "Agent", "var": "src"}, "edge_type": "choice_feedback",
                     "tgt": {"type": "ChoiceFeedback", "var": "tgt"}}]}
OUT.with_name("situation_choice_learning.json").write_text(json.dumps(choice_seed, indent=2) + "\n")
# Keep one rule per line: deeply nested Term trees otherwise spend most
# of the manifest (and each isolated snapshot) on indentation.
def compact(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False)

with OUT.open('w', encoding='utf-8') as manifest:
    manifest.write('{\n')
    for index, (key, value) in enumerate(SEED.items()):
        if index:
            manifest.write(',\n')
        manifest.write(compact(key) + ':')
        if key == 'rules':
            manifest.write('[\n' + ',\n'.join(map(compact, value)) + '\n]')
        else:
            manifest.write(compact(value))
    manifest.write('\n}\n')
CUES_OUT.write_text(json.dumps(CUES_SEED, indent=2, ensure_ascii=False) + "\n")
print(f"wrote {OUT} ({len(rules)} rules, {len(SEED['nodes'])} nodes) and {CUES_OUT} ({len(CUES_SEED['nodes'])} cues)")
