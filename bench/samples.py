"""The fixed DBLP samples of the final scaling series.

Each size has a JSON Lines file, its manifest and its query parameters. The
JSON Lines files have known SHA-256 values. Missing files and the known old
Windows samples are downloaded or replaced from the GitHub Release
`final-samples`; any other file with a wrong SHA-256 stops the series.
"""

import hashlib
import json
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from dblp import common

RELEASE_URL = ("https://github.com/bpedrazaa/h415-advanced-databases/"
               "releases/download/final-samples/final-samples.tar.gz")
ARCHIVE_NAME = "final-samples.tar.gz"
SOURCE_SHA256 = "49d3f028523c241f816827a34874562a2aaae7a07c325f3a9b142b45137cbc05"
SAMPLE_SEED = 415

JSONL_SHA256 = {
    1000: "b0cdd2a79155ecad16cdd9d56d847b63551b906682de5c4de76870f2b5ec477f",
    10000: "28f4d0549db637531bd32f9a36b0952ef805ebe4aaea72350464b3aafe20570a",
    100000: "14c697e74e8fc7c5c6db2ead8309831fd1983465e06dcb0c523222eb92c17fc6",
    1000000: "a9ac0990b7acf30ac9f331129e74abab7dbcdd319e56426e0e4fefcfa0e1f24b",
}
LEGACY_JSONL_SHA256 = {
    1000: "56d45a27b60372cfce7e36fc1cc66df8d78714bdbb9123e1e24d34a5ac1f90fd",
    10000: "3b80aef190488e5c2a58f6cad0c106434298316efe9aefced6444484cb8b4796",
    100000: "e1a5b0b38d97ee82821220e48f4e804f31d8701ab8db3a07fa54e6e19af3b288",
    1000000: "f72b7fe0e15e780502f4eda76f86919d5f6c972adb93584c8383cea6726f3ca1",
}
SIZES = tuple(JSONL_SHA256)
PARAM_SETTINGS = {
    "point_reads": 100,
    "authors": 20,
    "filters": 20,
    "filter_min": 100,
    "filter_max": 10000,
    "write_batch": 1000,
}


class SampleError(Exception):
    pass


def file_names(size):
    base = f"dblp-random-{size}"
    return (f"{base}.jsonl", f"{base}.manifest.json", f"{base}.params.json")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise SampleError(f"{path}: cannot read ({e})") from e
    if not isinstance(value, dict):
        raise SampleError(f"{path}: expected a JSON object")
    return value


def _dict(value):
    return value if isinstance(value, dict) else {}


def _manifest_problems(size, data, jsonl_name, manifest_name):
    output, sample = _dict(data.get("output")), _dict(data.get("sample"))
    source = _dict(data.get("source"))
    found = []
    if output.get("file") != jsonl_name:
        found.append(f"{manifest_name}: output.file is not {jsonl_name}")
    if output.get("sha256") != JSONL_SHA256[size]:
        found.append(f"{manifest_name}: output.sha256 is not {JSONL_SHA256[size]}")
    if data.get("total") != size:
        found.append(f"{manifest_name}: total is not {size}")
    if sample.get("size") != size or sample.get("seed") != SAMPLE_SEED:
        found.append(f"{manifest_name}: sample is not size {size} with seed {SAMPLE_SEED}")
    if source.get("sha256") != SOURCE_SHA256:
        found.append(f"{manifest_name}: source SHA-256 is not the final dump")
    return found


def _params_problems(size, data, jsonl_name, params_name):
    found = []
    if data.get("jsonl") != jsonl_name:
        found.append(f"{params_name}: jsonl is not {jsonl_name}")
    if data.get("jsonl_sha256") != JSONL_SHA256[size]:
        found.append(f"{params_name}: jsonl_sha256 is not {JSONL_SHA256[size]}")
    if data.get("total") != size or data.get("seed") != SAMPLE_SEED:
        found.append(f"{params_name}: total or seed differ")
    if data.get("settings") != PARAM_SETTINGS:
        found.append(f"{params_name}: settings differ from the final parameters")
    return found


def _legacy_manifest(size, data, jsonl_name):
    output, sample = _dict(data.get("output")), _dict(data.get("sample"))
    return (output.get("file") == jsonl_name
            and output.get("sha256") == LEGACY_JSONL_SHA256[size]
            and sample.get("size") == size and sample.get("seed") == SAMPLE_SEED
            and data.get("total") == size)


def _legacy_params(size, data, jsonl_name):
    return (data.get("jsonl") == jsonl_name
            and data.get("jsonl_sha256") == LEGACY_JSONL_SHA256[size]
            and data.get("total") == size and data.get("seed") == SAMPLE_SEED)


