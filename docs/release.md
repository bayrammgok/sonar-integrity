# Release procedure

1. Require green tests on all supported Python / OS combinations. Check the installed wheel and the evidence in [validation](validation.md). Keep raw surveys, local paths, private project code and user reports out of both archives.
2. From a clean checkout run `python -m build`, then `python -m twine check --strict dist/*`. Check wheel and sdist contents. Install the wheel into a clean environment, run the browser smoke test and check the real fixtures locally.
3. Create SHA256SUMS from inside dist with `sha256sum *.whl *.tar.gz > SHA256SUMS`. Attach these three files to a draft GitHub release targeting the exact tested commit. Keep RC releases marked as prereleases. Do not reuse a version.
4. Before stable publication, merge reviewed code, update the version and replace branch-specific links with the reviewed tag. Rebuild, verify and tag that exact main commit.
5. For first publication, the PyPI owner must configure a pending trusted publisher with project sonar-integrity, owner bayrammgok, repository sonar-integrity, workflow publish.yml and environment pypi. Enable deployment protection on the GitHub environment. Never put tokens in the repository.
6. Publishing the GitHub release does not automatically publish on PyPI. Dispatch the Publish reviewed release workflow on main with the public tag. It checks the tag against main, artifact names, checksums, metadata and CLI launch before the isolated OIDC publish job. Review the resulting project page and install the exact version from a clean environment.

A release candidate may remain GitHub-only. [Trusted publishing documentation](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
