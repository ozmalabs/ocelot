"""Validate and marshal typed collection examples. Program search lives in function_practice."""
from domains.function_practice import _identifier


def _name(value, *, function=False):
    _identifier(value, function=function)
    if value in {"tuple", "zip"} or len(value) > 64:
        raise ValueError("use up to 64 characters without shadowing tuple or zip")


def layout(name, parameters, config):
    if (not isinstance(config, dict) or set(config) - {"fields", "zipped", "tuple", "record"}
            or not isinstance(config.get("fields"), (list, tuple)) or not 1 <= len(config["fields"]) <= 3):
        raise ValueError("give one to three collection fields with optional record, zipped and tuple settings")
    fields = []
    _name(name, function=True)
    if "record" in config:
        _name(config["record"])
        if config.get("zipped") or config["record"] in parameters:
            raise ValueError("use a distinct record variable for one sequence of dictionaries")
    for variable in parameters:
        _name(variable)
    for item in config["fields"]:
        if not isinstance(item, (list, tuple)) or len(item) != 2 or item[1] not in ("text", "integer"):
            raise ValueError("each field needs a name and type text or integer")
        if "record" in config:
            if not isinstance(item[0], str) or not item[0] or not item[0].isprintable() or len(item[0].encode()) > 64:
                raise ValueError("give a nonempty printable record key up to 64 bytes")
        else:
            _name(item[0])
        fields.append(tuple(item))
    names = [key for key, _ in fields] + list(parameters)
    if len(set(names)) != len(names):
        raise ValueError("field and parameter names must be distinct")
    zipped, as_tuple = config.get("zipped", False), config.get("tuple", False)
    if type(zipped) is not bool or type(as_tuple) is not bool:
        raise ValueError("zipped and tuple must be booleans")
    if zipped and (len(parameters) < 2 or len(fields) != 2):
        raise ValueError("zip takes two input sequences and two fields")
    result = dict(fields=fields, zipped=zipped, tuple=as_tuple)
    if "record" in config:
        result["record"] = config["record"]
    return result


def _cell(value, kind=None):
    number = type(value) is int and abs(value) < 2**31
    text = isinstance(value, str) and value.isprintable() and len(value.encode()) <= 128
    if not (number and kind != "text" or text and kind != "integer"):
        raise ValueError("expected the declared integer or printable text up to 128 bytes")
    return value


def _sequence(values):
    if not isinstance(values, (list, tuple)) or len(values) > 32:
        raise ValueError("give a sequence of at most 32 items")
    return values


def _entry(item, schema):
    if type(item) is not dict or item.keys() != schema.keys():
        raise ValueError("give a dictionary with exactly the declared keys for each record")
    return {key: _cell(value, schema[key]) for key, value in item.items()}


def output(values, config, *, mapping):
    if not mapping:
        return [_cell(value) for value in _sequence(values)]
    schema = dict(config["fields"])
    if "record" not in config or config["tuple"] or "text" not in schema.values():
        raise ValueError("a dictionary result needs a record with a text field and no tuple setting")
    if type(values) is not dict or len(values) > 32:
        raise ValueError("give a dictionary with at most 32 entries")
    return {_cell(key, "text"): _entry(value, schema) if isinstance(value, dict) else _cell(value)
            for key, value in values.items()}


def point(parameters, config, data):
    if not isinstance(data, dict) or set(data) != set(parameters):
        raise ValueError("give exactly the named collection inputs")
    fields, zipped = config["fields"], config["zipped"]
    scalars = parameters[2 if zipped else 1:]
    row = {name: _cell(data[name], "integer") for name in scalars}
    if "record" in config:
        schema = dict(fields)
        row[parameters[0]] = [_entry(item, schema) for item in _sequence(data[parameters[0]])]
        return row
    if zipped or len(fields) == 1:
        for name, (_, kind) in zip(parameters, fields):
            row[name] = [_cell(v, kind) for v in _sequence(data[name])]
        return row
    rows = row[parameters[0]] = []
    for entry in _sequence(data[parameters[0]]):
        if not isinstance(entry, (list, tuple)) or len(entry) != len(fields):
            raise ValueError("give one value per declared field")
        rows.append([_cell(v, kind) for v, (_, kind) in zip(entry, fields, strict=True)])
    return row


def observations(parameters, config, examples):
    if not isinstance(examples, (list, tuple)) or not 1 <= len(examples) <= 32:
        raise ValueError("supply 1 to 32 collection examples")
    rows = []
    for row in examples:
        if not isinstance(row, dict) or set(row) != {"inputs", "output"}:
            raise ValueError("give named inputs and one output per example")
        if not rows:
            mapping = isinstance(row["output"], dict)
        label = output(row["output"], config, mapping=mapping)
        rows.append(dict(inputs=point(parameters, config, row["inputs"]), output=label))
    return rows


def probes(parameters, config, values):
    if values is None:
        return None
    return [point(parameters, config, row) for row in _sequence(values)]
