import struct
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from glowly.vision.oklab import P3_TO_XYZ

Double = NDArray[np.float64]
Floating = NDArray[np.floating]
General = tuple[float, float, float, float, float, float, float]

HEADER_SIZE = 128
TAG_TABLE = HEADER_SIZE + 4
TAG_ENTRY_SIZE = 12
TYPE_HEADER_SIZE = 8
CURVE_DATA = 12
FIXED_SIZE = 4
SHORT_SIZE = 2
FIXED_ONE = 65536.0
U8_FIXED_ONE = 256.0
U16_MAX = 65535.0
SIGNATURE = b"acsp"
SIGNATURE_AT = slice(36, 40)
COLOR_SPACE_AT = slice(16, 20)
PCS_AT = slice(20, 24)
RGB_SPACE = b"RGB "
XYZ_PCS = b"XYZ "
XYZ_TYPE = b"XYZ "
CURVE_TYPE = b"curv"
PARAMETRIC_TYPE = b"para"
MATRIX_TYPE = b"sf32"
COLORANTS = ("rXYZ", "gXYZ", "bXYZ")
TONE_CURVES = ("rTRC", "gTRC", "bTRC")
ADAPTATION = "chad"
PARAMETER_COUNTS = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}
MIN_DETERMINANT = 1e-9
D50 = np.array([0.9642, 1.0, 0.8249])
D65 = P3_TO_XYZ.sum(axis=1)
BRADFORD = np.array(
    [
        [0.8951, 0.2664, -0.1614],
        [-0.7502, 1.7135, 0.0367],
        [0.0389, -0.0685, 1.0296],
    ]
)
D50_TO_D65 = np.linalg.inv(BRADFORD) @ np.diag((BRADFORD @ D65) / (BRADFORD @ D50)) @ BRADFORD


class CurveKind(StrEnum):
    GAMMA = "gamma"
    TABLE = "table"
    PARAMETRIC = "parametric"


@dataclass(frozen=True)
class Curve:
    kind: CurveKind
    parameters: tuple[float, ...]
    function: int = 0

    @property
    def general(self) -> General:
        return _general(self.function, self.parameters)

    def decode(self, encoded: Floating) -> Floating:
        magnitude = np.abs(encoded)
        match self.kind:
            case CurveKind.GAMMA:
                linear = magnitude ** self.parameters[0]
            case CurveKind.TABLE:
                table = np.asarray(self.parameters, dtype=np.float64)
                grid = np.linspace(0.0, 1.0, table.size)
                linear = np.interp(magnitude, grid, table).astype(magnitude.dtype, copy=False)
            case CurveKind.PARAMETRIC:
                linear = _parametric_decode(self.general, magnitude)
        return np.copysign(linear, encoded)

    def encode(self, linear: Floating) -> Floating:
        magnitude = np.abs(linear)
        match self.kind:
            case CurveKind.GAMMA:
                encoded = magnitude ** (1.0 / self.parameters[0])
            case CurveKind.TABLE:
                table = np.asarray(self.parameters, dtype=np.float64)
                grid = np.linspace(0.0, 1.0, table.size)
                encoded = np.interp(magnitude, table, grid).astype(magnitude.dtype, copy=False)
            case CurveKind.PARAMETRIC:
                encoded = _parametric_encode(self.general, magnitude)
        return np.copysign(encoded, linear)


@dataclass(frozen=True)
class MatrixProfile:
    to_xyz_d65: Double
    red: Curve
    green: Curve
    blue: Curve

    @property
    def curves(self) -> tuple[Curve, Curve, Curve]:
        return (self.red, self.green, self.blue)


