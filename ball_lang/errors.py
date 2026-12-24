"""Error type shared by every part of BALL."""


class BallError(Exception):
    """A syntax or runtime error with an optional source position."""

    def __init__(self, phase, message, line=None, col=None):
        self.phase = phase
        self.message = message
        self.line = line
        self.col = col
        super().__init__(self._format())

    def _format(self):
        if self.line is not None and self.col is not None:
            return f"{self.phase} error at line {self.line}, column {self.col}: {self.message}"
        return f"{self.phase} error: {self.message}"

    def with_pos(self, line, col):
        """Attach a position if the error does not have one yet."""
        if self.line is None:
            self.line = line
            self.col = col
            self.args = (self._format(),)
        return self

    def __str__(self):
        return self._format()
