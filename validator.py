"""Validate extracted country information."""

import math
import re

from collections import Counter


REQUIRED_FIELDS = (
    "name",
    "capital",
    "population",
    "area",
    "density",
    "language",
    "timezone",
    "political_system",
    "neighbors",
)

LIST_FIELDS = (
    "capital",
    "language",
    "timezone",
    "neighbors",
)


def is_valid_timezone(value: str) -> bool:
    """Check whether a timezone is a normalized UTC offset."""
    match = re.fullmatch(
        r"UTC([+-])([0-9]{2}):([0-9]{2})",
        value
    )

    if match is None:
        return False

    sign, hours, minutes = match.groups()

    hours = int(hours)
    minutes = int(minutes)

    if minutes >= 60:
        return False

    offset = hours * 60 + minutes

    if sign == "-":
        if offset == 0:
            return False

        offset = -offset

    return -12 * 60 <= offset <= 14 * 60


def validate_country(country: dict) -> dict:
    """Identify missing fields and invalid country data."""
    missing_fields = []
    errors = []

    for field in REQUIRED_FIELDS:
        if field not in country:
            errors.append(f"Required field absent: {field}")
            missing_fields.append(field)

        elif country[field] is None:
            missing_fields.append(field)

    # Validate text fields.
    for field in ("name", "political_system"):
        value = country.get(field)

        if value is not None:
            if not isinstance(value, str) or not value.strip():
                errors.append(f"Invalid text field: {field}")

    # Validate population.
    population = country.get("population")

    if population is not None:
        if type(population) is not int or population <= 0:
            errors.append("Invalid population")

    # Validate area and density.
    for field in ("area", "density"):
        value = country.get(field)

        if value is None:
            continue

        if (
            type(value) not in (int, float)
            or (isinstance(value, float) and not math.isfinite(value))
            or value <= 0
        ):
            errors.append(f"Invalid numeric field: {field}")

    # Validate fields containing lists.
    for field in LIST_FIELDS:
        values = country.get(field)

        if values is None:
            continue

        if not isinstance(values, list):
            errors.append(f"Expected a list: {field}")
            continue

        if any(
            not isinstance(value, str) or not value.strip()
            for value in values
        ):
            errors.append(f"Invalid list element: {field}")
            continue

        normalized = [value.strip().casefold() for value in values]

        if len(normalized) != len(set(normalized)):
            errors.append(f"Duplicate values: {field}")

        if field in ("language", "timezone") and not values:
            errors.append(f"Unexpected empty list: {field}")

        if field == "timezone":
            for value in values:
                if not is_valid_timezone(value):
                    errors.append(f"Invalid timezone: {value}")

        if field == "neighbors":
            name = country.get("name")

            if (
                isinstance(name, str)
                and name.strip().casefold() in normalized
            ):
                errors.append("Country cannot be its own neighbor")

    return {
        "valid": not errors and not missing_fields,
        "missing_fields": missing_fields,
        "errors": errors,
    }


def check_density_consistency(country: dict) -> dict | None:
    """Identify significant population density discrepancies."""
    population = country.get("population")
    area = country.get("area")
    reported_density = country.get("density")

    if type(population) is not int:
        return None

    if type(area) not in (int, float):
        return None

    if type(reported_density) not in (int, float):
        return None

    try:
        if not all(
            math.isfinite(value) and value > 0
            for value in (population, area, reported_density)
        ):
            return None

        calculated_density = population / area

        if (
            not math.isfinite(calculated_density)
            or calculated_density <= 0
        ):
            return None

        difference = (
            abs(reported_density - calculated_density)
            / calculated_density
        ) * 100

    except (OverflowError, ZeroDivisionError):
        return None

    if not math.isfinite(difference):
        return None

    if difference <= 10:
        return None

    return {
        "country": country.get("name"),
        "reported_density": reported_density,
        "calculated_density": round(calculated_density, 2),
        "relative_difference_percent": round(difference, 2),
    }


