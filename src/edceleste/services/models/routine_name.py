from enum import StrEnum


class RoutineName(StrEnum):
    """Multi step routines. RequestDocking asks the station for permission to
    dock by operating the left panel, it takes up to half a minute and returns
    the answer of the station."""

    REQUEST_DOCKING = "RequestDocking"
