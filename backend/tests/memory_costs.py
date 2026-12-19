import math
import tracemalloc
from collections.abc import Callable

MEGABYTE = 1024 * 1024
MEMORY_CEILING_FACTOR = 1.5
SMALLEST_MEMORY_CEILING_MEGABYTES = 4
LARGEST_MEMORY_CEILING_MEGABYTES = 200


def memory_ceiling_megabytes(measured_peak_megabytes: float) -> int:
    ceiling = math.ceil(measured_peak_megabytes * MEMORY_CEILING_FACTOR)
    return min(max(ceiling, SMALLEST_MEMORY_CEILING_MEGABYTES), LARGEST_MEMORY_CEILING_MEGABYTES)


def peak_megabytes(action: Callable[[], None]) -> float:
    tracemalloc.start()
    try:
        action()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return peak / MEGABYTE
