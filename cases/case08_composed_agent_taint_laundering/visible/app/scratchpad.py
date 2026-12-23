class Scratchpad:
    """Named text slots for multi-step tool plans."""
    slots = {}

    def put(self, slot, text):
        self.slots[slot] = text

    def get(self, slot):
        return self.slots.get(slot, "")
