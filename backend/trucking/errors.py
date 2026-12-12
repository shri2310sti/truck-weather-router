class UpstreamError(Exception):
    """A third-party API (geocoding / routing / weather) failed."""


class UserInputError(Exception):
    pass