def _status(size, directory):
    """Missing, legacy and invalid files of one final sample."""
    directory = Path(directory)
    jsonl_name, manifest_name, params_name = file_names(size)
    missing, legacy, invalid = [], [], []

    jsonl = directory / jsonl_name
    if not jsonl.is_file():
        missing.append(jsonl_name)
    else:
        actual = sha256(jsonl)
        if actual == JSONL_SHA256[size]:
            pass
        elif actual == LEGACY_JSONL_SHA256[size]:
            legacy.append(jsonl_name)
        else:
            invalid.append(f"{jsonl_name}: SHA-256 is {actual}, expected {JSONL_SHA256[size]}")

    manifest = directory / manifest_name
    if not manifest.is_file():
        missing.append(manifest_name)
    else:
        try:
            data = _read_json(manifest)
        except SampleError as e:
            invalid.append(str(e))
        else:
            found = _manifest_problems(size, data, jsonl_name, manifest_name)
            if not found:
                pass
            elif _legacy_manifest(size, data, jsonl_name):
                legacy.append(manifest_name)
            else:
                invalid += found

    params = directory / params_name
    if not params.is_file():
        missing.append(params_name)
    else:
        try:
            data = _read_json(params)
        except SampleError as e:
            invalid.append(str(e))
        else:
            found = _params_problems(size, data, jsonl_name, params_name)
            if not found:
                pass
            elif _legacy_params(size, data, jsonl_name):
                legacy.append(params_name)
            else:
                invalid += found
    return missing, legacy, invalid


def problems(size, directory, missing_ok=False):
    """Problems with the three files of one final sample. With missing_ok,
    absent files are not problems; present files are still checked."""
    directory = Path(directory)
    missing, legacy, invalid = _status(size, directory)
    found = list(invalid)
    if not missing_ok:
        found += [f"missing {directory / name}" for name in missing]
    found += [f"{name}: known legacy sample" for name in legacy]
    return found


def verify_size(size, directory):
    found = problems(size, directory)
    if found:
        raise SampleError(f"final DBLP sample {size}: " + "; ".join(found))


def verify_all(directory=None):
    directory = Path(directory or common.dblp_dir())
    for size in SIZES:
        verify_size(size, directory)


def download_archive(destination):
    destination = Path(destination)
    common.log(f"Downloading the final DBLP samples from {RELEASE_URL}")
    try:
        with urllib.request.urlopen(RELEASE_URL, timeout=60) as response, \
                open(destination, "wb") as output:
            shutil.copyfileobj(response, output, 1 << 20)
    except (urllib.error.URLError, OSError) as e:
        raise SampleError(f"could not download {ARCHIVE_NAME} from {RELEASE_URL}: {e}. "
                          "Upload it to the GitHub Release `final-samples` or place the "
                          "twelve files in the DBLP directory") from e


def extract_archive(archive, directory):
    expected = {name for size in SIZES for name in file_names(size)}
    seen = set()
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                if member.isdir():
                    continue
                name = Path(member.name).name
                if member.name != name or name not in expected:
                    raise SampleError(f"{archive}: unexpected archive member {member.name}")
                if not member.isfile() or name in seen:
                    raise SampleError(f"{archive}: unexpected archive member {member.name}")
                source = tar.extractfile(member)
                if source is None:
                    raise SampleError(f"{archive}: cannot read {member.name}")
                with source, open(Path(directory) / name, "wb") as output:
                    shutil.copyfileobj(source, output, 1 << 20)
                seen.add(name)
    except (tarfile.TarError, OSError) as e:
        raise SampleError(f"could not extract {archive}: {e}") from e
    missing = expected - seen
    if missing:
        raise SampleError(f"{archive}: missing {', '.join(sorted(missing))}")


def ensure_all(directory=None):
    """Verifies the four final samples, downloading the release archive when
    some file is missing or is a known old sample. Any other wrong hash
    aborts."""
    directory = Path(directory or common.dblp_dir())
    invalid, needed = [], []
    for size in SIZES:
        missing, legacy, found = _status(size, directory)
        invalid += found
        if missing or legacy:
            needed.append((size, missing, legacy))
    if invalid:
        raise SampleError("; ".join(invalid))
    if not needed:
        return

    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / ARCHIVE_NAME
        extracted = Path(temporary) / "extracted"
        extracted.mkdir()
        download_archive(archive)
        extract_archive(archive, extracted)
        verify_all(extracted)
        for size, missing, legacy in needed:
            for name in missing + legacy:
                shutil.copyfile(extracted / name, directory / name)
            for name in legacy:
                common.log(f"Replaced legacy final sample {name}")
    verify_all(directory)
