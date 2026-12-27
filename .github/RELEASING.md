# Releasing xlast

## One-time setup

1. Create the [GitHub environment `pypi`](https://github.com/Horsmann/xlast/settings/environments).
   Configure required reviewers there if you want manual approval. The workflow
   alone does not require approval.
2. Before the first upload, add a [pending Trusted Publisher](https://pypi.org/manage/account/publishing/)
   on PyPI. For an existing project, use its Publishing settings instead.

   | PyPI field | Value |
   | --- | --- |
   | Project name | `xlast` |
   | Owner | `Horsmann` |
   | Repository | `xlast` |
   | Workflow name | `publish.yml` |
   | Environment name | `pypi` |

   The publish job uses GitHub OIDC. No PyPI API token is needed.

## Publish a version

1. Check the version with `uv version --short`. For subsequent releases, run
   `uv version --bump patch` (or choose another bump) and include both
   `pyproject.toml` and `uv.lock` in the release commit.
2. Wait for Tests to pass on the commit you intend to release.
3. [Publish a GitHub release](https://github.com/Horsmann/xlast/releases/new)
   targeting that commit. The tag must match the package version, with an
   optional `v` prefix, such as `v0.1.0` or `0.1.0`. Pushing a tag alone
   does not publish. **GitHub pre-releases also upload to PyPI**, so use a
   pre-release version such as `0.2.0rc1` for those builds.
4. The release runs the test matrix, mypy, pre-commit and a clean wheel
   installation. After the checks pass, approve the `pypi` deployment if
   required. Verify the wheel and source archive on [PyPI](https://pypi.org/project/xlast/#files).
