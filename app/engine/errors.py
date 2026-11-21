"""Errors the engine raises. Part of the Apache-2.0 engine (ADR 014): no imports from the rest of Mosa."""


class Unsupported(ValueError):
    """The company cannot be valued by design (no usable US-GAAP revenue, shares or equity). The data layer's own
    Unsupported (app.data.errors) subclasses this, so `except app.engine.errors.Unsupported` catches both."""
    code = "unsupported"

    def __init__(self, message: str = ""):
        super().__init__(message)
        self.message = message
