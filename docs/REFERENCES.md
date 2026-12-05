# References

Where the ideas in Chip555's autorouter come from. The code is our own; these are the published works it builds on,
so anyone can check the source of each method.

The papers themselves are **not** stored in this repository. They belong to their publishers (IEEE, ACM, Wiley/Nokia
Bell Labs), the same reason the repository never redistributes datasheets. Each one is reachable through its DOI, and
most university libraries give free access.

## Algorithms

| Work | What Chip555 takes from it | Where in the code |
| --- | --- | --- |
| C. Y. Lee, "An Algorithm for Path Connections and Its Applications", *IRE Transactions on Electronic Computers*, vol. EC-10, no. 3, pp. 346–365, 1961. [doi:10.1109/TEC.1961.5219222](https://doi.org/10.1109/TEC.1961.5219222) | Routing as a shortest path through a grid of cells with obstacles: the maze router. Written at Bell Labs for wiring problems. | `Agent/core/ruteo/grilla.py`, `busqueda.py` |
| P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of Minimum Cost Paths", *IEEE Transactions on Systems Science and Cybernetics*, vol. 4, no. 2, pp. 100–107, 1968. [doi:10.1109/TSSC.1968.300136](https://doi.org/10.1109/TSSC.1968.300136) | A\*: the same shortest path, searched toward the target with a heuristic that never overestimates (here, the octile distance to the target's box), so the path found is still the cheapest. | `Agent/core/ruteo/busqueda.py` |
| R. C. Prim, "Shortest Connection Networks and Some Generalizations", *Bell System Technical Journal*, vol. 36, no. 6, pp. 1389–1401, 1957. [doi:10.1002/j.1538-7305.1957.tb01515.x](https://doi.org/10.1002/j.1538-7305.1957.tb01515.x) | The minimum spanning tree between the groups of a net: which connections are missing (the ratsnest) and in what order a multi-pin net grows. | `Agent/core/ruteo/modelo.py` (`_arbol_minimo`) |
| L. McMurchie, C. Ebeling, "PathFinder: A Negotiation-Based Performance-Driven Router for FPGAs", *Proceedings of the 3rd ACM International Symposium on Field-Programmable Gate Arrays (FPGA '95)*, pp. 111–117, 1995. [doi:10.1145/201310.201328](https://doi.org/10.1145/201310.201328) | Negotiated congestion: routes compete for the same space and the ones that are in the way are routed again. Chip555 uses the simpler rip-up-and-reroute form today (only its own routes are ripped, never yours); full negotiation with history costs is chapter 9.4. | `Agent/core/ruteo/rutear.py`, `busqueda.py` (soft mode) |

## Standards and formats

| Source | Used for |
| --- | --- |
| IPC-2221, *Generic Standard on Printed Board Design* (IPC). Not freely redistributable. | Track width against current (`Agent/core/pistas.py`). |
| KiCad file formats, [dev-docs.kicad.org/en/file-formats](https://dev-docs.kicad.org/en/file-formats/) | Reading and writing `.kicad_pcb` and `.kicad_pro` (KiCad 6 to 10). |
| KiCad design rules (netclasses, clearances), [docs.kicad.org](https://docs.kicad.org/) | Clearance between two netclasses = the larger of the two, as KiCad does (`reglas_diseno.py`). |

## Adding a reference

When a new method enters the code, add its row here in the same change: the full citation with its DOI or official
link, what is taken from it, and the file that uses it.
