/**
 * OpenFDA Veterinary Adverse Events SDK
 * ======================================
 * TypeScript client for the openFDA Animal & Veterinary Adverse Events API.
 * Part of the Animal Meridian open veterinary AI skill library.
 *
 * Usage:
 *   import { OpenFDAVet } from "./openfda-vet";
 *
 *   const client = new OpenFDAVet("YOUR_API_KEY"); // or omit for unauth'd
 *
 *   const events = await client.search({ species: "Dog", drug: "Carprofen", limit: 10 });
 *   const counts = await client.count("reaction.veddra_term_name", { species: "Cat" });
 *   const topDrugs = await client.topDrugs("Dog");
 *
 * API Reference: https://open.fda.gov/apis/animalandveterinary/event/
 * Get API Key:   https://open.fda.gov/apis/authentication/
 */

// --- Types ---

interface Measurement {
  min?: number;
  max?: number;
  unit?: string;
  qualifier?: string;
}

export interface AdverseEvent {
  unique_aer_id_number: string;
  report_id?: string;
  original_receive_date?: string;
  animal?: {
    species?: string;
    breed?: { breed_component?: string };
    weight?: Measurement;
    age?: Measurement;
    gender?: string;
  };
  drug?: Array<{
    brand_name?: string;
    dosage_form?: string;
    route?: string;
    active_ingredients?: Array<{ name: string }>;
  }>;
  reaction?: Array<{
    veddra_term_name?: string;
    veddra_term_code?: string;
    veddra_version?: number;
  }>;
}

export interface SearchResponse {
  meta: {
    disclaimer: string;
    license: string;
    last_updated: string;
    results: {
      skip: number;
      limit: number;
      total: number;
    };
  };
  results: AdverseEvent[];
}

export type CountResult = { count: number } & (
  | { term: string; time?: never }
  | { time: string; term?: never }
);

export interface SearchParams {
  species?: string;
  breed?: string;
  drug?: string;
  reaction?: string;
  dateFrom?: string;
  dateTo?: string;
  rawQuery?: string;
  limit?: number;
  skip?: number;
  sort?: string;
}

// --- Errors ---

export class OpenFDAVetError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "OpenFDAVetError";
  }
}

export class RateLimitError extends OpenFDAVetError {
  constructor() {
    super(
      "Rate limit exceeded. With API key: 240/min, 120K/day. Without: 240/min, 1K/day."
    );
    this.name = "RateLimitError";
  }
}

// --- Client ---

export class OpenFDAVet {
  private readonly baseUrl =
    "https://api.fda.gov/animalandveterinary/event.json";
  private readonly apiKey?: string;

  static readonly MAX_LIMIT = 1000;
  static readonly MAX_SKIP = 25000;

  /**
   * Create a new client.
   * @param apiKey - Free API key from https://open.fda.gov/apis/authentication/
   *                 Without key: 1,000 requests/day. With key: 120,000/day.
   */
  constructor(apiKey?: string) {
    this.apiKey = apiKey;
  }

  private buildSearchQuery(params: SearchParams): string | undefined {
    const parts: string[] = [];

    for (const key of ["species", "breed", "drug", "reaction", "rawQuery"] as const) {
      const value = params[key];
      if (value !== undefined && (typeof value !== "string" || !value.trim()))
        throw new OpenFDAVetError(`Provide a nonempty ${key}.`);
    }

    if (params.rawQuery) parts.push(params.rawQuery);
    if (params.species !== undefined) {
      // The FDA keyword field contains both title and sentence case.
      const label = params.species.trim().replace(/\s+/g, " ").toLowerCase();
      const title = label.replace(/\b[a-z]/g, letter => letter.toUpperCase());
      const sentence = label[0].toUpperCase() + label.slice(1);
      const clause = `animal.species:"${title}"`;
      parts.push(title === sentence ? clause : `(${clause} OR animal.species:"${sentence}")`);
    }
    if (params.breed)
      parts.push(`animal.breed.breed_component:"${params.breed}"`);
    if (params.drug) {
      const name = params.drug.toUpperCase();
      parts.push(`(drug.brand_name:"${name}" OR drug.active_ingredients.name:"${name}")`);
    }
    if (params.reaction)
      parts.push(`reaction.veddra_term_name:"${params.reaction}"`);

    if (params.dateFrom !== undefined || params.dateTo !== undefined) {
      const boundary = (value?: string) => {
        if (value === undefined) return "*";
        if (!/^\d{4}(?:-\d{2}-\d{2}|\d{4})$/.test(value))
          throw new OpenFDAVetError("Use YYYY-MM-DD or YYYYMMDD dates.");
        const compact = value.replace(/-/g, "");
        const iso = compact.replace(/^(\d{4})(\d{2})(\d{2})$/, "$1-$2-$3");
        const date = new Date(iso);
        if (iso.startsWith("0000") || !Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== iso)
          throw new OpenFDAVetError("Invalid calendar date.");
        return compact;
      };
      const from = boundary(params.dateFrom);
      const to = boundary(params.dateTo);
      if (to !== "*" && from > to)
        throw new OpenFDAVetError("Start date must not follow end date.");
      parts.push(`original_receive_date:[${from} TO ${to}]`);
    }

    // Join with a spaced " AND ". URLSearchParams percent-encodes the space to
    // "+", producing the correct "...+AND+..." on the wire. A literal "+AND+"
    // here would be double-encoded to "%2BAND%2B" and break multi-filter queries.
    return parts.length > 0 ? parts.join(" AND ") : undefined;
  }

