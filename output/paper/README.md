# Patent research manuscripts

## From Invention Descriptions to Prior-Art Evidence

Open `patent-discovery.tex` as the main document. Keep
`patent-discovery-results.tex` and `patent-discovery.bib` beside it. The
source archive includes the IEEE-style class and font assets.

```text
pdflatex -halt-on-error patent-discovery.tex
bibtex patent-discovery
pdflatex -halt-on-error patent-discovery.tex
pdflatex -halt-on-error patent-discovery.tex
```

The draft uses an anonymous title block. Add the authors and affiliations when
they are confirmed. The [reproducibility notes](../../docs/reports/paper-retrieval-evidence.md)
describe both benchmark samples and the pending independent relevance review.

## Earlier platform manuscript

The submission draft is in `patent-retrieval.tex`. Open the folder as a LaTeX project, select pdfLaTeX, and use that file as the main document. The supplied IEEE Access class and its assets are included unchanged. The manuscript omits the template's publication-only DOI and volume metadata.

Build from this directory with a LaTeX distribution that includes BibTeX and the packages used in the source.

```text
pdflatex -halt-on-error patent-retrieval.tex
bibtex patent-retrieval
pdflatex -halt-on-error patent-retrieval.tex
pdflatex -halt-on-error patent-retrieval.tex
```

Edit the title-block author, affiliation, and correspondence information before submission. The benchmark reports one fixed CPU workload and cites the repository's verification records.
