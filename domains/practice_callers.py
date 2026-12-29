"""Read direct Python call sites and the parent suite's existing line observations."""
import hashlib

from domains import binding_transfer, code_practice


def _functions(source, *, calls=False):
    _, root = code_practice._tree(source, "python", "checked file")
    symbols = code_practice._local_symbols(source, "python") if calls else {}
    definitions, sites = {}, []
    for outer in root.named_children:
        decorated = outer.type == "decorated_definition"
        node = outer.child_by_field_name("definition") if decorated else outer
        if not node or node.type != "function_definition":
            continue
        name = node.child_by_field_name("name").text.decode()
        body = hashlib.sha256(node.text).hexdigest()
        definitions.setdefault(name, []).append(dict(body=body, plain=not decorated))
        if not calls:
            continue
        locals_ = symbols.get((node.start_point.row + 1, name))
        if locals_ is None:
            continue
        todo = [node.child_by_field_name("body")]
        while todo:
            part = todo.pop()
            if part.type in ("function_definition", "class_definition", "decorated_definition", "lambda",
                             "list_comprehension", "set_comprehension", "dictionary_comprehension",
                             "generator_expression"):
                continue
            if part.type == "call":
                target = part.child_by_field_name("function")
                if target.type == "identifier":
                    word = target.text.decode()
                    sites.append(dict(caller=name, target=word, local=word in locals_,
                                      line=target.start_point.row + 1, column=target.start_point.column + 1))
            todo.extend(reversed(part.named_children))
    return definitions, sites


def inspect(world, request, path, before, after, observation, traces):
    original, calls = _functions(before, calls=True)
    revised, _ = _functions(after)
    def pins(source):
        return binding_transfer._sources([(path, hashlib.sha256(source.encode()).hexdigest())])

    review = binding_transfer._add(world, world.agent, "inspects_calls", "BindingCallReview",
                                   request=request, observation=observation, traces=traces,
                                   original=original, revised=revised, calls=calls, before=pins(before), after=pins(after))
    world.s.tick(max_steps=1024)
    report = world.s.node(review)["attrs"].get("result")
    if not report or report.get("status") != "observed":
        raise ValueError("the graph could not verify the call observations")
    return dict(review_id=review.value, **report)
