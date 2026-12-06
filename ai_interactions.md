# AI Interactions Log

Material AI assistance on this project, with what was reviewed and what changed. Generated output is treated as a candidate until it has been read, run, and tested by the author.

| Date | Milestone | Tool | Task | Review and outcome |
|------|-----------|------|------|--------------------|
| 2026-12-06 | Planning | Claude | Read the problem baseline, solution design, and synthetic spreadsheets, then propose a build plan and list data gaps. | Plan reviewed by the author. Four choices made: Transfers added as a department, synthetic Contents and Adviser data, pluggable AI provider with an offline default, and Copilot used for code generation. |
| 2026-12-06 | 1 Scaffold | Claude | Create the folder layout, contributor guide, ignore rules, and decision log. | Reviewed by the author, who accepted decisions D1 to D12 with changes to D1 and D9. |
| 2026-12-06 | 2 Data | Claude | Write the setup script, the synthetic data generator, and the expected-result files. | Pending author review. Expected results were written by hand per row, not computed by the engine. |
| 2026-12-06 | 3 Engine | Claude | Write tests from the requirements and expected-result files, then write the audit log, rule library, store, intake, classifier, and worklist modules. | Tests run against the code: 52 pass. One test was wrong, not the code: it expected a blank matching department for assigned items. Author review pending. |
| 2026-12-06 | 4 Access and workbench | Claude | Write the access gateway, shared workspace, workbench screens, and 30 access tests. | 82 tests pass. A run of the app against a stand-in for Streamlit found one defect, which was fixed: the upload result was stored as a pair instead of a report. The screens have not been seen in a browser. Author review pending. |
| 2026-12-06 | 5 Drafts and reassign | Claude | Write the Adviser directory, draft service, draft actions, reassign action, workbench panels, and 36 tests. | 118 tests pass. Three failures were mistakes in the new tests (a wrong item count, a wrong denial count, and a history list missing the draft event), not in the code. Author review pending. |
| 2026-12-06 | 5b Interface adjustments | Claude | Replace the tabs with a view selector that keeps its place, add row selection with a copyable Item ID and an open-item button, make banners dismissible, add an Admin Associate (gateway, tests, screens). | 136 tests pass. A run against a stand-in for Streamlit confirms the view stays put after a claim or assign, open-from-worklist, banner dismiss, and the Admin flows. The screens have not been seen in a browser. Author review pending. |
| 2026-12-06 | 5c Interface revisions | Claude | Return the views to tabs that keep the selected tab, select a row by clicking any cell, and replace Mark seen with a dismiss button on notices. | 136 tests pass. Stand-in run passes. Not seen in a browser. Author review pending. |
| 2026-12-06 | 6 AI service and checker | Claude | Write the offline matcher, the optional Claude provider, the C6 checker, workspace and gateway actions for suggestions and wording, screens, and 29 tests. | 165 tests pass. The offline matcher reproduces the hand-written expected suggestions. The Claude provider is tested only against a stand-in client and has not been run against the live service. Author review pending. |
| 2026-12-06 | 7 Validation evidence | Claude | Write scenario tests S1 to S8, the 2,000-row timing test, and a script that writes the validation evidence record. | 174 tests pass. The evidence was generated on Claude's Linux workspace, so the timing needs a rerun on the author's machine. The Associate rating of drafts and the timed S1 run were not done. Author review pending. |
| 2026-12-06 | 8 Report | Claude | Draft the updated Solution Design Report from the earlier report, the decision log, and the validation evidence, and rebuild the diagrams. | 14-page PDF built and checked page by page for layout. The author must read the text against the prototype and put it in their own words before submitting. |

## Rejected or revised output

- The Copilot prompts in `docs/copilot-prompts/milestone-3.md` were prepared and not used, because the author asked Claude to write the code.
- A test expected a blank matching-department list for assigned items. The test was corrected, since recording the single matching department is useful for source tracing.
- The first workbench draft passed a pair to a function that expected a report. The stand-in run caught it before it reached the author.
- The first workbench draft used a Streamlit argument that is deprecated in the installed version. It was removed.
- Contents was first treated as a required column. The author's real export has none, so uploading it failed. Contents is now optional (decision D14).
- Three new tests expected the wrong numbers. The expected values were rechecked against the data and corrected, and the code was left as written.
- The README said a 2,000-row timing test existed when none did. The test was added in milestone 7 and the claim now matches.
- The first S2 test expected the new item at position one. The report text and FR-8 disagree, so the test was changed to check the Time-Sensitive group (decision D28).
- Three checker tests failed because the test helper left out four required item fields. The helper was fixed, not the checker.
- A run of the UI stand-in saved a test Title to the demo Title list file and broke the next run. The file was removed, and the stand-in run now removes it afterwards.
