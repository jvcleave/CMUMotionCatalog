"""Package category BVHs and metadata for a GitHub release."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


CATALOG = Path(__file__).resolve().parents[1] / "catalog"
RELEASES = "https://github.com/jvcleave/CMUMotionCatalog/releases"
BLOCK_SIZE = 1024 * 1024


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write_pack(destination, catalog, category, takes):
    root = Path(destination.stem)
    index = {
        "schemaVersion": catalog["schemaVersion"],
        "catalogVersion": catalog["catalogVersion"],
        "source": catalog["source"],
        "categoryPack": category["id"],
        "categories": catalog["categories"],
        "takes": [
            {key: value for key, value in take.items() if key not in {"thumbnail", "animation"}}
            for take in takes
        ],
    }
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr((root / "catalog.json").as_posix(), json_text(index))
        for take in takes:
            bvh = take["bvh"]
            path = Path(take["packID"]) / bvh["path"]
            digest = sha256()
            size = 0
            with (CATALOG / path).open("rb") as source, archive.open((root / path).as_posix(), "w") as member:
                while chunk := source.read(BLOCK_SIZE):
                    digest.update(chunk)
                    size += member.write(chunk)
            if size != bvh["byteCount"] or digest.hexdigest() != bvh["sha256"]:
                raise ValueError(f"Original BVH does not match the catalog: {path}")


def build(output, release_tag):
    catalog = json.loads((CATALOG / "catalog.json").read_bytes())
    version = catalog["catalogVersion"]
    categories = catalog["categories"]
    grouped = {category["id"]: [] for category in categories}
    for take in catalog["takes"]:
        for category in dict.fromkeys((take["primaryCategory"], *take.get("secondaryCategories", []))):
            grouped[category].append(take)

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as work_directory:
        staging = Path(work_directory)
        manifest = {"catalogVersion": version, "releaseTag": release_tag, "assets": {}}
        notes = [
            "## Download by category",
            "",
            "Each ZIP contains the original BVH files and a `catalog.json` with reviewed titles, action descriptions, and tags. "
            "The ZIPs follow the catalog browser's category assignments, including secondary categories.",
            "",
            f"[Download the complete catalog with previews]({RELEASES}/download/v{version}/cmu-motion-catalog-v{version}.zip).",
            "",
            "| Category | Takes | ZIP size |",
            "| --- | ---: | ---: |",
        ]
        for category in categories:
            category_id = category["id"]
            takes = grouped[category_id]
            filename = f"cmu-motion-{category_id}-{release_tag}.zip"
            destination = staging / filename
            write_pack(destination, catalog, category, takes)
            size = destination.stat().st_size
            digest = sha256()
            with destination.open("rb") as archive:
                while chunk := archive.read(BLOCK_SIZE):
                    digest.update(chunk)
            checksum = digest.hexdigest()
            manifest["assets"][category_id] = {"filename": filename, "byteCount": size, "sha256": checksum}
            url = f"{RELEASES}/download/{release_tag}/{filename}"
            notes.append(f"| [{category['name']}]({url}) | {len(takes):,} | {size / 2**20:.1f} MiB |")
            print(f"{filename} ({len(takes)} takes)", flush=True)
        notes.extend([
            "",
            catalog["source"]["acknowledgment"],
            "The MotionBuilder-friendly BVH conversion is by Bruce Hahne.",
        ])
        (staging / "release-notes.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
        (staging / "category-downloads.json").write_text(json_text(manifest), encoding="utf-8")
        for path in staging.iterdir():
            path.replace(output / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Destination for the ZIPs, manifest, and release notes")
    parser.add_argument("--release-tag", required=True, help="GitHub tag for the category ZIPs, such as v1.1.1")
    args = parser.parse_args()
    build(args.output, args.release_tag)
