# Settings: `.devtech/project.json`

One JSON file, kept in the project. Every key must be there. `null` says "this project has none", and the tool then says so as a fact. A key that is missing or wrong stops the tool, because a forgotten setting must never look like a pass.

| Key | Value |
|---|---|
| `version` | `1` |
| `repository` | `owner/name` on GitHub |
| `branch` | The branch pull requests go into and releases come from |
| `ci` | `workflow`: the file name in `.github/workflows`. `required`: the job names, exactly as GitHub shows them on a pull request. `null` is always listed as a gap. For a pull request, runs started by `pull_request`, `push` and `workflow_dispatch` count. For a candidate, runs of the branch started by `push`, `workflow_dispatch`, `schedule` or the merge queue count |
| `releases` | `tag_prefix`: what release tags begin with, such as `v`. The last published GitHub release with that prefix is what a candidate is compared with. `null`: every change so far is listed, and every walk is needed |
| `test_site` | `environment`: the name evidence files must carry. `deploy_workflow`: the file name of the workflow that deploys to it. `apps`: see below. `null`: no test site |
| `impact_map` | The path of the map that the `release-impact-walks` skill reads. `null`: the tool cannot say what needs testing |
| `widths` | The screen widths, in pixels, each walk is needed at. For a project with no screens, use one width, such as `[1280]` |

Each app of the test site has:

- `name`: small letters, digits and hyphens.
- `health_url`: an `https` address that answers 200 with a JSON object and needs no sign-in. None is sent, and no redirect is followed. It is asked only when your settings are the ones on the branch, so that an unmerged change cannot choose what your machine connects to. Use the test site's address, never production's.
- `build_field`: the key in that object that holds the build's commit, 12 characters or more.

If an app does not report its commit yet, add that first. Without it, nothing shows that a green deploy changed the app.

A workflow that deploys to more than one place cannot be told apart by this tool. Give the test site a workflow file of its own.

The tool reads the settings and the map from your clone, and says when they differ from the candidate's or from the branch's.
