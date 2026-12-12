"""
OpenFDA Veterinary Adverse Events SDK
======================================
Python client for the openFDA Animal & Veterinary Adverse Events API.
Part of the Animal Meridian open veterinary AI skill library.

Usage:
    from openfda_vet import OpenFDAVet

    client = OpenFDAVet(api_key="YOUR_KEY")  # or omit for unauthenticated (1K/day limit)

    # Search adverse events for dogs
    events = client.search(species="Dog", limit=10)

    # Search by drug and species
    events = client.search(species="Cat", drug="Amoxicillin", limit=5)

    # Search by reaction
    events = client.search(species="Dog", reaction="Seizure")

    # Date range search
    events = client.search(
        species="Dog",
        date_from="2023-01-01",
        date_to="2024-12-31",
        limit=100
    )

    # Count adverse events by species
    counts = client.count(field="animal.species")

    # Count reactions for a specific drug
    counts = client.count(
        field="reaction.veddra_term_name",
        drug="Ivermectin",
        species="Dog"
    )

    # Paginate through results
    for page in client.paginate(species="Dog", drug="NSAID", page_size=100):
        for event in page:
            print(event["unique_aer_id_number"])

API Reference: https://open.fda.gov/apis/animalandveterinary/event/
Get API Key:   https://open.fda.gov/apis/authentication/
"""

from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any, Generator, Optional

try:
    import requests
except ImportError:  # imported lazily so tests can inject a fake session without it
    requests = None  # type: ignore[assignment]


class OpenFDAVetError(Exception):
    """Raised when the openFDA API returns an error."""
    pass


class RateLimitError(OpenFDAVetError):
    """Raised when API rate limit is exceeded."""
    pass


