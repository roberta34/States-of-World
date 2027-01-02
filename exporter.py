"""Export country datasets and quality reports."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from validator import validate_dataset


EXPECTED_COUNTRY_COUNT = 195


def write_json_atomic(path: Path, data: object) -> None:
    """Write JSON without leaving partially written files."""
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = None

    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            json.dump(
                data,
                temporary_file,
                ensure_ascii=False,
                indent=4,
                allow_nan=False,
            )

            temporary_file.write("\n")

        temporary_path.replace(path)

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def export_results(
    countries: list[dict],
    expected_articles: list[str],
    output_dir: Path,
    *,
    check_all_neighbors: bool = True,
    publish: bool = False,
    external_entities: list[dict[str, str]] | None = None,
) -> bool:
    """Export data and publish only a complete validated dataset."""

    # Validate country information and external neighbor identities.
    report = validate_dataset(
        countries,
        expected_articles,
        check_all_neighbors=check_all_neighbors,
        external_entities=external_entities,
    )

    publication_blockers = []

    if not check_all_neighbors:
        publication_blockers.append(
            "Full neighbor validation is required"
        )

    if len(set(expected_articles)) != EXPECTED_COUNTRY_COUNT:
        publication_blockers.append(
            "Expected manifest must contain 195 unique countries"
        )

    if len(countries) != EXPECTED_COUNTRY_COUNT:
        publication_blockers.append(
            "Dataset must contain 195 country records"
        )

    if not report["valid"]:
        publication_blockers.append(
            "Dataset validation failed"
        )

    report["publication_requested"] = publish
    report["publication_allowed"] = not publication_blockers
    report["publication_blockers"] = publication_blockers

    report["export_status"] = "pending"
    report["candidate_written"] = False
    report["published"] = False
    report["export_error"] = None

    report_path = output_dir / "quality_report.json"

    # Record the beginning of the export.
    write_json_atomic(report_path, report)

    try:
        # Save the collected dataset.
        write_json_atomic(
            output_dir / "countries_candidate.json",
            countries
        )

        report["candidate_written"] = True

        # Publish only a complete validated dataset.
        if publish and not publication_blockers:
            write_json_atomic(
                output_dir / "countries.json",
                countries
            )

            report["published"] = True

        report["export_status"] = "completed"

    except (OSError, ValueError, TypeError) as error:
        report["export_status"] = "failed"
        report["export_error"] = str(error)

        write_json_atomic(report_path, report)

        raise

    # Record the final export status.
    write_json_atomic(report_path, report)

    return report["published"]