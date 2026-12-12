import { test } from "node:test";
import assert from "node:assert/strict";
import { OpenFDAVet, OpenFDAVetError } from "./dist/openfda-vet.js";

const api = new OpenFDAVet("SYNTHETIC_KEY");
const page = { meta: { results: { total: 41 } }, results: [{ unique_aer_id_number: "example" }] };
const noMatches = {error: {code:"NOT_FOUND", message:"No matches found!"}};

test("only the documented no-match response yields zero", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(noMatches, {status:404}));
  assert.equal(await api.getTotal({}), 0);
  assert.deepEqual(await api.topDrugs("Dog"), []);
  for (const [status, body] of [[404, "Resource unavailable"], [404,{error:{code:"NOT_FOUND"}}],
    [200,{}], [200,{results:[], meta:{results:{total:-1}}}], [500,noMatches]]) {
    request.mock.mockImplementation(async () => Response.json(body,{status}));
    await assert.rejects(api.getTotal({}), OpenFDAVetError);
  }
  request.mock.mockImplementation(async () => Response.json({results:[{}]}));
  await assert.rejects(api.topDrugs("Dog"), OpenFDAVetError);
});

test("redacts transport failures and malformed responses", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async url => { throw new Error(url); });
  for (const failure of [undefined, new Response("SYNTHETIC_KEY"), new Response("SYNTHETIC_KEY",{status:500})]) {
    if (failure) request.mock.mockImplementation(async () => failure);
    await assert.rejects(api.search(), e => e instanceof OpenFDAVetError && !e.message.includes("SYNTHETIC_KEY"));
  }
});

test("supports older end dates, checks dates, and searches both product fields", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  for (const filter of [{dateTo:"2024-02-30"}, {dateFrom:"2025-01-01",dateTo:"2024-01-01"}]) {
    await assert.rejects(api.search(filter), OpenFDAVetError);
  }
  assert.equal(request.mock.callCount(),0);
  await api.search({drug:"example",dateTo:"2000-12-31"});
  const query = new URL(request.mock.calls[0].arguments[0]).searchParams.get("search");
  assert.equal(query,'(drug.brand_name:"EXAMPLE" OR drug.active_ingredients.name:"EXAMPLE") AND original_receive_date:[* TO 20001231]');
  request.mock.mockImplementation(async () => Response.json({results:[{term:"Example",count:1}]}));
  assert.deepEqual(await api.topDrugs("Dog"),[{term:"Example",count:1}]);
  assert.equal(new URL(request.mock.calls[1].arguments[0]).searchParams.get("count"),"drug.active_ingredients.name.exact");
});

test("pagination honors the requested starting offset and total", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  for await (const rows of api.paginate({skip:40, maxResults:2, delayMs:0})) assert.equal(rows.length,1);
  assert.equal(request.mock.callCount(),1);
  assert.equal(new URL(request.mock.calls[0].arguments[0]).searchParams.get("skip"),"40");
});

test("date aggregations carry time instead of a term", async (t) => {
  const buckets = [{time:"20251201", count:42}];
  t.mock.method(globalThis, "fetch", async () => Response.json({results:buckets}));
  assert.deepEqual(await api.count("original_receive_date", {exact:false}), buckets);
});

test("species values use FDA casing and keyword and date counts use their native fields", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results:[]}));
  for (const [value, expected] of [["DOG","Dog"],["cat","Cat"]]) {
    await api.count("animal.species",{species:value});
    const params = new URL(request.mock.calls.at(-1).arguments[0]).searchParams;
    assert.equal(params.get("count"),"animal.species");
    assert.equal(params.get("search"),`animal.species:"${expected}"`);
  }
  await api.count("original_receive_date");
  assert.equal(new URL(request.mock.calls.at(-1).arguments[0]).searchParams.get("count"),"original_receive_date");
});

test("multiword species use both observed capitalizations", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results:[]}));
  for (const [species, first, second] of [
    [" guinea pig ", "Guinea Pig", "Guinea pig"],
    ["White tailed deer", "White Tailed Deer", "White tailed deer"],
    ["TURTLE DOVE", "Turtle Dove", "Turtle dove"],
  ]) {
    await api.count("animal.species", {species, reaction: "Example"});
    const params = new URL(request.mock.calls.at(-1).arguments[0]).searchParams;
    assert.equal(params.get("search"),
      `(animal.species:"${first}" OR animal.species:"${second}") AND reaction.veddra_term_name:"Example"`);
  }
});

