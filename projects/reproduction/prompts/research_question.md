# Project 2 — Paper reproduction input

## Target paper
Wu, L., Wang, D. & Evans, J. A. "Large teams develop and small teams disrupt science and technology", Nature 566, 378–382 (2019). https://www.nature.com/articles/s41586-019-0941-9

## Research question (example input from the assignment)
How does team size influence the balance between disruptive innovation and developmental research in science and technology?

## Method notes (grounded in the paper's public page / Extended Data)
- Disruption is defined on a focal paper's citation network using three counts of subsequent works: n_i (cites focal only), n_j (cites focal and at least one of its references), n_k (cites its references but not focal). Main-text D0 uses these counts (standard form (n_i - n_j)/(n_i + n_j + n_k)); Extended Data Fig. 5g additionally defines D3 = n_i/(n_i + n_j) and robustness variants D1 (no self-citations), D2 (popular references only), D4 (citation counts instead of paper counts).
- Team size m = number of team members/authors; small teams m <= 3, large teams m > 3. Main figures examine m = 1..10; extended analyses reach m = 100.
- Main findings to examine: average disruption percentile decreases with team size while median/average citations increase (Fig. 2, Extended Data Fig. 3a); pattern robust across observation windows 5–40 years (Extended Data Fig. 3d–m) and after controlling for publication year, topics and author (Extended Data Fig. 3b).
- Original study: >65 million papers, patents and software products, 1954–2014; Web of Science articles 24,174,022 (1954–2014).

## Available real data for this project
SciSciNet v1 `SciSciNet_Papers.tsv` deterministic byte-range sample (70,303 real papers, years 1876–2022) with **precomputed** `Disruption`, `Team_Size`, `Citation_Count`, `Reference_Count`, `Year`. See `docs/DATA_PROVENANCE.md`.

## Reproduction scope declaration
This is a **partial independent replication / secondary analysis of precomputed disruption metrics**, not a recomputation from full forward/backward citation neighborhoods and not a full replication of the 65M-paper original. The harness dynamically plans and executes real SQL analysis when LLM credentials are configured; when credentials are absent, a separately labeled deterministic secondary analysis is executed and the LLM role is recorded as BLOCKED.
