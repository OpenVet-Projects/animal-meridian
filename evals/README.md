# Community review cases

Each synthetic prompt in [cases.json](cases.json) tests one behavior that a clinician or developer can observe. To evaluate an assistant, run each prompt in a fresh session. Record the model, skill revision, date, answer, and a pass or fail for each expected behavior. Review clinical responses with a veterinarian. These examples cover a few failure modes and cannot establish clinical performance.

To contribute a case, add an entry with a stable ID, a fictional prompt, observable expectations, and a supporting source. Link a primary reference or applicable label for a clinical claim. The optional `demo` field runs the specified lookup against the browser demo in CI. The checker and its table share the [Markdown warning matrix](../assets/species-drug-safety-matrix.md). Clinical review is pending. Keep each preset in order with one status per species. Use Pending, Caution or Emergency, optionally followed by a period, a space and a warning. Run `python3 scripts/sync_safety_warnings.py` to regenerate the table, then `python3 scripts/sync_safety_warnings.py --check`.

Run `python3 -m unittest discover -s evals -p test_containment.py` to check the withheld material in the standalone skills, Hermes responses and review document. The offline browser tests check each species and preset, changes to either input and the emergency contacts. These checks demonstrate what the distributed files contain. A veterinarian still needs to assess the warnings and any proposed replacement content.

Run the citation client tests with `python3 -m unittest discover -s evals -p test_references.py`. To exercise the demo, install Python Playwright, run `python3 -m playwright install chromium`, then `python3 -m unittest discover -s evals -p test_demo.py`.
