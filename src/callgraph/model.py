"""Definition model: functions (funct) and classes (cls).

A ``funct`` represents a single module-level function, or a method. A
``cls`` represents a class with a tuple of methods. Both carry an optional
``parent`` reference, a ``cycle`` flag (set when a call tree would recurse
back into itself), a ``cycle_target`` label naming the node a cycle loops
back to, the file they were parsed from and free-form ``info``.
"""


def restore_info(info):
    """Restore an ``info`` dict loaded from JSON.

    The JSON round-trip turns list values such as ``location`` into plain
    lists; callers expect tuples. ``None`` becomes ``{}``.
    """
    if not info:
        return {}
    info = dict(info)
    if isinstance(info.get('location'), list):
        info['location'] = tuple(info['location'])
    return info


class funct:
    """A single function definition."""

    def __init__(self, name, calls=None, from_file=None, info=None):
        self.name = name
        # Never mutate the caller's list — work on a copy.
        self.calls = list(calls) if calls else []
        # A function never calls itself; drop the self-reference if present.
        if self.name in self.calls:
            self.calls.remove(self.name)
        self.parent = None
        self.cycle = False
        self.cycle_target = None
        self.from_file = from_file
        self.info = info if info is not None else {}

        for c in self.calls:
            if isinstance(c, (cls, funct)):
                c.parent = self

    def to_dict(self):
        return {
            'name': self.name,
            'type': 'function',
            'calls': self.calls,
            'from_file': self.from_file,
            'info': self.info,
        }

    @classmethod
    def from_dict(klass, d):
        return klass(d['name'], calls=d['calls'], from_file=d.get('from_file'),
                     info=restore_info(d.get('info')))

    def __repr__(self):
        return "<funct(" + self.name + ")>"

    def is_function(self):
        return True

    def is_class(self):
        return False

    def set_calls(self, calls):
        self.calls = calls
        for c in self.calls:
            if isinstance(c, (cls, funct)):
                c.parent = self

    def ancestors(self):
        parents = [self]
        temp_parent = self.parent
        while temp_parent is not None:
            parents.append(temp_parent)
            temp_parent = temp_parent.parent
        return list(reversed(parents))

    def get_funct(self, name):
        return self

    def function_names(self):
        return [self.name]

    def __eq__(self, other):
        return type(other) == self.__class__ and other.name == self.name

    def __hash__(self):
        return hash((type(self).__name__, self.name))


class cls:
    """A class definition holding its methods."""

    def __init__(self, name, *functs, calls=None, from_file=None, info=None):
        self.name = name
        self.functs = functs
        self.calls = list(calls) if calls else []
        self.parent = None
        self.cycle = False
        self.cycle_target = None
        self.from_file = from_file
        self.info = info if info is not None else {}

        for c in self.calls:
            if isinstance(c, (cls, funct)):
                c.parent = self

    def __repr__(self):
        return "<cls(" + self.name + " functs:[" + ",".join(self.function_names()) + "])>"

    def to_dict(self):
        return {
            'name': self.name,
            'type': 'class',
            'from_file': self.from_file,
            'info': self.info,
            'functions': [f.to_dict() for f in self.functs],
        }

    @classmethod
    def from_dict(klass, d):
        return klass(
            d['name'],
            *[funct.from_dict(fd) for fd in d['functions']],
            from_file=d.get('from_file'),
            info=restore_info(d.get('info')),
        )

    def is_function(self):
        return False

    def is_class(self):
        return True

    def set_calls(self, calls):
        self.calls = calls
        for c in self.calls:
            if isinstance(c, (cls, funct)):
                c.parent = self

    def ancestors(self):
        parents = [self]
        temp_parent = self.parent
        while temp_parent is not None:
            parents.append(temp_parent)
            temp_parent = temp_parent.parent
        return list(reversed(parents))

    def function_names(self):
        return [f.name for f in self.functs]

    def get_funct(self, funct_name):
        return next((f for f in self.functs if f.name == funct_name), None)

    def __eq__(self, other):
        return type(other) == self.__class__ and \
            other.name == self.name and \
            self.function_names() == other.function_names()

    def __hash__(self):
        return hash((type(self).__name__, self.name, tuple(self.function_names())))
