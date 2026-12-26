# Contributing

`README.md` is generated, so don't edit it. The list lives in [`data/spoons.yaml`](data/spoons.yaml).

## Getting a Spoon listed

A Spoon qualifies if it:

- is in a public GitHub repository that isn't archived;
- installs with `hs.spoons.use()`, from the repository or a release zip;
- sits at the top of the repository, or in a `*.spoon2` directory at the top level or in `Spoons/`;
- is useful outside its author's own configuration.

To add one:

1. Give the repository the [`hammerspoon2-spoon`](https://github.com/topics/hammerspoon2-spoon) topic, so it can be found.

2. Run `mise run discover` to refresh [`data/catalog.json`](data/catalog.json) from GitHub.

3. Add the Spoon to `data/spoons.yaml`, with a category from [`data/categories.yaml`](data/categories.yaml):

   ```yaml
   owner/repo:
     SpoonName:
       category: windows
   ```

   The description comes from the Spoon's `spoon.json`. Add a `description` only to replace one that is unclear, long or not in English.

4. Run `mise run generate`, then `hk check --all`.

## Previewing the site

`mise run serve-site` builds the site and opens it at <http://localhost:8000>. After editing `data/`, run `mise run site-pages` in another terminal and the page reloads.

## Maintaining the list

- `mise run pending` prints Spoons that are neither listed nor ignored.
- [`data/ignored.yaml`](data/ignored.yaml) records Spoons that won't be listed, with the reason.
- `mise run generate` refuses to run if a listed Spoon was removed, was archived or can no longer be installed.

Twice a month, [`discovery.yml`](.github/workflows/discovery.yml) refreshes the catalog. It opens:

- a pull request, if anything published has changed. It merges itself once its checks pass, unless `README.md` changed: review that text before merging, since descriptions come from the Spoons' authors.
- a `discovery-report` issue, if there are Spoons to triage or listed ones that broke. When a listed Spoon broke, the pull request's checks fail too.

To triage, work on your own branch rather than the pull request's, which the next run overwrites: run `mise run discover`, edit `data/spoons.yaml` or `data/ignored.yaml`, then run `mise run generate`. The next run closes whatever that settled.
