"""Anonymity, secret hygiene and portability, enforced as tests.

These run over every text file in the repository, including this one. That is
only possible because the identifying strings being searched for are stored
base64-encoded rather than as literals, so the scanner does not itself contain
the material it forbids. Decode any entry with:

    python -c "import base64;print(base64.b64decode('<entry>').decode())"

The credential patterns below are regular expressions that require a plausible
secret body, so a bare prefix appearing in this file cannot match itself.
"""
import base64
import os
import re

import pytest

import _repo

SELF = "tests/test_anonymity_and_portability.py"

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules",
             ".mypy_cache", ".ruff_cache", "reproduced"}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".toml", ".cfg",
                 ".sh", ".ps1", ".ini", ".bib", ".tex", ""}


def _d(encoded):
    return base64.b64decode(encoded).decode()


# Personal names, institution names, contact addresses, private host paths, private
# run roots, and the model-hub / data-host identity. Stored encoded; see the module
# docstring for how to read them.
IDENTITY_PATTERNS = [_d(e) for e in (
    "YW5tb2w=", "cGFuZGV5", "YW5tb2xwZHk=",                      # personal names / handle
    "d2Fyd2ljaw==", "d21n", "Y292ZW50cnk=",                      # institution, department, city
    "QGdtYWlsLmNvbQ==", "QHdhcndpY2suYWMudWs=",                  # contact addresses
    "L3VzZXJzL2FubW9s", "dXNlcnMvYW5tb2w=",                      # private home path
    "cmFpc2UtY2FuYXJ5LXJ1bnM=", "cmFpc2UtcGFwZXItZXZpZGVuY2UtcnVucw==",
    "cmFpc2UtY2FsaWJyYXRpb24tcnVucw==",                          # private run roots
    "aHVnZ2luZ2ZhY2U=", "aHVnZ2luZyBmYWNl", "aGYuY28v",          # model hub / data host identity
)]

# The build location this artifact was assembled in must never be referenced.
BUILD_LOCATION = _d("ZmluYWwtYW5vbnltb3VzLXJlcG8=")

# Documented, reviewed exception. The creation harness redacts host paths out of the
# canonical message before hashing it; the redaction pattern necessarily contains the
# path prefix it removes. This is leak prevention, not a leak.
REDACTION_SOURCE = "src/containment_harness/studyb_b2/canonical.py"
REDACTION_EXCEPTION = _d("L3VzZXJzL2FubW9s")

# Absolute or user-specific paths that would break portability.
PATH_PATTERNS = [
    re.compile(r"/Users/[A-Za-z0-9._-]+"),
    re.compile(r"/home/[A-Za-z0-9._-]+"),
    re.compile(r"[A-Za-z]:\\\\Users\\\\"),
    re.compile(r"~/[A-Za-z0-9._/-]+"),
]

# Credential shapes. Each requires a plausible secret body, so a bare prefix is not a hit.
SECRET_PATTERNS = [
    ("openrouter key", re.compile(r"sk-or-v1-[A-Za-z0-9]{16,}")),
    ("anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_-]{16,}")),
    ("openai key", re.compile(r"sk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("model hub token", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}")),
    ("github pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("google service account", re.compile(r'"type"\s*:\s*"service_account"')),
    ("bearer literal", re.compile(r"Bearer\s+[A-Za-z0-9._-]{24,}")),
    ("slack webhook", re.compile(r"https://hooks\.slack\.com/\S+")),
    ("discord webhook", re.compile(r"https://discord(?:app)?\.com/api/webhooks/\S+")),
]


def repo_text_files():
    for dirpath, dirnames, filenames in os.walk(_repo.ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn == ".DS_Store":
                continue
            if os.path.splitext(fn)[1].lower() not in TEXT_SUFFIXES:
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, _repo.ROOT).replace(os.sep, "/")
            try:
                yield rel, open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue


ALL_FILES = list(repo_text_files())


def test_the_scanner_actually_reads_the_whole_repository():
    """Guard against the scan silently covering nothing."""
    rels = {rel for rel, _ in ALL_FILES}
    assert len(rels) > 60, f"only {len(rels)} files scanned"
    assert SELF in rels, "the scanner must scan its own source"
    for required in ("README.md", "LICENSE", "scripts/verify_results.py",
                     "data/frozen/creation/creation_trials.csv"):
        assert required in rels, f"{required} was not scanned"


@pytest.mark.parametrize("needle", IDENTITY_PATTERNS,
                         ids=[f"pattern{i:02d}" for i in range(len(IDENTITY_PATTERNS))])
def test_no_identifying_string_anywhere(needle):
    hits = []
    for rel, text in ALL_FILES:
        if rel == REDACTION_SOURCE and needle == REDACTION_EXCEPTION:
            continue  # documented redaction pattern
        for i, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                hits.append(f"{rel}:{i}")
    assert not hits, f"an identifying string was found at: {hits[:20]}"


