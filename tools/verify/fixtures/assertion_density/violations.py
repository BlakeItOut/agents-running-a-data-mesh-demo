"""Each Power-of-10 rule fails here. The sensor must name file, rule, and line."""


def add_error(error_type, message):
    return {"type": error_type, "message": message}


def consume(records):
    for record in records:
        record["seen"] = True


def swallow(path):
    try:
        open(path, encoding="utf-8").read()
    except Exception:
        return None


def boom():
    raise Exception("undifferentiated failure")


def vacuous(value):
    assert True
    assert 1 == 1
    return value


def weak_waiver(value):
    # assertion-waiver: later
    return value
