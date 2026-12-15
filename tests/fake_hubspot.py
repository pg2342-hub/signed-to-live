"""An in-memory stand-in for the parts of the HubSpot API the autopilot calls, so CI can run every pass without a token."""

import itertools
import re


class FakeHttp:
    def __init__(self):
        self.objects = {}  # (type, id) -> properties
        self.assoc = set()  # (type, id, type, id), stored both ways
        self.pipelines = []
        self.ids = itertools.count(100)
        self.calls = 0

    def __call__(self, method, path, json=None, params=None):
        self.calls += 1
        if path == "/crm/v3/pipelines/tickets":
            if method == "GET":
                return {"results": self.pipelines}
            p = {
                "id": str(next(self.ids)),
                "label": json["label"],
                "stages": [{"id": str(next(self.ids)), "label": s["label"]} for s in json["stages"]],
            }
            self.pipelines.append(p)
            return p
        m = re.fullmatch(r"/crm/v3/objects/(\w+)/search", path)
        if m:
            obj = m.group(1)
            res = []
            for (t, i), props in self.objects.items():
                if t == obj and all(
                    props.get(f["propertyName"]) == f["value"] for f in json["filterGroups"][0]["filters"]
                ):
                    res.append({"id": i, "properties": dict(props)})
            return {"results": res}
        m = re.fullmatch(r"/crm/v3/objects/(\w+)", path)
        if m and method == "POST":
            i = str(next(self.ids))
            self.objects[(m.group(1), i)] = dict(json["properties"])
            return {"id": i, "properties": json["properties"]}
        m = re.fullmatch(r"/crm/v3/objects/(\w+)/(\d+)", path)
        if m and method == "PATCH":
            self.objects[(m.group(1), m.group(2))].update(json["properties"])
            return {}
        m = re.fullmatch(r"/crm/v4/objects/(\w+)/(\d+)/associations/default/(\w+)/(\d+)", path)
        if m:
            a, ai, b, bi = m.groups()
            self.assoc |= {(a, ai, b, bi), (b, bi, a, ai)}
            return {}
        m = re.fullmatch(r"/crm/v4/objects/(\w+)/(\d+)/associations/(\w+)", path)
        if m:
            a, ai, b = m.groups()
            return {"results": [{"toObjectId": int(x[3])} for x in sorted(self.assoc) if x[:3] == (a, ai, b)]}
        raise AssertionError(f"unexpected call {method} {path}")
