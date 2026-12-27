"""A larger example program used to generate the example call tree.

The tests analyze this file and write the call tree rooted at ``main`` to
``tests/assets/tree_example.html``. Every function and method name in this
file is unique so the name-based call resolver matches them unambiguously,
and calls are made through attributes (``self.method()``, ``instance.method()``)
so the analyzer records them.
"""


class Formatter():
    def strip_space(self, value):
        return value.strip()

    def lower_case(self, value):
        return value.lower()

    def pad(self, value, width):
        return value.rjust(width)

    def compose(self, value):
        stripped = self.strip_space(value)
        lowered = self.lower_case(stripped)
        return self.pad(lowered, 20)


class Validator():
    def is_present(self, value):
        return bool(value)

    def check_format(self, present, value):
        return present

    def is_valid(self, value):
        present = self.is_present(value)
        return self.check_format(present, value)

    def ensure_length(self, ok, value):
        return ok

    def validate_all(self, value):
        ok = self.is_valid(value)
        return self.ensure_length(ok, value)


class Storage():
    def open_connection(self):
        return "connection"

    def read(self, key):
        connection = self.open_connection()
        return connection

    def write(self, key, value):
        return self.read(key)


class Pipeline():
    def compose_input(self, value):
        formatter = Formatter()
        return formatter.compose(value)

    def transform_value(self, value):
        validator = Validator()
        return validator.validate_all(value)

    def run_validation(self, value):
        return self.transform_value(value)

    def store(self, value):
        storage = Storage()
        return storage.write("key", value)

    def finish(self, value):
        return self.summarize(value)

    def summarize(self, value):
        return value

    def prepare(self, value):
        composed = self.compose_input(value)
        return self.run_validation(composed)

    def run(self, value):
        prepared = self.prepare(value)
        stored = self.store(prepared)
        return self.finish(stored)


def main():
    pipeline = Pipeline()
    return pipeline.run("  Example  ")
