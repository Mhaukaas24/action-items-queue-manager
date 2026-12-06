# AI Interactions Log

Material AI assistance on this project, with what was reviewed and what changed. Generated output is treated as a candidate until it has been read, run, and tested by the author.

| Date | Milestone | Tool | Task | Review and outcome |
|------|-----------|------|------|--------------------|
| 2026-12-06 | Planning | Claude | Read the problem baseline, solution design, and synthetic spreadsheets, then propose a build plan and list data gaps. | Plan reviewed by the author. Four choices made: Transfers added as a department, synthetic Contents and Adviser data, pluggable AI provider with an offline default, and Copilot used for code generation. |
| 2026-12-06 | 1 Scaffold | Claude | Create the folder layout, contributor guide, ignore rules, and decision log. | Reviewed by the author, who accepted decisions D1 to D12 with changes to D1 and D9. |
| 2026-12-06 | 2 Data | Claude | Write the setup script, the synthetic data generator, and the expected-result files. | Pending author review. Expected results were written by hand per row, not computed by the engine. |
| 2026-12-06 | 3 Engine | Claude | Write tests from the requirements and expected-result files, then write the audit log, rule library, store, intake, classifier, and worklist modules. | Tests run against the code: 52 pass. One test was wrong, not the code: it expected a blank matching department for assigned items. Author review pending. |

## Rejected or revised output

- The Copilot prompts in `docs/copilot-prompts/milestone-3.md` were prepared and not used, because the author asked Claude to write the code.
- A test expected a blank matching-department list for assigned items. The test was corrected, since recording the single matching department is useful for source tracing.