  private async request(
    queryParams: Record<string, string>
  ): Promise<SearchResponse> {
    const params = new URLSearchParams(queryParams);
    if (this.apiKey) params.set("api_key", this.apiKey);

    const url = `${this.baseUrl}?${params.toString()}`;
    let response: Response;
    try {
      response = await fetch(url);
    } catch {
      throw new OpenFDAVetError("Could not reach openFDA.");
    }

    if (response.status === 429) throw new RateLimitError();

    if (response.status !== 200 && response.status !== 404)
      throw new OpenFDAVetError(`openFDA returned HTTP ${response.status}.`);
    const data = await response.json().catch(() => {
      throw new OpenFDAVetError("Invalid openFDA response.");
    });
    if (response.status === 404) {
      if (data?.error?.code !== "NOT_FOUND" || data.error.message !== "No matches found!" ||
          "results" in data || "meta" in data)
        throw new OpenFDAVetError("openFDA returned HTTP 404.");
      return {
        meta: {
          disclaimer: "",
          license: "",
          last_updated: "",
          results: { skip: 0, limit: 0, total: 0 },
        },
        results: [],
      };
    }

    if (!Array.isArray(data?.results) || "error" in data)
      throw new OpenFDAVetError("Invalid openFDA response.");
    if (queryParams.count) {
      if (data.results.some((row: CountResult) =>
        !row || typeof row !== "object" || ("term" in row) === ("time" in row) ||
        typeof ("term" in row ? row.term : row.time) !== "string" ||
        !Number.isSafeInteger(row.count) || row.count < 0))
        throw new OpenFDAVetError("Invalid openFDA count response.");
    } else {
      const total = data.meta?.results?.total;
      const skip = Number(queryParams.skip ?? 0);
      const size = data.results.length;
      const offset = data.meta?.results?.skip;
      if (!Number.isSafeInteger(total) || total < 0 ||
          (offset !== undefined && offset !== skip) ||
          size > Number(queryParams.limit) ||
          (size === 0 ? skip < total : skip + size > total) ||
          data.results.some((row: unknown) => !row || typeof row !== "object" || Array.isArray(row)))
        throw new OpenFDAVetError("Inconsistent openFDA search page.");
    }
    return data as SearchResponse;
  }

  /**
   * Search adverse event reports.
   *
   * @example
   * const events = await client.search({ species: "Dog", drug: "Carprofen", limit: 5 });
   */
  async search(params: SearchParams = {}): Promise<SearchResponse> {
    const queryParams: Record<string, string> = {};

    const query = this.buildSearchQuery(params);
    if (query) queryParams.search = query;

    const { limit = 10, skip = 0 } = params;
    if (!Number.isInteger(limit) || limit < 1 || !Number.isInteger(skip) || skip < 0 || skip > OpenFDAVet.MAX_SKIP)
      throw new OpenFDAVetError("Invalid search limit or offset.");
    queryParams.limit = String(Math.min(limit, OpenFDAVet.MAX_LIMIT));
    if (skip) queryParams.skip = String(skip);

    if (params.sort) queryParams.sort = params.sort;

    return this.request(queryParams);
  }