class OpenFDAVet:
    """Client for the openFDA Animal & Veterinary Adverse Events API."""

    BASE_URL = "https://api.fda.gov/animalandveterinary/event.json"

    # Rate limits
    RATE_LIMIT_PER_MINUTE = 240
    DAILY_LIMIT_NO_KEY = 1_000
    DAILY_LIMIT_WITH_KEY = 120_000
    MAX_SKIP = 25_000
    MAX_LIMIT = 1_000

    def __init__(self, api_key: Optional[str] = None, session: Optional[Any] = None):
        """
        Initialize the client.

        Args:
            api_key: openFDA API key (free from https://open.fda.gov/apis/authentication/).
                     Without a key, rate limit is 1,000 requests/day.
                     With a key, rate limit is 120,000 requests/day.
            session: Optional pre-built HTTP session (anything with a ``.get()``
                     matching requests.Session). Mainly for testing/dependency
                     injection; if omitted, a ``requests.Session`` is created.
        """
        self.api_key = api_key
        if session is not None:
            self.session = session
        else:
            if requests is None:
                raise ImportError("Install requests: pip install requests")
            self.session = requests.Session()
            self.session.headers.update({"Accept": "application/json"})

    def _build_search_query(
        self,
        species: Optional[str] = None,
        breed: Optional[str] = None,
        drug: Optional[str] = None,
        reaction: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        raw_query: Optional[str] = None,
    ) -> Optional[str]:
        """Build an openFDA search query string from structured parameters."""
        parts = []

        for field, value in (("species", species), ("breed", breed), ("drug", drug),
                             ("reaction", reaction), ("raw query", raw_query)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise OpenFDAVetError(f"Provide a nonempty {field}.")

        if raw_query:
            parts.append(raw_query)
        if species is not None:
            # The FDA keyword field contains both title and sentence case.
            label = " ".join(species.split())
            title, sentence = label.title(), label.capitalize()
            clause = f'animal.species:"{title}"'
            if title != sentence:
                clause = f'({clause} OR animal.species:"{sentence}")'
            parts.append(clause)
        if breed:
            parts.append(f'animal.breed.breed_component:"{breed}"')
        if drug:
            name = drug.upper()
            parts.append(f'(drug.brand_name:"{name}" OR drug.active_ingredients.name:"{name}")')
        if reaction:
            parts.append(f'reaction.veddra_term_name:"{reaction}"')
        if date_from is not None or date_to is not None:
            def boundary(value):
                if value is None:
                    return "*"
                if not re.fullmatch(r"\d{4}(?:-\d{2}-\d{2}|\d{4})", value):
                    raise OpenFDAVetError("Use YYYY-MM-DD or YYYYMMDD dates.")
                compact = value.replace("-", "")
                try:
                    datetime.strptime(compact, "%Y%m%d")
                except ValueError:
                    raise OpenFDAVetError("Invalid calendar date.") from None
                return compact

            start, end = boundary(date_from), boundary(date_to)
            if end != "*" and start > end:
                raise OpenFDAVetError("Start date must not follow end date.")
            parts.append(f"original_receive_date:[{start} TO {end}]")

        # Join with a spaced " AND ". The HTTP layer (requests) percent-encodes
        # the space to "+", producing the correct "...+AND+..." on the wire.
        # A literal "+AND+" here would be double-encoded to "%2BAND%2B" and break
        # any multi-filter query.
        return " AND ".join(parts) if parts else None

    def _request(self, params: dict[str, Any]) -> dict[str, Any]:
        """Make a request to the openFDA API with error handling."""
        # Copy so we never mutate the caller's dict (e.g. injecting api_key).
        params = dict(params)
        if self.api_key:
            params["api_key"] = self.api_key

        try:
            response = self.session.get(self.BASE_URL, params=params, timeout=30)
        except (OSError, ValueError):
            # Transport exceptions can include the entire URL and API key.
            raise OpenFDAVetError("Could not reach openFDA.") from None

        if response.status_code == 429:
            raise RateLimitError(
                "Rate limit exceeded. With an API key: 240/min, 120K/day. "
                "Without: 240/min, 1K/day."
            )

        if response.status_code not in (200, 404):
            raise OpenFDAVetError(f"openFDA returned HTTP {response.status_code}.")
        try:
            data = response.json()
        except ValueError:
            raise OpenFDAVetError("Invalid openFDA response.") from None
        error = data.get("error") if isinstance(data, dict) else None
        if response.status_code == 404:
            if (isinstance(error, dict) and error.get("code") == "NOT_FOUND"
                    and error.get("message") == "No matches found!"
                    and "results" not in data and "meta" not in data):
                return {"meta": {"results": {"total": 0}}, "results": []}
            raise OpenFDAVetError("openFDA returned HTTP 404.")

        if not isinstance(data, dict) or "error" in data or not isinstance(data.get("results"), list):
            raise OpenFDAVetError("Invalid openFDA response.")
        if "count" in params:
            for row in data["results"]:
                if (not isinstance(row, dict) or ("term" in row) == ("time" in row)
                        or not isinstance(row.get("term", row.get("time")), str)
                        or type(row.get("count")) is not int or row["count"] < 0):
                    raise OpenFDAVetError("Invalid openFDA count response.")
        else:
            try:
                total = data["meta"]["results"]["total"]
            except (TypeError, KeyError):
                raise OpenFDAVetError("Missing openFDA total.") from None
            rows = data["results"]
            skip = params.get("skip", 0)
            offset = data["meta"]["results"].get("skip", skip)
            if (type(total) is not int or total < 0 or type(offset) is not int or offset != skip
                    or len(rows) > params.get("limit", self.MAX_LIMIT)
                    or (not rows and skip < total) or (rows and skip + len(rows) > total)
                    or any(not isinstance(row, dict) for row in rows)):
                raise OpenFDAVetError("Inconsistent openFDA search page.")
        return data

    def search(
        self,
        species: Optional[str] = None,
        breed: Optional[str] = None,
        drug: Optional[str] = None,
        reaction: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        raw_query: Optional[str] = None,
        limit: int = 10,
        skip: int = 0,
        sort: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Search adverse event reports.

        Args:
            species: Animal species (e.g., "Dog", "Cat", "Horse")
            breed: Breed name (e.g., "Labrador Retriever")
            drug: Drug name (e.g., "Amoxicillin", "Ivermectin")
            reaction: Adverse reaction (e.g., "Seizure", "Vomiting")
            date_from: Start date (YYYY-MM-DD)
            date_to: End date (YYYY-MM-DD)
            raw_query: Raw openFDA search syntax (advanced)
            limit: Max results to return (1-1000)
            skip: Number of results to skip (max 25000)
            sort: Sort field and direction (e.g., "original_receive_date:desc")

        Returns:
            dict with "meta" and "results" keys

        Example:
            >>> client.search(species="Dog", drug="Carprofen", limit=5)
        """
        params: dict[str, Any] = {}

        query = self._build_search_query(
            species=species, breed=breed, drug=drug,
            reaction=reaction, date_from=date_from, date_to=date_to,
            raw_query=raw_query,
        )
        if query:
            params["search"] = query

        if type(limit) is not int or limit < 1 or type(skip) is not int or not 0 <= skip <= self.MAX_SKIP:
            raise OpenFDAVetError("Invalid search limit or offset.")
        params["limit"] = min(limit, self.MAX_LIMIT)

        if skip > 0:
            params["skip"] = skip

        if sort:
            params["sort"] = sort

        return self._request(params)

    def count(
        self,
        field: str,
        species: Optional[str] = None,
        breed: Optional[str] = None,
        drug: Optional[str] = None,
        reaction: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        raw_query: Optional[str] = None,
        exact: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Count adverse events grouped by a field.

        Args:
            field: Field to count by. Common fields:
                   "animal.species", "animal.breed.breed_component",
                   "drug.brand_name", "reaction.veddra_term_name",
                   "original_receive_date"
            species: Filter by species
            drug: Filter by drug name
            reaction: Filter by reaction
            exact: Count whole field phrases (append ".exact"). openFDA tokenizes
                   text fields for counting unless the ".exact" variant is used, so
                   without this you get counts of word fragments, not full terms.
                   Set False to count the tokenized/base field instead.
            (other search params also accepted)

        Returns:
            Buckets with count and term (or time for date counts).

        Example:
            >>> client.count("reaction.veddra_term_name", species="Cat", drug="Ivermectin")
        """
        # Species and report date already aggregate directly. Their .exact
        # variants can return "Nothing to count" for a populated result set.
        count_field = field
        if exact and field not in ("animal.species", "original_receive_date") and not field.endswith(".exact"):
            count_field = f"{field}.exact"
        params: dict[str, Any] = {"count": count_field}

        query = self._build_search_query(
            species=species, breed=breed, drug=drug,
            reaction=reaction, date_from=date_from, date_to=date_to,
            raw_query=raw_query,
        )
        if query:
            params["search"] = query

        data = self._request(params)
        return data.get("results", [])

    def paginate(
        self,
        species: Optional[str] = None,
        breed: Optional[str] = None,
        drug: Optional[str] = None,
        reaction: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        raw_query: Optional[str] = None,
        page_size: int = 100,
        max_results: int = 25_000,
        delay: float = 0.3,
    ) -> Generator[list[dict[str, Any]], None, None]:
        """
        Paginate through adverse event results.

        Yields pages of results up to max_results or the API skip limit (25,000).

        Args:
            page_size: Results per page (max 1000)
            max_results: Stop after this many total results
            delay: Seconds between requests (respect rate limits)
            (other search params also accepted)

        Yields:
            List of adverse event dicts per page

        Example:
            >>> for page in client.paginate(species="Dog", drug="NSAID", page_size=100):
            ...     for event in page:
            ...         print(event["unique_aer_id_number"])
        """
        skip = 0
        fetched = 0
        expected_total = None
        page_size = min(page_size, self.MAX_LIMIT)

        while skip <= self.MAX_SKIP and fetched < max_results:
            remaining = max_results - fetched
            current_limit = min(page_size, remaining)

            data = self.search(
                species=species, breed=breed, drug=drug,
                reaction=reaction, date_from=date_from, date_to=date_to,
                raw_query=raw_query, limit=current_limit, skip=skip,
            )

            total = data["meta"]["results"]["total"]
            if expected_total is None:
                expected_total = total
            elif total != expected_total:
                raise OpenFDAVetError("openFDA total changed during pagination. Restart the search.")

            results = data["results"]
            if not results:
                break

            # Advance before yielding because callers may consume or clear the list.
            fetched += len(results)
            skip += len(results)
            yield results

            if fetched >= total or fetched >= max_results:
                break

            if delay > 0:
                time.sleep(delay)

    def get_total(
        self,
        species: Optional[str] = None,
        drug: Optional[str] = None,
        reaction: Optional[str] = None,
        raw_query: Optional[str] = None,
    ) -> int:
        """Get total count of matching adverse events."""
        data = self.search(
            species=species, drug=drug, reaction=reaction,
            raw_query=raw_query, limit=1,
        )
        return data["meta"]["results"]["total"]

    # --- Convenience methods ---

    def dog_events(self, drug: Optional[str] = None, limit: int = 10) -> dict[str, Any]:
        """Shortcut: search adverse events for dogs."""
        return self.search(species="Dog", drug=drug, limit=limit)

    def cat_events(self, drug: Optional[str] = None, limit: int = 10) -> dict[str, Any]:
        """Shortcut: search adverse events for cats."""
        return self.search(species="Cat", drug=drug, limit=limit)

    def horse_events(self, drug: Optional[str] = None, limit: int = 10) -> dict[str, Any]:
        """Shortcut: search adverse events for horses."""
        return self.search(species="Horse", drug=drug, limit=limit)

    def _top_counts(self, field: str, species: str, drug: Optional[str] = None) -> list[dict[str, Any]]:
        if species is None:
            raise OpenFDAVetError("Provide a species label.")
        return self.count(field, species=species, drug=drug)

    def top_reactions(self, species: str, drug: Optional[str] = None) -> list[dict[str, Any]]:
        """Get top adverse reactions for a species (optionally filtered by drug)."""
        return self._top_counts("reaction.veddra_term_name", species, drug)

    def top_drugs(self, species: str) -> list[dict[str, Any]]:
        """Group reports by active ingredient. Product brands can be masked."""
        return self._top_counts("drug.active_ingredients.name", species)

    def top_breeds(self, species: str) -> list[dict[str, Any]]:
        """Get breeds with most adverse event reports for a species."""
        return self._top_counts("animal.breed.breed_component", species)


# --- Quick test ---
if __name__ == "__main__":
    client = OpenFDAVet()
    print("Top 5 species by adverse events:")
    for item in client.count("animal.species")[:5]:
        print(f"  {item['term']}: {item['count']:,}")

    print("\nTop 5 active ingredients reported for dogs:")
    for item in client.top_drugs("Dog")[:5]:
        print(f"  {item['term']}: {item['count']:,}")

    print("\nTop 5 reactions for cats:")
    for item in client.top_reactions("Cat")[:5]:
        print(f"  {item['term']}: {item['count']:,}")