def _general(function: int, parameters: tuple[float, ...]) -> General:
    match function, parameters:
        case 0, (gamma, *_):
            return (gamma, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        case 1, (gamma, slope, offset, *_):
            return (gamma, slope, offset, 0.0, -offset / slope, 0.0, 0.0)
        case 2, (gamma, slope, offset, lift, *_):
            return (gamma, slope, offset, 0.0, -offset / slope, lift, lift)
        case 3, (gamma, slope, offset, linear_slope, knee, *_):
            return (gamma, slope, offset, linear_slope, knee, 0.0, 0.0)
        case _, (gamma, slope, offset, linear_slope, knee, lift, linear_lift, *_):
            return (gamma, slope, offset, linear_slope, knee, lift, linear_lift)
        case _:
            return (1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0)


def _parametric_decode(general: General, values: Floating) -> Floating:
    gamma, slope, offset, linear_slope, knee, lift, linear_lift = general
    upper = np.maximum(slope * values + offset, 0.0) ** gamma + lift
    return np.where(values >= knee, upper, linear_slope * values + linear_lift)


def _parametric_encode(general: General, values: Floating) -> Floating:
    gamma, slope, offset, linear_slope, knee, lift, linear_lift = general
    turn = max(slope * knee + offset, 0.0) ** gamma + lift
    upper = (np.maximum(values - lift, 0.0) ** (1.0 / gamma) - offset) / slope
    lower = (values - linear_lift) / linear_slope if linear_slope else np.full_like(values, knee)
    return np.where(values >= turn, upper, lower)


def _tags(icc: bytes) -> dict[str, bytes] | None:
    if (
        len(icc) < TAG_TABLE
        or icc[SIGNATURE_AT] != SIGNATURE
        or icc[COLOR_SPACE_AT] != RGB_SPACE
        or icc[PCS_AT] != XYZ_PCS
    ):
        return None
    (count,) = struct.unpack_from(">I", icc, HEADER_SIZE)
    if TAG_TABLE + TAG_ENTRY_SIZE * count > len(icc):
        return None
    tags: dict[str, bytes] = {}
    for index in range(count):
        signature, offset, size = struct.unpack_from(
            ">4sII", icc, TAG_TABLE + TAG_ENTRY_SIZE * index
        )
        if offset + size <= len(icc):
            tags[bytes(signature).decode("latin-1")] = icc[offset : offset + size]
    return tags


def _fixed(data: bytes, kind: bytes, count: int, start: int = TYPE_HEADER_SIZE) -> Double | None:
    if data[:4] != kind or len(data) < start + FIXED_SIZE * count:
        return None
    values = struct.unpack_from(f">{count}i", data, start)
    return np.array([float(value) for value in values]) / FIXED_ONE


def _sampled_curve(data: bytes) -> Curve | None:
    if len(data) < CURVE_DATA:
        return None
    (count,) = struct.unpack_from(">I", data, TYPE_HEADER_SIZE)
    if len(data) < CURVE_DATA + SHORT_SIZE * count:
        return None
    if count == 0:
        return Curve(CurveKind.GAMMA, (1.0,))
    values = [float(value) for value in struct.unpack_from(f">{count}H", data, CURVE_DATA)]
    if count == 1:
        gamma = values[0] / U8_FIXED_ONE
        return Curve(CurveKind.GAMMA, (gamma,)) if gamma > 0 else None
    table = np.array(values) / U16_MAX
    if bool(np.any(np.diff(table) < 0)) or table[-1] <= table[0]:
        return None
    return Curve(CurveKind.TABLE, tuple(float(value) for value in table))


def _parametric_curve(data: bytes) -> Curve | None:
    if len(data) < CURVE_DATA:
        return None
    (function,) = struct.unpack_from(">H", data, TYPE_HEADER_SIZE)
    count = PARAMETER_COUNTS.get(function)
    if count is None:
        return None
    values = _fixed(data, PARAMETRIC_TYPE, count, CURVE_DATA)
    if values is None:
        return None
    parameters = tuple(float(value) for value in values)
    if parameters[0] <= 0 or (function > 0 and parameters[1] <= 0):
        return None
    curve = Curve(CurveKind.PARAMETRIC, parameters, function)
    return curve if curve.general[3] >= 0 else None


def _curve(data: bytes) -> Curve | None:
    if data[:4] == CURVE_TYPE:
        return _sampled_curve(data)
    if data[:4] == PARAMETRIC_TYPE:
        return _parametric_curve(data)
    return None


def _colorants(tags: dict[str, bytes]) -> Double | None:
    columns: list[Double] = []
    for name in COLORANTS:
        column = _fixed(tags.get(name, b""), XYZ_TYPE, 3)
        if column is None:
            return None
        columns.append(column)
    return np.stack(columns, axis=1)


def _adaptation(tags: dict[str, bytes]) -> Double | None:
    data = tags.get(ADAPTATION)
    if data is None:
        return D50_TO_D65
    values = _fixed(data, MATRIX_TYPE, 9)
    if values is None:
        return None
    matrix = values.reshape(3, 3)
    if abs(float(np.linalg.det(matrix))) < MIN_DETERMINANT:
        return None
    return np.linalg.inv(matrix)


def parse_matrix_profile(icc: bytes) -> MatrixProfile | None:
    tags = _tags(icc)
    if tags is None:
        return None
    colorants = _colorants(tags)
    adaptation = _adaptation(tags)
    red, green, blue = (_curve(tags.get(name, b"")) for name in TONE_CURVES)
    if colorants is None or adaptation is None or red is None or green is None or blue is None:
        return None
    matrix = adaptation @ colorants
    if not bool(np.all(np.isfinite(matrix))) or abs(float(np.linalg.det(matrix))) < MIN_DETERMINANT:
        return None
    matrix.setflags(write=False)
    return MatrixProfile(matrix, red, green, blue)


def decode(profile: MatrixProfile, encoded: Floating) -> Double:
    values = np.asarray(encoded, dtype=np.float64)
    linear = np.stack(
        [curve.decode(values[..., index]) for index, curve in enumerate(profile.curves)], axis=-1
    )
    return np.asarray(linear @ profile.to_xyz_d65.T, dtype=np.float64)


def encode(profile: MatrixProfile, xyz: Floating) -> Double:
    linear = np.asarray(xyz, dtype=np.float64) @ np.linalg.inv(profile.to_xyz_d65).T
    encoded = np.stack(
        [curve.encode(linear[..., index]) for index, curve in enumerate(profile.curves)], axis=-1
    )
    return np.asarray(encoded, dtype=np.float64)
