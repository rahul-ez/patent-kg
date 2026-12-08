# IEEE Access manuscript package

**Prior-Art Discovery and Invention Screening from Short Technical Descriptions**

This expanded edition documents catalogue verification, graph construction,
assessment formulas, and the recorded cooler assessment in more detail. Two
appendices describe benchmark reproduction and the pending relevance review.

Open `patent-intelligence.tex` as the main document. Edit `author-details.tex` with the real byline, affiliations, corresponding author, and one short biography for each author. Add any applicable funding or publication disclosures. Rebuild the PDF after editing so the source and PDF agree.

```text
pdflatex -halt-on-error patent-intelligence.tex
bibtex patent-intelligence
pdflatex -halt-on-error patent-intelligence.tex
pdflatex -halt-on-error patent-intelligence.tex
```

The source archive contains the IEEE Access class, fonts, graphic assets, bibliography, and case-result values. The rendered manuscript uses double-column formatting. The submission portal requires a corresponding author and an ORCID for the submitting author. [IEEE Access submission guidance](https://ieeeaccess.ieee.org/authors/submission-guidelines/)

## Evidence scope

The two main benchmarks answer distinct questions. The external DAPFAM comparison tests lexical and dense reference recovery. The CPU workload tests embedding reuse within an otherwise unchanged graph-enabled system. The reproducibility archive includes the broader local ablation, and the paper covers the graph method without attributing the external benchmark's retrieval gain to it.

The full assessment walkthrough uses a separate public vaccine-carrier input. This exercise verifies that the current pipeline, fast assessment, and local guidance produce a result for the same input. The short-description review packet still requires independent grades to measure mechanism-level relevance. The screening and guidance have preliminary research uses.