  /**
   * Count adverse events grouped by a field.
   *
   * @param field - Field to count by (e.g., "animal.species", "drug.brand_name",
   *                "reaction.veddra_term_name", "animal.breed.breed_component")
   * @param params - Optional search filters plus `exact` (default true). openFDA
   *                tokenizes text fields for counting unless the ".exact" variant
   *                is used, so without it you get counts of word fragments rather
   *                than whole terms. Pass `{ exact: false }` to count the base field.
   *
   * @example
   * const counts = await client.count("reaction.veddra_term_name", { species: "Cat" });
   */
  async count(
    field: string,
    params: Omit<SearchParams, "limit" | "skip" | "sort"> & { exact?: boolean } = {}
  ): Promise<CountResult[]> {
    const { exact = true, ...searchParams } = params;
    // Species and report date aggregate on their native fields.
    const native = field === "animal.species" || field === "original_receive_date";
    const countField = exact && !native && !field.endsWith(".exact") ? `${field}.exact` : field;
    const queryParams: Record<string, string> = { count: countField };

    const query = this.buildSearchQuery(searchParams);
    if (query) queryParams.search = query;

    const data = await this.request(queryParams);
    return (data.results as unknown as CountResult[]) || [];
  }

  /**
   * Paginate through results. Yields pages up to maxResults or API limit (25,000).
   *
   * @param params - Search filters plus `pageSize`, `maxResults`, and `delayMs`
   *                (milliseconds to wait between page requests to respect rate
   *                limits; default 300, set 0 to disable).
   *
   * @example
   * for await (const page of client.paginate({ species: "Dog", drug: "NSAID" })) {
   *   for (const event of page) console.log(event.unique_aer_id_number);
   * }
   */
  async *paginate(
    params: SearchParams & {
      pageSize?: number;
      maxResults?: number;
      delayMs?: number;
    } = {}
  ): AsyncGenerator<AdverseEvent[]> {
    const pageSize = Math.min(params.pageSize ?? 100, OpenFDAVet.MAX_LIMIT);
    const maxResults = params.maxResults ?? OpenFDAVet.MAX_SKIP;
    const delayMs = params.delayMs ?? 300;
    let skip = params.skip ?? 0;
    if (!Number.isInteger(skip) || skip < 0 || skip > OpenFDAVet.MAX_SKIP)
      throw new OpenFDAVetError("Invalid starting offset.");
    let fetched = 0;
    let expectedTotal: number | undefined;

    while (skip <= OpenFDAVet.MAX_SKIP && fetched < maxResults) {
      const remaining = maxResults - fetched;
      const currentLimit = Math.min(pageSize, remaining);

      const data = await this.search({ ...params, limit: currentLimit, skip });
      const total = data.meta.results.total;
      expectedTotal ??= total;
      if (total !== expectedTotal)
        throw new OpenFDAVetError("openFDA total changed during pagination. Restart the search.");

      const results = data.results;
      if (!results.length) break;

      // Advance before yielding because callers may consume or clear the array.
      fetched += results.length;
      skip += results.length;
      yield results;

      if (skip >= total || fetched >= maxResults) break;

      // Throttle between pages to respect the API rate limit.
      if (delayMs > 0) {
        await new Promise<void>((resolve) => setTimeout(resolve, delayMs));
      }
    }
  }

  /**
   * Get total count of matching adverse events.
   */
  async getTotal(
    params: Omit<SearchParams, "limit" | "skip">
  ): Promise<number> {
    const data = await this.search({ ...params, limit: 1 });
    return data.meta.results.total;
  }

  // --- Convenience methods ---

  /** Search adverse events for dogs. */
  async dogEvents(drug?: string, limit = 10) {
    return this.search({ species: "Dog", drug, limit });
  }

  /** Search adverse events for cats. */
  async catEvents(drug?: string, limit = 10) {
    return this.search({ species: "Cat", drug, limit });
  }

  /** Search adverse events for horses. */
  async horseEvents(drug?: string, limit = 10) {
    return this.search({ species: "Horse", drug, limit });
  }

  private topCounts(field: string, species: string, drug?: string) {
    if (species === undefined) throw new OpenFDAVetError("Provide a species label.");
    return this.count(field, { species, drug });
  }

  /** Top adverse reactions for a species. */
  async topReactions(species: string, drug?: string) {
    return this.topCounts("reaction.veddra_term_name", species, drug);
  }

  /** Group reports by active ingredient. Product brands can be masked. */
  async topDrugs(species: string) {
    return this.topCounts("drug.active_ingredients.name", species);
  }

  /** Breeds with most adverse event reports. */
  async topBreeds(species: string) {
    return this.topCounts("animal.breed.breed_component", species);
  }
}
