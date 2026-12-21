# Release procedure

1. Require green tests on all supported Python / OS combinations. Check the installed wheel and the evidence in [validation](validation.md). Keep raw surveys, local paths, private project code and user reports out of both archives.
2. From a clean checkout run `python -m build`, then `python -m twine check --strict dist/*`. Check wheel and sdist contents. Install the wheel into a clean environment, run the browser smoke test and check the real fixtures locally.
3. Create SHA256SUMS from inside dist with `sha256sum *.whl *.tar.gz > SHA256SUMS`. Attach these three files to a draft GitHub release targeting the exact tested commit. Keep RC releases marked as prereleases. Do not reuse a version.
4. Before stable publication, merge reviewed code, update the version and replace branch-specific links with the reviewed tag. Rebuild, verify and tag that exact main commit.
5. For first publication, the PyPI owner must configure a pending trusted publisher with project sonar-integrity, owner bayrammgok, repository sonar-integrity, workflow publish.yml and environment pypi. Enable deployment protection on the GitHub environment. Never put tokens in the repository.
6. Publishing the GitHub release does not automatically publish on PyPI. Dispatch the Publish reviewed release workflow on main with the public tag. It checks the tag against main, artifact names, checksums, metadata and CLI launch before the isolated OIDC publish job. Review the resulting project page and install the exact version from a clean environment.

A release candidate may remain GitHub-only. [Trusted publishing documentation](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

## Software citation and archiving

Keep one authoritative metadata file, `CITATION.cff`. Validate it with `cffconvert --validate` and inspect `cffconvert --format bibtex`. Check the author spelling, version, release date in UTC, license and release URL against the published record. For a new version remove the previous version's commit and version DOI before tagging. A release cannot contain its own Git hash. Record the verified tag target on main after release.

Check Zenodo for an existing record before depositing. Archive the exact tagged source once, either manually or via the GitHub integration. Use the same Zenodo version family for subsequent releases. Confirm that the public landing page resolves, matches the software version and lists the intended archive before adding its version DOI to the citation and [research guide](research.md). Keep a concept DOI for references to the project across versions. Never use a dataset DOI as the software DOI.
