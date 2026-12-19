# New file intake

For an unfamiliar Jira attachment, place a copy under `data/inbox/<issue-key>/`. Keep the original file unchanged. Run `profile_input.py` to produce a structure-only report under `reports/profiles/`. The profile contains column names, inferred types, blank counts, and structural information; it does not copy sample field values into the report.

If the file belongs to a feed the pipeline already supports, place it in that feed's `data/raw/` folder and rerun `run_pipeline.py`. If its schema is new, use the profile together with the Jira error and expected output to add a source-specific parser and validation rule before moving it into the active raw folder.
