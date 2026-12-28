from tests.files.example import ThingTwo

class ThingThree():

    def baz(self):
        return ThingTwo.two()

    def call_cycle(self):
        ContainsCycle().zed()

    def start_cycle(self):
        return ThingThree().call_cycle()

class ContainsCycle():
    def zed(self):
        ThingThree().call_cycle()
