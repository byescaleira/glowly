import hashlib
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MAX_WORDS = 3
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WORD_PATTERN = re.compile(r"[^\W_]+")
SKIPPED_FILES = frozenset({"LICENSE", "LICENSE-DATA"})
SKIPPED_PREFIX = "data/guards/"


class GuardError(Exception):
    pass


@dataclass(frozen=True, order=True)
class GuardHit:
    path: Path
    line: int
    column: int
    words: int


@dataclass(frozen=True)
class Token:
    word: str
    line: int
    column: int


def fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word)
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return "".join(char for char in stripped.lower() if char.isalnum())


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for match in WORD_PATTERN.finditer(line):
            word = fold(match.group(0))
            if word:
                tokens.append(Token(word=word, line=line_number, column=match.start() + 1))
    return tokens


def normalize(text: str) -> list[str]:
    return [token.word for token in tokenize(text)]


def term_hash(words: list[str]) -> str:
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()


def load_hashes(path: Path) -> frozenset[str]:
    hashes: set[str] = set()
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        value = raw.strip()
        if not value:
            continue
        if not HASH_PATTERN.match(value):
            raise GuardError(f"{path}:{number} is not a SHA-256 hash")
        hashes.add(value)
    return frozenset(hashes)


def scan_text(text: str, hashes: frozenset[str], path: Path = Path("<text>")) -> list[GuardHit]:
    hits: list[GuardHit] = []
    if not hashes:
        return hits
    tokens = tokenize(text)
    for start, first in enumerate(tokens):
        window: list[str] = []
        for token in tokens[start : start + MAX_WORDS]:
            window.append(token.word)
            if term_hash(window) in hashes:
                hits.append(
                    GuardHit(path=path, line=first.line, column=first.column, words=len(window))
                )
    return hits


def tracked_files(root: Path) -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise GuardError(f"could not list the files tracked by git in {root}") from error
    names = [name for name in result.stdout.decode("utf-8").split("\0") if name]
    return [
        Path(name)
        for name in names
        if name not in SKIPPED_FILES and not name.startswith(SKIPPED_PREFIX)
    ]


def read_text_file(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan_files(root: Path, files: list[Path], hashes: frozenset[str]) -> tuple[list[GuardHit], int]:
    hits: list[GuardHit] = []
    scanned = 0
    for relative in files:
        text = read_text_file(root / relative)
        if text is None:
            continue
        scanned += 1
        hits.extend(scan_text(text, hashes, relative))
    return sorted(hits), scanned


def scan_repository(root: Path, hashes: frozenset[str]) -> tuple[list[GuardHit], int]:
    return scan_files(root, tracked_files(root), hashes)


def repository_root(start: Path) -> Path | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(result.stdout.decode("utf-8").strip())


def is_inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def ensure_outside(plain_list: Path, root: Path) -> None:
    if is_inside(plain_list, root):
        raise GuardError("the plain list must live outside the repository")


def build_hashes(plain_list: Path, repo_root: Path) -> list[str]:
    ensure_outside(plain_list, repo_root)
    hashes: set[str] = set()
    for number, raw in enumerate(plain_list.read_text(encoding="utf-8").splitlines(), start=1):
        words = normalize(raw)
        if not words:
            continue
        if len(words) > MAX_WORDS:
            raise GuardError(f"line {number} has more than {MAX_WORDS} words")
        hashes.add(term_hash(words))
    return sorted(hashes)
