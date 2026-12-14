from enum import StrEnum


class RoutineName(StrEnum):
    """Multi step routines. RequestDocking asks the station for permission to
    dock by operating the left panel, it takes up to half a minute and returns
    the answer of the station. PlotRoute plots a route to a star system in the
    galaxy map and returns the number of jumps, it needs the arguments
    {"system_name": "<the destination star system as the pilot said it>"}."""

    REQUEST_DOCKING = "RequestDocking"
    PLOT_ROUTE = "PlotRoute"