test("empty species never broadens the query", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results:[]}));
  for (const species of ["", "   "]) {
    await assert.rejects(api.topDrugs(species), OpenFDAVetError);
  }
  assert.equal(request.mock.callCount(), 0);
});

test("count buckets have one string key and allow a reported blank term", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results: [{term: "", count: 2}]}));
  assert.equal((await api.count("animal.species"))[0].count, 2);
  for (const bucket of [{term: null}, {term: {}}, {term: "Dog", time: "20260101"}]) {
    request.mock.mockImplementation(async () => Response.json({results: [{...bucket, count: 1}]}));
    await assert.rejects(api.count("animal.species"), OpenFDAVetError);
  }
});

test("rejects inconsistent search pages", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  const event = page.results[0];
  for (const [results, total, offset, skip] of [
    [[], 4, 0, 0], [[null], 1, 0, 0], [[[]], 1, 0, 0],
    [[event], 4, 0, 2], [[event], 2, 2, 2], [[event, event], 2, 0, 0],
  ]) {
    request.mock.mockImplementation(async () => Response.json({meta: {results: {total, skip: offset}}, results}));
    await assert.rejects(api.search({skip, limit: 1}), OpenFDAVetError);
  }
});

test("pagination cannot silently truncate after a short page", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  for (const total of [0, 3]) {
    const responses = [page, {meta: {results: {total}}, results: []}];
    request.mock.mockImplementation(async () => Response.json(responses.shift()));
    const pages = api.paginate({pageSize: 2, delayMs: 0});
    assert.deepEqual((await pages.next()).value, page.results);
    await assert.rejects(pages.next(), OpenFDAVetError);
  }
});

test("invalid search windows fail before transport", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  for (const params of [{limit: 0}, {skip: -1}, {skip: 1.5}, {limit: false}])
    await assert.rejects(api.search(params), OpenFDAVetError);
  assert.equal(request.mock.callCount(), 0);
});

test("blank filters cannot turn into an unfiltered request", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results: []}));
  for (const name of ["drug", "breed", "reaction", "rawQuery"]) {
    for (const value of ["", "  "]) {
      await assert.rejects(api.count("animal.species", {[name]: value}), OpenFDAVetError);
    }
  }
  assert.equal(request.mock.callCount(), 0);
});

test("required species cannot be omitted by helpers", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json({results: []}));
  for (const method of ["topDrugs", "topBreeds", "topReactions"]) {
    await assert.rejects(api[method](), OpenFDAVetError);
  }
  assert.equal(request.mock.callCount(), 0);
});

test("a changed total fails before yielding a mixed page", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(page));
  for (const total of [2, 4]) {
    const replies = [
      {meta: {results: {total: 3}}, results: [{unique_aer_id_number: "first"}]},
      {meta: {results: {total}}, results: [{unique_aer_id_number: "second"}]},
    ];
    request.mock.mockImplementation(async () => Response.json(replies.shift()));
    const pages = api.paginate({pageSize: 1, delayMs: 0});
    assert.equal((await pages.next()).value[0].unique_aer_id_number, "first");
    await assert.rejects(pages.next(), OpenFDAVetError);
  }
});

test("contradictory no-match responses fail", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(noMatches, {status:404}));
  for (const extra of [{results: page.results}, {meta: {results: {total: 1}}}]) {
    request.mock.mockImplementation(async () => Response.json({...noMatches, ...extra}, {status:404}));
    await assert.rejects(api.getTotal({}), OpenFDAVetError);
  }
});

test("consuming a page cannot rewind the offset", async (t) => {
  const replies = ["first", "second"].map(key => ({
    meta: {results: {total: 2}}, results: [{unique_aer_id_number: key}],
  }));
  const request = t.mock.method(globalThis, "fetch", async () => Response.json(replies.shift()));
  const pages = api.paginate({pageSize: 1, delayMs: 0});
  assert.equal((await pages.next()).value.pop().unique_aer_id_number, "first");
  assert.equal((await pages.next()).value[0].unique_aer_id_number, "second");
  assert.equal(new URL(request.mock.calls[1].arguments[0]).searchParams.get("skip"), "1");
  assert.equal((await pages.next()).done, true);
});