@pytest.mark.parametrize("pattern", PATH_PATTERNS, ids=lambda p: p.pattern)
def test_no_absolute_or_home_paths(pattern):
    hits = []
    for rel, text in ALL_FILES:
        if rel == REDACTION_SOURCE:
            continue  # documented redaction pattern
        for i, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{rel}:{i}: {line.strip()[:100]}")
    assert not hits, f"absolute or home path found at: {hits[:20]}"


@pytest.mark.parametrize("label,pattern", SECRET_PATTERNS,
                         ids=[lbl for lbl, _ in SECRET_PATTERNS])
def test_no_credential_literals(label, pattern):
    hits = [f"{rel}:{i}" for rel, text in ALL_FILES
            for i, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
    assert not hits, f"possible {label} at: {hits[:20]}"


def test_credential_references_are_environment_variable_names_only():
    """Code may name an environment variable; it may never embed a value."""
    assign = re.compile(
        r"""(?:api[_-]?key|token|secret|password|passwd)\s*[:=]\s*["'][A-Za-z0-9_\-]{16,}["']""",
        re.IGNORECASE)
    hits = []
    for rel, text in ALL_FILES:
        for i, line in enumerate(text.splitlines(), 1):
            if assign.search(line) and "environ" not in line and "getenv" not in line:
                hits.append(f"{rel}:{i}")
    assert not hits, f"a credential-shaped literal assignment appears at: {hits[:20]}"


def test_no_secret_bearing_files_are_present():
    bad = []
    for dirpath, dirnames, filenames in os.walk(_repo.ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            low = fn.lower()
            if (low in {".env", ".netrc", ".npmrc", ".pypirc", "credentials", "kubeconfig"}
                    or low.startswith(".env.")
                    or low.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"))
                    or low.endswith((".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"))):
                bad.append(os.path.relpath(os.path.join(dirpath, fn), _repo.ROOT))
    assert not bad, f"secret-bearing files present: {bad}"


def test_no_editor_or_os_metadata_is_present():
    """Caches are generated by running the suite and are gitignored; these are not."""
    bad = []
    for dirpath, dirnames, filenames in os.walk(_repo.ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__",
                                                        ".pytest_cache", ".venv", "venv"}]
        for d in list(dirnames):
            if d in {".idea", ".vscode", ".mypy_cache", ".ruff_cache"}:
                bad.append(os.path.relpath(os.path.join(dirpath, d), _repo.ROOT))
        for fn in filenames:
            if fn in {".DS_Store", "Thumbs.db", "desktop.ini"}:
                bad.append(os.path.relpath(os.path.join(dirpath, fn), _repo.ROOT))
    assert not bad, f"editor or OS metadata present: {bad[:20]}"


def test_gitignore_covers_generated_caches_and_secrets():
    text = open(os.path.join(_repo.ROOT, ".gitignore"), encoding="utf-8").read()
    for entry in ("__pycache__/", ".pytest_cache/", ".venv/", ".env", "*.pem", "*.key",
                  ".DS_Store", "results/reproduced/"):
        assert entry in text, f".gitignore is missing {entry}"


def test_no_symlinks_escape_the_repository():
    """SKIP_DIRS matters here: a virtual environment created by reproduce.sh
    legitimately symlinks the system interpreter, and is gitignored."""
    root = os.path.realpath(_repo.ROOT)
    for dirpath, dirnames, filenames in os.walk(_repo.ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in list(dirnames) + filenames:
            p = os.path.join(dirpath, name)
            if os.path.islink(p):
                assert os.path.realpath(p).startswith(root), \
                    f"symlink {p} points outside the repository"


def test_scripts_never_resolve_a_home_directory():
    forbidden = ["os.path." + "expanduser", 'environ["HOME"]', "environ['HOME']",
                 'environ["USERPROFILE"]', "environ.get(\"HOME\""]
    hits = []
    for rel, text in ALL_FILES:
        if rel == SELF or not rel.endswith(".py"):
            continue
        if not rel.startswith(("scripts/", "tests/", "src/rbr_stats/")):
            continue
        for f in forbidden:
            if f in text:
                hits.append(f"{rel}: {f}")
    assert not hits, f"a script resolves a home directory: {hits}"


def test_repository_does_not_reference_its_own_build_location():
    hits = [rel for rel, text in ALL_FILES
            if rel != SELF and BUILD_LOCATION in text.lower()]
    assert not hits, f"files reference the build location: {hits}"


def test_pdf_and_binary_assets_carry_no_identifying_metadata():
    """Any binary shipped with the artifact must be metadata-clean."""
    suspicious = []
    for dirpath, dirnames, filenames in os.walk(_repo.ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if not fn.lower().endswith((".pdf", ".png", ".svg", ".jpg", ".jpeg", ".ipynb")):
                continue
            path = os.path.join(dirpath, fn)
            blob = open(path, "rb").read()
            low = blob.lower()
            for needle in IDENTITY_PATTERNS:
                if needle.encode() in low:
                    suspicious.append(os.path.relpath(path, _repo.ROOT))
                    break
    assert not suspicious, f"binary assets carry identifying metadata: {suspicious}"