def validate_dataset(
    countries: list[dict],
    expected_articles: list[str],
    *,
    check_all_neighbors: bool = True,
    external_entities: list[dict[str, str]] | None = None,
) -> dict:
    """Validate dataset coverage, uniqueness and neighbor relations."""

    country_ids = []
    country_names = []
    country_errors = []
    density_warnings = []
    missing_fields = Counter()
    countries_by_name = {}

    valid_countries = 0

    # Index known external entities.
    external_by_name = {}

    for entity in external_entities or []:
        key = entity["name"].strip().casefold()

        if not key or not entity["article"] or not entity["url"]:
            raise ValueError("Invalid external entity record")

        previous = external_by_name.get(key)

        if (
            previous is not None
            and previous["article"] != entity["article"]
        ):
            raise ValueError(
                f"Ambiguous external entity: {entity['name']}"
            )

        external_by_name.setdefault(key, entity)

    # Validate individual country records.
    for country in countries:
        country_id = country.get("country_id")
        name = country.get("name")

        if isinstance(country_id, str) and country_id.strip():
            country_ids.append(country_id)
        else:
            country_errors.append({
                "name": name,
                "errors": ["Missing or invalid country_id"],
            })

        if isinstance(name, str) and name.strip():
            normalized_name = name.strip().casefold()

            country_names.append(normalized_name)
            countries_by_name[normalized_name] = country

        result = validate_country(country)
        density_warning = check_density_consistency(country)

        if density_warning is not None:
            density_warnings.append(density_warning)

        missing_fields.update(result["missing_fields"])

        if result["valid"]:
            valid_countries += 1
        else:
            country_errors.append({
                "name": name,
                "missing_fields": result["missing_fields"],
                "errors": result["errors"],
            })

    # Check duplicate countries.
    duplicate_ids = sorted(
        country_id
        for country_id, count in Counter(country_ids).items()
        if count > 1
    )

    duplicate_names = sorted(
        name
        for name, count in Counter(country_names).items()
        if count > 1
    )

    # Compare collected countries with the manifest.
    expected = set(expected_articles)
    collected = set(country_ids)

    missing_countries = sorted(expected - collected)
    unexpected_countries = sorted(collected - expected)

    # Check neighbor relations.
    unresolved_neighbors = []
    asymmetric_neighbors = []
    explained_asymmetric_neighbors = []
    unchecked_neighbors = []
    external_neighbors = []

    for country in countries:
        name = country.get("name")
        neighbors = country.get("neighbors")

        if not isinstance(name, str) or not isinstance(neighbors, list):
            continue

        for neighbor in neighbors:
            if not isinstance(neighbor, str):
                continue

            neighbor_key = neighbor.strip().casefold()
            neighbor_country = countries_by_name.get(neighbor_key)

            if neighbor_country is None:
                relation = {
                    "country": name,
                    "neighbor": neighbor,
                }

                # Check whether the neighbor is a known external entity.
                external_entity = external_by_name.get(neighbor_key)

                if external_entity is not None:
                    relation["entity"] = dict(external_entity)
                    external_neighbors.append(relation)

                elif check_all_neighbors:
                    unresolved_neighbors.append(relation)

                else:
                    unchecked_neighbors.append(relation)

                continue

            # Validate reciprocal internal neighbor relations.
            reverse_neighbors = neighbor_country.get("neighbors")

            if not isinstance(reverse_neighbors, list):
                continue

            reverse_names = {
                value.strip().casefold()
                for value in reverse_neighbors
                if isinstance(value, str)
            }

            if name.strip().casefold() not in reverse_names:
                relation = {
                    "country": name,
                    "neighbor": neighbor,
                }

                explanations = []

                # Explain a scope difference only using source-backed
                # affiliations of entities in the actual reverse list.
                for reverse_neighbor in reverse_neighbors:
                    if not isinstance(reverse_neighbor, str):
                        continue

                    external_entity = external_by_name.get(
                        reverse_neighbor.strip().casefold()
                    )

                    if external_entity is None:
                        continue

                    affiliation = external_entity.get(
                        "affiliation_country", ""
                    )
                    evidence = external_entity.get("affiliation_evidence")
                    source_url = external_entity.get(
                        "affiliation_source_url"
                    )

                    if (
                        isinstance(affiliation, str)
                        and affiliation.strip().casefold()
                        == name.strip().casefold()
                        and isinstance(evidence, str)
                        and evidence.strip()
                        and isinstance(source_url, str)
                        and source_url.strip()
                    ):
                        explanations.append({
                            "external_neighbor": reverse_neighbor,
                            "affiliation_country": affiliation,
                            "evidence": evidence,
                            "source_url": source_url,
                        })

                if explanations:
                    relation["explanations"] = explanations
                    explained_asymmetric_neighbors.append(relation)
                else:
                    asymmetric_neighbors.append(relation)

    valid = (
        bool(expected)
        and len(expected_articles) == len(expected)
        and not country_errors
        and not duplicate_ids
        and not duplicate_names
        and not missing_countries
        and not unexpected_countries
        and not unresolved_neighbors
        and not asymmetric_neighbors
    )

    return {
        "valid": valid,
        "expected_countries": len(expected),
        "collected_countries": len(countries),
        "individually_valid_countries": valid_countries,
        "missing_countries": missing_countries,
        "unexpected_countries": unexpected_countries,
        "duplicate_ids": duplicate_ids,
        "duplicate_names": duplicate_names,
        "missing_fields_by_type": dict(missing_fields),
        "country_errors": country_errors,
        "unresolved_neighbors": unresolved_neighbors,
        "asymmetric_neighbors": asymmetric_neighbors,
        "explained_asymmetric_neighbors": explained_asymmetric_neighbors,
        "unchecked_neighbors": unchecked_neighbors,
        "external_neighbors": external_neighbors,
        "neighbor_check_mode": (
            "full" if check_all_neighbors else "subset"
        ),
        "density_warnings": density_warnings,
    }
