from enum import Enum

import numpy as np
from numpy.typing import NDArray

class ImageFormat(Enum):
    SRGB = 1

class Image:
    def __init__(self, image_format: ImageFormat, data: NDArray[np.uint8]) -> None: ...
    def numpy_view(self) -> NDArray[np.float32] | NDArray[np.uint8]: ...
